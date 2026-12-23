# Development guide

This guide explains how to run Smidgen on your computer, run its tests, make a
release, and find your way around the code.

## Set up

You need Python 3.13 and Node.js 22 or later.

1. Get the code and install both halves:

    ```bash
    git clone https://github.com/adbsmith/smidgen.git
    cd smidgen/backend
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
GitHub Actions runs them for each push to `main` and each pull request. It also
builds the Docker image, checks that the app starts in it, downloads the real
USDA foods, and looks up a real barcode, so a change on their side shows up
there.

The iPhone app has tests of its own, described [below](#the-iphone-app).

Dependabot opens pull requests with updates each week. Minor and patch updates
come together, and can be merged once the checks pass. A new major version comes
on its own: read its release notes first. Python, Node.js, and TypeScript stay
at the version they are; `.github/dependabot.yml` says why.

## Make a release

The server, the website, and the iPhone app share one version. Until 1.0, a
release with something new raises the middle number, as in `0.2.0`. One that
only fixes something raises the last, as in `0.2.1`.

When you change something that people will notice, add it to `CHANGELOG.md`,
under **Not released yet** at the top. If that heading isn't there, add it, too.
What's below it becomes the notes of the next release. They have to say whether
people need to install the iPhone app again, in a line that starts with
`**iPhone app:**`.

To release what's on `main`:

1. On GitHub, open **Actions > Release**, and press **Run workflow**.
1. Type the version, and press the green **Run workflow**.

This takes about 45 minutes, mostly for the iPhone tests. It runs all tests,
builds an image for each kind of processor, and tries both, also as an update
from the last release. Only when everything has worked does it publish them with
the notes, and move the branch `release`, which people install from. To try all
that without publishing anything, uncheck **Publish it**.

If a part of it fails for no good reason, such as a simulator that got stuck,
press **Re-run failed jobs**. If GitHub has no Macs for the iPhone tests for
hours, and nothing that the iPhone app uses has changed, you can run it again
with **Test the iPhone app** unchecked.

Make a release now and then even if there's little new. Each image has the
security fixes for Python and the operating system from the day it was built.

## Project layout

```none
backend/
  app/
    main.py            the server: security headers, errors, and the front end's files
    config.py          settings
    models.py          the database tables
    schemas.py         what the API accepts
    nutrients.py       every nutrient, with its USDA and Open Food Facts names
    about.py           what each nutrient does, in a few sentences
    targets.py         recommended amounts and the calorie estimate
    foods.py           creating, describing, and adding up foods and recipes
    search.py          search and its ranking
    matching.py        finding the food that a few words mean
    shortages.py       what someone is short on, and which foods would help
    diets.py           what's in a food, to leave out what someone doesn't eat
    meals.py           turning a photo of a meal, or words about one, into foods
    spoken.py          taking a sentence about a meal apart
    labels/            making sense of the text on a nutrition label
    manage.py          commands for backups and forgotten passwords
    apple_health.py    what the iPhone app puts into Apple Health
    connector.py       the tools AI apps use, at /mcp
    assistants.py      AI apps signing in with OAuth, and keys for the rest
    routes/            the API, one file per subject
    sources/           USDA, Open Food Facts, Mealie, and phones
    data/              everyday food names, and foods that are rich in something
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
ios/
  Smidgen/             the iPhone app
    Health/            everything about Apple Health
    Meals/             meals from photos and words, Siri, and the Action button
    Labels/            photographing a nutrition label, and reading its text
  SmidgenTests/        fast tests of single pieces
  SmidgenUITests/      uses the app in the simulator, with a real server
  scripts/test.sh      runs both
scripts/
  release.py           puts a release's number where it belongs, and gives its notes
  try-image.sh         tries out a Docker image, also as an update from another
