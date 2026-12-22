#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -B connect.py || { printf 'Press Return to close. '; read -r reply; }
