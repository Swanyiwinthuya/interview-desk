#!/bin/zsh
cd "$(dirname "$0")" || exit 1
python3 dashboard.py --live --port 0
