# Concert Seats

A mobile-first web app for selling concert tickets at the door: sellers take cash and reserve
seats on a live seating chart. Built as a Mistral App (TanStack Start frontend, FastAPI API,
Postgres database).

## What it does

- **Public seating chart** (`/`): every seat shown as free or reserved, refreshing every few
  seconds. No passcode needed; customer names and ticket numbers are never shown publicly.
- **Seller page** (`/seller`): behind a seller passcode. Tap one or more free seats, enter the
  seller name and customer name **once**, then **one unique ticket number per seat**. Reservations
  can be edited (names, ticket numbers) or cancelled; cancelled seats become free again and their
  ticket numbers can be resold.
- **Admin page** (`/admin`): behind the admin passcode. Occupancy counts, warnings (e.g. a reserved
  seat that was removed from the venue config), the full reservation list including cancelled ones,
  **CSV export**, and **printable QR codes** — one per seller passcode. Scanning a QR code opens the
  seller page signed in with that passcode.

Double-booking a seat or selling one ticket number twice is impossible, even when two sellers save
at the same moment: the database enforces it with partial unique indexes, not just the app.

## The venue config — changing seats without touching the database

`event.config.json` at the repo root describes the whole venue. The API re-reads it whenever the
file changes, so an edit appears on the next request — no restart, no migration, no SQL.

```json
{
  "event": "Concert",
  "sections": [
    {
      "id": "section-1",
      "name": "Section 1",
      "rows": [
        { "id": "1", "blocks": [{ "seats": 11 }, { "aisle": true }, { "seats": 11 }] },
        { "id": "10", "blocks": [{ "seats": 17 }] }
      ]
    }
  ]
}
```

- Each **row** is a list of **blocks**: `{ "seats": N }` (a run of N seats), `{ "aisle": true }`
  (a gap), `{ "access_aisle": true }` (a wider gap, e.g. for wheelchair access).
- Seat numbers continue across the seat blocks of a row, so the example row has seats 1–11, an
  aisle, then seats 12–22. A seat's id is `<section-id>:<row-id>:<number>`, e.g. `section-1:1:12`.
- Section and row ids must be unique; every row needs at least one seat block.
- The shipped config matches the planned venue: Section 1 with 10 rows (rows 1–9 with 22 seats and
  a middle aisle, row 10 with 17 seats and no aisle), Section 2 with 8 rows (10 seats and an aisle,
  row 7 with seats on one side only plus an access aisle, row 8 with no aisle) — 290 seats total.
- **Caution:** if you remove a seat that has an active reservation, the reservation is kept and
  flagged in the admin overview and the CSV (`seat_in_config=false`). Prefer adding seats, or
  cancel the affected reservations first.

## Setup on your machine

Prerequisites: [Docker](https://www.docker.com/) (for the local Postgres) and the
[Mistral CLI](https://docs.mistral.ai/mistral-studio/mistral-cli) (`mistral`).

1. Clone the repo and install everything:
   ```bash
   bun run install-all
   ```
2. Set the passcodes in the repo-root `.env` (this file is gitignored — never commit it):
   ```env
   APP_NAME=Concert Seats
   SELLER_PASSCODES=choose-one,choose-another
   ADMIN_PASSCODE=choose-a-different-one
   ```
   `SELLER_PASSCODES` is comma-separated: hand one out per seller (or per group of sellers) and
   print their QR codes from the admin page. Blank passcodes fail closed — nobody can sign in
   until you set them.
3. Edit `event.config.json` to match your real venue, and set `"event"` to your concert's name.
4. Start the app:
   ```bash
   mistral dev
   ```
   This starts Postgres in Docker, applies the database migration, and serves the web app and API.
   Open the printed local URL. To try it on a phone, open the same URL from the phone while both
   are on the same Wi-Fi (the dev server may need `--host` to accept LAN connections).

The first run creates the database schema from `packages/py/db/src/db/migrations/`. To apply
migrations manually: `bunx nx run db:migrate`.

## Tests

```bash
# Frontend tests and route-render smoke check
bunx nx run web:test
bunx nx run web:check

# API tests. The config-loader tests always run; the API tests need a disposable Postgres:
# create a dedicated database, then point TEST_DATABASE_URL at it (every test drops and
# recreates the schema there — never point it at a database you care about).
bash tools/uv.sh run --all-packages pytest apps/api/tests/test_event_config.py
TEST_DATABASE_URL='postgresql+asyncpg://postgres:postgres@localhost:5432/concert_test' \
  bash tools/uv.sh run --all-packages pytest apps/api/tests/test_reservations_api.py

# Everything the repo checks (build + generated-client drift + web checks)
bun run check
```

The API tests cover the passcode tiers, creating/editing/cancelling reservations, conflict
messages, CSV export, config hot-reload, and a real race: two sellers trying to book the same seat
at the same moment produce exactly one winner.

## Project layout

| Path | What |
| --- | --- |
| `event.config.json` | The venue: sections, rows, seat blocks, aisles. Edit this to change seats. |
| `apps/api/src/api/event_config.py` | Config loading, validation, hot reload, seat-id expansion |
| `apps/api/src/api/reservations.py` | Reservation logic, CSV export, admin overview |
| `apps/api/src/api/auth.py` | Seller/admin passcode checks |
| `apps/api/src/api/routers/api/{public,seller,admin}/` | HTTP routes; each group declares its access rule |
| `packages/py/db/src/db/models/reservation.py` | The reservation tables and their uniqueness indexes |
| `apps/web/src/routes/{index,seller,admin}.tsx` | The three pages |
| `apps/web/src/components/seating-chart.tsx` | The seating chart renderer |

## Known pre-existing issues

Two scaffold test files fail independently of this project's code, because the capabilities that
provide their fixtures were not selected when the app was scaffolded: `test_metrics.py` (missing
`metric_reader` fixture from the observability capability) and `test_postgres_keepwarm_hooks.py`
(`@pytest.mark.asyncio` without pytest-asyncio). All tests for this project pass.
