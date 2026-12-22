"""The venue config: expansion into seat ids, validation, and hot reload. No database needed."""

import json
import os

import pytest
from env.event import env as event_env
from pydantic import ValidationError

from api import event_config
from api.event_config import EventConfig, expand, get_layout

TEST_CONFIG = {
    "event": "Test Concert",
    "sections": [
        {
            "id": "a",
            "name": "Hall A",
            "rows": [
                {"id": "1", "blocks": [{"seats": 2}, {"aisle": True}, {"seats": 2}]},
                {"id": "2", "blocks": [{"seats": 3}]},
            ],
        },
        {
            "id": "b",
            "name": "Hall B",
            "rows": [
                {"id": "1", "blocks": [{"seats": 1}, {"aisle": True}, {"access_aisle": True}]},
            ],
        },
    ],
}


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    path = tmp_path / "event.config.json"
    path.write_text(json.dumps(TEST_CONFIG))
    monkeypatch.setattr(event_env, "event_config_path", str(path))
    event_config.reload_for_tests()
    yield path
    event_config.reload_for_tests()


def test_seat_numbers_continue_across_an_aisle(config_path) -> None:
    layout = get_layout()
    row = layout.sections[0].rows[0]
    assert [block.kind for block in row.blocks] == ["seats", "aisle", "seats"]
    assert [seat.id for seat in row.blocks[0].seats] == ["a:1:1", "a:1:2"]
    assert [seat.id for seat in row.blocks[2].seats] == ["a:1:3", "a:1:4"]
    assert [seat.number for seat in row.blocks[2].seats] == [3, 4]


def test_access_aisle_is_a_gap_without_seats(config_path) -> None:
    layout = get_layout()
    row = layout.sections[1].rows[0]
    assert [block.kind for block in row.blocks] == ["seats", "aisle", "access_aisle"]
    assert row.blocks[2].seats == []
    assert layout.seat_ids == {"a:1:1", "a:1:2", "a:1:3", "a:1:4", "a:2:1", "a:2:2", "a:2:3", "b:1:1"}


def test_find_seat_reads_its_position(config_path) -> None:
    layout = get_layout()
    assert layout.find_seat("a:1:3") == ("Hall A", "1", 3)
    assert layout.find_seat("a:9:9") is None


def test_a_file_edit_reloads_the_layout_without_a_restart(config_path) -> None:
    assert len(get_layout().seat_ids) == 8
    edited = json.loads(config_path.read_text())
    edited["sections"][0]["rows"][1]["blocks"] = [{"seats": 5}]
    config_path.write_text(json.dumps(edited))
    # mtime granularity must not hide the edit from the reload check.
    stat = config_path.stat()
    os.utime(config_path, (stat.st_atime, stat.st_mtime + 10))
    layout = get_layout()
    assert len(layout.seat_ids) == 10
    assert "a:2:5" in layout.seat_ids


def test_a_removed_seat_disappears_from_the_layout_but_its_id_is_just_a_string(config_path) -> None:
    edited = json.loads(config_path.read_text())
    edited["sections"].pop(1)
    config_path.write_text(json.dumps(edited))
    stat = config_path.stat()
    os.utime(config_path, (stat.st_atime, stat.st_mtime + 10))
    assert "b:1:1" not in get_layout().seat_ids


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda c: c["sections"][0]["rows"][0]["blocks"].__setitem__(0, {"seats": 2, "aisle": True}), id="two-kinds"),
        pytest.param(lambda c: c["sections"][0]["rows"][0].__setitem__("blocks", [{"aisle": True}]), id="row-without-seats"),
        pytest.param(lambda c: c["sections"][0].__setitem__("rows", [c["sections"][0]["rows"][0], c["sections"][0]["rows"][0]]), id="duplicate-row-ids"),
        pytest.param(lambda c: c.__setitem__("sections", [c["sections"][0], c["sections"][0]]), id="duplicate-section-ids"),
        pytest.param(lambda c: c["sections"][0]["rows"][0]["blocks"].__setitem__(0, {"seats": 0}), id="zero-seats"),
    ],
)
def test_invalid_configs_are_refused(mutate) -> None:
    config = json.loads(json.dumps(TEST_CONFIG))
    mutate(config)
    with pytest.raises(ValidationError):
        EventConfig.model_validate(config)


def test_the_shipped_venue_config_is_well_formed() -> None:
    """The committed event.config.json must load and expand consistently, whatever layout it holds.

    Counts are deliberately not asserted: editing this file is how the organizer adapts the venue.
    """
    from pathlib import Path

    root = next(
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "package.json").is_file() and (parent / "pyproject.toml").is_file()
    )
    path = root / "event.config.json"
    assert path.is_file(), "the repo ships event.config.json at its root"
    layout = expand(EventConfig.model_validate(json.loads(path.read_text())))
    assert len(layout.seat_ids) > 0
    # Seat ids are unique and every seat finds its own position again.
    for section in layout.sections:
        for row in section.rows:
            number = 0
            for block in row.blocks:
                for seat in block.seats:
                    number += 1
                    assert seat.number == number
                    assert layout.find_seat(seat.id) == (section.name, row.id, seat.number)
    assert len(layout.seat_ids) == sum(
        len(block.seats)
        for section in layout.sections
        for row in section.rows
        for block in row.blocks
    )
