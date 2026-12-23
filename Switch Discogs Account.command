#!/bin/sh
cd "$(dirname "$0")" || exit 1
exec /bin/sh './Deploy to Pi.command' --switch-account "$@"
