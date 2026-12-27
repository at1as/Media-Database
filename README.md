# Media Database

Media Database catalogs movies, TV series, stand-up specials, and live concerts stored on your own drives. It scans your media folders, fetches IMDb metadata, and generates a local website where you can search, compare, and browse your collection.

> **[Try the live demo →](https://www.jasonwillems.com/sites/mediadatabase/output/)** — browse a hosted sample catalog with table & tile views, dark mode, and live filters.

## Quick start

You’ll need Python 3.10+, Git, Make, and a web browser. Indexing new titles and refreshing metadata require an internet connection to IMDb.

```bash
git clone https://github.com/at1as/Media-Database.git
cd Media-Database
make config
```

Edit `conf.json` and set each media category’s `location` to your library folder. Set `index_asset` to `false` for categories you don’t want to scan.

```bash
make run COUNT=1
```

This installs the dependencies in the local virtual environment, tries up to one new title per enabled category, and generates the site. Open `_output/index.html` in your browser. On macOS, use `open _output/index.html`.

Run `make run` for a normal indexing run, or `make` to see all available commands.

## Interface

- **Search and filter.** Combine a title search with minimum IMDb rating and vote count, years, genres, languages, cast, and directors or creators. Dropdown counts reflect the current matches.
- **Table and Tiles.** The table opens by default. Sort by a column or choose which columns to display. Tiles load as you scroll, support title, rating, and random sorting, and show a preview on hover. **Surprise Me** picks a title from your current results.
- **Floating filters.** Once the regular filters scroll out of view, **Filters** opens a panel with a match-count preview. Apply your changes to jump to the first match, or cancel to keep your place. The site remembers your view and theme across catalog pages. Dark mode is the default.
- **Title details.** Open a title to see its description, credits, IMDb link, and trailer when available. The detail view shows local media information and series episode lists, including resolution where it has been scanned. Compatible files can play in the browser.
- **Insights.** Open `_output/insights.html` directly or choose Insights in the navigation bar. Explore release years, genres and languages, IMDb ratings, collaborations, runtimes and file formats. Select a chart, count or connection to see its titles. The dashboard uses saved metadata and cached posters. It describes the collection and does not track viewing or acquisition dates.

Select any screenshot to enlarge it.

| Movie table | Movie tiles |
| --- | --- |
| <a href="docs/images/movie-table.jpg"><img src="docs/images/movie-table.jpg" width="390" alt="Movie table filtered by rating, votes, and thriller genre, with descriptions and cast"></a> | <a href="docs/images/movie-tiles.jpg"><img src="docs/images/movie-tiles.jpg" width="390" alt="Filtered movie posters with the Tiles view and Random sort selected"></a> |

| Series filters and tile preview | Floating Filters panel |
| --- | --- |
| <a href="docs/images/series-tile-preview.jpg"><img src="docs/images/series-tile-preview.jpg" width="390" alt="Series poster grid with a tile preview and result counts beside language choices"></a> | <a href="docs/images/floating-filters.jpg"><img src="docs/images/floating-filters.jpg" width="390" alt="Floating Filters panel with sort, minimum rating, minimum votes, and a count of matching series"></a> |

### Title details

<a href="docs/images/movie-details.jpg"><img src="docs/images/movie-details.jpg" width="640" alt="Movie detail view with a poster, description, credits, trailer and IMDb links, and a local player"></a>

## Configuration and output

`make config` copies [`conf.json.template`](conf.json.template) and refuses to overwrite an existing configuration.

| Setting | What it controls |
| --- | --- |
| `assets` | Media folders, saved JSON paths, enabled categories, and scan limits |
| `exclude_files` | Files and directories the indexer skips |
| `include_extensions` | Video file extensions the indexer recognizes |
| `file_override` | IMDb IDs to use when a filename lookup picks the wrong title |
| `pause_time_sec` | Delay between IMDb lookups |
| `imdb_source` | Scraper implementation |

For each category, `max_assets` limits how many filesystem entries the indexer inspects and `max_assets_chunk` limits new lookup attempts in one run. The default saved catalogs are `_data/movie_data.json`, `_data/series_data.json`, `_data/standup_data.json`, and `_data/live_music_data.json`. The generated pages are in `_output/`. Git ignores the local configuration, catalog data, and generated pages.

Set `assets.live_music.location` to a concert directory to show the Live Music tab, and set `index_asset` to `true` to scan it. Use `Artist - Performance (Year)` filenames or map paths relative to that directory to artist names in `assets.live_music.artists`. The live music pages show the file duration measured by MediaInfo.

## Running and maintenance

### How Insights counts titles

Each matching IMDb title ID counts once. Without an ID, the fallback is category, title and release year. The first matching edition supplies the metadata. A series counts once by premiere year. Each genre gets one count per title, so genre totals can overlap. Recurring pairs require two or more titles with the same cast name and director. Credits are names only, so namesakes can be conflated.

Every site build, including `./mediadb/bin/python run.py --dry-run`, regenerates the dashboard. Filters recalculate the charts locally. The release timeline supports Left, Right, Home and End to select a year, then Enter to see titles.

IMDb averages give each rated title equal weight. Director averages require five rated titles. Familiar faces and cast reunions use the first five saved cast credits. Actor–director pairs use the entire saved cast. Runtime totals use saved minutes for standalone titles and measured duration for live music when available. Series runtimes vary in scope and are excluded. Series file counts include parts and specials. Technical charts use standalone titles with known values for each field.

Titles connect through shared cast, director or creator names. A bridge scores one point per pair of **other** titles that would lose every connecting path without it. If removing a title splits its group into two titles on one side and three on the other, its score is 2 × 3 = 6. An alternate path between the sides makes the score zero. Filtering rebuilds the connections within the selection.

### Rebuilding and refreshing

Rebuild the site from the saved catalog without fetching new metadata.

```bash
make dryrun
```

`COUNT` caps new lookup attempts per enabled category, including misses. A lower `max_assets_chunk` still applies. `make run COUNT=0` skips new lookups.

Refresh saved IMDb metadata for one category at a time. Each command checks up to `COUNT` entries and rebuilds the site.

| Command | Default order |
| --- | --- |
| `make refresh-movie COUNT=10` | Oldest first |
| `make refresh-live-music COUNT=10` | Oldest first |
| `make refresh-series COUNT=10` | Missing creators or descriptions first |
| `make refresh-standup COUNT=10` | Missing directors or descriptions first |

Set `assets.live_music.location` in `conf.json` to enable Live Music. Refreshes keep the saved artist and measured runtime, even when the drive is offline or `index_asset` is `false`. You can also use `make refresh TYPE=live_music COUNT=10` or `./mediadb/bin/python run.py --refresh live-music 10`.

Use a fixed cutoff to refresh older records in batches of up to 100.

```bash
make refresh-movie COUNT=100 UPDATED_BEFORE=2026-11-01 PRIORITY=missing
```

Reuse the same cutoff across batches. Only records checked or retrieved strictly before it are eligible. A date without a time means midnight UTC. `PRIORITY=missing` starts with gaps in metadata. `PRIORITY=oldest` orders by last retrieval or check.

Each cutoff run saves the time and outcome of each attempt, so unchanged, failed, and mismatched lookups don’t hold up future batches. Use a newer cutoff to retry them. Movie and Live Music refreshes use the saved IMDb ID and preserve saved media paths, file details, and fuller metadata. `info_retrieved` advances when improved metadata is saved.

Run the test suite with `make test`. With Node.js installed, it also compares the browser’s Insights calculations against a direct Python implementation on fixtures and a seeded catalog.

Remove a saved record when you want the indexer to look up the title again.

```bash
python3 scripts/remove_entry.py --movie "<movie_title>" "<YYYY>"
python3 scripts/remove_entry.py --series "<series_title>" "<YYYY>"
```

The year is optional. If omitted, the first matching record is removed.

## Library layout

Movies can be individual files or directories containing the video and related assets.

```text
Inception (2010).mp4

Inception (2010)/
|-- Inception (2010).mp4
`-- Inception (2010).srt
```

Series should use a top-level directory named after the show and its start year, with episodes in season subdirectories.

```text
Firefly (2002)/
`-- Firefly Season 1/
    |-- Firefly S01E01.mp4
    |-- Firefly S01E01.srt
    |-- Firefly S01E02 The Train Job.mp4
    `-- Firefly S01E02 The Train Job.srt
```

## Related files

- [`run.py`](run.py) runs indexing, refreshes, and site builds.
- [`src/worker.py`](src/worker.py) handles indexing and catalog persistence.
- [`src/site_generator.py`](src/site_generator.py) renders the static pages.
- [`src/scrapers/imdb_suggest.py`](src/scrapers/imdb_suggest.py) implements the default IMDb lookup.
