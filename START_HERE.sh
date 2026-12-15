#!/usr/bin/env bash
# Run the installed tool or this checkout. Supply only named PlateLume options.
set -euo pipefail
if [[ "$#" -eq 0 ]]; then
    set -- --demo --output-dir "runs/demo_$(date +%Y%m%d_%H%M%S)"
fi
python -m platelume "$@"
