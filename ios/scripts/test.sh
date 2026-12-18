#!/bin/bash
# Builds the iPhone app, and tries it in the simulator with a real server on
# this Mac. Leaves the results in build/Tests.xcresult and pictures in
# build/pictures. Needs Xcode, Python 3.13 and Node.js.
#   ios/scripts/test.sh [VERSION OF IOS, SUCH AS 26]
set -euo pipefail
cd "$(dirname "$0")/.."
build=$PWD/build
rm -rf "$build" && mkdir -p "$build/data"
say() { echo "$(date +%T) $*"; }

# --- A simulator ---
read -r simulator runtime name <<< "$(xcrun simctl list devices available --json | python3 -c '
import json, re, sys
found = []
for runtime, devices in json.load(sys.stdin)["devices"].items():
    version = tuple(int(n) for n in re.findall(r"\d+", runtime.rpartition("iOS")[2])) if "iOS" in runtime else ()
    if version and sys.argv[1] in ("", str(version[0])):
        # A plain Pro if there is one, because its screen is the most usual size
        found += [(d["name"].endswith(" Pro"), version, d["udid"], runtime, d["name"]) for d in devices if "iPhone" in d["name"]]
_, version, udid, runtime, name = max(found)
print(udid, runtime, name, "with iOS", ".".join(map(str, version)))' "${1:-}")"
say "Testing on $name, $(xcodebuild -version | tr '\n' ' ')"

# Until a Mac has prepared this for a version of iOS, every program starts many times slower in its simulator
xcrun simctl runtime dyld_shared_cache 2>&1 | head -30 || true
xcrun simctl runtime dyld_shared_cache update "$runtime" 2>&1 | tail -5 || true
say "prepared $runtime"
( while sleep 40; do echo "$(date +%T) $(sysctl -n vm.loadavg) $(sysctl -n vm.swapusage)"; top -l 2 -o cpu -n 8 -stats command,cpu,mem | tail -8; done ) > "$build/busy.log" 2>&1 &

# --- A server ---
(cd ../frontend && npm ci --no-fund --no-audit --fetch-retries 5 && npm run build) > "$build/website.log" 2>&1 || { cat "$build/website.log"; exit 1; }
python3 -m venv "$build/venv"
"$build/venv/bin/pip" install --quiet --disable-pip-version-check --requirement ../backend/requirements.txt
(
  cd ../backend
  export DATA_DIR=$build/data STATIC_DIR=$PWD/../frontend/dist LOAD_FOODS=false OPEN_FOOD_FACTS=false
  exec "$build/venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port 8082
) > "$build/server.log" 2>&1 &
server=$!
trap 'kill $server $(jobs -p)' EXIT
../scripts/wait-for.sh "the server" 60 curl --silent --fail --output /dev/null http://127.0.0.1:8082/health

(cd ../backend && DATA_DIR=$build/data PYTHONPATH=. "$build/venv/bin/python" ../ios/scripts/made-up-data.py http://127.0.0.1:8082)
say "the server is up"

# --- The app ---
options=(-project Smidgen.xcodeproj -scheme Smidgen -destination "id=$simulator" -derivedDataPath "$build/derived")
log=$build/xcodebuild.log
status=0
xcodebuild build-for-testing "${options[@]}" -showBuildTimingSummary > "$log" 2>&1 || status=$?
say "built"
if [ $status = 0 ]; then
  # Not while building: the first start takes a small machine's full attention
  xcrun simctl bootstatus "$simulator" -b > "$build/simulator.log" 2>&1 || cat "$build/simulator.log"
  say "the simulator is up"
  # It's busy with itself for a while after that
  for _ in $(seq 12); do [ "$(sysctl -n vm.loadavg | awk '{print int($2)}')" -lt 4 ] && break; sleep 10; done
  say "the simulator is ready"
  # The address this Mac has on its network, because that's what a phone would use
  TEST_RUNNER_SMIDGEN_SERVER=http://$(ipconfig getifaddr en0 || echo 127.0.0.1):8082 \
    xcodebuild test-without-building "${options[@]}" -resultBundlePath "$build/Tests.xcresult" \
    -parallel-testing-enabled NO >> "$log" 2>&1 || status=$?
  say "tested"
  xcrun xcresulttool export attachments --path "$build/Tests.xcresult" --output-path "$build/pictures" > /dev/null 2>&1 || true
fi

grep -E "error:|warning: |✔|✘|Test Case|Asking for|In Apple Health|Steps 60 days|TEST (FAILED|EXECUTE)|BUILD FAILED" "$log" | grep -v "Metadata extraction" || true
if [ $status != 0 ]; then
  sed -n '/WHAT WAS ON SCREEN/,/END OF SCREEN/p' "$log" | cut -c1-200 | head -300
  echo "--- The last the server was asked"; tail -50 "$build/server.log"
fi
echo "--- busy"; cat "$build/busy.log"
exit $status
