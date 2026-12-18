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
read -r simulator name <<< "$(xcrun simctl list devices available --json | python3 -c '
import json, re, sys
found = []
for runtime, devices in json.load(sys.stdin)["devices"].items():
    version = tuple(int(n) for n in re.findall(r"\d+", runtime.rpartition("iOS")[2])) if "iOS" in runtime else ()
    if version and sys.argv[1] in ("", str(version[0])):
        # The plain Pro before any other, because its screen is the most usual size
        found += [(version, "Pro" in d["name"], "Max" not in d["name"], d["udid"], d["name"]) for d in devices if "iPhone" in d["name"]]
version, _, _, udid, name = max(found)
print(udid, name, "with iOS", ".".join(map(str, version)))' "${1:-}")"
say "Testing on $name, $(xcodebuild -version | tr '\n' ' ')"
# Starting one takes minutes the first time, so it gets a head start
xcrun simctl bootstatus "$simulator" -b > "$build/simulator.log" 2>&1 &
booting=$!

# --- A server with one person and one product ---
(cd ../frontend && npm ci --no-fund --no-audit && npm run build) > "$build/website.log" 2>&1 || { cat "$build/website.log"; exit 1; }
python3 -m venv "$build/venv"
"$build/venv/bin/pip" install --quiet --disable-pip-version-check --requirement ../backend/requirements.txt
(
  cd ../backend
  export DATA_DIR=$build/data STATIC_DIR=$PWD/../frontend/dist LOAD_FOODS=false OPEN_FOOD_FACTS=false
  exec "$build/venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port 8082
) > "$build/server.log" 2>&1 &
server=$!
trap 'kill $server' EXIT
../scripts/wait-for.sh "the server" 60 curl --silent --fail --output /dev/null http://127.0.0.1:8082/health

export BASE_URL=http://127.0.0.1:8082 TMPDIR=$build
ask() { ../scripts/try-api.sh "$@" > /dev/null; }
ask setup --json '{"username": "sam", "password": "only-for-this-test"}'
ask profile --request PUT --json '{"sex": "female", "birth_date": "1990-05-04", "height_cm": 170, "weight_kg": 68}'
ask foods --json '{
  "name": "Oat and almond bar", "brand": "Northfield", "barcode": "0012345678905", "base_unit": "g",
  "nutrients": {"energy": 412, "protein": 11, "carbs": 52, "fat": 18, "fiber": 7, "sugars": 14, "iron": 4.2,
                "vitamin_d": 1.5, "sodium": 210, "cholesterol": 0, "added_sugars": 9},
  "servings": [{"label": "bar", "grams": 100}]
}'
say "the server is up"

# --- The app ---
options=(-project Smidgen.xcodeproj -scheme Smidgen -destination "id=$simulator" -derivedDataPath "$build/derived")
log=$build/xcodebuild.log
status=0
xcodebuild build-for-testing "${options[@]}" -showBuildTimingSummary > "$log" 2>&1 || status=$?
say "built"
if [ $status = 0 ]; then
  wait $booting || cat "$build/simulator.log"
  # A simulator is busy with itself for a while after its first start
  for _ in $(seq 30); do [ "$(sysctl -n vm.loadavg | awk '{print int($2)}')" -lt 4 ] && break; sleep 10; done
  say "the simulator is ready"
  # The address this Mac has on its network, because that's what a phone would use
  TEST_RUNNER_SMIDGEN_SERVER=http://$(ipconfig getifaddr en0 || echo 127.0.0.1):8082 \
    xcodebuild test-without-building "${options[@]}" -resultBundlePath "$build/Tests.xcresult" \
    -parallel-testing-enabled NO >> "$log" 2>&1 || status=$?
  say "tested"
  xcrun xcresulttool export attachments --path "$build/Tests.xcresult" --output-path "$build/pictures" > /dev/null 2>&1 || true
fi

grep -E "error:|warning: |✔|✘|Test Case|Asking for|TEST (FAILED|EXECUTE)|BUILD FAILED" "$log" | grep -v "Metadata extraction" || true
if [ $status != 0 ]; then sed -n '/WHAT WAS ON SCREEN/,/END OF SCREEN/p' "$log" | cut -c1-200 | head -300; fi
exit $status
