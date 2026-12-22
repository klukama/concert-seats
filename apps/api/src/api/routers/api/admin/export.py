from fastapi import APIRouter, Response

from api.reservations import reservations_csv

router = APIRouter(tags=["admin"])


@router.get("", operation_id="admin_export_csv", summary="Export all reservations as CSV")
async def admin_export_csv() -> Response:
    return Response(
        content=await reservations_csv(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="reservations.csv"'},
    )
