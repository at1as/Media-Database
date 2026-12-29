"""Convert pre-e6bb9b7 flat series paths to the nested directory schema."""
from _staging import load, stage


def main():
  series = load("_data/series_data.json")
  for item in series.values():
    if "directory" in item or not item.get("filename"):
      continue
    item["directory"] = {
      "name": item.pop("filename"),
      "absolute_path": item.pop("absolute_path", None),
      "relative_path": item.pop("relative_path", None),
    }
    item.pop("extension", None)
  stage("tmp-series-schema-change", series)


if __name__ == "__main__":
  main()
