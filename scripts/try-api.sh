#!/bin/sh
# Asks the API something, staying signed in between calls.
# Usage: scripts/try-api.sh PATH [CURL OPTION ...]
#   scripts/try-api.sh sign-in --json '{"username": "me", "password": "..."}'
#   scripts/try-api.sh "foods/search?q=banana"
path=$1
shift
cookies=${TMPDIR:-/tmp}/nutrition-tracker-cookies
exec curl --silent --show-error --fail-with-body --cookie "$cookies" --cookie-jar "$cookies" \
  --header "X-Requested-With: nutrition-tracker" "$@" "${BASE_URL:-http://localhost:8000}/api/$path"
