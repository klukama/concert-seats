"""Reservation business logic: create, list, edit, cancel, CSV export, admin overview.

Every write is one transaction, and the database's partial unique indexes (one active row per
seat, one active row per ticket number) are the final guard against two sellers saving at the
same moment. The pre-checks below exist to return a useful conflict message; the indexes exist
so a race cannot slip through anyway.
"""

import csv
import io
from datetime import datetime, timezone

from db import get_session_maker
from db.models.reservation import ACTIVE, CANCELLED, Reservation, ReservationSeat
from env.event import env as event_env
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.event_config import get_layout


class ReservationError(Exception):
    """A reservation request the API refuses, with the HTTP status it maps to."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class SeatRequest(BaseModel):
    seat_id: str = Field(min_length=1, max_length=100)
    ticket_number: str = Field(min_length=1, max_length=100)


class CreateReservationRequest(BaseModel):
    seller_name: str = Field(min_length=1, max_length=200)
    customer_name: str = Field(min_length=1, max_length=200)
    seats: list[SeatRequest] = Field(min_length=1)


class UpdateReservationRequest(BaseModel):
    seller_name: str = Field(min_length=1, max_length=200)
    customer_name: str = Field(min_length=1, max_length=200)
    # One entry per seat the reservation already has; seats themselves do not change (cancel and
    # re-book to move seats).
    tickets: list[SeatRequest] = Field(min_length=1)


class SeatOut(BaseModel):
    seat_id: str
    ticket_number: str
    status: str


class ReservationOut(BaseModel):
    id: int
    seller_name: str
    customer_name: str
    status: str
    created_at: datetime
    updated_at: datetime
    seats: list[SeatOut]


class OverviewOut(BaseModel):
    event: str
    total_seats: int
    reserved_seats: int
    free_seats: int
    warnings: list[str]
    seller_passcodes: list[str]


def _reservation_out(reservation: Reservation, seats: list[ReservationSeat]) -> ReservationOut:
    return ReservationOut(
        id=reservation.id,
        seller_name=reservation.seller_name,
        customer_name=reservation.customer_name,
        status=reservation.status,
        created_at=reservation.created_at,
        updated_at=reservation.updated_at,
        seats=[
            SeatOut(seat_id=seat.seat_id, ticket_number=seat.ticket_number, status=seat.status)
            for seat in seats
        ],
    )


async def _load_reservations(*, include_cancelled: bool) -> list[ReservationOut]:
    async with get_session_maker()() as session:
        statement = select(Reservation).order_by(Reservation.id)
        if not include_cancelled:
            statement = statement.where(Reservation.status == ACTIVE)
        reservations = list((await session.execute(statement)).scalars())
        if not reservations:
            return []
        ids = [reservation.id for reservation in reservations]
        seats = list(
            (
                await session.execute(
                    select(ReservationSeat).where(ReservationSeat.reservation_id.in_(ids)).order_by(ReservationSeat.id)
                )
            ).scalars()
        )
    by_reservation: dict[int, list[ReservationSeat]] = {reservation_id: [] for reservation_id in ids}
    for seat in seats:
        by_reservation[seat.reservation_id].append(seat)
    return [
        _reservation_out(reservation, by_reservation[reservation.id]) for reservation in reservations
    ]


async def list_active_reservations() -> list[ReservationOut]:
    return await _load_reservations(include_cancelled=False)


async def list_all_reservations() -> list[ReservationOut]:
    return await _load_reservations(include_cancelled=True)


async def active_seat_ids() -> set[str]:
    async with get_session_maker()() as session:
        rows = await session.execute(select(ReservationSeat.seat_id).where(ReservationSeat.status == ACTIVE))
        return set(rows.scalars())


def _check_new_seats(seats: list[SeatRequest]) -> None:
    layout = get_layout()
    seat_ids = [seat.seat_id for seat in seats]
    if len(set(seat_ids)) != len(seat_ids):
        raise ReservationError(400, "Each seat can appear only once in a reservation.")
    ticket_numbers = [seat.ticket_number for seat in seats]
    if len(set(ticket_numbers)) != len(ticket_numbers):
        raise ReservationError(400, "Each seat needs its own distinct ticket number.")
    unknown = [seat_id for seat_id in seat_ids if seat_id not in layout.seat_ids]
    if unknown:
        raise ReservationError(400, f"Unknown seat(s): {', '.join(unknown)}. Check the seating chart.")


async def _conflicts(
    session: AsyncSession, seats: list[SeatRequest], *, exclude_reservation_id: int | None = None
) -> list[str]:
    """Active rows that would collide with the requested seats or ticket numbers."""
    seat_ids = [seat.seat_id for seat in seats]
    ticket_numbers = [seat.ticket_number for seat in seats]
    statement = select(ReservationSeat).where(
        ReservationSeat.status == ACTIVE,
        (ReservationSeat.seat_id.in_(seat_ids)) | (ReservationSeat.ticket_number.in_(ticket_numbers)),
    )
    if exclude_reservation_id is not None:
        statement = statement.where(ReservationSeat.reservation_id != exclude_reservation_id)
    conflicts = []
    for row in (await session.execute(statement)).scalars():
        if row.seat_id in seat_ids:
            conflicts.append(f"seat {row.seat_id} is already reserved")
        if row.ticket_number in ticket_numbers:
            conflicts.append(f"ticket number {row.ticket_number} is already in use")
    return conflicts


async def create_reservation(request: CreateReservationRequest) -> ReservationOut:
    _check_new_seats(request.seats)
    async with get_session_maker()() as session:
        conflicts = await _conflicts(session, request.seats)
        if conflicts:
            raise ReservationError(409, "; ".join(conflicts))
        reservation = Reservation(seller_name=request.seller_name, customer_name=request.customer_name)
        session.add(reservation)
        try:
            await session.flush()
            seats = [
                ReservationSeat(reservation_id=reservation.id, seat_id=seat.seat_id, ticket_number=seat.ticket_number)
                for seat in request.seats
            ]
            session.add_all(seats)
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise ReservationError(409, "A seat or ticket number was taken by another sale just now. Please retry.")
        return _reservation_out(reservation, seats)


async def _get_reservation(session: AsyncSession, reservation_id: int) -> Reservation:
    reservation = await session.get(Reservation, reservation_id)
    if reservation is None:
        raise ReservationError(404, f"Reservation {reservation_id} does not exist.")
    return reservation


async def update_reservation(reservation_id: int, request: UpdateReservationRequest) -> ReservationOut:
    async with get_session_maker()() as session:
        reservation = await _get_reservation(session, reservation_id)
        if reservation.status != ACTIVE:
            raise ReservationError(409, "A cancelled reservation cannot be edited.")
        seats = list(
            (
                await session.execute(
                    select(ReservationSeat).where(
                        ReservationSeat.reservation_id == reservation_id, ReservationSeat.status == ACTIVE
                    )
                )
            ).scalars()
        )
        requested = {ticket.seat_id: ticket.ticket_number for ticket in request.tickets}
        if len(requested) != len(request.tickets):
            raise ReservationError(400, "Each seat can appear only once.")
        current_ids = {seat.seat_id for seat in seats}
        if set(requested) != current_ids:
            raise ReservationError(400, "Tickets must name exactly the reservation's current seats; seats do not change on edit.")
        if len(set(requested.values())) != len(requested):
            raise ReservationError(400, "Each seat needs its own distinct ticket number.")
        ticket_requests = [SeatRequest(seat_id=seat_id, ticket_number=number) for seat_id, number in requested.items()]
        conflicts = await _conflicts(session, ticket_requests, exclude_reservation_id=reservation_id)
        if conflicts:
            raise ReservationError(409, "; ".join(conflicts))
        reservation.seller_name = request.seller_name
        reservation.customer_name = request.customer_name
        reservation.updated_at = datetime.now(timezone.utc)
        for seat in seats:
            seat.ticket_number = requested[seat.seat_id]
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise ReservationError(409, "A ticket number was taken by another sale just now. Please retry.")
        return _reservation_out(reservation, seats)


async def cancel_reservation(reservation_id: int) -> ReservationOut:
    async with get_session_maker()() as session:
        reservation = await _get_reservation(session, reservation_id)
        seats = list(
            (
                await session.execute(
                    select(ReservationSeat).where(ReservationSeat.reservation_id == reservation_id)
                )
            ).scalars()
        )
        if reservation.status == ACTIVE:
            reservation.status = CANCELLED
            reservation.updated_at = datetime.now(timezone.utc)
            for seat in seats:
                seat.status = CANCELLED
            await session.commit()
        return _reservation_out(reservation, seats)


async def reservations_csv() -> str:
    """Every reservation and seat, cancelled ones included, as CSV."""
    layout = get_layout()
    reservations = await list_all_reservations()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "reservation_id",
            "reservation_status",
            "seller_name",
            "customer_name",
            "seat_id",
            "section",
            "row",
            "seat_number",
            "seat_status",
            "ticket_number",
            "seat_in_config",
            "created_at",
            "updated_at",
        ]
    )
    for reservation in reservations:
        for seat in reservation.seats:
            found = layout.find_seat(seat.seat_id)
            section, row_id, number = found if found is not None else ("", "", "")
            writer.writerow(
                [
                    reservation.id,
                    reservation.status,
                    reservation.seller_name,
                    reservation.customer_name,
                    seat.seat_id,
                    section,
                    row_id,
                    number,
                    seat.status,
                    seat.ticket_number,
                    found is not None,
                    reservation.created_at.isoformat(),
                    reservation.updated_at.isoformat(),
                ]
            )
    return buffer.getvalue()


async def overview() -> OverviewOut:
    layout = get_layout()
    reserved = await active_seat_ids()
    warnings = [
        f"Seat {seat_id} has an active reservation but is no longer in the venue config."
        for seat_id in sorted(reserved - layout.seat_ids)
    ]
    total = len(layout.seat_ids)
    reserved_in_config = len(reserved & layout.seat_ids)
    return OverviewOut(
        event=layout.event,
        total_seats=total,
        reserved_seats=reserved_in_config,
        free_seats=total - reserved_in_config,
        warnings=warnings,
        seller_passcodes=event_env.seller_passcode_list(),
    )
