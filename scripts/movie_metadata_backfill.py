"""Migrate pre-872bdaa flat movie paths and media attributes."""
from pathlib import Path
from _staging import helpers, library, load, stage


def main():
  root, source, config = library("movies")
  movies = load(source)
  for key, item in movies.items():
    if "file_metadata" in item or not item.get("filename") or "extension" not in item:
      continue
    name, extension = item["filename"], item["extension"]
    entry = f"{name}.{extension}" if extension else name
    if (entry.startswith(".") or Path(entry).name != entry or
        key in config["exclude_files"] or entry in config["exclude_files"]):
      continue
    path = helpers.get_filepath_from_dir(str(root / entry), config["include_extensions"])
    media = helpers.video_media_details(path)
    if not media:
      print(f"Skipping unreadable movie {key}")
      continue
    item["media"] = media
    item["file_metadata"] = {
      "filename": name, "extension": extension,
      "relative_path": str(Path(path).relative_to(root)), "absolute_path": path,
    }
    for field in ("format", "width", "height", "bit_depth", "bit_rate", "subtitles",
                  "filename", "extension", "relative_path", "absolute_path"):
      item.pop(field, None)
  stage("tmp-file", movies)


if __name__ == "__main__":
  main()
