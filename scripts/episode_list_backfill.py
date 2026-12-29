"""Stage updated season mappings without changing the saved series catalog."""
from pathlib import Path
from _staging import helpers, library, load, stage


def main():
  root, source, config = library("series")
  series = load(source)
  for title, item in series.items():
    name = (item.get("directory") or {}).get("name") or title
    if name in config["exclude_files"] or name in ("", ".", "..") or Path(name).name != name:
      continue
    try:
      seasons = helpers.get_nested_directory_contents(root / name, config["include_extensions"], strict=True)
    except OSError as exc:
      print(f"Keeping saved episodes for {title}: {exc}")
      continue
    if seasons and seasons != item.get("episodes"):
      print(f"{title}: {sum(map(len, seasons))} episodes")
      item["episodes"] = seasons
  stage("tmp-file-series", series)


if __name__ == "__main__":
  main()
