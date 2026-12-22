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

## Setup on your machine — one command

Prerequisites: [Docker](https://www.docker.com/) (for Postgres), [uv](https://docs.astral.sh/uv/)
(for Python), and **Node.js 26** (the web dev server and API client generator run on Node — the
project pins Node 26 in `deploy/docker/Dockerfile.web`). Bun and Python itself are downloaded
automatically. `run.sh` checks for uv, Node, curl, unzip and pgrep upfront and prints the exact
install command when one is missing.

```bash
./run.sh
```

The first run creates a repo-root `.env` with **random seller/admin passcodes** (printed at
startup), installs dependencies, applies the database migration, and starts the API and web app.
Then open **http://localhost:3001**. Press **Ctrl-C** to stop everything; `./run.sh stop` cleans up
leftovers from a previous run.

- **Passcodes**: edit `.env` (`SELLER_PASSCODES` is comma-separated, `ADMIN_PASSCODE` separate;
  the file is gitignored — never commit it). Hand one seller code to each seller (or group) and
  print their QR codes from the admin page. Blank passcodes fail closed — nobody can sign in
  until you set them.
- **Venue**: edit `event.config.json` and set `"event"` to your concert's name (see below).
- **Phones on the same Wi-Fi**: `WEB_HOST=0.0.0.0 ./run.sh`, then open
  `http://<your-computer's-LAN-IP>:3001` on the phone.
- **Your own Postgres instead of Docker**: set `DATABASE_URL` in `.env` or the environment;
  `run.sh` then skips Docker entirely.
- **Ports**: `API_PORT` / `WEB_PORT` environment variables (defaults 3000 / 3001).

The database schema comes from `packages/py/db/src/db/migrations/`; `run.sh` applies it on every
start (`bash tools/db.sh migrate` runs it manually). The Mistral CLI is **not** needed locally —
`mistral dev` does the same orchestration and only matters if you later deploy to Mistral Cloud.

### Windows via WSL2

`run.sh` is a bash script, so on Windows you run it inside **WSL2** (a real Linux environment):

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) with the **WSL2
   backend** (Settings → General → *Use the WSL 2 based engine*) and enable integration with your
   distro (Settings → Resources → **WSL Integration**).
2. In your WSL2 terminal (e.g. Ubuntu), install the tools **inside WSL** (not on the Windows side):
   `sudo apt update && sudo apt install -y unzip curl` (needed to unpack the pinned Bun), then
   uv: `curl -LsSf https://astral.sh/uv/install.sh | sh`, then `source $HOME/.local/bin/env` (or
   restart the terminal) and check `uv --version` prints a version. `run.sh` also picks up uv
   from `~/.local/bin` automatically if it is installed but not on PATH, and checks for
   `curl`/`unzip`/`pgrep` before installing, printing the exact apt command if one is missing.

   Then Node.js 26 (the web tooling runs on Node, not just Bun):
   `curl -fsSL https://deb.nodesource.com/setup_26.x | sudo -E bash - && sudo apt install -y nodejs`
   (or `nvm install 26`), and check `node --version`.

   There is **no `requirements.txt`**: Python dependencies are declared in `pyproject.toml` and
   pinned in `uv.lock`; the install step runs `uv sync --all-packages`, which installs exactly
   the locked versions.
3. Clone the repo **inside the Linux filesystem** (e.g. `~/concert-seats`, not `/mnt/c/...` —
   file I/O is much faster there), then `./run.sh` as above.
4. Open **http://localhost:3001** in your Windows browser — WSL2 forwards localhost ports to
   Windows automatically. The Python virtual environment (`.venv`) is created and used
   automatically by uv; you never activate anything manually.

Phone testing from WSL2 depends on your Windows version's WSL networking mode (NAT vs. mirrored);
`WEB_HOST=0.0.0.0 ./run.sh` plus the usual port forwarding may be needed. Running the app directly
on macOS/Linux is the simplest option for phone testing.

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