```

## How the data works

A few rules hold everywhere:

- **Foods are per 100 g, 100 ml, or 100 servings** (`base_unit`). The last one
  is for foods whose weight nobody knows.
- **A food's own measures come first.** Its `servings` say what one weighs,
  and the first is the serving size on its label. `unit_options()` adds the
  cups and spoons worked out from a measure of volume, and the units of weight
  or volume that every food has. `own` in the API tells them apart.
- **A missing nutrient isn't zero.** It's left out of `nutrients`, never stored
  as 0, and totals say which foods they're missing something from. Recipes list
  the nutrients they only know in part under `incomplete`.
- **The diary keeps its own copy.** Each entry holds the nutrients it was logged
  with, so correcting a food doesn't rewrite the past unless someone asks for
  that.
- **Supplements are a section of the diary,** next to the four meals. What
  came from them is whatever is logged there, so `supplements` in an answer is
  always a part of the `totals`, not on top of them.
- **Deleting a food only hides it,** because diaries and recipes may use it.
- **Days are plain dates** such as `2026-12-18`, in the person's own time zone.
  Moments are stored in UTC.

### USDA foods

On the first start, `app/sources/usda.py` downloads three files from FoodData
Central and loads them:

- **SR Legacy** and **Foundation Foods** are mostly single foods, with the most
  nutrients.
- **FNDDS** has what people say they ate in the USDA's surveys. That includes
  dishes, with the portions they come in. `survey.py` gives these plainer names,
  and leaves out what the other two have.

To leave out that download, build the data into the app:

```bash
cd backend
python -m app.sources.usda build SR_LEGACY.zip FOUNDATION_FOODS.zip SURVEY_FOODS.zip
```

This writes `app/data/usda_foods.json.gz`, which the app prefers over a
download. Commit it to ship it with the app.

When a new release of one comes out, change its name in `DOWNLOADS`. Servers
that downloaded the old one get the new one the next time they start. Foods keep
their IDs from one release to the next, so diaries and recipes stay linked.

When the app should read more from the same files, raise `EDITION`, and every
server loads them again.

Some of the USDA's servers have been seen to send an incomplete file, so the app
checks each download and asks again. If a file still doesn't come, the app uses
the others in the meantime, and asks for it again after a minute, then after 5,
and so on up to every 6 hours. Only SR Legacy has to be there, because it has
most of what people cook with.

### Search

`app/data/common_foods.json` links everyday names to USDA foods. The first name
that matches a search comes first in the results. With `cooking`, an entry is
for recipes, where "rice" means uncooked rice. With `close`, it's something that
the USDA doesn't have, and the closest food that it does.

After changing this file or the one in the next section, check that every food
in them is still there:

```bash
python -m app.sources.usda check
```

### What someone is short on

`shortages.py` compares the last two weeks with someone's targets. Because so
many foods lack data, each nutrient also gets a share of what was eaten that has
data for it. If that's low, the answer is "can't tell".

Suggestions come from what someone ate before, from recipes, and from
`app/data/helpful_foods.json`, which has everyday foods with a normal portion.
Ranked by weight alone, the USDA's best source of iron is dried thyme. A food
scores by how much of each gap a portion fills, for its calories, and loses out
if it's high in sodium, saturated fat, or added sugars.

Suggestions also leave out what doesn't fit someone's diet, allergies, and
other foods they avoid. `diets.py` works out what a USDA food may have in it,
such as milk or tree nuts, from its food group and the words in its name, and a
recipe's from its ingredients. Only groups of plain foods count, such as
vegetables or fish. Dishes, brands, and anything else are unknown, and so are
scanned products and people's own foods, whose ingredients nobody knows here.
Unknown foods aren't suggested to anyone who avoids anything. The survey's
names leave out what people didn't say, such as the fat that eggs were fried
in, so its foods only count when the name says enough. `test_diets.py` has the
real names of the everyday foods and of many that look like something else,
such as kidney beans or butternut squash.

### Nutrition labels

An iPhone reads the letters on a label, and sends each line with its four
corners to `POST /api/foods/label`. The package `app/labels` turns those back
into rows, finds each nutrient's amount, and checks it. Most mistakes show,
because a label says many things twice: saturated fat that's 23% of the Daily
Value has to be 4.5 g, not 45. What doesn't add up comes back with `sure` set to
false, and the form asks people to check it.

Checking goes from top to bottom, so everything comes back in the order of the
label. `order.py` works that out, one column after the other, and adds what
should be on a label like this, but wasn't found. Where the number isn't the
printed one, such as sodium from a label that has salt, `why` says what's behind
it.

To improve it, start from a real label that went wrong: add what was read from
it to `tests/data/labels.json`, with the right amounts, and then make that test
pass.

### AI assistants

AI apps use Smidgen through MCP, at `/mcp`. `connector.py` has the tools, made
with the MCP Python SDK. They call the same functions as the API, so their
numbers match the website's, and their descriptions tell the model what those
mean, such as which targets are limits. Annotations say which tools change
something. The connector keeps no state between requests and answers in JSON.

To sign apps in, `assistants.py` and `routes/assistants.py` are a small OAuth
2.1 server for that one resource. An app learns about it from the `401` at
`/mcp` and the metadata under `/.well-known/`. It registers itself, or names
the address of a document that describes it, as Claude does. That document is
only read from addresses on the internet, never from your network. The person
says yes on the website's `/connect/:id` page, and the app gets a token for an
hour, and one to renew it, which lasts 90 days. Apps that can't sign in use a
key instead. Only hashes of tokens, codes, and keys are stored.

With `CONNECTOR_URL` and `WEBSITE_URL`, the connector has an address of its
own, for a Smidgen that isn't on the internet. The metadata then names that
address everywhere but in `authorization_endpoint`, which is on the website,
where people say yes. At the connector's address, `main.py` answers only the
paths in `OPEN_TO_ANY_SITE`.

`test_assistants.py` goes through signing in, and `test_connector.py` calls
each tool the way an app would.

### Change the database

1. Change `app/models.py`.
1. Write a migration, and read it before you run it:

    ```bash
    cd backend
    alembic revision --autogenerate -m "What changes"
    ```

1. Start the app, which runs it. It first makes a copy of the database, in
   `backend/data/backups`.

Once a migration is on `main`, don't change it anymore, because somebody's
server may have run it. Write another one instead.

The search index, `foods_fts`, is kept up to date by triggers on the `foods`
table, and Alembic doesn't know about them. SQLite makes many changes by
building a new table, which drops the triggers: a migration that does this to
`foods` has to create them again, as in `0001_first_version.py`. A test checks
that they work.

### Add a nutrient

Add it to `NUTRIENTS` in `nutrients.py`, with its USDA number, and to
`LABEL_SECTIONS` in `frontend/src/lib/nutrients.ts`, which has the order on the
label. Say what it does in `about.py`. If there's a recommended amount, add it to
`targets.py`.

Then raise `EDITION` in `sources/usda.py`, so that servers load the USDA foods
again. To fill it in on days that are already logged, add it to `ADDED_LATER` in
`foods.py`.

## The iPhone app

The app shows the website in a web view, so a new feature on the website is in
the app right away. Only what a website can't do is written in Swift: the
camera, Apple Health, Siri, and the screens for when there's no server.

The website asks the app for something by name, such as `scan` or `connect`, and
gets an answer. `frontend/src/lib/iphone.ts` has one side of this, and
`ios/Smidgen/Bridge.swift` the other. Change them together, and remember that
people update their server more often than the app: the website has to cope with
an older app.

Syncing works like this:

- **To the server:** `HealthReader.swift` sends totals for the last two weeks,
  and the weights and workouts that are new since the last time, to
  `POST /api/health/import`.
- **To Apple Health:** `FoodWriter.swift` tells `POST /api/health/food` which
  diary entries are in Apple Health, with a version for each. The server answers
  with what to remove and what to add. Most of the rules are there, in
  `apple_health.py`, because the server is easier to update and to test.

Meals from photos and words go through three places:

- **In the app:** `MealReader.swift` has the language model on the iPhone list
  the foods, with a name and an amount for each. It isn't asked what's in them,
  because it would make that up. `Meals.swift` keeps the meal until someone has
  added it.
- **On the server:** `POST /api/foods/match` finds a food and a fitting unit for
  each name. The rules are in `meals.py`. If there are only words, because a
  browser or an iPhone without Apple Intelligence sent them, `spoken.py` takes
  those apart first.
- **On the website:** `CheckMeal.tsx` shows the result to correct, and
  `POST /api/diary/{day}/meal` logs all of it at once.

Labels go the same way. `LabelCamera.swift` takes the photo, because the
ready-made camera doesn't focus on small print from close up. `LabelReader.swift`
reads all of it, and then again only the part with text, because each look misses
something else. The website's food form gets the photo and the text, has the
server make sense of the text, and shows each number next to its line on the
photo.

Siri does the last step without the website. `MealIntents.swift` is what Siri
sees, and `SpokenMeal.swift` does the work: it asks the same two questions of
the server, with the website's sign-in.

To run the tests, you need a Mac with Xcode. They use the newest iOS it has a
simulator for, or the one you add, such as `26`:

```bash
ios/scripts/test.sh
```

This builds the app, starts a server with made-up data, and then uses the app in
the simulator: it connects, signs in, allows Apple Health, scans, takes a photo
of a meal and one of a label, tells Siri about another meal, and logs. Then it
looks at what arrived in the diary and in Apple Health. The simulator has no
camera and no Apple Intelligence, so the test says what they would have seen. It
draws a label, and the app reads that like any other. It runs Siri's
shortcut from the Shortcuts app, which works from iOS 27 on. Before that, a page
in `Testing.swift` takes Siri's place. GitHub Actions runs the same script when
the app changes, and keeps the pictures it takes.

## How the pages look

The design comes from the Nutrition Facts label: black rules of three weights
(`rule-thick`, `rule-medium`, `rule-thin`), heavy type for names and figures,
and no boxes, shadows, or shading. The thin rule under a nutrient fills up as
the day goes on.

- **Color always means something:** berry for what can be pressed and for data,
  green for enough of something, and red for too much of it or a problem.
  Everything else is black on white. Each color has a light and a dark version
  in `styles.css`.
- **Not everything is something to reach.** `aimOf` in `lib/nutrients.ts` says
  which nutrients ask for at least some amount, at most some, or something in
  between. Each kind has its own words, so nobody gets a check mark for too much
  fat. Only the part of a line that's too much is red.
- **Calories are never green or red.** Going over the target isn't an error, and
  the words stay neutral: "130 more than 2,050".
- **What's open is in the address.** Dialogs are opened with `useOverlay`, so
  the phone's Back button closes them.
- **No inline `<script>` or `style="…"` in HTML:** the server's security policy
  blocks them. Setting `style` on a React element is fine.
- **Words** are plain and in sentence case. An error says what went wrong and
  what to do about it.
