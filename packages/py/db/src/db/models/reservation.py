"""Reservations and their seats.

A reservation holds the seller and customer name once; each of its seats carries its own ticket
number. Uniqueness is enforced by the database, not the application, so two sellers saving at the
same moment cannot double-book a seat or sell one ticket number twice:

- ``one_active_seat`` / ``one_active_ticket``: partial unique indexes that apply only to active
  rows. Cancelling a reservation frees its seats and its ticket numbers for resale, while the
  cancelled rows stay in the table as the audit trail the CSV export reads.
"""

from datetime import datetime, timezone

from sqlalchemy import Index, text
from sqlmodel import Field, SQLModel

ACTIVE = "active"
CANCELLED = "cancelled"


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Reservation(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    seller_name: str = Field(min_length=1, max_length=200)
    customer_name: str = Field(min_length=1, max_length=200)
    status: str = Field(default=ACTIVE, max_length=20, index=True)
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class ReservationSeat(SQLModel, table=True):
    __table_args__ = (
        Index(
            "one_active_seat",
            "seat_id",
            unique=True,
            sqlite_where=text("status = 'active'"),
            postgresql_where=text("status = 'active'"),
        ),
        Index(
            "one_active_ticket",
            "ticket_number",
            unique=True,
            sqlite_where=text("status = 'active'"),
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    reservation_id: int = Field(foreign_key="reservation.id", index=True)
    # ``<section-id>:<row-id>:<seat-number>``, as the venue config names it.
    seat_id: str = Field(max_length=100)
    ticket_number: str = Field(min_length=1, max_length=100)
    status: str = Field(default=ACTIVE, max_length=20)
