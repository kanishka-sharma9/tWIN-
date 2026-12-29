# Explorer walkthrough

[Watch desktop](desktop.webm) · [Watch phone](phone.webm)

Sign up or sign in and choose **New folder**. The server allocates a name immediately. Save a different name or cancel to keep the default. Use the pencil to rename, the folder arrow to move and the breadcrumb to return Home. The phone tree opens from the button beside the breadcrumb.

The walkthrough creates Studio, Archive and Reports, opens Reports, handles a duplicate name, renames the folder to Annual reports and moves it into Studio. It reloads the destination, reverses Alter order, then checks one taken and one free pair.

The two Report.pdf entries are metadata fixtures in the new demo account. File transfer starts in E05. The browser drives signup, folder actions, sorting and pair checks against FastAPI and PostgreSQL.

![Explorer with the moved folder open](files.png)

## Reproduce

Start the project database. Configure a local signing secret in the root .env as described in .env.example. In backend run `uv run alembic upgrade head` then `uv run twin`. In frontend run `npm run dev -- --host 127.0.0.1 --strictPort`. Open [the site](http://127.0.0.1:5173/).

With the same development database configured for both processes, run the following from frontend. Each browser creates a separate disposable account. The demo flag adds two metadata records per account. Use a local development database.

```bash
EXPLORER_DEMO=1 npx playwright test e2e/explorer.spec.ts --project=chromium-desktop --project=chromium-phone --output=../.verification/explorer
```
