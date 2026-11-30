#!/bin/bash
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Python fehlt. Bitte von python.org installieren."; read; exit 1; }
python3 installieren.py
