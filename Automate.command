#!/bin/zsh
cd "$(dirname "$0")" || exit 1
python3 automate.py setup
echo
read "?Press Return to close."
