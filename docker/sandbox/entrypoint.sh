#!/bin/sh
set -eu

# The runner passes an explicit command. Keep this wrapper minimal so the
# container never interprets repository content as shell input by default.
exec "$@"
