#!/bin/bash
cd "$(dirname "$0")"

if [ ! -d venv ]; then
  python3 -m venv venv
  ./venv/bin/pip install -q -r requirements.txt
  ./venv/bin/pip install -q -e .
fi

./venv/bin/lecturepipe serve
