"""Shared catalog writes for the worker and the standalone maintenance scripts."""

from contextlib import contextmanager
from fcntl import LOCK_EX, flock
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def catalog_lock(path):
  # Replacement changes the file inode. All writers lock its parent instead.
  fd = os.open(path.parent, os.O_RDONLY)
  try:
    flock(fd, LOCK_EX)
    yield
  finally:
    os.close(fd)


def save_catalog(path, catalog):
  """Replace a complete catalog while the caller holds the directory lock."""
  temporary = None
  try:
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
      temporary = Path(handle.name)
      json.dump(catalog, handle, indent=4, ensure_ascii=False)
    if path.exists():
      temporary.chmod(path.stat().st_mode & 0o777)
    temporary.replace(path)
  finally:
    if temporary is not None:
      temporary.unlink(missing_ok=True)
