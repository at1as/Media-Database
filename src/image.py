import requests
from urllib3.exceptions import HTTPError
from .helpers import HEADERS
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

class Image(object):
  def __init__(self):
    pass

  @staticmethod
  def fetch_remote_image(url):
    """ Fetch remote image, return raw image or return a null response """
    try:
      img = requests.get(url, headers=HEADERS, stream=True, timeout=15)

      if img.status_code == 200 and img.headers.get("Content-Type", "").startswith("image/"):
        return img.raw
      img.close()
    except requests.RequestException:
      return None

  @staticmethod
  def poster_path(name, mediatype):
    media_dir = {"movie": "movies", "live_music": "live-music"}.get(mediatype, mediatype)
    return Path("_output", "images", media_dir, name + ".png")

  @staticmethod
  def save_remote_image(url, name, mediatype):
    """
      Write image to directory if image was found at URL
      (Occasionally IMDB has no image for a movie)
    """
    img = Image.fetch_remote_image(url)

    if not img:
      return False

    destination = Image.poster_path(name, mediatype)
    temporary_path = None
    try:
      destination.parent.mkdir(parents=True, exist_ok=True)
      with NamedTemporaryFile(dir=destination.parent, delete=False) as f:
        temporary_path = Path(f.name)
        img.decode_content = True
        shutil.copyfileobj(img, f)
        if not f.tell():
          return False
      mode = destination.stat().st_mode & 0o777 if destination.exists() else 0o644
      temporary_path.chmod(mode)
      temporary_path.replace(destination)
      return True
    except (OSError, ValueError, HTTPError):
      return False
    finally:
      img.close()
      if temporary_path is not None:
        temporary_path.unlink(missing_ok=True)
