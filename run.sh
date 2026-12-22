#!/usr/bin/env bash
# Run Sloreba straight from this folder (for development). To add it to your app menu,
# use ./install.sh instead.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x ".venv/bin/python" ] || ! cmp -s requirements.txt .venv/requirements.installed; then
  echo "Setting up the Python environment (.venv)…"
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
  cp requirements.txt .venv/requirements.installed
fi

LIBS="$(PATH="$PATH:/usr/sbin:/sbin" ldconfig -p)"
if [ ! -f lib/librubberband.so ] && [[ "$LIBS" != *librubberband.so.* ]]; then
  ./.venv/bin/python tools/build_rubberband.py
elif [ ! -f lib/libbiquads.so ]; then
  ./.venv/bin/python tools/build_rubberband.py --filters
fi

exec ./.venv/bin/python -m src.main "$@"
