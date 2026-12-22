# About the Algorithm Register

The Ministry of the Interior and Kingdom Relations is developing the Algorithm Register. The team does this using an open development style, through open source software. Anyone can view the team’s progress on the GitHub of the Ministry of the Interior and Kingdom Relations. The Algorithm Register is under development. The content changes over time. New algorithms are added and algorithms are updated.
The Algorithm Register (algoritmes.overheid.nl) is being developed with open source software. The source code can be viewed here on GitHub. It can be downloaded and reused. Github is a platform with transparent version control, where technology in development can be easily shared.

## Motivation

The government increasingly works digitally and uses more and more algorithms when doing so. The government wants to work towards transparent and responsible use of these algorithms. Therefore, the government is making information about the algorithms used by the government available to everyone: citizens, their representatives, the media and (government) professionals.
See the Frequently Asked Questions on the Algorithm Register for more information.

### Open source software

The source code of the Algoritmeregister (published on 22 December 2026) is now available on GitHub.
This version does not include the chat assistant. It uses a separately developed component, and we are still confirming the licensing terms for publishing it. 
We aim to include it in the next open-source update.

# Technical information

| Directory | What it is |
|---|---|
| `backend/` | FastAPI + SQLAlchemy API (Python 3.13). Public API and the versioned "aanleverapi". |
| `frontend/` | Nuxt 4 public website. |
| `frontend-beheer-2024/` | Vue 3 admin panel for managing algorithm descriptions. |
| `frontend-cms/` | Vue 3 CMS for editing content pages. |
| `etl/` | Loads the public production export into your local database. |

## Requirements

- Docker with Compose ([installation instructions](https://docs.docker.com/get-docker/)).
- Node.js. The version is in `.nvmrc`; with [nvm](https://github.com/nvm-sh/nvm),
  `nvm use` activates it.
- Python (version in `backend/.python-version`) and
  [uv](https://docs.astral.sh/uv/getting-started/installation/), for the tests
  and quality checks, or to run the backend outside Docker.

These ports must be free: 5432 (PostgreSQL), 8000 (backend), 8001 (ETL),
8002 (DBGate), 8080 (Keycloak), 9000 and 9001 (MinIO), and 3000–3002 for the
frontends.

## Running the app locally

### Quick start

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

cd backend
docker compose up -d --build  # postgres, keycloak, minio, backend, etl, dbgate
```

The backend applies its Alembic migrations on start. Once
http://localhost:8000/api-docs answers, everything is up:

| Service | URL | Notes |
|---|---|---|
| API docs | http://localhost:8000/api-docs | |
| ETL (seed data) | http://localhost:8001 | press **Synchroniseer** to load data |
| Database GUI | http://localhost:8002 | DBGate |
| Keycloak | http://localhost:8080 | admin console: `admin` / `admin` |
| MinIO console | http://localhost:9001 | `minio` / `miniosecret` |

### Load some data

The database starts empty. Load the algorithm descriptions:

```bash
curl http://localhost:8001/load     # or press "Synchroniseer" at http://localhost:8001
```

### Load the content pages

The website's editorial text does not come from the export above — it lives in
the database as well, and `frontend-cms` is what edits it. Two importers fill
it. From `backend/`:

```bash
# Algoritmeregister: the site's own static text blocks. Safe to re-run.
docker compose exec backend python -m scripts.import_ar_content

# Algoritmekader: all published pages, the glossary, and the images and
# documents they and the site texts link to.
# Only runs on an empty Algoritmekader; it refuses if any content exists.
docker compose exec backend python -m scripts.import_ak_content
```

Without them the CMS opens on an empty tree and `/algoritmekader` stays empty.

### Frontends

Each development server keeps running in its terminal, so open three
terminals, each starting from the repository root:

```bash
cd frontend               && npm install && npm run dev -- --port 3000
cd frontend-beheer-2024   && npm install && npm run dev -- --port 3001
cd frontend-cms           && npm install && npm run dev -- --port 3002
```

- Public site: http://localhost:3000
- Admin panel: http://localhost:3001
- CMS: http://localhost:3002/cms

### Stopping and starting over

From `backend/`, `docker compose down` stops everything and keeps your data.
`docker compose down -v` also deletes the database, MinIO and DBGate volumes;
after the next `docker compose up -d --build`, load the data again as above. That is
also the way to re-run the Algoritmekader importer.

### Logging in

A local Keycloak is started by Compose and imports the realm in
`backend/keycloak/realm-export.json` on every boot. It is a development realm:
the accounts and the client secret below are public on purpose, and it must
never be used for anything but local development.

| User | Password | Can do |
|---|---|---|
| `admin` | `admin` | everything, across all organisations — admin panel and CMS with one login |
| `editor` | `editor` | create and edit algorithm descriptions |
| `content-editor` | `content-editor` | edit content pages in the CMS |

The frontends ask the backend where Keycloak is (`GET /api/config`), so there is
no frontend configuration to set. Your browser logs in at
`http://localhost:8080`; the backend container talks to the same Keycloak at
`http://keycloak:8080` inside the Compose network. Both are set by Compose.

### Running the backend outside Docker

Stop the backend container first, so port 8000 is free; the other services
keep running in Docker:

```bash
cd backend
docker compose stop backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Leave `KEYCLOAK_URI` unset in `backend/.env`; the defaults already point at
`http://localhost:8080`.

### Running without Keycloak

Set `ENABLE_AUTH=False` in `backend/.env`. The backend then treats every request
as a local administrator. The public site and the API work fully; the two admin
frontends still redirect to Keycloak's login page, so they need it running.

## Tests and quality checks

Install the development dependencies once, from the repository root:

```bash
make install        # uv sync + npm install for all apps
```

```bash
make check          # lint + format + typecheck
make test-critical  # fast backend gate, needs no running services
make test           # full suite: pytest + vitest
```

**`make test` uses the same local database as the application and deletes
algorithm descriptions and organisations while it runs.** Load the data again
afterwards (see "Load some data"), or run `docker compose down -v` first if
you want to start from scratch.

### Versioning

This register allows use of multiple versions of the metadata standard. To add a new version (`v0_x_x`), follow these steps:

1. In `backend/app/schemas/config/` you find the metadata standard in JSON format. Create a new file named after your version, e.g. `v0_x_x.json`, and change the standard as you see fit.
2. In `backend/app/routers/`, duplicate one of the version folders and rename it to your version, e.g. `v0_x_x`. Do not change its content.
3. Add the folder to the `__init__.py` in `backend/app/routers/`, e.g. `from . import v0_1, v0_x_x  # noqa`.
4. If your new schema changes the database (notably new columns), change the SQLAlchemy model in `backend/app/models/algoritme_version.py` and add an Alembic migration.
5. The frontend needs a layout configuration in `backend/app/core/layouts/`, named like the other files, e.g. `v0_x_x.json`. It defines how the data is displayed in the tabs.

### Icons

Icons library can be found at `https://icones.js.org/`.
