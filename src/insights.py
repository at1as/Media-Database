"""Project renderable catalog entries onto the fields used by the offline view."""
import unicodedata
from urllib.parse import quote

from .series_refresh import is_missing, valid_stat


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
        **{field: values(field, record.get(field))
           for field in ("stars", "director", "creator", "genre", "languages")},
      }
