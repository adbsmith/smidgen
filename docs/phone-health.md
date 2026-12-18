# Phone health data

Your phone can send your steps, active calories, weight, and workouts to
Smidgen. They show up in the diary and under **Trends**. You can also let them
set your targets:

- **Use the latest weight for my targets** keeps your calories in line with
  your weight.
- **Add active calories to my calorie target** starts each day from a day of
  sitting, and adds what you burn as you move.

Apple Health and Health Connect only share data with apps on the phone, not
with websites. That's why an app has to send it.

On an iPhone, that can be [Smidgen's own app](iphone-app.md). It sends all of
this for free, and adds the food you log to Apple Health, but you need a Mac to
install it. The other apps below are made by others, so check that you're happy
with them; with your own server as the address, they send your data there.

## Before you begin

- The phone has to reach your server. At home, that's usually its address on
  your network, such as `http://192.168.1.20:8082`. To send data from
  elsewhere, you need [HTTPS and a reverse proxy](deployment.md#use-https), or
  a VPN such as Tailscale or WireGuard.
- Open Smidgen at that address, not as `localhost`, before you follow the steps.
  The app puts the address you're using into the phone's settings.

## Connect an Android phone

This uses [Health Connect Webhook](https://play.google.com/store/apps/details?id=com.hcwebhook.app),
which is free.

1. On the phone, check that your fitness app writes to Health Connect. In
   Android's settings, search for **Health Connect**.
1. Install Health Connect Webhook.
1. In Smidgen, open **Settings > Phone health data**, pick **Android**, and
   press **Set up an Android phone**.
1. On the phone, press the link, or scan the code from another screen. Health
   Connect Webhook opens with everything filled in.
1. Let it read steps, active calories, weight, and exercise.
1. Send once from the app. **Settings > Phone health data** then shows what
   arrived.

## Connect an iPhone

If you use [Smidgen's own app](iphone-app.md), connect Apple Health there, and
skip this section and the next.

This uses [Health Auto Export](https://apps.apple.com/app/id1115567069).
Sending data by itself needs its Premium version. For a free way, see the next
section.

1. Install Health Auto Export, and let it read steps, active energy, weight,
   and workouts.
1. In Smidgen, open **Settings > Phone health data**, pick **iPhone**, and press
   **Set up an iPhone**.
1. In Health Auto Export, add an automation of the type **REST API**, with the
   address and the header that Smidgen shows.
1. Choose **JSON** as the format, and pick step count, active energy, and
   weight as the metrics.
1. For workouts, add a second automation with the same address and header.
1. Send once from the app. **Settings > Phone health data** then shows what
   arrived.

## Use an Apple shortcut

Apple's Shortcuts app can send a day's totals for free:

1. In Smidgen, open **Settings > Phone health data**, pick **iPhone**, and press
   **Set up an iPhone** to get the address and the key.
1. In Shortcuts, make a shortcut that finds today's steps with **Find Health
   Samples** and adds them up with **Calculate Statistics**. Do the same for
   active energy, and get the latest weight.
1. Add **Get Contents of URL** with the address, the method **POST**, the
   header `X-API-Key` with the key, and a **JSON** body with the fields in the
   next section.
1. Under **Automation**, run the shortcut every evening. Sending a day again
   replaces what was there, so running it more than once is fine.

## Send data from a script

Anything that can make a web request can send data, such as Home Assistant or
a smart scale's own software. Send a `POST` request with a key from
**Settings > Phone health data**:

```bash
curl https://food.example.com/api/health/import \
  --header "X-API-Key: YOUR_KEY" \
  --json '{"date": "2026-12-18", "steps": 8234, "active_calories": 410, "weight": 181.2, "weight_unit": "lb"}'
```

| Field | What it is |
|---|---|
| `date` | The day, as `2026-12-18`. Without it, the data counts for today. |
| `steps` | The day's steps |
| `active_calories` | Calories burned by moving that day, without what the body uses at rest |
| `weight` | A weight |
| `weight_unit` | `kg`, which is the default, or `lb` |

Send only the fields you have. Sending a day again replaces what was there. The
answer says what was received, such as `{"received": "1 step count, 1 weight"}`.

The key also works as `Authorization: Bearer YOUR_KEY`.

## Good to know

- **The key can only send data.** It can't read your diary or change anything
  else. Only the key of Smidgen's iPhone app can also read what you've logged,
  to add it to Apple Health. If you lose a phone, press the trash can next to it
  under **Settings > Phone health data**. What it sent stays.
- **Nothing is counted twice** when a phone sends the same readings again. If
  two apps on the phone count the same steps, though, pick one of them in
  Health Connect or Apple Health.
- **Days follow the phone's time zone** when the data says which one it is, as
  it does on an iPhone. Otherwise, they follow the time zone of the device you
  last saved your profile on.

If nothing arrives, see [Phone data doesn't arrive](troubleshooting.md#phone-data-doesnt-arrive).
