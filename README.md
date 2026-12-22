# Smidgen

Smidgen is a self-hosted food diary, in the spirit of Cronometer: it counts
every smidgen of vitamins and minerals, not just calories. You log what you eat,
and a Nutrition Facts label fills up toward your own daily targets.

![The diary, with a day's meals on the left and its Nutrition Facts on the right](docs/images/diary.png)

> [!NOTE]
> Smidgen is in beta, as is every version before 1.0. The
> [changelog](CHANGELOG.md) says what's new in each one. If something doesn't
> work, [open an issue](https://github.com/adbsmith/smidgen/issues).

## Features

- **Food diary:** search about 13,000 foods and restaurant dishes from the USDA,
  type or dictate a whole meal at once, or log again what you had before. Each
  food has up to 58 nutrients, and Smidgen explains what each one does.
- **Your own targets:** calories from your body, activity, and goal, a range for
  protein, carbohydrate, and fat, and the recommended amount of each vitamin and
  mineral for your age and sex. Any of them can be changed.
- **What you're short on:** the nutrients you've had too little of over the last
  two weeks, and foods that would help, without what your diet or allergies
  rule out.
- **Supplements:** they're kept apart from your meals, so you can see how much
  of each nutrient comes from food.
- **Barcodes:** scan a product with your phone, and its label comes from
  [Open Food Facts](https://world.openfoodfacts.org).
- **Your own foods and recipes:** type in a label, or add up what goes into a
  dish and log it by the serving.
- **Mealie:** bring over recipes from [Mealie](https://mealie.io), with each
  ingredient matched to a food.
- **AI assistants:** ask Claude, ChatGPT, or a model on your own computer about
  what you eat, have it log food, or plan meals from your Mealie recipes.
- **Phone health data:** steps, active calories, weight, and workouts from
  Health Connect or Apple Health.
- **iPhone app:** the same pages with the iPhone's own barcode scanner, labels
  and meals from a photo, meals by telling Siri, and your food in Apple Health.
  It isn't in the App Store, so you install it from a Mac.
- **Trends:** any nutrient, your weight, and your steps, over a week to a year.
- **Several people:** everyone has a private diary. Foods and recipes are
  shared, so a product only has to be added once.

It works on phones, where you can put it on the home screen, and follows your
light or dark preference. Your diary stays on your server, unless you connect
an AI app to it.

![On a phone: the diary, the day's nutrients, what you're short on, and trends](docs/images/phone.png)

## Quick start

To run Smidgen with Docker:

1. Make a folder for it, and get the file that tells Docker what to run:

    ```bash
    mkdir smidgen
    cd smidgen
    curl -O https://raw.githubusercontent.com/adbsmith/smidgen/release/docker-compose.yml
    ```

1. Start the app:

    ```bash
    docker compose up -d
    ```

1. Open `http://localhost:8082` and create the first account. That account is
   the administrator; there's no default username or password.

The first start downloads the USDA foods, which can take a minute. To connect
Mealie, use HTTPS, or change other settings, see the
[deployment guide](docs/deployment.md). It also explains how to
[update](docs/deployment.md#update-the-app).

## Documentation

| Guide | What's in it |
|---|---|
| [User guide](docs/user-guide.md) | Targets, logging, barcodes, foods, supplements, recipes, Mealie, and trends |
| [Phone health data](docs/phone-health.md) | Connecting an Android phone or an iPhone, and sending data from a script |
| [iPhone app](docs/iphone-app.md) | Installing it with Xcode, photos of meals and labels, Siri, and Apple Health |
| [AI assistants](docs/ai-assistants.md) | Connecting Claude, ChatGPT, or a model on your own computer, and what they can do |
| [Deployment guide](docs/deployment.md) | Installing, every setting, HTTPS, backups, and updates |
| [Troubleshooting](docs/troubleshooting.md) | Fixes for common problems, including a forgotten password |
| [Development guide](docs/development.md) | Running the app and its tests, making a release, the project layout, and how the data works |
| [Changelog](CHANGELOG.md) | What's new in each version |

## Where the numbers come from

- **Foods:** [USDA FoodData Central](https://fdc.nal.usda.gov) (SR Legacy,
  Foundation Foods, and the survey foods, which include dishes), which is in the
  public domain.
- **Products:** [Open Food Facts](https://world.openfoodfacts.org), under the
  [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/), and
  the USDA's branded foods if you add a key.
- **Targets:** the Dietary Reference Intakes of the US National Academies, and
  the Mifflin–St Jeor equation for calories.

The targets are for healthy people in general. They aren't medical advice; if
you have a condition that affects what you should eat, use the numbers from
your doctor or dietitian.

## Built with

[FastAPI](https://fastapi.tiangolo.com), [SQLite](https://www.sqlite.org) with
[SQLAlchemy](https://www.sqlalchemy.org), [React](https://react.dev),
[Vite](https://vite.dev), [Tailwind CSS](https://tailwindcss.com),
[ZXing](https://github.com/Sec-ant/zxing-wasm) for barcodes, and the typeface
[Public Sans](https://public-sans.digital.gov). The iPhone app is written in
Swift, with Apple's HealthKit, Vision, and VisionKit.

## License

[MIT](LICENSE). The food data has its own terms, listed under
[Where the numbers come from](#where-the-numbers-come-from).

Smidgen isn't made by or affiliated with Cronometer, the USDA, Open Food Facts,
Mealie, Anthropic, or OpenAI.
