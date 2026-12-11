#!/bin/bash
# Double-click this on a Mac to check for new listings.
cd "$(dirname "$0")" || exit 1

echo "Checking Boston sublet listings..."
echo

PY=python3
command -v $PY >/dev/null 2>&1 || PY=python
command -v $PY >/dev/null 2>&1 || {
  echo "Python isn't installed. Get it from https://python.org/downloads"
  echo
  read -r -p "Press return to close."
  exit 1
}

# Install dependencies the first time only.
$PY -c "import requests, bs4, yaml" >/dev/null 2>&1 || {
  echo "First run - installing a few things, this takes a minute..."
  $PY -m pip install -r requirements.txt || {
    echo "Install failed. Try running this in Terminal:"
    echo "    $PY -m pip install -r requirements.txt"
    read -r -p "Press return to close."
    exit 1
  }
  echo
}

$PY run.py --open
status=$?

echo
if [ $status -ne 0 ]; then
  echo "Something went wrong above. The README has a 'When something"
  echo "breaks' section that covers the usual causes."
fi
read -r -p "Press return to close."
