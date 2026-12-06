#!/bin/sh
# Place this file beside the app environment and data directory.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
runtime=${AGENTWIKI_PYTHON:-"$script_dir/app/bin/python"}
instance=${AGENTWIKI_HOME:-"$script_dir/data"}

if [ ! -x "$runtime" ]; then
    printf '%s\n' 'AgentWiki Python was not found. Set AGENTWIKI_PYTHON to the installed Python.' >&2
    exit 1
fi

printf '%s\n' 'AgentWiki dashboard - keep this terminal open while using the dashboard.'
printf '%s\n' 'Press Ctrl+C or close this terminal to stop the server. Wiki data is preserved.'
exec "$runtime" -m agentwiki --instance "$instance" serve "$@"
