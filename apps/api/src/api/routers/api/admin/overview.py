from fastapi import APIRouter

from api.reservations import OverviewOut, overview

router = APIRouter(tags=["admin"])


@router.get("", operation_id="admin_overview", summary="Seat counts, config warnings and seller passcodes for QR printing")
async def admin_overview() -> OverviewOut:
    return await overview()
