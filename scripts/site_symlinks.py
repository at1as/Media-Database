"""Opt in to serving the configured movies through a local Apache site."""
from pathlib import Path
from _staging import library


if __name__ == "__main__":
  location, _, _ = library("movies")
  try:
    Path("Movies").symlink_to(location, target_is_directory=True)
  except OSError as exc:
    raise SystemExit(f"Cannot create Movies link: {exc}") from exc
