"""Add extensions to pre-853c15f movies. Folder entries use null."""
from _staging import helpers, library, load, stage


def main():
  root, source, config = library("movies")
  movies = load(source)
  extensions = helpers.allowed_extensions(config["include_extensions"])
  for entry in root.iterdir():
    if entry.name.startswith(".") or entry.name in config["exclude_files"]:
      continue
    if entry.is_dir():
      key, extension = entry.name, None
    else:
      extension = helpers.video_extension(entry.name, extensions)
      if not extension:
        continue
      key = entry.stem
    if key in movies and "file_metadata" not in movies[key]:
      movies[key].setdefault("extension", extension)
  stage("tmp-file_extension-migration", movies)


if __name__ == "__main__":
  main()
