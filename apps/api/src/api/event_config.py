"""The venue layout, read from ``event.config.json`` and expanded into a seating chart.

The layout lives in a file, not the database: adding or removing seats means editing the file,
never a migration. The file is re-read whenever its mtime changes, so an edit shows up on the next
request without a restart. Reservations reference seats by the id this module derives
(``<section-id>:<row-id>:<seat-number>``); a seat removed from the file keeps its reservation
rows, which the admin overview flags.
"""

import json
from pathlib import Path

from env.event import env as event_env
from pydantic import BaseModel, Field, model_validator


class Block(BaseModel):
    """One horizontal part of a row: a run of seats, or a gap (aisle / access aisle)."""

    seats: int | None = Field(default=None, ge=1)
    aisle: bool = False
    access_aisle: bool = False

    @model_validator(mode="after")
    def _exactly_one_kind(self) -> "Block":
        kinds = sum([self.seats is not None, self.aisle, self.access_aisle])
        if kinds != 1:
            raise ValueError("a block is exactly one of: seats, aisle, access_aisle")
        return self


class Row(BaseModel):
    id: str = Field(min_length=1)
    blocks: list[Block] = Field(min_length=1)


class Section(BaseModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    rows: list[Row] = Field(min_length=1)


class EventConfig(BaseModel):
    event: str = Field(min_length=1)
    sections: list[Section] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> "EventConfig":
        section_ids = [section.id for section in self.sections]
        if len(set(section_ids)) != len(section_ids):
            raise ValueError("section ids must be unique")
        for section in self.sections:
            row_ids = [row.id for row in section.rows]
            if len(set(row_ids)) != len(row_ids):
                raise ValueError(f"row ids must be unique within section {section.id!r}")
            for row in section.rows:
                if not any(block.seats is not None for block in row.blocks):
                    raise ValueError(f"row {section.id}:{row.id} has no seats")
        return self


class Seat(BaseModel):
    id: str
    number: int


class LayoutBlock(BaseModel):
    kind: str  # "seats" | "aisle" | "access_aisle"
    seats: list[Seat] = []


class LayoutRow(BaseModel):
    id: str
    blocks: list[LayoutBlock]


class LayoutSection(BaseModel):
    id: str
    name: str
    rows: list[LayoutRow]


class Layout(BaseModel):
    event: str
    sections: list[LayoutSection]
    seat_ids: set[str]

    def find_seat(self, seat_id: str) -> tuple[str, str, int] | None:
        """The seat's (section name, row id, number), or None when the config no longer has it."""
        for section in self.sections:
            for row in section.rows:
                for block in row.blocks:
                    for seat in block.seats:
                        if seat.id == seat_id:
                            return section.name, row.id, seat.number
        return None


def seat_id(section_id: str, row_id: str, number: int) -> str:
    return f"{section_id}:{row_id}:{number}"


def expand(config: EventConfig) -> Layout:
    sections: list[LayoutSection] = []
    seat_ids: set[str] = set()
    for section in config.sections:
        rows: list[LayoutRow] = []
        for row in section.rows:
            blocks: list[LayoutBlock] = []
            number = 0
            for block in row.blocks:
                if block.seats is not None:
                    seats = []
                    for _ in range(block.seats):
                        number += 1
                        sid = seat_id(section.id, row.id, number)
                        seats.append(Seat(id=sid, number=number))
                        seat_ids.add(sid)
                    blocks.append(LayoutBlock(kind="seats", seats=seats))
                elif block.aisle:
                    blocks.append(LayoutBlock(kind="aisle"))
                else:
                    blocks.append(LayoutBlock(kind="access_aisle"))
            rows.append(LayoutRow(id=row.id, blocks=blocks))
        sections.append(LayoutSection(id=section.id, name=section.name, rows=rows))
    return Layout(event=config.event, sections=sections, seat_ids=seat_ids)


def _find_repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "package.json").is_file() and (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()


def config_path() -> Path:
    path = Path(event_env.event_config_path)
    return path if path.is_absolute() else _find_repo_root() / path


_cache: tuple[float, Layout] | None = None


def get_layout() -> Layout:
    """The current layout, re-read from disk when the file changed since the last read."""
    global _cache
    path = config_path()
    mtime = path.stat().st_mtime
    if _cache is None or _cache[0] != mtime:
        config = EventConfig.model_validate(json.loads(path.read_text()))
        _cache = (mtime, expand(config))
    return _cache[1]


def reload_for_tests() -> None:
    global _cache
    _cache = None
