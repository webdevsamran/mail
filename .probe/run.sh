#!/bin/bash
here="$(cd "$(dirname "$0")" && pwd)"
export OUT="$PWD/results/cold"; mkdir -p "$OUT"
swiftc -O -swift-version 5 -suppress-warnings "$here/helper.swift" -o "$PWD/results/helper" || exit 1
mkdir -p results/Cold.app/Contents/MacOS
swiftc -O -swift-version 5 -suppress-warnings "$here/view.swift" -o "$PWD/results/Cold.app/Contents/MacOS/Cold" || exit 1
cat > results/Cold.app/Contents/Info.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>test.cold.view</string><key>CFBundleName</key><string>Cold</string>
<key>CFBundleExecutable</key><string>Cold</string><key>CFBundlePackageType</key><string>APPL</string>
<key>NSPrincipalClass</key><string>NSApplication</string><key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
codesign --force --sign - results/Cold.app
python3 -u "$here/cold.py" 2>&1 | tee "$OUT/log.txt"
rm -rf results/helper results/Cold.app
