# tWIN!!

A web-first, fully responsive file explorer in which every file has a **Name** and an **Alter** (a second, user-typed name). The (name, alter) pair must be unique across a user's vault using case-sensitive NFC keys; the folder plays no part. Each account has one private vault.

## Status

E01 through E04 are complete. The [Explorer](docs/explorer/README.md) supports folder creation, navigation, rename, move, sorting and Name–Alter checks. File transfers are planned in E05. See the [story index](issues/README.md) and [delivery checks](docs/delivery.md).

## Planned stack

- **Backend:** Python 3.14, FastAPI and PostgreSQL (Docker Compose), structured as ports and adapters, with file bytes stored in PostgreSQL and JWT login.
- **Frontend:** Vite, React, TypeScript, Tailwind and shadcn/ui.
- **Tooling:** [uv](https://docs.astral.sh/uv/), Ruff, ty, mypy and pytest for Python; Biome, ESLint and Vitest for the frontend; GitHub Actions for CI.

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | Python project (package `twin`, tests, `pyproject.toml`, `uv.lock`) |
| `frontend/` | Web app (Vite, React, TypeScript, Tailwind) |
| `scripts/` | Helper scripts, such as `check-env.sh` |
| `issues/` | Epics and stories, with the definition of done |
| `DECISIONS.md` | Every product and technical decision, with the options weighed |
| `FLOWS.md` | User and system flows (Mermaid) |
| `.github/`, `.devcontainer/` | CI workflow and dev container |

## Everyday commands

From `backend/`: `uv sync` installs the project and `uv run twin` starts the API. Tests and checks:

| What | Where | Command |
|---|---|---|
| All backend tests | `backend/` | `uv run pytest` |
| Fast rule tests only (no database) | `backend/` | `uv run pytest -m unit` |
| One backend test | `backend/` | `uv run pytest tests/api/test_health.py::test_health_ok` |
| Backend lint and types | `backend/` | `uv run ruff format --check && uv run ruff check && uv run ty check && uv run mypy` |
| Frontend unit tests | `frontend/` | `npm test` |
| One frontend test | `frontend/` | `npx vitest run src/pages/Health.test.tsx -t "database down"` |
| Frontend lint and types | `frontend/` | `npx biome ci && npx eslint . && npm run typecheck` |
| Browser tests (API and database running) | `frontend/` | `npm run e2e` |
| Browser tests, starting the database and API too | `frontend/` | `npm run e2e:full` |
| One browser test, one project | `frontend/` | `npx playwright test e2e/smoke.spec.ts --project=firefox-phone` |

Backend tests that touch the database need the `db` container running (`docker compose up -d db`); `-m unit` does not. Browser tests need a one-time `npx playwright install --with-deps` (it uses `sudo` for system libraries). The six Playwright projects are Chromium, Firefox and WebKit at desktop (1280x800) and phone (390x844) sizes; WebKit stands in for Safari (D-044). Playwright is not run in CI yet (E09-S01, D-041).

## Setup

Work inside WSL (Ubuntu) on Windows, or use the [dev container](#dev-container) instead. After the steps below, `scripts/check-env.sh` checks them all at once.

### 1. Docker Desktop

Docker Desktop > Settings > Resources > WSL integration > turn on Ubuntu.

Proof, inside WSL:

```bash
docker compose version
```

### 2. Node

Install [nvm](https://github.com/nvm-sh/nvm#installing-and-updating) in WSL, then read the version from `frontend/.nvmrc` (Node 26):

```bash
cd frontend && nvm install
```

Proof: `node --version` prints `v26.x`. WSL's apt Node 18 is too old for Vite.

### 3. Python

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then in `backend/` (it fetches Python 3.14 from `backend/.python-version`):

```bash
cd backend && uv sync
```

Proof: `uv run python --version` prints `Python 3.14.x`.

### 4. Git

Run `git` inside WSL, not from Windows against the `\\wsl.localhost\...` path. Windows git rejects that checkout with a "dubious ownership" error because the files belong to the WSL user, not your Windows account.

### 5. Check everything

```bash
scripts/check-env.sh
```

It prints each tool's version and exits non-zero naming the first one that is missing or too old.

## Database

From the repository root, copy `.env.example` to `.env`, then:

```bash
docker compose up -d db           # PostgreSQL on 127.0.0.1:5432
cd backend && uv run alembic upgrade head
uv run twin                       # API on http://127.0.0.1:8000/api/health
```

The health endpoint answers `{"status": "ok", "database": "up"}`. Tests need the `db` container running; they use a separate `twin_test` database.

## Reset a forgotten password

There is no email in v1, so a developer resets a password from `backend/` (the database must be running):

```bash
uv run twin set-password ada@example.com    # asks for the new password twice, without echo
printf 'a new long passphrase' | uv run twin set-password ada@example.com    # from a script
```

The password is never taken from the command line (it would end up in shell history and `ps`). It follows the sign-up rules (10 to 128 characters). Every device of that account must log in again. It refuses an unknown email and an account that signs in with Google, with exit code 1. `uv run twin --help` lists the commands.

## Google sign-in (optional)

Off by default; email and password works without it. To switch it on, follow [docs/google-oauth-setup.md](docs/google-oauth-setup.md).

## Running the web app

With the database and API running (see above):

```bash
cd frontend && npm ci && npm run dev   # http://localhost:5173, proxies /api to the API
```

## Changing the API

After changing a backend response or request schema, regenerate the frontend types and commit the result:

```bash
cd frontend && npm run api:types
```

CI fails when `frontend/src/api/openapi.json` or `schema.d.ts` is out of date.

## Dev container

As an alternative to the steps above, open the folder in VS Code and choose **Reopen in Container**. It gives the same toolchain (uv, Node 26) with Docker-in-Docker (D-041), so `docker compose up` works inside it.

## Ports

| Port | Service |
|---|---|
| 5432 | PostgreSQL |
| 8000 | API |
| 5173 | Web |

## Troubleshooting

- **`docker compose version` fails in WSL:** WSL integration is off. Turn it on for Ubuntu in Docker Desktop (step 1), then restart the WSL terminal.
- **`node --version` prints v18:** you are on WSL's apt Node. Run `nvm install` in `frontend/`, then `nvm alias default 26` so new shells use it, and open a new shell. `nvm install` alone can leave another version as the default.
- **`uv: command not found` from a script or `wsl -e`:** uv is added to PATH by your login profile. Run through a login shell: `wsl -d Ubuntu -e bash -lc 'cd ~/MultiID-folder-mgmt/backend && uv run pytest'`.
