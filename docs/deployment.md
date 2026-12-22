# Deployment guide

This guide explains how to install Smidgen, configure it, put it behind HTTPS,
and back it up and update it. For using the app, see the
[user guide](user-guide.md).

## Before you begin

You need Docker Engine with Docker Compose, on a computer with a 64-bit Intel,
AMD, or ARM processor. The app uses about 100 MB of memory and 100 MB of disk
space, besides the image.

The server needs the internet to download the image, to download the USDA foods
the first time it starts, and to look up barcodes. Everything else works
without.

## Install with Docker

1. Make a folder for Smidgen, and get the file that tells Docker what to run:

    ```bash
    mkdir smidgen
    cd smidgen
    curl -O https://raw.githubusercontent.com/adbsmith/smidgen/release/docker-compose.yml
    ```

1. Optional: to change any [settings](#settings), make a file named `.env` in
   the same folder. It has a line for each setting, such as `FORCE_HTTPS=true`.

1. Start the app:

    ```bash
    docker compose up -d
    ```

1. Open `http://localhost:8082`, or `http://SERVER_ADDRESS:8082` from another
   device, where `SERVER_ADDRESS` is your server's name or IP address.

1. Create the first account. That account is the administrator; there's no
   default username or password. Do this right away: until then, anyone who can
   open the page can create it.

The first start downloads the USDA foods (15 MB), which can take a minute. The
app shows a note until they're ready. You can fill in your profile in the
meantime.

The database is kept in a Docker volume, so it survives updates. Docker names
the volume after the folder, so don't rename that later.

## Settings

Set these in `.env`, then run `docker compose up -d`. The app runs without any
of them.

| Setting | What it does | Default |
|---|---|---|
| `MEALIE_URL` | The address the server reaches Mealie at. See [Connect Mealie](#connect-mealie). | Not set |
| `MEALIE_API_TOKEN` | A token from Mealie | Not set |
| `OPEN_FOOD_FACTS` | Set to `false` to never look up barcodes in Open Food Facts. | `true` |
| `FDC_API_KEY` | Looks up barcodes in the USDA's branded foods if Open Food Facts doesn't have them. [Get a free key](https://fdc.nal.usda.gov/api-key-signup). | Not set |
| `CONTACT_EMAIL` | Sent to Open Food Facts with each lookup, so they can reach you about your use of their service. | Not set |
| `FORCE_HTTPS` | Set to `true` when people reach the app over HTTPS. It marks cookies as HTTPS-only and tells browsers to keep using HTTPS. | Not set |
| `FORWARDED_ALLOW_IPS` | The address of your reverse proxy. See [Set FORWARDED_ALLOW_IPS](#set-forwarded_allow_ips). | `127.0.0.1` |
| `CONNECTOR_URL` | A public address of the AI connector's own, if Smidgen isn't on the internet. See [If Smidgen is only on your own network](ai-assistants.md#if-smidgen-is-only-on-your-own-network). | Not set |
| `WEBSITE_URL` | The address you open Smidgen at, which goes with `CONNECTOR_URL` | Not set |
| `SMIDGEN_VERSION` | Stays at one version, such as `0.1.0`. See [Go back to an older version](#go-back-to-an-older-version). | The newest |

These are for running the app [without Docker](#run-without-docker):

| Setting | What it does | Default |
|---|---|---|
| `DATA_DIR` | The folder for the database, `nutrition.db` | `./data` |
| `STATIC_DIR` | The folder with the built front end | `app/static` |
| `LOAD_FOODS` | Set to `false` to not load the USDA foods at the start. | `true` |

### Change the port

The app is published on port 8082. To use another port, change the first number
in `docker-compose.yml`, then run `docker compose up -d`:

```yaml
ports:
  - "3000:8000"  # The app is now at http://localhost:3000
```

## Connect Mealie

1. In Mealie, open your profile, then **API Tokens**, and make a token.
1. Add it to `.env` with Mealie's address:

    ```bash
    MEALIE_URL=http://192.168.1.50:9925
    MEALIE_API_TOKEN=YOUR_TOKEN
    ```

    Use an address that works from inside the container: not `localhost`, which
    is the container itself.

1. Apply the change:

    ```bash
    docker compose up -d
    ```

**Recipes** now has a **From Mealie** button. The app reads recipes from
Mealie and never changes them. The one thing it adds there is a meal on Mealie's
meal plan, when an [AI app](ai-assistants.md) that may make changes asks it to.
Everyone with an account here can see the recipes the token can see.

## Use HTTPS

The app works over plain HTTP on your own network, with three limits:
browsers only give the live camera to pages with an `https` address, phones only
install such pages as an app, and [AI apps](ai-assistants.md) such as Claude and
ChatGPT only connect to an `https` address on the internet. Use HTTPS if people
reach the app from the internet, too.

The usual way is a reverse proxy such as Caddy, nginx, or Traefik, which keeps
the certificate up to date for you. Then do both of the following:

- Set `FORCE_HTTPS=true` in `.env`. The app can then no longer be used over
  plain HTTP.
- Set `FORWARDED_ALLOW_IPS`, as described after the examples.

These examples forward `food.example.com` to the app on port 8082.

**Caddy:**

```none
food.example.com {
    reverse_proxy localhost:8082
}
```

**nginx:**

```nginx
server {
    listen 443 ssl;
    server_name food.example.com;
    ssl_certificate     /etc/letsencrypt/live/food.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/food.example.com/privkey.pem;

    # A phone's first delivery can be larger than nginx allows by default
    client_max_body_size 25m;

    location / {
        proxy_pass http://localhost:8082;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

**Traefik,** as labels on the service in `docker-compose.yml`:

```yaml
labels:
  - "traefik.enable=true"
  - "traefik.http.routers.smidgen.rule=Host(`food.example.com`)"
  - "traefik.http.routers.smidgen.tls.certresolver=YOUR_RESOLVER"
  - "traefik.http.services.smidgen.loadbalancer.server.port=8000"
```

### Set FORWARDED_ALLOW_IPS

After 10 wrong passwords in 15 minutes, the app makes whoever sent them wait.
It tells people apart by their IP address. Behind a proxy, every request comes
from the proxy's address, so one person's mistakes would lock out everyone.
`FORWARDED_ALLOW_IPS` names the proxy, and the app then reads each person's
real address from the `X-Forwarded-For` header the proxy adds.

Don't set it to `*`. The app would then trust that header from anyone, and
anyone can fake it to keep guessing passwords.

1. Find the address the proxy connects from:

    | Where the proxy runs | Value |
    |---|---|
    | On the same host as the Docker app | The Docker network's gateway (see the command below) |
    | In another container | That container's IP address |
    | On another machine | That machine's IP address |

    To find the gateway:

    ```bash
    docker inspect smidgen \
      --format '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}'
    ```

1. Add it to `.env`, for example `FORWARDED_ALLOW_IPS=172.20.0.1`, and run
   `docker compose up -d`.

1. Open the app through the proxy, then check the log with
   `docker compose logs --tail 5 smidgen`. If each request shows your
   own IP address, the setting works. If it shows the gateway's, the value
   doesn't match the proxy.

`docker compose down` can change the gateway's address. If the log shows it
again, repeat these steps.

## Back up your data

Everything is in the database. This command makes a copy of it, also while the
app is running:

```bash
docker compose exec -T smidgen python -m app.manage backup > smidgen-$(date +%F).db
```

To do this every night, add the command to the server's crontab with the full
path to the project folder. In a crontab, `%` has to be written as `\%`:

```none
15 3 * * * cd /opt/smidgen && docker compose exec -T smidgen python -m app.manage backup > /srv/backups/smidgen-$(date +\%F).db
```

## Restore from a backup

1. Stop the app:

    ```bash
    docker compose stop
    ```

1. Put the copy back. This replaces everything in the app:

    ```bash
    docker compose run --rm -T smidgen python -m app.manage restore < smidgen-2026-12-18.db
    ```

1. Start the app:

    ```bash
    docker compose start
    ```

## Update the app

1. Read [what's new](https://github.com/adbsmith/smidgen/releases). It says if
   there's something else to do, such as installing the iPhone app again.
1. [Back up your data](#back-up-your-data).
1. Get the new version, and start it:

    ```bash
    docker compose pull
    docker compose up -d
    ```

The app brings the database up to date when it starts. If that changes it, the
app first makes a copy, and keeps the last three of these. They're in the same
volume as the database, so they don't take the place of your own backups.

If the new version reads more from the USDA's files, it also downloads them
again, as on the first start. Search works in the meantime. If you loaded those
files
[by hand](troubleshooting.md#search-finds-nothing-or-the-usda-foods-couldnt-be-downloaded),
the log asks you to do that again.

To hear about new versions, open
[Smidgen on GitHub](https://github.com/adbsmith/smidgen), and choose **Watch >
Custom > Releases**. Each one also brings the latest security fixes for Python
and the operating system in the image.

### Go back to an older version

1. Add the version to `.env`:

    ```bash
    SMIDGEN_VERSION=0.1.0
    ```

1. Get it, and start it:

    ```bash
    docker compose pull
    docker compose up -d
    ```

1. Look at the end of the log:

    ```bash
    docker compose logs --tail 5 smidgen
    ```

If the newer version had changed the database, the older one can't use it. The
log then says so, with the name of the copy from before the update. To put that
back, run these commands with the name from your log. Whatever you logged after
the update is gone then.

```bash
docker compose stop
docker compose run --rm smidgen python -m app.manage restore 2026-12-20-0214
docker compose up -d
```

To get new versions again, take the line out of `.env`.

### Build it from the code

To use something that isn't released yet, or changes of your own, build the
image yourself. This needs about 1 GB of memory for a minute.

```bash
git clone https://github.com/adbsmith/smidgen.git
cd smidgen
docker compose up -d --build
```

If you already have Smidgen, copy your `.env` into the new folder before the
last command. The folder needs the same name as the one you have, because that's
how Docker finds your database. The new version then takes the place of the one
that's running.

To update, run `git pull`, and then the last command again. The end of
**Settings** says when a version was built from the code. To return to the
releases, run `docker compose pull`, and then `docker compose up -d`.

## Run without Docker

You need Python 3.13 and Node.js 22 or later.

1. Build the front end:

    ```bash
    cd frontend
    npm ci
    npm run build
    ```

1. Install the server's packages, and start it with the folder you just built:

    ```bash
    cd ../backend
    python3.13 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    STATIC_DIR=../frontend/dist uvicorn app.main:app --host 0.0.0.0 --port 8082 --timeout-keep-alive 75
    ```

The database is `backend/data/nutrition.db`. Run a single process: the limit on
wrong passwords is kept in memory, so several would each have their own.

## Security checklist

- Create the first account right after installing.
- Use a strong password for each admin.
- If the app can be reached from the internet, use HTTPS, or keep it behind a
  VPN.
- Back up regularly, and update the app so that it gets security fixes.
- Disconnect AI apps you no longer use, under **Settings > AI assistants**.
