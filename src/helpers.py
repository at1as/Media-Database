
from collections import OrderedDict
import json
from .message import Message
import os
from pymediainfo import MediaInfo
import re

# Change User Agent header from Requests to Mozilla for requests made to IMDB
HEADERS = {
  "User-Agent":      "Mozilla/5.0",
  "Accept-Language": "en-US,en;q=0.8"
}


def relative_path(file_path):
  # Get path relative to this file location
  current_dir = os.path.dirname(__file__)
  return os.path.join(current_dir, file_path)


def path_of_depth(file_path, depth):
  # "/Volumes/Drive/Folder/Subfolder/File.mkv" -> "Subfolder/File.mkv"
  if file_path is None:
    return None

  return "/".join(file_path.split('/')[-depth:])

def get_movie_location():
  # TODO: use relative path helper
  try:
    with open('conf.json') as config_json:
      return json.load(config_json)['assets']['movies']['location']
  except:
    return

def verify_config_file():
  try:
    config = get_config_file()
    extensions = config["include_extensions"]
    if not isinstance(extensions, list) or not all(isinstance(ext, str) and ext.strip() for ext in extensions):
      raise ValueError("include_extensions must be a list of extensions")
    if not extensions:
      Message.warn("No extensions specified in include_extensions in conf.json")
    for name, asset in config["assets"].items():
      if not asset["saved_data"]:
        raise ValueError(f"Specify assets.{name}.saved_data")
      for key in ("max_assets", "max_assets_chunk"):
        if key == "max_assets_chunk" and key not in asset:
          continue
        if type(asset[key]) is not int or asset[key] < 0:
          raise ValueError(f"assets.{name}.{key} must be a nonnegative integer")
      if asset["index_asset"] and not asset["location"]:
        raise ValueError(f"Specify assets.{name}.location for indexing")
  except json.JSONDecodeError as exc:
    raise SystemExit(f"Invalid JSON in conf.json: {exc}") from exc
  except (KeyError, AttributeError, TypeError, ValueError, OSError) as exc:
    raise SystemExit(f"Invalid conf.json: {exc}") from exc
  return config


def get_config_file():
  try:
    with open(relative_path('../conf.json'), encoding="utf-8") as config_json:
      return json.load(config_json)
  except FileNotFoundError as exc:
    raise SystemExit("Missing conf.json. Copy conf.json.template to conf.json before running.") from exc


def video_extension(filename, extensions):
  name = os.path.basename(filename)
  suffix = os.path.splitext(name)[1][1:]
  if suffix and not name.startswith("._") and suffix.lower() in extensions:
    return suffix


def allowed_extensions(extensions):
  if extensions is None:
    extensions = verify_config_file()["include_extensions"]
  return {ext.lower().lstrip(".") for ext in extensions}


def get_filepath_from_dir(filepath, extensions=None):
  """Select an immediate child video, retaining the filesystem's original spelling."""
  if not filepath:
    return None
  allowed = allowed_extensions(extensions)
  if os.path.isfile(filepath):
    return filepath if video_extension(filepath, allowed) else None
  if os.path.isdir(filepath):
    for name in os.listdir(filepath):
      path = os.path.join(filepath, name)
      if video_extension(name, allowed) and os.path.isfile(path):
        return path
  return None


def video_media_details(filepath, *, include_duration=False):
  # Get media video dimensions info from file path
  if not filepath:
    return

  # MediaInfo can fail to open some Unicode paths even when Python can read them.
  try:
    try:
      media_info = MediaInfo.parse(filepath)
    except RuntimeError:
      with open(filepath, "rb") as media_file:
        media_info = MediaInfo.parse(media_file)
  except (OSError, RuntimeError) as exc:
    Message.warn("Could not read media details for '{}': {}".format(filepath, exc))
    return

  video_track = next((t for t in media_info.tracks if t.track_type == "Video"), None)
  if video_track is None:
    return None
  subtitles = sorted({t.language for t in media_info.tracks if t.track_type == "Text" and t.language})
  width = video_track.width
  file_details = {
    "format":     video_track.format,
    "width":      video_track.width,
    "height":     video_track.height,
    "bit_depth":  "{} bits".format(video_track.bit_depth) if video_track.bit_depth else None,
    "subtitles":  subtitles
  }

  # MediaInfo can return multiple bitrates separated by slashes.
  try:
    bitrate = int(str(video_track.bit_rate).split("/")[0])
  except ValueError:
    bitrate = None
  file_details["bit_rate"] = f"{bitrate / 1000} kbps" if bitrate else None
  if not isinstance(width, int) or width <= 0:
    resolution = None
  elif width in range(7660, 7700):
    resolution = "8K"
  elif width in range(3820, 3860):
    resolution = "4K"
  elif width in range(1910, 1930):
    resolution = "1080p"
  elif width in range(1270, 1290):
    resolution = "720p"
  elif width < 1270:
    resolution = "SD"
  else:
    resolution = f"{width}x{video_track.height}" if video_track.height else None
  file_details["resolution"] = resolution

  if include_duration:
    container = next((track for track in media_info.tracks if track.track_type == "General"), None)
    milliseconds = getattr(container, "duration", None) or getattr(video_track, "duration", None)
    try:
      duration_seconds = round(float(milliseconds) / 1000)
    except (TypeError, ValueError, OverflowError):
      duration_seconds = 0
    if duration_seconds > 0:
      file_details["duration_seconds"] = duration_seconds

  return file_details


def get_nested_directory_contents(filepath, extensions=None, *, strict=False):
  """Return one ordered episode mapping per season, in natural season order."""
  allowed = allowed_extensions(extensions)
  seasons = []
  try:
    entries = natural_sort(os.listdir(filepath))
  except OSError as exc:
    if strict:
      raise
    Message.warn(f"Could not list series {filepath}: {exc}")
    return []
  for name in entries:
    season = os.path.join(filepath, name)
    if name.startswith("._") or not os.path.isdir(season):
      continue
    try:
      names = os.listdir(season)
    except OSError as exc:
      if strict:
        raise
      Message.warn(f"Could not list season {season}: {exc}")
      continue
    episodes = OrderedDict()
    for filename in sorted(names):
      path = os.path.join(season, filename)
      if video_extension(filename, allowed) and os.path.isfile(path):
        episodes[os.path.splitext(filename)[0]] = video_media_details(path)
    if episodes:
      seasons.append(episodes)
  return seasons


def natural_sort(l):
    convert = lambda text: int(text) if text.isdigit() else text.lower()
    alphanum_key = lambda key: [convert(c) for c in re.split('([0-9]+)', key)]
    return sorted(l, key=alphanum_key)
