"""Project renderable catalog entries onto the fields used by the offline view."""
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

from .series_refresh import is_missing, valid_stat


def _number(value):
  text = str(value).strip()
  return int(text) if re.fullmatch(r"[0-9]{1,8}", text) and int(text) else None


def _library_fields(category, record):
  series = category == "series"
  file = record.get("directory" if series else "file_metadata") or {}
  media = record.get("media") or {}
  name = str(file.get("name" if series else "filename") or "")
  poster = Path("images", category, name + ".png")
  # Keep all media paths and individual episode names out of the embedded data.
  cached = name and Path(name).name == name and (Path("_output") / poster).is_file()
  result = {"poster": quote(str(poster)) if cached else None}
  if series:
    result["episodeFiles"] = sum(len(group) for group in record.get("episodes") or [] if isinstance(group, dict))
    return result

  # TV runtimes can describe an episode, season or entire run. Never sum them.
  seconds = _number(media.get("duration_seconds")) if category == "live-music" else None
  minutes = _number(record.get("running_time"))
  result["seconds"] = seconds or (minutes * 60 if minutes else None)
  result["width"] = _number(media.get("width"))
  result["codec"] = media.get("format") if not is_missing(media.get("format")) else None
  result["extension"] = str(file.get("extension") or "").upper() or None
  result["depth"] = media.get("bit_depth") if not is_missing(media.get("bit_depth")) else None
  if isinstance(media.get("subtitles"), list):
    result["subtitles"] = bool(media["subtitles"])
  return result


def insight_rows(catalogs, imdb_url):
  labels = {}

  def values(field, raw):
    entries = raw if isinstance(raw, list) else [raw]
    namespace = field if field in ("genre", "languages") else "person"
    names = {}
    for value in entries:
      if isinstance(value, str) and not is_missing(value):
        name = " ".join(unicodedata.normalize("NFC", value).split())
        key = (namespace, name.casefold())
        names[key] = labels.setdefault(key, name)
    return list(names.values())

  for category, records in catalogs.items():
    for key in sorted(records):
      record = records[key]
      title = record["title"]
      year = str(record["year"])
      start = year[:4] if category == "series" else year
      yield {
        "id": imdb_url(record.get("url")) or (category, " ".join(title.casefold().split()), start),
        "category": category, "title": title, "year": year,
        "href": f"./{category}/{quote(record['detail_file'], safe='()')}",
        "artist": record.get("artist") or "",
        "rating": valid_stat("rating", record.get("rating")),
        "votes": valid_stat("votes", record.get("votes")),
        **_library_fields(category, record),
        **{field: values(field, record.get(field))
           for field in ("stars", "director", "creator", "genre", "languages")},
      }
