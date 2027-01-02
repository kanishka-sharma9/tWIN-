# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Feature delivery

Read [the working app roadmap](issues/ROADMAP.md) before dispatching a story. Include the frontend for every affected user action with its backend in the same PR. Use Factory UI proof from the running site, with real API and database calls, desktop and phone video, a visible result and a recovery path. Keep API evidence as supporting diagnostics. Link the app videos and state any seeded data. Group internal prerequisites with the first visible feature.

## Status

The signed-in Explorer uses E04 migration 0006, the folder routes and E03 pair checks. See [the walkthrough](docs/explorer/README.md).

Epic E01 (Foundation) is built: a FastAPI app with `GET /api/health`, PostgreSQL 18 with Alembic migrations, a Vite + React + TypeScript frontend with the oxblood/rose/cyan theme tokens, one API error shape and a typed client generated from the OpenAPI schema, and test harnesses for pytest, Vitest and Playwright. CI (`.github/workflows/ci.yml`) and the dev container (`.devcontainer/`) are in place. E02-S01 added the users, vaults and folders tables (migration 0002), `CreateUser` (user, vault and root folder in one transaction) and the `get_current_vault` dependency that scopes every later query; `POST /api/auth/signup` (E02-S02) creates an account with an Argon2id-hashed password; E02-S03 added login, refresh and logout (`/api/auth/login`, `/refresh`, `/logout`, `/me`): a 15-minute HS256 access token plus a 30-day rotating refresh token in an httpOnly cookie, recorded as a SHA-256 hash in `refresh_tokens` (migration 0003). The API will not start without `TWIN_JWT_SECRET` (32+ characters, see `.env.example`), and `get_current_vault` now resolves from the bearer token. E02-S04 added Google sign-in (`GET /api/auth/providers`, `/google/start`, `/google/callback`) behind the `IdentityProvider` port; it is off unless `TWIN_GOOGLE_CLIENT_ID`, `TWIN_GOOGLE_CLIENT_SECRET` and `TWIN_GOOGLE_REDIRECT_URI` are set (setup: `docs/google-oauth-setup.md`), and tests use a fake provider. E02-S07 added `POST /api/auth/change-password` (bearer; wrong current password 401, Google account 409, other devices logged out, the request's own refresh cookie keeps its session); the authenticated routes now declare the bearer scheme so Swagger UI has an Authorize button. E02-S08 added `uv run twin set-password <email>` (password from a no-echo prompt or one stdin line; ends every session of the account) and `twin --help`. E02-S06 added the web screens: `/signup`, `/login`, `/` (Explorer) and `/account` (change password), with auth state in `frontend/src/auth/` (access token in memory, refresh on load, route guards); the E01 health page moved to `/health`. Update this file as the stories in `issues/` land.

E03-S01 added `FileName`, `Alter` and `FolderName` in `backend/src/twin/domain/names.py`. Use `.value` for display and `.key` for lookups. File names and alters compare by case-sensitive NFC keys and reject leading whitespace. File names reject trailing whitespace and uppercase letters in the final extension (a lone initial dot does not start an extension). Alters drop trailing whitespace before display, length and final-dot checks. Raw controls remain invalid. Folder keys still trim, normalize to NFC and case-fold. Validation errors carry a field and reason.

E03-S02 added file identity in migration 0004. Use `uow.files.find_conflicts(vault_id, pairs)` with a collection of `(FileName, Alter)` tuples. The result maps matching pairs to `FileConflict` with file ID, display values and a root-inclusive folder path. `uow.files.add(file)` inserts a `FileIdentity` in the caller's transaction. The partial index `uq_files_live_pair` protects live rows. A conflict raises `PairTaken` even when another transaction wins after the initial check. Bytes and upload routes come later. If a disposable pre-release database contains files created with case-folded keys, recreate it before testing this revision. Migration 0004 does not rewrite existing keys.

E03-S03 adds bearer-authenticated `POST /api/files/pair-availability`. Send `{"pairs":[{"name":"Report.pdf","alter":"April"}]}` with 1 to 100 pairs. Each entry in `results` has `available`, `reason` and `conflict`. All copies of a normalized duplicate get `duplicate_in_request` before any stored conflict is considered. Only `pair_taken` includes the file ID, name, alter and folder path. This check never reserves a pair. Handle `PairTaken` on the actual write.

E04-S01 adds migration 0005_folders. Stop writers before upgrading. If validation fails, repair the reported legacy IDs and retry. Use `uow.folders.get(vault_id, folder_id)` for live folders and `add(folder)` or `change(vault_id, folder_id, at=..., parent_id=..., name=...)` for mutations. Writers lock the vault until commit. Call `uow.folders.lock(vault_id)` before any preparatory reads such as allocating a default name. Only provisioning creates Home. Apply `require_child` before any future bin operation. Downgrade loses modification and deletion metadata.

E04-S02 exposes bearer-authenticated folder operations. Discover Home with `GET /api/folders/root`. Create under a live parent with `POST /api/folders` and `{"parent_id":"<uuid>"}` to allocate the first free numbered default, or add a string `name` for an explicit choice. Rename with `PATCH /api/folders/{folder_id}` and `{"name":"Reports"}`. Responses include id, parent_id, name and modified_at. Keep the user's spelling editable on 409 `folder_name_taken`. Home is protected. Foreign, missing and deleted folders share the same 404.

E04-S03 exposes `POST /api/folders/{folder_id}/move`. Send `parent_id` and optionally a new `name` to move and rename together. Omitting the name preserves spelling. Retry a 409 `folder_name_taken` with an available name. Moving Home or creating a cycle returns 409 `root_folder_protected` or `folder_cycle`.

## What is being built

**tWIN!!** (D-047): a web-first, fully responsive file explorer in which every file has a Name and an **Alter** (a second, user-typed name). The (name, alter) pair must be unique across a user's vault using case-sensitive NFC keys. The folder plays no part. Planned stack: FastAPI + PostgreSQL (Docker Compose), structured as ports and adapters, with file bytes stored in PostgreSQL and JWT login, plus a Vite + React + TypeScript + Tailwind/shadcn frontend.

D-025 puts the Python project in `backend/` and the web app in `frontend/` (story E01-S09, done). The root keeps `package.json`, `package-lock.json` and `node_modules`, which only install the BMad tooling.

## Project documents

- `DECISIONS.md`: every product and technical decision with the options weighed. Entries marked **Proposed** are not confirmed by the owner, so ask before building on one. Never renumber entries.
- `FLOWS.md`: user and system flows (Mermaid).
- `issues/`: epics and stories, indexed in `issues/README.md`, which also holds the definition of done (D-049) and the rules every UI story follows. Story specs are barebones drafts that get fleshed out before implementation; each story's open questions are answered with the owner at that point.

The owner wants new decisions and flows recorded in those two files as they are made, and wants to be asked, with trade-offs, instead of having choices assumed.

## Commands

The project is managed with [uv](https://docs.astral.sh/uv/) (build backend `uv_build`, Python 3.14 pinned in `backend/.python-version`). Run the commands below from `backend/`.

```bash
uv sync                      # create .venv and install the project
docker compose up -d db      # from the repo root: start PostgreSQL (needs .env, copy .env.example)
uv run alembic upgrade head  # apply migrations
uv run alembic revision -m "message"   # new migration (write by hand; review any autogenerate)
uv run twin                  # start the API on TWIN_HOST:TWIN_PORT (default 127.0.0.1:8000)
uv add <package>             # add a runtime dependency
uv add --dev <package>       # add a dev dependency
uv build                     # build sdist + wheel into dist/
```

Checks (the same ones CI runs; Python and ruff/mypy/ty settings are in `pyproject.toml`):

```bash
uv run ruff format           # format (CI runs `--check`)
uv run ruff check --fix      # lint
uv run ty check              # type check, fast; warnings fail
uv run mypy                  # type check, strict
uv run pytest                # all tests
uv run pytest tests/api/test_health.py::test_health_ok   # one test
```

Frontend (D-038, in `frontend/`; run from there with Node 26 via nvm): `npm run dev` serves on 5173 and proxies `/api` to 8000. `npm run api:types` regenerates `src/api/openapi.json` (from `uv run twin export-openapi`) and `src/api/schema.d.ts`; both are committed and CI fails if they are stale. API calls go through `src/api/client.ts` (`api` plus `unwrap`), which throws `ApiError` with the server's `code`; show text with `errorMessage()`. Every non-2xx response has the shape `{error: {code, message, details}}` (`adapters/api/errors.py`; domain errors subclass `twin.domain.errors.DomainError` and are mapped to a status in `STATUS_BY_ERROR`). Biome formats and lints, ESLint holds only the type-aware typescript-eslint and react-hooks rules, and `tsc` type-checks. CI's web job runs `npx biome ci`, `npx eslint .`, `npm run typecheck`, `npm test` and `npm run build` inside `frontend/`, so `package.json` must define the `typecheck`, `test` and `build` scripts. Node is pinned in `frontend/.nvmrc`; the dev container's Node feature version must match it.

The checkout lives in the WSL filesystem (`/home/kanis/MultiID-folder-mgmt`). Run `uv` and `git` inside WSL rather than from Windows against the `\\wsl.localhost\...` path — Windows git rejects the repo with a "dubious ownership" error, and `uv` is installed on the WSL side. From a Windows shell:

```bash
wsl -d Ubuntu -e bash -lc 'cd ~/MultiID-folder-mgmt/backend && uv run twin'
```

## Test and check commands (E01-S07)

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

## Layout

- `backend/src/` layout: the importable package, the distribution and the console script are all `twin` (D-050).
- Layers (`domain`, `application`, `adapters`, `bootstrap`) and their import rules are described in D-024 and enforced by `tests/architecture/test_layers.py`. Only `bootstrap.py` wires adapters. Configuration comes from `TWIN_`-prefixed environment variables or the root `.env` (see `.env.example`). Tests use the `<database>_test` database on the same server (created and migrated by a session fixture in `tests/conftest.py`); they never touch the development database, so the `db` container must be running for `uv run pytest`.
- The console script is wired in `pyproject.toml` under `[project.scripts]` as `twin:main`, so `main()` must stay importable from the package root if the implementation moves into submodules.

## Factory checks

Follow [AGENTS.md](AGENTS.md) and [the delivery checks](docs/delivery.md) for graph story IDs, tracked completion and Conventional Commit PR titles. Commit story updates before recording proof. Both the Factory audit and GitHub check the tracked statuses.
