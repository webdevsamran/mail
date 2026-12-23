#!/bin/bash
# The app that other machines built, put together as Xcode does it, in an iPhone simulator with real touches.
# PARTS in the environment: "now" for this state, "was" for main's look in the same program,
# "sideways" for this state's test of a phone held sideways alone.
set -u
parts="${PARTS:-now}"
here="$(cd "$(dirname "$0")" && pwd)"; root="$PWD"
out="$root/out"; mkdir -p "$out"; chmod 777 "$out"
newest() {
  # The newest kind of a device and the newest system that runs on it.
  type=$(xcrun simctl list devicetypes | sed -nE "s/.*\((com\.apple\.CoreSimulator\.SimDeviceType\.$1)\)\$/\1/p" | tail -1)
  runtime=$(xcrun simctl list runtimes -j | TYPE="$type" python3 -I -c 'import json,os,sys; r=[x for x in json.load(sys.stdin)["runtimes"] if x["isAvailable"] and x["name"].startswith("iOS") and any(d["identifier"]==os.environ["TYPE"] for d in x["supportedDeviceTypes"])]; r.sort(key=lambda x:[int(n) for n in x["version"].split(".")]); print(r[-1]["identifier"] if r else "")')
  [ -n "$type" ] && [ -n "$runtime" ]
}
newest 'iPhone-1[67]' || { echo "no iPhone"; exit 1; }
echo "$runtime $type $(uname -m) $(xcodebuild -version | head -1)" | tee "$out/machine.txt"
device=$(xcrun simctl create touch "$type" "$runtime") || exit 1
xcrun simctl boot "$device" &
pad=
if newest 'iPad-Pro-13-inch[^)]*'; then echo "$runtime $type" | tee -a "$out/machine.txt"; pad=$(xcrun simctl create pad "$type" "$runtime"); fi
archive="$RUNNER_TEMP/xcodegen.zip"
curl --fail --location --silent --show-error https://github.com/yonaskolb/XcodeGen/releases/download/2.46.0/xcodegen.zip --output "$archive" || exit 1
echo "4d9e34b62172d645eed6457cac13fc222569974098ef4ee9c3368bedf0196806  $archive" | shasum -a 256 --check || exit 1
unzip -q "$archive" -d "$RUNNER_TEMP"; generate="$RUNNER_TEMP/xcodegen/bin/xcodegen"

# The Mac tests' helper, only to see whether it compiles.
[ -f "$here/helper.swift" ] && { swiftc -O -swift-version 5 -suppress-warnings "$here/helper.swift" -o "$RUNNER_TEMP/helper" && echo "the Mac's helper compiles"; } 2>&1 | tail -20

for part in program look; do tar -C built -xf "built/$part.tar"; done
# Stands in for cargo, first in the PATH that platform/ios/build-with-cargo.sh sets.
sudo mkdir -p /usr/local/bin
sudo tee /usr/local/bin/cargo > /dev/null <<STUB
#!/bin/bash
mkdir -p "\$CARGO_TARGET_DIR/aarch64-apple-ios-sim/debug"
exec cp "$root/built/flectar-mail" "\$CARGO_TARGET_DIR/aarch64-apple-ios-sim/debug/flectar-mail"
STUB
sudo chmod 755 /usr/local/bin/cargo
version=$(sed -n 's/^version = "\([^"]*\)"/\1/p' Cargo.toml | head -1)
"$generate" generate --quiet --spec platform/ios/project.yml || exit 1
time xcodebuild build -quiet -project platform/ios/FlectarMail.xcodeproj -scheme FlectarMail -configuration Debug \
  -destination "id=$device" -derivedDataPath "$RUNNER_TEMP/app" ENABLE_DEBUG_DYLIB=NO CODE_SIGN_IDENTITY=- \
  MARKETING_VERSION="${version%%-*}" CURRENT_PROJECT_VERSION="$(python3 scripts/android-version-code.py "$version")" 2>&1 | tail -40
app="$RUNNER_TEMP/app/Build/Products/Debug-iphonesimulator/FlectarMail.app"
[ -f "$app/FlectarMail" ] || { echo "no app"; exit 1; }
use_look() {
  rm -rf "$app/Frameworks/FlectarMailLook.framework"; cp -R "$1/FlectarMailLook.framework" "$app/Frameworks/"
  codesign --force --sign - "$app/Frameworks/FlectarMailLook.framework" && codesign --force --sign - "$app" && codesign --verify --deep --strict "$app" && echo "signed with the look of $1"
}
if [ "$parts" = was ]; then mkdir -p was; tar -C was -xf built-main/look.tar; use_look was; else use_look built; fi
ls -la "$app" "$app/Frameworks"; otool -L "$app/FlectarMail" | grep -v "/usr/lib\|/System" | head

