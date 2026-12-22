from fastapi import APIRouter

from api.reservations import ReservationOut, list_all_reservations

router = APIRouter(tags=["admin"])


@router.get("", operation_id="admin_list_reservations", summary="List every reservation, cancelled ones included")
async def admin_list_reservations() -> list[ReservationOut]:
    return await list_all_reservations()
