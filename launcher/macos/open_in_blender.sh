#!/bin/bash
# Opens a 3D file in Blender through the Save Back add-on.
BLENDER="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$HOME/Library/Logs/SaveBack.log"
echo "$(date '+%F %T') open: $1" >> "$LOG"
exec "$BLENDER" --python "$HERE/launch_blender.py" -- "$1" >> "$LOG" 2>&1
