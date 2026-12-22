from fastapi import APIRouter

from api.chart import ChartOut, get_chart

router = APIRouter(tags=["public"])


@router.get("", operation_id="public_chart", summary="The seating chart with free/reserved status")
async def public_chart() -> ChartOut:
    return await get_chart()
