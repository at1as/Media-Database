import contextlib
from fcntl import flock, LOCK_EX, LOCK_NB
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from urllib3.exceptions import ProtocolError, ReadTimeoutError

from scripts import metadata_override_csv as overrides, remove_entry
from src.image import Image
from src.scrapers.imdb_suggest import IMDB_SUGGEST
from src.site_generator import SiteGenerator
from src.worker import Worker


class MaintenanceTests(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.root = Path(tmp.name)
    self.file = self.root / "series.json"
    self.config = {"assets": {"series": {"saved_data": str(self.file)}}}
    (self.root / "conf.json").write_text(json.dumps(self.config))
    self.records = {
      "short": {"title": "The", "year": 2020},
      "first": {"title": "The Show", "year": "2019"},
      "second": {"title": "The Show", "year": "2020–2022"},
    }
    self.file.write_text(json.dumps(self.records))
    self.csv = self.root / "changes.csv"
    self.enterContext(patch.object(remove_entry, "REPO_ROOT", self.root))
    self.enterContext(patch.object(overrides, "get_saved_data_paths", return_value={"series": self.file}))
    self.enterContext(contextlib.redirect_stdout(io.StringIO()))

  def read(self):
    return json.loads(self.file.read_text())

  def test_bad_arguments_never_remove_a_partial_title(self):
    with contextlib.redirect_stderr(io.StringIO()):
      for args in (["The", "Show", "2020"], ["The", "Show"], ["The", "20"], ["The", "20200"]):
        with self.subTest(args=args), self.assertRaises(SystemExit) as result:
          remove_entry.main(["--series", *args])
        self.assertEqual(result.exception.code, 2)
    self.assertEqual(self.read(), self.records)

  def test_series_start_year_and_optional_first_match(self):
    self.assertEqual(remove_entry.main(["-s", "The Show", "2020"]), 0)
    self.assertEqual(list(self.read()), ["short", "first"])
    self.assertEqual(remove_entry.main(["--series", "The Show"]), 0)
    self.assertEqual(list(self.read()), ["short"])

  def test_interrupted_removal_preserves_original_bytes(self):
    before = self.file.read_bytes()
    with patch("json.dump", side_effect=OSError("disk full")), self.assertRaises(OSError):
      remove_entry.main(["--series", "The"])
    self.assertEqual(self.file.read_bytes(), before)
    self.assertEqual(set(self.root.iterdir()), {self.file, self.root / "conf.json"})

  def test_empty_unchanged_and_dry_run_do_not_write(self):
    header = "media_type,title_key,field,override_value\n"
    with patch.object(overrides, "save_catalog") as save:
      for value, write in [("", True), ("series,short,title,The", True), ("series,short,title,New", False)]:
        self.csv.write_text(header + value)
        overrides.apply_overrides(self.csv, write)
      save.assert_not_called()

  def test_stale_csv_does_not_overwrite_a_newly_filled_field(self):
    self.csv.write_text("media_type,title_key,field,current_value,override_value\nseries,first,genre,,Comedy\n")
    self.records["first"]["genre"] = ["Drama"]
    self.file.write_text(json.dumps(self.records))
    with contextlib.redirect_stderr(io.StringIO()) as warnings, patch.object(overrides, "save_catalog") as save:
      self.assertEqual(overrides.apply_overrides(self.csv, True), 1)
      self.assertIn("first / genre", warnings.getvalue())
      save.assert_not_called()
    self.assertEqual(self.read(), self.records)

  def test_overrides_read_under_worker_lock_and_keep_unrelated_updates(self):
    self.csv.write_text("media_type,title_key,field,override_value\nseries,first,genre,A|B\n")
    worker = Worker.__new__(Worker)
    worker.config = self.config
    with worker.catalog_lock("series"):
      worker.save_catalog("series", {**self.records, "extra": {"title": "New"}})
    def locked_read(path):
      fd = os.open(path.parent, os.O_RDONLY)
      try:
        with self.assertRaises(BlockingIOError):
          flock(fd, LOCK_EX | LOCK_NB)
      finally:
        os.close(fd)
      return self.read()
    with patch.object(overrides, "load_saved_data", side_effect=locked_read):
      overrides.apply_overrides(self.csv, True)
    self.assertEqual(self.read()["first"]["genre"], ["A", "B"])
    self.assertEqual(self.read()["extra"]["title"], "New")


class OptionalLibraryTests(unittest.TestCase):
  def test_only_an_absent_disabled_live_catalog_is_skipped(self):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp) / "live.json"
      live = {"location": "", "saved_data": str(path)}
      with patch.object(overrides, "load_config", return_value={"assets": {"live_music": live}}):
        self.assertEqual(overrides.get_saved_data_paths(), {})
        live["location"] = "/configured"
        with self.assertRaises(FileNotFoundError):
          overrides.export_missing(Path(tmp) / "missing.csv")
        live["location"] = ""
        path.write_text("{}")
        self.assertEqual(overrides.get_saved_data_paths(), {"live_music": path.resolve()})

  def test_failed_poster_stream_keeps_the_previous_image(self):
    with tempfile.TemporaryDirectory() as tmp:
      poster = Path(tmp) / "poster.png"
      poster.write_bytes(b"original")
      for error in (ProtocolError("interrupted"), ReadTimeoutError(None, "/poster", "timeout")):
        stream = Mock()
        stream.read.side_effect = [b"partial", error]
        with patch.object(Image, "fetch_remote_image", return_value=stream), patch.object(Image, "poster_path", return_value=poster):
          self.assertFalse(Image.save_remote_image("url", "name", "movie"))
        stream.close.assert_called_once()
        self.assertEqual(poster.read_bytes(), b"original")
        self.assertEqual(list(Path(tmp).iterdir()), [poster])


class MetadataTests(unittest.TestCase):
  def setUp(self):
    self.client = IMDB_SUGGEST.__new__(IMDB_SUGGEST)

  def test_duration_is_already_in_minutes(self):
    duration = self.client._IMDB_SUGGEST__running_time_from_imdbinfo
    for value in (400, 401, 480, "541"):
      self.assertEqual(duration({"duration": value}), int(value))
    self.assertIsNone(duration({"duration": "unknown"}))

  def test_person_and_non_movie_suggestions_are_never_fallbacks(self):
    choose = self.client._IMDB_SUGGEST__select_best_suggestion
    entries = [{"id": "nm123"}, {"id": "tt456", "qid": "videoGame"}, {"id": "ttx"}]
    self.assertIsNone(choose(entries, "Test", None))
    title = {"id": "tt789", "qid": "tvSpecial", "l": "Test"}
    self.assertEqual(choose([*entries, title], "Test", None), title)

  def test_movie_lookup_rejects_wrong_id(self):
    self.client.config = {"pause_time_sec": 0}
    self.client.imdb_id = "tt123"
    with patch("src.scrapers.imdb_suggest.imdbinfo_get_movie", return_value={"imdbId": "tt456"}):
      with self.assertRaisesRegex(ValueError, "tt456"):
        self.client.get_movie_details(None, None)

  def test_invalid_title_is_filtered_before_filename_assignment(self):
    rows = {str(i): {"title": title, "year": 2024, "file_metadata": {"filename": "File"}}
            for i, title in enumerate([[], 42, " ", "Valid"])}
    self.assertEqual(list(SiteGenerator._filter_renderable_assets(rows, "movie")), ["3"])
