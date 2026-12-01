#!/bin/bash
# Optional macOS companion: double-click a 3D file -> Blender + Save Back.
# Install the add-on first (Blender > Preferences > Get Extensions, or Install from Disk).
#   ./install.sh               build the launcher app and make it the default for 3D files
#   ./install.sh --no-default  build the app only (use Finder > Open With)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BLENDER_APP="${BLENDER_APP:-/Applications/Blender.app}"
SUPPORT="$HOME/Library/Application Support/SaveBack"
APP="$HOME/Applications/Save Back.app"
EXTS=(fbx obj glb gltf usd usda usdc usdz stl ply abc)

# Keep the scripts in a stable place so the app keeps working if this folder moves.
mkdir -p "$SUPPORT"
cp "$HERE/open_in_blender.sh" "$HERE/../launch_blender.py" "$SUPPORT/"
chmod +x "$SUPPORT/open_in_blender.sh"
if [[ "$BLENDER_APP" != "/Applications/Blender.app" ]]; then
  sed -i '' "s#/Applications/Blender.app#$BLENDER_APP#" "$SUPPORT/open_in_blender.sh"
fi

mkdir -p "$HOME/Applications"
rm -rf "$APP"
osacompile -o "$APP" "$HERE/SaveBack.applescript"
PL="$APP/Contents/Info.plist"
PB=/usr/libexec/PlistBuddy
$PB -c "Set :CFBundleIdentifier io.github.brsk420.save-back" "$PL" 2>/dev/null || $PB -c "Add :CFBundleIdentifier string io.github.brsk420.save-back" "$PL"
$PB -c "Delete :CFBundleDocumentTypes" "$PL" 2>/dev/null || true
$PB -c "Add :CFBundleDocumentTypes array" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0 dict" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:CFBundleTypeName string 3D Model" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:CFBundleTypeRole string Editor" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:LSHandlerRank string Default" "$PL"
$PB -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions array" "$PL"
for e in "${EXTS[@]}"; do $PB -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions: string $e" "$PL"; done
cp "$BLENDER_APP/Contents/Resources/blender icon.icns" "$APP/Contents/Resources/applet.icns" 2>/dev/null || true
codesign --force --deep -s - "$APP" >/dev/null 2>&1 || true
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"
echo "App: $APP"

if [[ "${1:-}" != "--no-default" ]]; then
  swift "$HERE/set_default.swift" "$APP" "${EXTS[@]}" || echo "warn: some associations failed (Finder > Get Info > Open with > Change All)"
fi
echo "Done. Log: ~/Library/Logs/SaveBack.log"
