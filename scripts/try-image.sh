#!/bin/bash
# Tries out a Docker image the way someone would who just installed it. This
# catches what the tests can't, such as a missing file, or a change on USDA's
# side. With an older image as well, it starts with that one, logs something,
# and updates to the new one.
# Usage: scripts/try-image.sh IMAGE [OLDER_IMAGE]
# The app stays there as smidgen-try, on port 8000, for a closer look.
set -euo pipefail
cd "$(dirname "$0")"
image=$1 older=${2:-}
say() { echo "--- $*"; }

run() {
  say "$1 starts"
  docker rm --force smidgen-try > /dev/null 2>&1 || true
  docker run --detach --name smidgen-try --publish 8000:8000 --volume smidgen-try:/data "$1" > /dev/null
  ./wait-for.sh "the app to start" 60 curl --silent --fail --output /dev/null http://localhost:8000/health
  curl --silent --fail http://localhost:8000/ | grep "<title>Smidgen</title>" > /dev/null
}

has_foods() {
  ./wait-for.sh "the USDA foods" 180 sh -c './try-api.sh session | jq --exit-status ".foods.status == \"ready\""'
  ./try-api.sh "foods/search?q=banana" | jq --exit-status '.[0] | {name, calories}'
}

docker rm --force smidgen-try > /dev/null 2>&1 || true
docker volume rm --force smidgen-try > /dev/null

run "${older:-$image}"
./try-api.sh setup --json '{"username": "check", "password": "only-for-this-check"}' > /dev/null
say "It has the USDA foods"
has_foods

if [ "$older" ]; then
  ./try-api.sh diary/2026-12-01/quick-entries --json '{"meal": "lunch", "name": "Soup", "nutrients": {"energy": 210}}' > /dev/null
  run "$image"
  say "The diary is still there, and so are the foods"
  ./try-api.sh diary/2026-12-01 | jq --exit-status '.meals.lunch[0] | select(.name == "Soup") | {name, nutrients}'
  has_foods
fi

say "The USDA still has every food that the app knows by name"
# Some of its servers send an incomplete file. The app then asks for it again after a minute, and after 5 more.
./wait-for.sh "all of the USDA foods" 180 docker exec smidgen-try python -m app.sources.usda check
