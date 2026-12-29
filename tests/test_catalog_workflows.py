import json
import os
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import unquote

from lxml import html


ROOT = Path(__file__).resolve().parent.parent
INDEX_PAGES = {
  "movies": "index.html", "series": "series.html", "standup": "standup.html",
  "live_music": "live-music.html",
}


class TestCatalogWorkflows(unittest.TestCase):

  def setUp(self):
    workspace = tempfile.TemporaryDirectory()
    self.addCleanup(workspace.cleanup)
    self.workspace = Path(workspace.name).resolve()
    self.output = self.workspace / "_output"
    (self.workspace / "_data").mkdir()
    (self.workspace / "_templates").symlink_to(ROOT / "_templates", target_is_directory=True)

    self.config = json.loads((ROOT / "conf.json.template").read_text())
    self.libraries = {}
    for category, settings in self.config["assets"].items():
      library = self.workspace / category
      library.mkdir()
      self.libraries[category] = library
      settings["location"] = str(library) + "/"
      settings["index_asset"] = True

    config_file = self.workspace / "conf.json"
    config_file.write_text(json.dumps(self.config))
    original_directory = Path.cwd()
    os.chdir(self.workspace)
    self.addCleanup(os.chdir, original_directory)

    config_path = patch("src.helpers.relative_path", return_value=str(config_file))
    config_path.start()
    self.addCleanup(config_path.stop)

    scraper = patch("src.worker.scraper.Scraper")
    self.scraper = scraper.start()
    self.addCleanup(scraper.stop)
    self.client = self.scraper.return_value
    self.client.get_movie_details.side_effect = self.video_details
    self.client.get_standup_details.side_effect = self.video_details
    self.client.get_series_details.side_effect = self.series_details

    poster = patch("src.worker.Image.save_remote_image")
    self.poster = poster.start()
    self.addCleanup(poster.stop)

    track = SimpleNamespace(
      track_type="Video", format="AVC", width=1920, height=1080, bit_depth=8, bit_rate=1000000
    )
    container = SimpleNamespace(track_type="General", duration=2597840)
    media_probe = patch("src.helpers.MediaInfo.parse", return_value=SimpleNamespace(tracks=[container, track]))
    self.media_probe = media_probe.start()
    self.addCleanup(media_probe.stop)

  def run_cli(self, *args):
    script = str(ROOT / "run.py")
    with patch.object(sys, "argv", [script, *args]), redirect_stdout(StringIO()) as output:
      runpy.run_path(script, run_name="__main__")
    return output.getvalue()

  def add_media(self, category, name):
    if category == "series":
      season = self.libraries[category] / name / "Season 2"
      season.mkdir(parents=True)
      path = season / f"{name.removesuffix(' (2024)')} S02E01.mp4"
    else:
      path = self.libraries[category] / f"{name}.mp4"
    path.write_bytes(b"fixture")
    return path

  def catalog_path(self, category):
    return self.workspace / self.config["assets"][category]["saved_data"]

  def read_catalog(self, category):
    return json.loads(self.catalog_path(category).read_text())

  def metadata(self, title, year):
    return {
      "title": title, "year": year, "description": "A test synopsis.",
      "rating": 8.1, "votes": 12345, "genre": ["Drama"], "languages": ["English"],
      "stars": ["Example Actor"], "image_url": "https://example.test/poster.jpg",
      "url": "http://imdb.com/title/tt1230001/?ref_=saved",
    }

  def video_details(self, file_details, _):
    return self.metadata(file_details["name"].removesuffix(" (2024)"), 2024)

  def series_details(self, file_details, _):
    return {
      **self.metadata(file_details["name"].removesuffix(" (2024)"), "2024-2025"),
      "creator": ["Example Creator"],
    }

  def test_count_limits_each_category_and_reruns_do_not_duplicate_records(self):
    expected = {}
    for category in self.libraries:
      names = [f"{category.title()} {letter} (2024)" for letter in ("A", "B")]
      expected[category] = set(names)
      for name in names:
        self.add_media(category, name)

    self.run_cli("--count", "1")
    self.assertEqual(self.scraper.call_count, len(expected))
    first_batch = {category: self.read_catalog(category) for category in expected}
    for category, records in first_batch.items():
      with self.subTest(category=category):
        self.assertEqual(len(records), 1)
        self.assertTrue(records.keys() <= expected[category])

    self.run_cli("--count", "1")
    self.assertEqual(self.scraper.call_count, 2 * len(expected))
    for category, names in expected.items():
      with self.subTest(category=category):
        saved = self.read_catalog(category)
        self.assertEqual(saved.keys(), names)
        for name, record in first_batch[category].items():
          self.assertEqual(saved[name], record)

    before = {category: self.catalog_path(category).read_bytes() for category in expected}
    self.run_cli("--count", "1")
    self.assertEqual(self.scraper.call_count, 2 * len(expected))
    for category, payload in before.items():
      with self.subTest(category=category):
        self.assertEqual(self.catalog_path(category).read_bytes(), payload)

  def test_failed_lookup_uses_one_attempt_and_preserves_the_saved_movie(self):
    self.add_media("movies", "Saved Feature (2024)")
    self.run_cli("--count", "1")
    catalog = self.catalog_path("movies")
    before = catalog.read_bytes()
    self.add_media("movies", "Pending Feature A (2024)")
    self.add_media("movies", "Pending Feature B (2024)")
    self.client.get_movie_details.reset_mock()
    self.client.get_movie_details.side_effect = OSError("IMDb timed out")
    (self.output / "movies" / "Saved Feature(2024).html").unlink()

    output = self.run_cli("--count", "1")

    self.client.get_movie_details.assert_called_once()
    self.assertIn("IMDb timed out", output)
    self.assertEqual(catalog.read_bytes(), before)
    self.assertTrue((self.output / "movies" / "Saved Feature(2024).html").is_file())

  def test_live_music_indexes_artist_and_file_runtime(self):
    overrides = self.config["assets"]["live_music"]["artists"]
    artist = "Headlining Band"
    concert = self.add_media("live_music", "Festival Night (2024)")
    overrides[concert.name] = artist
    named = self.add_media("live_music", "Second Artist - Acoustics (2024)")
    Path("conf.json").write_text(json.dumps(self.config))

    self.run_cli()
    catalog = self.read_catalog("live_music")
    self.assertEqual(catalog[concert.stem]["artist"], artist)
    self.assertEqual(catalog[named.stem]["artist"], "Second Artist")
    self.assertEqual(catalog[concert.stem]["media"]["duration_seconds"], 2598)
    self.assertEqual(catalog[concert.stem]["file_metadata"]["absolute_path"], str(concert))
    self.poster.assert_any_call("https://example.test/poster.jpg", concert.stem, "live_music")

    index = html.parse(str(self.output / "live-music.html"))
    self.assertEqual(index.xpath("//a[@aria-current='page']/@href"), ["./live-music.html"])
    self.assertEqual(index.xpath("normalize-space(//a[@aria-current='page']//span[@id='total_num'])"), "2")
    self.assertEqual(index.xpath("normalize-space(//th[@name='artist_data'])"), "Artist")
    self.assertEqual(index.xpath("normalize-space(//th[@name='stars_data'])"), "Performers")
    self.assertEqual(index.xpath("//td[@name='runtime_data']/text()"), ["43:18", "43:18"])
    for page in ("index.html", "series.html", "standup.html", "about.html"):
      other = html.parse(str(self.output / page))
      self.assertTrue(other.xpath("//nav//a[@href='./live-music.html']"), page)
    detail = html.parse(str(self.output / "live-music" / "Festival Night(2024).html"))
    self.assertEqual(detail.xpath("normalize-space(//p[contains(@class, 'artist-name')])"), artist)
    self.assertEqual(detail.xpath("normalize-space(//span[@class='badge-runtime'])"), "File runtime 43:18")
    self.assertIn("Performers", detail.xpath("//h3/text()"))
    self.assertEqual(detail.xpath("//video/@src"), [str(concert)])

  def test_existing_config_without_live_music_still_builds(self):
    del self.config["assets"]["live_music"]
    Path("conf.json").write_text(json.dumps(self.config))
    self.run_cli("--dry-run")
    self.assertFalse((self.output / "live-music.html").exists())
    index = html.parse(str(self.output / "index.html"))
    self.assertFalse(index.xpath("//nav//a[@href='./live-music.html']"))
    insights = html.parse(str(self.output / "insights.html"))
    self.assertFalse(insights.xpath("//nav//a[@href='./live-music.html']"))
    self.assertEqual(json.loads(insights.xpath("string(//script[@id='catalog'])")), [])

  def test_insights_links_follow_title_collisions_without_exposing_file_paths(self):
    records = {}
    for key in ("first", "second"):
      records[key] = {
        **self.metadata("Same: Name #1", 2024), "director": None, "genre": None,
        "stars": ["A </script> credit"] if key == "first" else None,
        "file_metadata": {"filename": key, "absolute_path": "/private/library/" + key},
      }
    self.catalog_path("movies").write_text(json.dumps(records))
    self.run_cli("--dry-run")
    for page in [*INDEX_PAGES.values(), "about.html"]:
      self.assertTrue(html.parse(str(self.output / page)).xpath("//nav//a[@href='./insights.html']"))
    page = (self.output / "insights.html").read_text()
    self.assertNotIn("/private/library/", page)
    rows = json.loads(html.fromstring(page).xpath("string(//script[@id='catalog'])"))
    self.assertEqual(rows[0]["stars"], ["A </script> credit"])
    self.assertEqual(rows[1]["stars"], [])
    self.assertNotEqual(rows[0]["href"], rows[1]["href"])
    for row, key in zip(rows, records):
      detail = html.parse(str(self.output / unquote(row["href"])))
      self.assertIn(key, detail.xpath("string(//*[@id='data-retrieved'])"))

  def test_live_music_refresh_requires_a_configured_catalog(self):
    settings = self.config["assets"].pop("live_music")
    settings.update(location="", index_asset=False)
    for optional_assets in ({}, {"live_music": settings}):
      with self.subTest(assets=optional_assets):
        config = {**self.config, "assets": {**self.config["assets"], **optional_assets}}
        Path("conf.json").write_text(json.dumps(config))
        with self.assertRaisesRegex(SystemExit, r"assets\.live_music\.location"):
          self.run_cli("--refresh", "live-music", "1")
    self.scraper.assert_not_called()

  def test_live_music_refresh_preserves_local_data_and_rebuilds_concert_pages(self):
    self.config["assets"]["live_music"]["index_asset"] = False
    Path("conf.json").write_text(json.dumps(self.config))
    key = "Festival Night (2024)"
    saved = {
      **self.metadata("Festival Night", 2024), "info_retrieved": "2024-01-01",
      "artist": "Headlining Band", "stars": ["Performer A", "Performer B"],
      "media": {"duration_seconds": 2598, "resolution": "1080p"},
      "file_metadata": {"filename": key, "extension": "mp4", "absolute_path": f"/offline/{key}.mp4"},
    }
    self.catalog_path("live_music").write_text(json.dumps({key: saved}))
    self.catalog_path("movies").write_text("{}")
    movie_poster = self.output / "images" / "movies" / f"{key}.png"
    movie_poster.parent.mkdir(parents=True)
    movie_poster.write_bytes(b"movie")
    self.client.get_movie_details.side_effect = None
    self.client.get_movie_details.return_value = {
      "url": saved["url"], "rating": 8.9, "running_time": 90,
      "title": "Localized title", "year": 2025, "stars": ["Performer A"],
      "artist": "Other", "media": {}, "file_metadata": {},
      "image_url": "https://example.test/concert.jpg",
    }

    self.run_cli("--refresh", "live-music", "1", "--updated-before", "2025-01-01", "--priority", "missing")

    self.scraper.assert_called_once_with("IMDB_SUGGEST", key, "tt1230001")
    self.client.get_movie_details.assert_called_once_with(None, saved["url"])
    self.client.get_standup_details.assert_not_called()
    self.media_probe.assert_not_called()
    self.poster.assert_called_once_with("https://example.test/concert.jpg", key, "live_music")
    refreshed = self.read_catalog("live_music")[key]
    for field in ("artist", "media", "file_metadata", "title", "year", "stars"):
      self.assertEqual(refreshed[field], saved[field])
    self.assertEqual(refreshed["rating"], 8.9)
    self.assertEqual(refreshed["last_refresh_attempt"]["result"], "updated")
    self.assertEqual(self.read_catalog("movies"), {})
    index = html.parse(str(self.output / "live-music.html"))
    self.assertEqual(index.xpath("normalize-space(//td[@name='rating_data'])"), "8.9")
    self.assertEqual(index.xpath("normalize-space(//td[@name='runtime_data'])"), "43:18")
    detail = html.parse(str(self.output / "live-music" / "Festival Night(2024).html"))
    self.assertEqual(detail.xpath("//video/@src"), [saved["file_metadata"]["absolute_path"]])

    self.run_cli("--refresh", "live_music", "1", "--updated-before", "2025-01-01")
    self.scraper.assert_called_once()
    concert_poster = self.output / "images" / "live-music" / f"{key}.png"
    concert_poster.write_bytes(b"concert")
    self.run_cli("--refresh", "live_music", "1")
    self.assertEqual(self.scraper.call_count, 2)
    self.poster.assert_called_once()
    self.assertEqual(self.read_catalog("live_music")[key], refreshed)

  def test_dry_run_renders_saved_catalog_and_resolves_detail_links(self):
    names = {
      "movies": "Feature: After Dark",
      "series": "Harbor Signal",
      "standup": "A Night of Jokes",
    }
    video_paths = {}
    before = {}
    for category, title in names.items():
      name = f"{title} (2024)"
      media_path = self.add_media(category, name)
      if category == "series":
        details = {
          "directory": {"name": name},
          "creator": ["Example Creator"],
          "episodes": [{media_path.stem: {"resolution": "1080p"}}],
        }
      else:
        video_paths[category] = media_path
        details = {
          "file_metadata": {"filename": name, "extension": "mp4", "absolute_path": str(media_path)},
          "media": {"resolution": "1080p"},
        }
      if category == "movies":
        details["trailer_url"] = "http://m.imdb.com/video/vi1234567?ref_=saved"

      year = "2024-2025" if category == "series" else 2024
      records = {name: {**self.metadata(title, year), **details}}
      if category == "movies":
        records["Incomplete title"] = {"title": "Incomplete title", "year": 2024}
      catalog = self.catalog_path(category)
      catalog.write_text(json.dumps(records))
      before[category] = catalog.read_bytes()

    self.run_cli("--dry-run")

    self.scraper.assert_not_called()
    self.poster.assert_not_called()
    self.media_probe.assert_not_called()
    self.assertTrue((self.output / "about.html").is_file())
    for category, title in names.items():
      with self.subTest(category=category):
        self.assertEqual(self.catalog_path(category).read_bytes(), before[category])
        index = html.parse(str(self.output / INDEX_PAGES[category]))
        for counter in ("total_num", "page_total_num"):
          self.assertEqual(index.xpath(f"string(//*[@id='{counter}'])"), "1")
        links = index.xpath("//a[@data-title-details]")
        title_links = index.xpath("//a[@data-title-details and normalize-space(.)]")
        self.assertEqual([link.text_content().strip() for link in title_links], [title])

        detail_path = self.output / unquote(title_links[0].get("href"))
        self.assertEqual(detail_path.parent, self.output / category)
        self.assertEqual({self.output / unquote(link.get("href")) for link in links}, {detail_path})
        detail = html.parse(str(detail_path))
        self.assertIn("https://www.imdb.com/title/tt1230001/", detail.xpath("//a/@href"))
        trailers = detail.xpath("//a[contains(@class, 'trailer-button')]/@href")
        self.assertEqual(trailers, ["https://www.imdb.com/video/vi1234567/"] if category == "movies" else [])
        if category == "series":
          self.assertIn("Season 2", detail.xpath("normalize-space(//summary[@class='season-header'])"))
          self.assertEqual(detail.xpath("//span[@class='episode-name']/text()"), ["Harbor Signal S02E01"])
          self.assertEqual(detail.xpath("//span[contains(@class, 'episode-resolution')]/text()"), ["1080p"])
        else:
          self.assertEqual(detail.xpath("//video/@src"), [str(video_paths[category])])

  def test_nested_videos_and_sidecars_respect_raw_and_new_limits(self):
    from src.worker import Worker
    worker = Worker()
    catalog = self.catalog_path("movies")
    catalog.write_text("{}")
    root = self.libraries["movies"]
    entries = ["._Movie.mp4", "mp4", "Movie.MP4", "Feature", "Short"]
    for name in entries[:3]:
      (root / name).touch()
    for name, video in zip(entries[3:], ["Film.mov", "Extra.ts"]):
      folder = root / name
      folder.mkdir()
      for filename in ("Cover.jpg", "._" + video, video):
        (folder / filename).touch()
    listing = os.listdir
    with patch("os.listdir", side_effect=lambda path: entries if path == root else sorted(listing(path))):
      def pending(limit=None):
        return [item["relative_path"] for item in worker.get_file_list(root, catalog, "movie", limit)]
      self.assertEqual(pending(1), ["Movie.MP4"])
      self.assertEqual(pending(), ["Movie.MP4", "Feature/Film.mov", "Short/Extra.ts"])
      worker.config["assets"]["movies"]["max_assets"] = 2
      self.assertEqual(pending(), [])

  def test_trailer_path_remains_an_override_while_episodes_use_series_directory(self):
    name = "Test (2024)"
    episode = self.add_media("series", name)
    episode.rename(episode.with_suffix(".MP4"))
    (episode.parent / "._copy.mp4").touch()
    (episode.parent.parent / "trailer.mp4").touch()
    key = name + "/trailer.mp4"
    self.config["file_override"][key] = "tt9990000"
    Path("conf.json").write_text(json.dumps(self.config))
    self.run_cli()
    self.scraper.assert_called_with("IMDB_SUGGEST", name, "tt9990000")
    item = self.read_catalog("series")[name]
    self.assertEqual(item["directory"]["relative_path"], key)
    self.assertEqual(list(item["episodes"][0]), [episode.stem])

  def test_unreadable_season_does_not_erase_other_seasons(self):
    from src.helpers import get_nested_directory_contents
    root = self.libraries["series"]
    for n in [10, 3, 2]:
      season = root / str(n)
      season.mkdir()
      (season / f"E{n}.mKv").touch()
    listing = os.listdir
    def list_season(path):
      if Path(path).name == "3":
        raise PermissionError("offline")
      return listing(path)
    with patch("os.listdir", side_effect=list_season), patch("src.helpers.Message.warn") as warn:
      self.assertEqual([list(group) for group in get_nested_directory_contents(root, ["MKV"])],
                       [["E2"], ["E10"]])
      self.assertIn("offline", warn.call_args.args[0])
      with self.assertRaises(PermissionError):
        get_nested_directory_contents(root, ["MKV"], strict=True)

  def test_partial_video_probe_keeps_known_fields(self):
    from src.helpers import video_media_details
    track = self.media_probe.return_value.tracks[1]
    track.width = track.bit_rate = None
    details = video_media_details("sample.mov")
    self.assertEqual(details["format"], "AVC")
    self.assertIsNone(details["resolution"])
    self.assertIsNone(details["bit_rate"])
    track.bit_rate = "1500000 / 2500000"
    self.assertEqual(video_media_details("sample.mov")["bit_rate"], "1500.0 kbps")

  def test_cli_reports_actionable_failures(self):
    config = Path("conf.json")
    config.unlink()
    with self.assertRaisesRegex(SystemExit, "Missing conf.json"):
      self.run_cli()
    config.write_text("{")
    with self.assertRaisesRegex(SystemExit, "Invalid JSON"):
      self.run_cli()
    for key in ("max_assets", "max_assets_chunk"):
      self.config["assets"]["movies"][key] = -1
      config.write_text(json.dumps(self.config))
      with self.assertRaisesRegex(SystemExit, key):
        self.run_cli()
      self.config["assets"]["movies"][key] = 5
    config.write_text(json.dumps(self.config))
    library = self.libraries["movies"]
    library.rmdir()
    with self.assertRaisesRegex(SystemExit, "Cannot read movies directory"):
      self.run_cli()
    library.mkdir()
    self.add_media("movies", "Example")
    self.config["imdb_source"] = "IMDBV1"
    config.write_text(json.dumps(self.config))
    with self.assertRaisesRegex(SystemExit, "saved URL"):
      self.run_cli()
    self.scraper.assert_not_called()

  def test_manual_migrations_only_stage_changes(self):
    import subprocess
    def invoke(tool, *args, success=True):
      result = subprocess.run([sys.executable, "-B", ROOT / "scripts" / (tool + ".py"), *args],
                              capture_output=True, text=True)
      self.assertEqual(result.returncode == 0, success, result.stderr)
    def read(path):
      return json.loads(Path(path).read_text())

    movies = {"A": {"filename": "A", "info_retrieved": "2024-01-01"},
              "B": {"filename": "B", "info_retrieved": "2023-03-02"}}
    self.add_media("movies", "A")
    (self.libraries["movies"] / "B").mkdir()
    self.catalog_path("movies").write_text(json.dumps(movies))
    invoke("delete_oldest", "-1", success=False)
    self.assertFalse(Path("temp-deleted").exists())
    invoke("delete_oldest", "1")
    invoke("delete_oldest", "2", success=False)
    self.assertEqual(read("temp-deleted"), {"A": movies["A"]})
    invoke("migrate_extensions")
    staged = read("tmp-file_extension-migration")
    self.assertEqual(staged["A"]["extension"], "mp4")
    self.assertIsNone(staged["B"]["extension"])
    self.assertEqual(self.read_catalog("movies"), movies)
    staged["A"]["width"] = 640
    self.catalog_path("movies").write_text(json.dumps(staged))
    with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
      runpy.run_path(str(ROOT / "scripts/movie_metadata_backfill.py"), run_name="__main__")
    self.assertEqual(read("tmp-file")["A"]["media"]["width"], 1920)
    self.assertNotIn("width", read("tmp-file")["A"])
    self.assertEqual(read("tmp-file")["B"], staged["B"])
    self.assertEqual(self.read_catalog("movies"), staged)

    series = {"Present": {"filename": "Present"}, "Gone": {"directory": {"name": "Absent"},
                                                            "episodes": [{"Saved": {}}]}}
    self.add_media("series", "Present")
    self.catalog_path("series").write_text(json.dumps(series))
    invoke("series_directory_object_backfill")
    self.assertEqual(read("tmp-series-schema-change")["Gone"], series["Gone"])
    self.assertEqual(read("tmp-series-schema-change")["Present"]["directory"]["name"], "Present")
    with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
      runpy.run_path(str(ROOT / "scripts/episode_list_backfill.py"), run_name="__main__")
    self.assertEqual(read("tmp-file-series")["Gone"], series["Gone"])
    self.assertIn("Present S02E01", read("tmp-file-series")["Present"]["episodes"][0])
    self.assertEqual(self.read_catalog("series"), series)

    library = self.libraries["movies"].rename("Films & shorts")
    self.config["assets"]["movies"]["location"] = str(library)
    Path("conf.json").write_text(json.dumps(self.config))
    invoke("site_symlinks")
    invoke("site_symlinks", success=False)
    self.assertTrue(Path("Movies").samefile(library))