time xcrun simctl bootstatus "$device" -b | tail -1
xcrun simctl install "$device" "$app" || exit 1
data=$(xcrun simctl get_app_container "$device" com.flectar.mail data) || exit 1
mkdir -p "$root/seeds"; gzip -dc "$here/bench.db.gz" > "$root/seeds/system.db"
python3 -I - "$root/seeds" <<'PY'
import json, shutil, sqlite3, sys
signatures = [{"id": name.lower(), "accountId": 1, "name": name, "html": f"<p>{name} words</p>"} for name in ("Work", "Short")]
for theme in ("system", "dark", "light"):
    path = f"{sys.argv[1]}/{theme}.db"
    if theme != "system":
        shutil.copy(f"{sys.argv[1]}/system.db", path)
    con = sqlite3.connect(path)
    con.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES ('settings', ?)", (json.dumps({"undoSendSeconds": 10, "theme": theme, "signatureList": signatures}),))
    con.execute("INSERT OR IGNORE INTO sender_identities (account_id, email, display_name, source) VALUES (1, 'other@flectar.test', 'Test Other', 'manual')")
    con.commit(); con.close()
PY
chmod -R a+rwX "$root/seeds"
xcrun simctl spawn "$device" log stream --style compact --predicate 'process == "FlectarMail"' > "$out/system-log.txt" 2>&1 &
logger=$!
cd "$here" && "$generate" generate --quiet || exit 1
export TEST_RUNNER_OUT="$out" TEST_RUNNER_DATA="$data" TEST_RUNNER_SEEDS="$root/seeds"
time xcodebuild build-for-testing -quiet -project Real.xcodeproj -scheme Real -destination "id=$device" -derivedDataPath "$RUNNER_TEMP/dd" 2>&1 | tail -20
if [ "$parts" = was ]; then main=WasTests fields=WasFieldTests pads=WasPadTests; else main=RealTests fields=FieldTests pads=PadTests; fi
[ "$parts" = sideways ] && main=RealTests/test7Sideways
time xcodebuild test-without-building -quiet -project Real.xcodeproj -scheme Real -destination "id=$device" -derivedDataPath "$RUNNER_TEMP/dd" -only-testing:RealTests/$main 2>&1 | tail -60

if [ "$parts" = now ]; then
  # The setting that a test asks for.
  ( while sleep 0.4; do for to in enabled disabled; do
      [ -f "$out/contrast-$to" ] && { rm "$out/contrast-$to"; xcrun simctl ui "$device" increase_contrast "$to"; touch "$out/contrast-done"; }
    done; done ) &
  switcher=$!
  time xcodebuild test-without-building -quiet -project Real.xcodeproj -scheme Real -destination "id=$device" -derivedDataPath "$RUNNER_TEMP/dd" -only-testing:RealTests/ContrastTests 2>&1 | tail -20
  kill "$switcher"; xcrun simctl ui "$device" increase_contrast disabled; rm -f "$out/contrast-done"
fi
if [ "$parts" = sideways ]; then kill "$logger"; tail -c 200000 "$out/system-log.txt" > "$out/system-log-end.txt"; rm "$out/system-log.txt"; cat "$out/log.txt"; exit; fi

# The keyboard's place while the cursor goes from field to field.
swiftc -O -swift-version 5 -suppress-warnings "$here/film.swift" -o "$RUNNER_TEMP/film" 2>&1 | tail -20
xcrun simctl io "$device" recordVideo --codec h264 --force "$out/fields.mov" > "$out/film.txt" 2>&1 &
film=$!
until grep -q "Recording started" "$out/film.txt" || ! kill -0 "$film" 2>/dev/null; do sleep 0.1; done
echo "film: started at $(python3 -I -c 'import time; print(f"{time.time():.2f}")')" >> "$out/log.txt"
xcodebuild test-without-building -quiet -project Real.xcodeproj -scheme Real -destination "id=$device" -derivedDataPath "$RUNNER_TEMP/dd" -only-testing:RealTests/$fields 2>&1 | tail -20
kill -INT "$film"; wait "$film"; cat "$out/film.txt"
"$RUNNER_TEMP/film" "$out/fields.mov" "$out/h03-film.png" 0.68 | tee -a "$out/log.txt"

kill "$logger"; xcrun simctl shutdown "$device"

if [ -n "$pad" ]; then
  xcrun simctl boot "$pad"; time xcrun simctl bootstatus "$pad" -b | tail -1
  xcrun simctl install "$pad" "$app"
  TEST_RUNNER_DATA=$(xcrun simctl get_app_container "$pad" com.flectar.mail data); export TEST_RUNNER_DATA
  time xcodebuild test-without-building -quiet -project Real.xcodeproj -scheme Real -destination "id=$pad" -derivedDataPath "$RUNNER_TEMP/dd" -only-testing:RealTests/$pads 2>&1 | tail -40
fi
cp ~/Library/Logs/DiagnosticReports/*.ips "$out/" 2>/dev/null
tail -c 200000 "$out/system-log.txt" > "$out/system-log-end.txt"; rm "$out/system-log.txt"
ls -la "$out"; cat "$out/log.txt"
