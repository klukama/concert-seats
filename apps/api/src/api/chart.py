"""The public seating chart: the venue layout plus each seat's free/reserved status.

Status only — customer names and ticket numbers never leave the seller and admin endpoints.
"""

from pydantic import BaseModel

from api.event_config import get_layout
from api.reservations import active_seat_ids


class ChartSeat(BaseModel):
    id: str
    number: int
    status: str  # "free" | "reserved"


class ChartBlock(BaseModel):
    kind: str  # "seats" | "aisle" | "access_aisle"
    seats: list[ChartSeat] = []


class ChartRow(BaseModel):
    id: str
    blocks: list[ChartBlock]


class ChartSection(BaseModel):
    id: str
    name: str
    rows: list[ChartRow]


class ChartOut(BaseModel):
    event: str
    sections: list[ChartSection]
    total_seats: int
    reserved_seats: int


async def get_chart() -> ChartOut:
    layout = get_layout()
    reserved = await active_seat_ids()
    sections = [
        ChartSection(
            id=section.id,
            name=section.name,
            rows=[
                ChartRow(
                    id=row.id,
                    blocks=[
                        ChartBlock(
                            kind=block.kind,
                            seats=[
                                ChartSeat(
                                    id=seat.id,
                                    number=seat.number,
                                    status="reserved" if seat.id in reserved else "free",
                                )
                                for seat in block.seats
                            ],
                        )
                        for block in row.blocks
                    ],
                )
                for row in section.rows
            ],
        )
        for section in layout.sections
    ]
    reserved_in_config = len(reserved & layout.seat_ids)
    return ChartOut(
        event=layout.event,
        sections=sections,
        total_seats=len(layout.seat_ids),
        reserved_seats=reserved_in_config,
    )
