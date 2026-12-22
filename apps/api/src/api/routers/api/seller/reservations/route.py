from fastapi import APIRouter, HTTPException

from api.reservations import (
    CreateReservationRequest,
    ReservationError,
    ReservationOut,
    create_reservation,
    list_active_reservations,
)

router = APIRouter(tags=["seller"])


@router.get("", operation_id="seller_list_reservations", summary="List active reservations with full details")
async def seller_list_reservations() -> list[ReservationOut]:
    return await list_active_reservations()


@router.post("", operation_id="seller_create_reservation", summary="Reserve one or more seats for a customer")
async def seller_create_reservation(request: CreateReservationRequest) -> ReservationOut:
    try:
        return await create_reservation(request)
    except ReservationError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail)
