# Troubleshooting

This page lists common problems with Smidgen and how to fix them. The commands
assume the Docker setup from the [deployment guide](deployment.md), and run in
the project folder.

Most problems leave a message in the app's log. To follow it:

```bash
docker compose logs --follow smidgen
```

## The container doesn't start

Check its status and the end of its log:

```bash
docker compose ps
docker compose logs --tail 30 smidgen
```

| Message | Fix |
|---|---|
| `port is already allocated` | Another program uses port 8082. Stop it, or [change the port](deployment.md#change-the-port). |
| `unable to open database file` | The app can't write to its data folder. If you replaced the volume with a folder on the server, give it to the user the app runs as: `sudo chown 1000:1000 FOLDER`. |
| `A newer version of Smidgen has changed this database` | Use the newer version again, or [put back the copy from before the update](deployment.md#go-back-to-an-older-version). |

## Search finds nothing, or the USDA foods couldn't be downloaded

The app downloads the USDA foods the first time it starts, and shows a note
until they're ready. If some don't come, it asks for them again a minute later,
and then less and less often. An admin can also press **Try now** in the note.

If a few hundred foods are missing, the log says `Going on without
FoodData_Central_foundation_food…`: the USDA sent an incomplete file. There's
nothing to do, because the app goes on asking until it gets the whole file.

If nothing comes at all, check that the server can reach the USDA:

```bash
docker compose exec smidgen python -c "import httpx2; print(httpx2.head('https://fdc.nal.usda.gov').status_code)"
```

If it can't, you can bring the files over by hand. On a computer that can,
download these from the
[USDA's download page](https://fdc.nal.usda.gov/download-datasets):

- the CSV files of **SR Legacy** and **Foundation Foods**
- the JSON file of **FNDDS**, the survey foods

Then load them, with your files' names:

```bash
docker compose cp sr_legacy.zip smidgen:/tmp/
docker compose cp foundation.zip smidgen:/tmp/
docker compose cp survey.zip smidgen:/tmp/
docker compose exec smidgen python -m app.sources.usda load /tmp/sr_legacy.zip /tmp/foundation.zip /tmp/survey.zip
```

## You can't sign in

**On a new installation:** there's no default account. Open the app and create
the first one, which becomes the administrator.

**If you forgot your password:** ask an admin to set a new one under
**Settings > People**.

**If you're the only admin:** set a new password from the command line, with
your username in place of `NAME`. Your data isn't affected.

```bash
docker compose exec smidgen python -m app.manage password NAME
```

**If it says you've tried too many times:** wait 15 minutes, or restart the app
with `docker compose restart`. If everyone is locked out at once, [set
FORWARDED_ALLOW_IPS](deployment.md#set-forwarded_allow_ips).

**If signing in seems to work but you're asked again:** `FORCE_HTTPS` is on, and
you've opened the app with `http`. Use the `https` address, or turn the setting
off.

## The camera doesn't start

- **"The live camera needs a secure (https) address":** browsers only give the
  camera to pages with an `https` address. [Use HTTPS](deployment.md#use-https),
  or take a photo of the barcode instead. The [iPhone app](iphone-app.md) doesn't
  have this limit.
- **"The app isn't allowed to use the camera":** you or the browser blocked it.
  Press the icon next to the address, and allow the camera. On an iPhone, also
  check **Settings > Apps > Safari > Camera**.

## A barcode isn't found

- **"This product isn't in the database":** nobody has added it to Open Food
  Facts yet. Add it from its label, and it works from then on. With an
  [FDC_API_KEY](deployment.md#settings), the app also looks in the USDA's
  branded foods, which has many American products.
- **"This product isn't complete":** it's in Open Food Facts, but without its
  calories or its name. What's there is filled in already, and the rest is on
  the label. The [iPhone app](iphone-app.md#photograph-a-label) can read that
  from a photo.
- **"The food database can't be reached":** Open Food Facts may be down, which
  happens now and then. Try again later, or check that the server has internet
  access.

## Mealie doesn't work

The app says what went wrong when you open **Recipes > From Mealie**.

| Message | Fix |
|---|---|
| Couldn't reach Mealie | Check `MEALIE_URL`. It has to work from inside the container, so `localhost` doesn't. Use the server's IP address. |
| Mealie didn't accept the API token | Make a new token in Mealie and update `MEALIE_API_TOKEN`. |
| The answer isn't from Mealie | `MEALIE_URL` leads somewhere else, such as a sign-in page in front of Mealie. Use Mealie's own address and port. |

After you change `.env`, run `docker compose up -d`.

## An AI app doesn't connect

[AI assistants](ai-assistants.md#if-something-doesnt-work) covers the usual
problems. In the app's log, an AI app that gets through shows up as
`"POST /mcp HTTP/1.1"`: first with `401`, which makes it sign in, and then with
`200`. If there's nothing, the app's requests don't reach Smidgen. Check the
address, and any proxy in between.

## Phone data doesn't arrive

Open **Settings > Phone health data** to see what each phone last sent.

1. **Nothing received yet:** open the app's address in the phone's browser. If
   that doesn't work, the phone can't reach your server, for example because
   it's not on your Wi-Fi.
1. Check that the address in the phone's app ends in `/api/health/import`.
1. Look for the phone's requests in the app's log:

    | In the log | What it means |
    |---|---|
    | `"POST /api/health/import HTTP/1.1" 200` | It worked |
    | `401` | The key is wrong. Disconnect the phone and set it up again. |
    | `413` | Too much at once. Send a shorter time range. If this comes from nginx, raise `client_max_body_size`. |
    | `422` | The data isn't in a format the app knows. On an iPhone, check that the format is **JSON**. |
    | Nothing | The request didn't get here. Check the address, and any proxy in between. |

**The steps are too high:** two apps on the phone may count the same steps. Pick
one source for steps in Health Connect or Apple Health.

## The numbers look wrong

- **A food:** open it and compare it with its label. Products come from Open
  Food Facts, where people sometimes mistype. Press **Copy** or **Change** to
  correct it.
- **A recipe from Mealie:** open it, and look for an ingredient with far too
  many calories. Its amount, unit, or food is probably wrong.
- **Vitamins are low every day:** products from a barcode often have no vitamin
  data. Press a nutrient with a **+** to see which foods it's missing for. For
  simple foods, log the USDA's version instead.
  [What you're short on](user-guide.md#what-youre-short-on) leaves out nutrients
  that it can't tell about.
- **There's no ALA, or no EPA and DHA:** a food that you added with only its
  total omega-3 doesn't say which kind that is. Open it, press **Change**, and
  fill in the kind.

## Ask for help

If none of this helps, [open an issue](https://github.com/adbsmith/smidgen/issues)
with what you did, what you expected, the version at the end of **Settings**,
and the end of the log. Remove anything private first.
