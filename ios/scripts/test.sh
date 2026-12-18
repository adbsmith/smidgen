#!/bin/bash
# Builds the iPhone app, and tries it in the simulator with a real server on
# this Mac. Leaves the results in build/Tests.xcresult and pictures in
# build/pictures. Needs Xcode, Python 3.13 and Node.js.
#   ios/scripts/test.sh [NAME OF A SIMULATOR]
set -euo pipefail
cd "$(dirname "$0")/.."
build=$PWD/build
rm -rf "$build" && mkdir -p "$build/data"

# --- A server with one person and one product ---
(cd ../frontend && npm ci --no-fund --no-audit && npm run build) > "$build/website.log" 2>&1 || { cat "$build/website.log"; exit 1; }
python3 -m venv "$build/venv"
"$build/venv/bin/pip" install --quiet --requirement ../backend/requirements.txt
(
  cd ../backend
  export DATA_DIR=$build/data STATIC_DIR=$PWD/../frontend/dist LOAD_FOODS=false OPEN_FOOD_FACTS=false
  exec "$build/venv/bin/uvicorn" app.main:app --host 0.0.0.0 --port 8082
) > "$build/server.log" 2>&1 &
trap 'kill $!' EXIT
../scripts/wait-for.sh "the server" 30 curl --silent --fail --output /dev/null http://127.0.0.1:8082/health

export BASE_URL=http://127.0.0.1:8082 TMPDIR=$build
ask() { ../scripts/try-api.sh "$@"; }
ask setup --json '{"username": "sam", "password": "only-for-this-test"}' > /dev/null
ask profile --request PUT --json "{\"sex\": \"female\", \"birth_date\": \"1990-05-04\", \"height_cm\": 170, \"weight_kg\": 68, \"timezone\": \"UTC\"}" > /dev/null
ask foods --json '{
  "name": "Oat and almond bar", "brand": "Northfield", "barcode": "0012345678905", "base_unit": "g",
  "nutrients": {"energy": 412, "protein": 11, "carbs": 52, "fat": 18, "fiber": 7, "sugars": 14, "iron": 4.2,
                "vitamin_d": 1.5, "sodium": 210, "cholesterol": 0, "added_sugars": 9},
  "servings": [{"label": "bar", "grams": 100}]
}' > /dev/null

# --- The app ---
name=${1:-$(xcrun simctl list devices available --json | python3 -c '
import json, sys
found = [d["name"] for r, ds in json.load(sys.stdin)["devices"].items() if "iOS" in r for d in ds if "iPhone" in d["name"]]
print(next((n for n in found if "Pro" in n and "Max" not in n), found[0]))')}
echo "Testing on $name"
# The address this Mac has on its network, because that's what a phone would use
address=$(ipconfig getifaddr en0 || echo 127.0.0.1)
status=0
TEST_RUNNER_SMIDGEN_SERVER=http://$address:8082 xcodebuild test \
  -project Smidgen.xcodeproj -scheme Smidgen -destination "platform=iOS Simulator,name=$name" \
  -derivedDataPath "$build/derived" -resultBundlePath "$build/Tests.xcresult" \
  -parallel-testing-enabled NO > "$build/xcodebuild.log" 2>&1 || status=$?
grep -E "error:|warning: |✔|✘|Test Case|Executed|TEST|BUILD" "$build/xcodebuild.log" | grep -v "Metadata extraction" | sort -u | head -80 || true
xcrun xcresulttool export attachments --path "$build/Tests.xcresult" --output-path "$build/pictures" > /dev/null 2>&1 || true
if [ $status != 0 ]; then
  sed -n '/WHAT WAS ON SCREEN/,/END OF SCREEN/p' "$build/xcodebuild.log" | cut -c1-220 | head -250
  # What Apple Health had to say about it
  xcrun simctl spawn booted log show --last 15m --style compact \
    --predicate '(process CONTAINS[c] "health" OR process == "Smidgen") AND messageType >= error' 2> /dev/null | cut -c1-400 | tail -60 || true
fi
exit $status
