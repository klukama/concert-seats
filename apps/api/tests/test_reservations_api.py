"""The reservation API end to end, against a real Postgres.

Runs only when ``TEST_DATABASE_URL`` points at a **dedicated, disposable** database: every test
drops and recreates the schema there. Never point it at a database you care about. Without it the
whole module skips, like the repo's other live-Postgres suites.

Each test runs one ``asyncio.run``: the engine, the schema reset and the HTTP calls (through
httpx's ASGITransport, no separate portal loop) all share that one loop.
"""

import asyncio
import csv
import io
import json
import os

import httpx
import pytest
from db import create_engine, metadata
from db import engine as db_engine
from env.event import env as event_env
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api import event_config
from api.reservations import (
    CreateReservationRequest,
    ReservationError,
    ReservationOut,
    SeatRequest,
    create_reservation,
)
from conftest import build_app

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason="TEST_DATABASE_URL is not set")

SELLER = {"X-Passcode": "seller-one"}
OTHER_SELLER = {"X-Passcode": "seller-two"}
ADMIN = {"X-Passcode": "admin-secret"}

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
            "rows": [{"id": "1", "blocks": [{"seats": 2}]}],
        },
    ],
}


class Harness:
    """A fresh schema and an HTTP client against the app, all inside the test's event loop."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
        config = tmp_path / "event.config.json"
        config.write_text(json.dumps(TEST_CONFIG))
        monkeypatch.setattr(event_env, "event_config_path", str(config))
        monkeypatch.setattr(event_env, "seller_passcodes", "seller-one,seller-two")
        monkeypatch.setattr(event_env, "admin_passcode", "admin-secret")
        event_config.reload_for_tests()
        self._monkeypatch = monkeypatch
        self.config_path = config

    async def __aenter__(self) -> httpx.AsyncClient:
        self.engine = create_engine(TEST_DATABASE_URL)
        maker = async_sessionmaker(
            bind=self.engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
        )
        self._monkeypatch.setattr(db_engine, "_engine", self.engine)
        self._monkeypatch.setattr(db_engine, "_session_maker", maker)
        async with self.engine.begin() as connection:
            await connection.run_sync(metadata.drop_all)
            await connection.run_sync(metadata.create_all)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=build_app()), base_url="http://test"
        )
        await self.client.__aenter__()
        return self.client

    async def __aexit__(self, *args: object) -> None:
        await self.client.__aexit__(*args)
        await self.engine.dispose()
        event_config.reload_for_tests()


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch, tmp_path) -> Harness:
    return Harness(monkeypatch, tmp_path)


def run(coro) -> None:
    asyncio.run(coro)


def create_body(seats: list[tuple[str, str]], seller: str = "Alice", customer: str = "Bob") -> dict:
    return {
        "seller_name": seller,
        "customer_name": customer,
        "seats": [{"seat_id": seat_id, "ticket_number": ticket} for seat_id, ticket in seats],
    }


def test_public_chart_needs_no_passcode_and_hides_customer_data(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            response = await client.get("/api/public/chart")
            assert response.status_code == 200
            chart = response.json()
            assert chart["event"] == "Test Concert"
            assert chart["total_seats"] == 9
            assert chart["reserved_seats"] == 0
            assert "customer_name" not in response.text

    run(scenario())


def test_seller_and_admin_routes_reject_missing_and_wrong_passcodes(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            for path in ("/api/seller/reservations", "/api/admin/overview", "/api/admin/export"):
                assert (await client.get(path)).status_code == 401
                assert (await client.get(path, headers={"X-Passcode": "wrong"})).status_code == 401
            # The admin passcode does not unlock seller routes, and vice versa.
            assert (await client.get("/api/seller/reservations", headers=ADMIN)).status_code == 401
            assert (await client.get("/api/admin/overview", headers=SELLER)).status_code == 401

    run(scenario())


def test_create_list_edit_cancel_and_resale(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            created = await client.post(
                "/api/seller/reservations",
                json=create_body([("a:1:1", "T-001"), ("a:1:2", "T-002")]),
                headers=SELLER,
            )
            assert created.status_code == 200
            reservation = created.json()
            assert reservation["seller_name"] == "Alice"
            assert reservation["customer_name"] == "Bob"
            assert [seat["ticket_number"] for seat in reservation["seats"]] == ["T-001", "T-002"]
            reservation_id = reservation["id"]

            chart = (await client.get("/api/public/chart")).json()
            assert chart["reserved_seats"] == 2

            listed = await client.get("/api/seller/reservations", headers=OTHER_SELLER)
            assert listed.status_code == 200
            assert [r["id"] for r in listed.json()] == [reservation_id]

            edited = await client.patch(
                f"/api/seller/reservations/{reservation_id}",
                json={
                    "seller_name": "Alice",
                    "customer_name": "Bob Smith",
                    "tickets": [
                        {"seat_id": "a:1:1", "ticket_number": "T-001"},
                        {"seat_id": "a:1:2", "ticket_number": "T-002-FIXED"},
                    ],
                },
                headers=SELLER,
            )
            assert edited.status_code == 200
            assert edited.json()["customer_name"] == "Bob Smith"
            assert [s["ticket_number"] for s in edited.json()["seats"]] == ["T-001", "T-002-FIXED"]

            cancelled = await client.delete(f"/api/seller/reservations/{reservation_id}", headers=SELLER)
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "cancelled"
            assert (await client.get("/api/public/chart")).json()["reserved_seats"] == 0
            assert (await client.get("/api/seller/reservations", headers=SELLER)).json() == []

            # The freed seat and ticket number can be sold again; the cancelled row stays as audit.
            resold = await client.post(
                "/api/seller/reservations",
                json=create_body([("a:1:1", "T-001")], seller="Carol", customer="Dan"),
                headers=OTHER_SELLER,
            )
            assert resold.status_code == 200
            admin_list = (await client.get("/api/admin/reservations", headers=ADMIN)).json()
            assert [r["status"] for r in admin_list] == ["cancelled", "active"]

    run(scenario())


def test_conflicts_are_refused_with_a_clear_message(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            assert (
                await client.post(
                    "/api/seller/reservations", json=create_body([("a:1:1", "T-001")]), headers=SELLER
                )
            ).status_code == 200

            double_booked = await client.post(
                "/api/seller/reservations", json=create_body([("a:1:1", "T-999")]), headers=OTHER_SELLER
            )
            assert double_booked.status_code == 409
            assert "a:1:1" in double_booked.json()["detail"]

            duplicate_ticket = await client.post(
                "/api/seller/reservations", json=create_body([("a:1:3", "T-001")]), headers=OTHER_SELLER
            )
            assert duplicate_ticket.status_code == 409
            assert "T-001" in duplicate_ticket.json()["detail"]

            unknown = await client.post(
                "/api/seller/reservations", json=create_body([("a:9:9", "T-100")]), headers=SELLER
            )
            assert unknown.status_code == 400

            repeated_seat = await client.post(
                "/api/seller/reservations",
                json=create_body([("a:1:3", "T-100"), ("a:1:3", "T-101")]),
                headers=SELLER,
            )
            assert repeated_seat.status_code == 400

            repeated_ticket = await client.post(
                "/api/seller/reservations",
                json=create_body([("a:1:3", "T-100"), ("a:1:4", "T-100")]),
                headers=SELLER,
            )
            assert repeated_ticket.status_code == 400

            missing_names = await client.post(
                "/api/seller/reservations",
                json=create_body([("a:1:3", "T-100")], seller="", customer=""),
                headers=SELLER,
            )
            assert missing_names.status_code == 422

    run(scenario())


def test_edit_refuses_cancelled_reservations_and_seat_changes(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            created = await client.post(
                "/api/seller/reservations", json=create_body([("a:1:1", "T-001")]), headers=SELLER
            )
            reservation_id = created.json()["id"]

            wrong_seats = await client.patch(
                f"/api/seller/reservations/{reservation_id}",
                json={
                    "seller_name": "Alice",
                    "customer_name": "Bob",
                    "tickets": [{"seat_id": "a:1:2", "ticket_number": "T-001"}],
                },
                headers=SELLER,
            )
            assert wrong_seats.status_code == 400

            assert (await client.delete(f"/api/seller/reservations/{reservation_id}", headers=SELLER)).status_code == 200
            edit_cancelled = await client.patch(
                f"/api/seller/reservations/{reservation_id}",
                json={
                    "seller_name": "Alice",
                    "customer_name": "Bob",
                    "tickets": [{"seat_id": "a:1:1", "ticket_number": "T-001"}],
                },
                headers=SELLER,
            )
            assert edit_cancelled.status_code == 409

            missing = await client.patch(
                "/api/seller/reservations/999",
                json={
                    "seller_name": "Alice",
                    "customer_name": "Bob",
                    "tickets": [{"seat_id": "a:1:1", "ticket_number": "T-001"}],
                },
                headers=SELLER,
            )
            assert missing.status_code == 404

    run(scenario())


def test_csv_export_contains_every_reservation_and_flags_removed_seats(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            created = await client.post(
                "/api/seller/reservations",
                json=create_body([("a:1:1", "T-001"), ("b:1:1", "T-002")]),
                headers=SELLER,
            )
            reservation_id = created.json()["id"]
            await client.delete(f"/api/seller/reservations/{reservation_id}", headers=SELLER)

            # Remove hall B from the venue: its reserved seat must be flagged, not lost.
            edited = json.loads(harness.config_path.read_text())
            edited["sections"].pop(1)
            harness.config_path.write_text(json.dumps(edited))
            stat = harness.config_path.stat()
            os.utime(harness.config_path, (stat.st_atime, stat.st_mtime + 10))

            exported = await client.get("/api/admin/export", headers=ADMIN)
            assert exported.status_code == 200
            assert exported.headers["content-type"].startswith("text/csv")
            rows = list(csv.DictReader(io.StringIO(exported.text)))
            assert len(rows) == 2  # both seats of the cancelled reservation, as audit trail
            first, second = rows
            assert first["reservation_status"] == "cancelled"
            assert first["seller_name"] == "Alice"
            assert first["customer_name"] == "Bob"
            assert first["seat_id"] == "a:1:1"
            assert first["section"] == "Hall A"
            assert first["row"] == "1"
            assert first["seat_number"] == "1"
            assert first["seat_status"] == "cancelled"
            assert first["ticket_number"] == "T-001"
            assert first["seat_in_config"] == "True"
            # The seat removed from the config stays in the export, flagged, with no position.
            assert second["seat_id"] == "b:1:1"
            assert second["section"] == ""
            assert second["seat_number"] == ""
            assert second["ticket_number"] == "T-002"
            assert second["seat_in_config"] == "False"

            overview = (await client.get("/api/admin/overview", headers=ADMIN)).json()
            assert overview["total_seats"] == 7
            assert overview["seller_passcodes"] == ["seller-one", "seller-two"]

    run(scenario())


def test_overview_warns_about_active_reservations_on_removed_seats(harness: Harness) -> None:
    async def scenario() -> None:
        async with harness as client:
            await client.post(
                "/api/seller/reservations", json=create_body([("b:1:1", "T-002")]), headers=SELLER
            )
            edited = json.loads(harness.config_path.read_text())
            edited["sections"].pop(1)
            harness.config_path.write_text(json.dumps(edited))
            stat = harness.config_path.stat()
            os.utime(harness.config_path, (stat.st_atime, stat.st_mtime + 10))

            overview = (await client.get("/api/admin/overview", headers=ADMIN)).json()
            assert any("b:1:1" in warning for warning in overview["warnings"])

    run(scenario())


def test_two_sellers_racing_for_one_seat_have_exactly_one_winner(harness: Harness) -> None:
    """The database's partial unique index, not the pre-check, settles a real race."""

    async def scenario() -> None:
        async with harness:
            first = CreateReservationRequest(
                seller_name="Alice",
                customer_name="Bob",
                seats=[SeatRequest(seat_id="a:1:1", ticket_number="T-001")],
            )
            second = CreateReservationRequest(
                seller_name="Carol",
                customer_name="Dan",
                seats=[SeatRequest(seat_id="a:1:1", ticket_number="T-002")],
            )
            results = await asyncio.gather(
                create_reservation(first), create_reservation(second), return_exceptions=True
            )
            winners = [result for result in results if isinstance(result, ReservationOut)]
            losers = [result for result in results if isinstance(result, ReservationError)]
            assert len(winners) == 1
            assert len(losers) == 1
            assert losers[0].status_code == 409

    run(scenario())
