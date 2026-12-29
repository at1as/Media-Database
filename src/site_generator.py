
from collections import Counter
from datetime import datetime
from . import helpers
from .insights import insight_rows
import jinja2
import re
import os

class SiteGenerator(object):
  def __init__(self):
    pass

  @staticmethod
  def _asset_is_renderable(asset, mediatype):
    if not isinstance(asset, dict):
      return False

    title = asset.get('title')
    year = asset.get('year')

    if not isinstance(title, str) or not title.strip() or year in [None, "", []]:
      return False

    if mediatype == 'series':
      return asset.get('directory') not in [None, "", []]

    return asset.get('file_metadata') not in [None, "", []]

  @staticmethod
  def _filter_renderable_assets(saved_assets, mediatype):
    result = {}
    filenames = Counter()
    for key, value in saved_assets.items():
      if not SiteGenerator._asset_is_renderable(value, mediatype):
        continue
      # Older entries can have null lists or a single credit. Don't edit the saved data.
      row = dict(value)
      row.setdefault("media", {})
      for field in ("stars", "genre", "director", "creator", "languages"):
        data = row.get(field)
        row[field] = [data] if isinstance(data, str) and data else data or []
      if mediatype == "series":
        row["year"] = str(row["year"])
      # Even different IMDb titles can have the same sanitized title and year.
      year = row["year"][:4] if mediatype == "series" else row["year"]
      stem = f"{SiteGenerator.sanitize_filename(row['title'])}({year})"
      filenames[stem.casefold()] += 1
      number = filenames[stem.casefold()]
      row["detail_file"] = f"{stem}.{number}.html" if number > 1 else f"{stem}.html"
      result[key] = row
    return result

  @staticmethod
  def sanitize_filename(title):
    """Sanitize title for use as HTML filename"""
    # Replace problematic characters that cause file system or URL issues
    sanitized = title.replace('/', '').replace('\\', '').replace(':', '').replace('*', '').replace('?', '').replace('"', '').replace('<', '').replace('>', '').replace('|', '').replace('&', 'and').replace(',', '').replace("'", "")
    return sanitized

  @staticmethod
  def season_filter(episodes):
    """Find the season number most often used in this group's episode filenames."""
    pattern = r"(?<![A-Za-z0-9])(?:s([0-9]{1,3})[ ._-]*e[0-9]|([0-9]{1,2})x[0-9]{1,3}(?![0-9]))"
    numbers = Counter()
    for episode_name in episodes:
      match = re.search(pattern, episode_name, re.IGNORECASE)
      if match:
        numbers[int(match.group(1) or match.group(2))] += 1
    return numbers.most_common(1)[0][0] if numbers else None

  @staticmethod
  def part_collection(episodes):
    """Identify groups with part numbers and no verified episode numbering."""
    return bool(episodes) and all(re.search(r"\bpart +[0-9]+$", name, re.IGNORECASE) for name in episodes)

  @staticmethod
  def sanitize_title_filter(title):
    """Jinja2 filter version of sanitize_filename for use in templates"""
    return SiteGenerator.sanitize_filename(title)

  @staticmethod
  def format_number_filter(number):
    """Jinja2 filter to format numbers with comma separators"""
    if number is None or number == '':
      return ''
    try:
      # Convert to int first to handle string numbers, then format with commas
      return f"{int(number):,}"
    except (ValueError, TypeError):
      return str(number)

  @staticmethod
  def format_duration_filter(seconds):
    if not isinstance(seconds, int) or seconds <= 0:
      return ""
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"

  @staticmethod
  def imdb_title_url(value):
    """Turn a saved IMDb title link into its canonical HTTPS URL."""
    if not isinstance(value, str):
      return None

    title = re.fullmatch(
      r"https?://(?:(?:www|m)\.)?imdb\.com/title/(tt[0-9]+)/?(?:[?#]\S*)?",
      value.strip(),
      re.IGNORECASE,
    )
    if title:
      return f"https://www.imdb.com/title/{title.group(1).lower()}/"
    return None

  @staticmethod
  def imdb_trailer_url(value):
    """Normalize saved IMDb video links before exposing them in a page."""
    if not isinstance(value, str):
      return None

    video = re.fullmatch(
      r"https?://(?:(?:www|m)\.)?imdb\.com/video/(vi[0-9]+)/?(?:[?#]\S*)?",
      value.strip(),
      re.IGNORECASE,
    )
    if video:
      return "https://www.imdb.com/video/{}/".format(video.group(1).lower())
    return None

  @staticmethod
  def content_rating_parts(value):
    """Separate the badge label from the saved certificate text."""
    values = value if isinstance(value, (list, tuple)) else [value]
    entries = [
      part.strip()
      for rating in values if isinstance(rating, str)
      for part in rating.split("::") if part.strip()
    ]
    if not entries:
      return "", entries

    primary = entries[0]
    code = re.match(r"(?:TV-[A-Z0-9]+(?:-[A-Z0-9]+)*|[0-9]{1,2}\+?|NC-17|PG-13|PG|G|R)(?=\s|$)", primary, re.IGNORECASE)
    return (code.group() if code else primary), entries

  @staticmethod
  def build_site(saved_movies, saved_series, saved_standup, saved_live_music=None):
    """
      Generate static HTML files
    """
    movie_location = helpers.get_movie_location()

    saved_movies = SiteGenerator._filter_renderable_assets(saved_movies, 'movie')
    saved_series = SiteGenerator._filter_renderable_assets(saved_series, 'series')
    saved_standup = SiteGenerator._filter_renderable_assets(saved_standup, 'standup')
    if saved_live_music is not None:
      saved_live_music = SiteGenerator._filter_renderable_assets(saved_live_music, "live_music")

    num_movies = len(saved_movies)
    num_series = len(saved_series)
    num_standup = len(saved_standup)

    os.makedirs("_output", exist_ok=True)
    os.makedirs("_output/movies", exist_ok=True)
    os.makedirs("_output/series", exist_ok=True)
    os.makedirs("_output/standup", exist_ok=True)
    os.makedirs("_output/images/movies", exist_ok=True)
    os.makedirs("_output/images/series", exist_ok=True)
    os.makedirs("_output/images/standup", exist_ok=True)
    if saved_live_music is not None:
      os.makedirs("_output/live-music", exist_ok=True)
      os.makedirs("_output/images/live-music", exist_ok=True)

    # Output Environment for static html generation
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(["./_templates"]))
    env.filters['seasonnumber'] = SiteGenerator.season_filter
    env.filters['partcollection'] = SiteGenerator.part_collection
    env.filters['sanitize_title'] = SiteGenerator.sanitize_title_filter
    env.globals.update(
      number_of_movies=num_movies,
      number_of_live_music=len(saved_live_music) if saved_live_music is not None else None,
    )
    env.filters['format_number'] = SiteGenerator.format_number_filter
    env.filters['format_duration'] = SiteGenerator.format_duration_filter
    env.filters['content_rating_parts'] = SiteGenerator.content_rating_parts
    env.filters['imdb_title_url'] = SiteGenerator.imdb_title_url
    env.filters['imdb_trailer_url'] = SiteGenerator.imdb_trailer_url

    movie_index     = env.get_template("index.html")
    series_index    = env.get_template("series.html")
    standup_index   = env.get_template("standup.html")
    about           = env.get_template("about.html")
    movie_details   = env.get_template("movie_details.html")
    series_details  = env.get_template("series_details.html")
    standup_details = env.get_template("standup_details.html")

    # List Pages
    SiteGenerator.build_movies_index_page(movie_index, saved_movies, num_series, num_standup)
    SiteGenerator.build_series_index_page(series_index, saved_series, num_movies, num_standup)
    SiteGenerator.build_standup_index_page(standup_index, saved_standup, num_series, num_movies)
    catalogs = {"movies": saved_movies, "series": saved_series, "standup": saved_standup}
    if saved_live_music is not None:
      catalogs["live-music"] = saved_live_music
    rows = insight_rows(catalogs, SiteGenerator.imdb_title_url)
    env.get_template("insights.html").stream(rows=list(rows), insights_current=True).dump(
      "_output/insights.html", encoding="utf-8"
    )

    # Instance Pages
    SiteGenerator.build_about_page(about, num_movies, num_series, num_standup)
    SiteGenerator.build_movie_pages(saved_movies, movie_details, num_movies, num_series, num_standup, movie_location)
    SiteGenerator.build_series_pages(saved_series, series_details, num_movies, num_series, num_standup)
    SiteGenerator.build_standup_pages(saved_standup, standup_details, num_movies, num_series, num_standup, movie_location)
    if saved_live_music is not None:
      SiteGenerator.build_movies_index_page(movie_index, saved_live_music, num_series, num_standup, live_music=True)
      SiteGenerator.build_movie_pages(
        saved_live_music, movie_details, num_movies, num_series, num_standup, movie_location, live_music=True
      )


  @staticmethod
  def build_movies_index_page(movies_index, saved_movies, num_series, num_standup, *, live_music=False):
    """Render the shared Movies and Live Music catalog."""
    movies_page = movies_index.render(
      movie_list = saved_movies,
      number_of_series = num_series,
      number_of_standup = num_standup,
      live_music = live_music
    )

    output = "_output/live-music.html" if live_music else "_output/index.html"
    with open(output, "w") as f:
      f.write(movies_page)


  @staticmethod
  def build_series_index_page(series_index, saved_series, num_movies, num_standup):
    """ TV Series Index Page """
    series_page = series_index.render(
      series_list = saved_series,
      number_of_movies = num_movies,
      number_of_standup = num_standup
    )

    with open("_output/series.html", "w") as f:
      f.write(series_page)

  @staticmethod
  def build_standup_index_page(standup_index, saved_standup, num_series, num_movies):
    """ TV Series Index Page """
    standup_page = standup_index.render(
      standup_list = saved_standup,
      number_of_movies = num_movies,
      number_of_series = num_series
    )

    with open("_output/standup.html", "w") as f:
      f.write(standup_page)


  @staticmethod
  def build_about_page(about, num_movies, num_series, num_standup):
    """ About Page """
    about_page = about.render(
      number_of_movies = num_movies,
      number_of_series = num_series,
      number_of_standup = num_standup,
      time = str(datetime.now())
    )

    with open("_output/about.html", "w") as f:
      f.write(about_page)


  @staticmethod
  def build_movie_pages(saved_movies, movie_details, num_movies, num_series, number_of_standup, movie_location,
                        *, live_music=False):
    """Render the shared detail page for each movie or concert."""
    category = "live-music" if live_music else "movies"
    for item in saved_movies:
      output_dir = os.path.join("_output", category, saved_movies[item]["detail_file"])
      movie_page = movie_details.render(
        number_of_movies = num_movies,
        movie = saved_movies[item],
        number_of_series = num_series,
        number_of_standup = number_of_standup,
        location = movie_location,
        live_music = live_music
      )

      with open(output_dir, "w") as f:
        f.write(movie_page)


  @staticmethod
  def build_series_pages(saved_series, series_details, num_movies, num_series, num_standup):
    """ Individual Series Pages, one for each movie """
    for item in saved_series:
      output_dir = os.path.join("_output", "series", saved_series[item]["detail_file"])
      series_page = series_details.render(
        number_of_series = num_series,
        series = saved_series[item],
        number_of_movies = num_movies,
        number_of_standup = num_standup
      )

      with open(output_dir, "w") as f:
        f.write(series_page)

  @staticmethod
  def build_standup_pages(saved_standup, standup_details, num_movies, num_series, number_of_standup, standup_location):
    """ Individual Standup Pages, one for each standup """
    for item in saved_standup:
      output_dir = os.path.join("_output", "standup", saved_standup[item]["detail_file"])
      standup_page = standup_details.render(
        standup = saved_standup[item],
        number_of_movies = num_movies,
        number_of_series = num_series,
        number_of_standup = number_of_standup,
        location = standup_location
      )

      with open(output_dir, "w") as f:
        f.write(standup_page)
