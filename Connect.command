#!/bin/zsh
cd "$(dirname "$0")" || exit 1
python3 connect.py
echo
read "?Press Return to close."
