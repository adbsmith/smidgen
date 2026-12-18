#!/bin/sh
# Runs a command once a second until it works.
# Usage: scripts/wait-for.sh WHAT SECONDS COMMAND [ARGUMENT ...]
what=$1 left=$2
shift 2
while [ "$left" -gt 0 ]; do
  "$@" >/dev/null 2>&1 && exit 0
  left=$((left - 1))
  sleep 1
done
echo "Gave up waiting for $what. The last try said:" >&2
"$@" >&2
exit 1
