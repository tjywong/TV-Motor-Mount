#!/usr/bin/env bash
# Build the runnable App Lab app "scissor_motors" in your ArduinoApps folder:
# copies the app (sketch, python, web page) plus the shared modules it needs from
# Motor-Actuation/ (config.py, scissor_kinematics.py, console.py, calibration.py, tilt.py).
#   ./install_app.sh                          # -> ~/ArduinoApps/ArduinoApps/scissor_motors
#   ./install_app.sh /path/to/ArduinoApps     # -> /path/to/ArduinoApps/scissor_motors
# Edit the files here in TV-Motor-Mount, then rerun this to update the copy.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST_ROOT="${1:-$HOME/ArduinoApps/ArduinoApps}"
DEST="$DEST_ROOT/scissor_motors"

mkdir -p "$DEST"
rsync -a --exclude __pycache__ --exclude data --exclude '.DS_Store' "$HERE/scissor_motors/" "$DEST/"
cp "$HERE/../config.py" "$HERE/../scissor_kinematics.py" "$HERE/../console.py" \
   "$HERE/../calibration.py" "$HERE/../tilt.py" "$DEST/python/"
echo "Installed to $DEST"
echo "Deploy and run:  cd \"$DEST_ROOT\" && python3 tools/deploy.py scissor_motors --board MotorMount"
