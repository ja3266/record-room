#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 -B deploy.py "$@" || {
    printf 'Press Return to close. '
    read -r reply
    exit 1
}
