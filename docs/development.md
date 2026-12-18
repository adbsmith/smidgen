# Development guide

This guide explains how to run Nutrition Tracker on your computer, run its
tests, and find your way around the code.

## Set up

You need Python 3.13 and Node.js 22 or later.

1. Get the code and install both halves:

    ```bash
    git clone https://github.com/adbsmith/nutrition-tracker.git
    cd nutrition-tracker/backend
    python3.13 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt -r requirements-dev.txt
    cd ../frontend
    npm install
    ```

1. In `backend`, start the API. It reloads when you change a file:

    ```bash
    uvicorn app.main:app --reload --port 8000
    ```

1. In `frontend`, start the pages, which send their requests on to the API:

    ```bash
    npm run dev
    ```

1. Open `http://localhost:5173`.

The database is `backend/data/nutrition.db`, which git ignores. Delete the
folder to start over. Settings are environment variables, listed in the
[deployment guide](deployment.md#settings).

The API describes itself at `http://localhost:8000/api/docs`.

## Run the tests

```bash
cd backend && pytest && ruff check .
cd frontend && npm test && npm run lint && npm run build
```

The tests never reach outside services: they use made-up foods and answers.
GitHub Actions runs them for each pull request. It also builds the Docker image,
checks that the app starts in it, downloads the real USDA foods, and looks up a
real barcode, so a change on their side shows up there.

Dependabot opens pull requests with updates each week. Minor and patch updates
come together, and can be merged once the checks pass. A new major version comes
on its own: read its release notes first. Python, Node.js, and TypeScript stay at
the version they are; `.github/dependabot.yml` says why.

## Project layout

```none
backend/
  app/
    main.py            the server: security headers, errors, and the front end's files
    config.py          settings
    models.py          the database tables
    schemas.py         what the API accepts
    nutrients.py       every nutrient, with its USDA and Open Food Facts names
    targets.py         recommended amounts and the calorie estimate
    foods.py           creating, describing, and adding up foods and recipes
    search.py          search and its ranking
    manage.py          commands for backups and forgotten passwords
    routes/            the API, one file per subject
    sources/           USDA, Open Food Facts, Mealie, and phones
    data/              everyday food names
  migrations/          changes to the database, run at the start
  tests/
frontend/
  src/
    api.ts             every request, as React Query hooks
    types.ts           the shapes the API sends
    components/        shared pieces
    lib/               calculations without any page, with their tests
    pages/
    styles.css         colors, type, and rules
```

## How the data works

A few rules hold everywhere:

- **Foods are per 100 g, 100 ml, or 100 servings** (`base_unit`). The last one
  is for foods whose weight nobody knows.
- **A missing nutrient isn't zero.** It's left out of `nutrients`, never stored
  as 0, and totals say which foods they're missing something from. Recipes list
  the nutrients they only know in part under `incomplete`.
- **The diary keeps its own copy.** Each entry holds the nutrients it was logged
  with, so correcting a food doesn't rewrite the past unless someone asks for
  that.
- **Deleting a food only hides it,** because diaries and recipes may use it.
- **Days are plain dates** such as `2026-12-18`, in the person's own time zone.
  Moments are stored in UTC.

### USDA foods

On the first start, `app/sources/usda.py` downloads two files from FoodData
Central and loads them. To leave out that download, build the data into the app:

```bash
cd backend
python -m app.sources.usda build SR_LEGACY.zip FOUNDATION_FOODS.zip
```

This writes `app/data/usda_foods.json.gz`, which the app prefers over a
download. Commit it to ship it with the app.

When a new release of Foundation Foods comes out, change its name in
`DOWNLOADS`. Servers that downloaded the old one get the new one the next time
they start. Foods keep their IDs from one release to the next, so diaries and
recipes stay linked.

Some of the USDA's servers have been seen to send an incomplete file, so the app
checks each download and asks again. If Foundation Foods still doesn't come, the
app goes on with SR Legacy, which has about 95% of the foods, and asks for the
rest at the next start.

### Search

`app/data/common_foods.json` links everyday names to USDA foods. The first name
that matches a search comes first in the results. With `cooking`, an entry is
for recipes, where "rice" means uncooked rice. After changing the file, check
that every name still leads somewhere:

```bash
python -m app.sources.usda check
```

### Change the database

1. Change `app/models.py`.
1. Write a migration, and read it before you run it:

    ```bash
    cd backend
    alembic revision --autogenerate -m "What changes"
    ```

1. Start the app, which runs it.

The search index, `foods_fts`, is kept up to date by triggers on the `foods`
table, and Alembic doesn't know about them. SQLite makes many changes by
building a new table, which drops the triggers: a migration that does this to
`foods` has to create them again, as in `0001_first_version.py`. A test checks
that they work.

### Add a nutrient

Add it to `NUTRIENTS` in `nutrients.py`, with its USDA number, and to
`LABEL_SECTIONS` in `frontend/src/lib/nutrients.ts`, which has the order on the
label. If there's a recommended amount, add it to `targets.py`. Then load the
USDA foods again with `python -m app.sources.usda load`.

## How the pages look

The design comes from the Nutrition Facts label: black rules of three weights
(`rule-thick`, `rule-medium`, `rule-thin`), heavy type for names and figures, and
no boxes, shadows, or shading. The thin rule under a nutrient fills up as the day
goes on.

- **Color always means something:** berry for what can be pressed and for data,
  green for a target that's been reached, and red for a limit that's been passed
  or a problem. Everything else is black on white. Each color has a light and a
  dark version in `styles.css`.
- **Calories are never red.** Going over the target isn't an error, and the
  words stay neutral: "130 more than 2,050".
- **What's open is in the address.** Dialogs are opened with `useOverlay`, so
  the phone's Back button closes them.
- **No inline `<script>` or `style="…"` in HTML:** the server's security policy
  blocks them. Setting `style` on a React element is fine.
- **Words** are plain and in sentence case. An error says what went wrong and
  what to do about it.
