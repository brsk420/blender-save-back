#!/bin/bash
# Removes the macOS launcher app. File types fall back to other installed apps.
APP="$HOME/Applications/Save Back.app"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -u "$APP" 2>/dev/null || true
rm -rf "$APP" "$HOME/Library/Application Support/SaveBack"
echo "Removed. Pick default apps again in Finder > Get Info > Open with > Change All if needed."
