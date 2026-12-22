from fastapi import APIRouter, HTTPException

from api.reservations import (
    ReservationError,
    ReservationOut,
    UpdateReservationRequest,
    cancel_reservation,
    update_reservation,
)

router = APIRouter(tags=["seller"])


@router.patch("", operation_id="seller_update_reservation", summary="Edit names or ticket numbers of a reservation")
async def seller_update_reservation(reservation_id: int, request: UpdateReservationRequest) -> ReservationOut:
    try:
        return await update_reservation(reservation_id, request)
    except ReservationError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail)


@router.delete("", operation_id="seller_cancel_reservation", summary="Cancel a reservation, freeing its seats")
async def seller_cancel_reservation(reservation_id: int) -> ReservationOut:
    try:
        return await cancel_reservation(reservation_id)
    except ReservationError as error:
        raise HTTPException(status_code=error.status_code, detail=error.detail)
