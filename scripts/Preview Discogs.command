#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -B ../src/connect.py || { printf 'Press Return to close. '; read -r reply; }
