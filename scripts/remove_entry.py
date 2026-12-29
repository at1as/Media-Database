#!/usr/bin/env python3
"""Remove the first matching saved title, optionally restricted to its start year."""

import argparse
import json
from pathlib import Path
import re
import sys
from unicodedata import normalize

REPO_ROOT = Path(__file__).resolve().parent.parent
# The maintenance scripts also run with system Python, without the scraper dependencies.
sys.path.insert(0, str(REPO_ROOT / "src"))
from catalog_store import catalog_lock, save_catalog


def sanitize(string):
  return " ".join(normalize("NFC", string).lower().replace(":", "").replace("-", "").split())


def remove_file(filetype, asset_name, year):
  category = {"-m": "movies", "--movie": "movies", "-s": "series", "--series": "series"}[filetype]
  config = json.loads((REPO_ROOT / "conf.json").read_text(encoding="utf-8"))
  path = (REPO_ROOT / config["assets"][category]["saved_data"]).resolve()
  target = sanitize(asset_name)
  if not target:
    raise ValueError("A title is required")
  with catalog_lock(path):
    records = json.loads(path.read_text(encoding="utf-8"))
    for key, record in records.items():
      if sanitize(record.get("title") or "") != target:
        continue
      if year is not None:
        saved = str(record.get("year", "")).strip()
        if category == "series":
          saved = re.split(r"[-–—]", saved, maxsplit=1)[0].strip()
        if saved != str(year):
          continue
      del records[key]
      save_catalog(path, records)
      print(f'Entry deleted: "{asset_name}" from "{path}"')
      return True
  print(f'Entry not found: "{asset_name}" for {year or "any year"} in "{path}"')
  return False


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
  types = parser.add_mutually_exclusive_group(required=True)
  types.add_argument("-m", "--movie", dest="kind", action="store_const", const="--movie")
  types.add_argument("-s", "--series", dest="kind", action="store_const", const="--series")
  parser.add_argument("title", help="Quote titles containing spaces")
  parser.add_argument("year", nargs="?", help="Four-digit start year")
  args = parser.parse_args(argv)
  if args.year is not None and not re.fullmatch("[0-9]{4}", args.year):
    parser.error("Expected a four-digit year. Quote titles containing spaces.")
  if not sanitize(args.title):
    parser.error("A title is required")
  return 0 if remove_file(args.kind, args.title, args.year) else 1


if __name__ == "__main__":
  raise SystemExit(main())
