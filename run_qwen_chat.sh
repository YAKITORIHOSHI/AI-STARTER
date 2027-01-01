#!/bin/sh
set -eu

app_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python=python3
if [ -x "$app_dir/.venv/bin/python" ]; then
    python="$app_dir/.venv/bin/python"
fi
exec "$python" -B "$app_dir/qt_starter.py" "$@"
