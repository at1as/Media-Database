"""Helpers for the manual migrations. Run from a catalog root, never on import."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import helpers
from src.catalog_store import catalog_lock, save_catalog


def load(path):
  return json.loads(Path(path).read_text(encoding="utf-8"))


def library(category):
  config = load("conf.json")
  asset = config["assets"][category]
  if not asset["location"] or not Path(asset["location"]).is_dir():
    raise SystemExit(f"Missing {category} directory")
  return Path(asset["location"]).resolve(), asset["saved_data"], config


def stage(output, catalog):
  path = Path(output)
  with catalog_lock(path):
    if path.is_symlink() or path.exists():
      raise SystemExit(f"Review or move the existing {output} first.")
    save_catalog(path, catalog)
  print(f"Review {output} before replacing the original catalog.")
