"""Compare the browser queries with a direct title graph and vertex removal."""
import itertools
import json
import random
import shutil
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

from src.insights import insight_rows
from src.site_generator import SiteGenerator

ROOT = Path(__file__).resolve().parents[1]
QUERY = """
const {select, analyze} = require('./_resources/js/insights.js');
const [rows, filters] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const titles = select(rows, filters);
const result = analyze(titles);
const names = items => items.map(t => t.title).sort();
const out = {titles: names(titles)};
for (const k of ['genres','decades','pairs'])
  out[k] = Object.fromEntries(result[k].map(e => [e.label, names(e.titles)]));
out.bridges = Object.fromEntries(result.bridges.map(e =>
  [e.label, [e.count, e.groups().map(g => names(g.titles)).sort()]]));
console.log(JSON.stringify(out));
"""

REVIEW = """
const {select, review, average} = require('./_resources/js/insights.js');
const d = review(select(JSON.parse(require('fs').readFileSync(0, 'utf8'))));
const names = items => items.map(t => t.title).sort();
const out = {seconds: d.seconds, files: d.files, mean: average(d.rated)};
for (const k of ['selfDirected','multilingual','high','rare','subtitled','series'])
  out[k] = names(d[k]);
for (const k of ['years','crossovers','duos','billed','creators','languages','widths','codecs'])
  out[k] = Object.fromEntries(d[k].filter(e => e.count).map(e => [e.label, names(e.titles)]));
for (const k of ['lengths','ratingBands','voteBands'])
  out[k] = d[k].map(e => names(e.titles));
out.acclaim = d.acclaim.map(e => [e.label, e.count, e.score]);
console.log(JSON.stringify(out));
"""


def reference(rows):
  # Fixtures have unique display titles after editions have been removed.
  results = {key: defaultdict(list) for key in ('genres', 'decades', 'pairs', 'bridges')}
  results['titles'] = sorted(row['title'] for row in rows)
  credits = {}
  for row in rows:
    title = row['title']
    for genre in set(row['genre']) or {'Unclassified'}:
      results['genres'][genre].append(title)
    results['decades'][str(int(row['year'][:4]) // 10 * 10) + 's'].append(title)
    for actor, director in itertools.product(row['stars'], row['director']):
      if actor != director:
        results['pairs'][actor + ' × ' + director].append(title)
    credits[title] = set(row['stars'] + row['director'] + row['creator'])
  for k in ('genres', 'decades', 'pairs'):
    results[k] = {key: sorted(v) for key, v in results[k].items() if k != 'pairs' or len(v) >= 2}

  edges = {t: set() for t in credits}
  for a, b in itertools.combinations(credits, 2):
    if credits[a] & credits[b]:
      edges[a].add(b)
      edges[b].add(a)
  for missing in edges:
    visited = {missing}
    groups = []
    for neighbor in edges[missing]:
      if neighbor in visited:
        continue
      pending, group = [neighbor], set()
      while pending:
        title = pending.pop()
        if title not in visited:
          visited.add(title)
          group.add(title)
          pending.extend(edges[title] - visited)
      groups.append(sorted(group))
    if len(groups) > 1:
      score = sum(len(a) * len(b) for a, b in itertools.combinations(groups, 2))
      results['bridges'][missing] = [score, sorted(groups)]
  return results


def project(catalogs):
  prepared = {}
  for category, rows in catalogs.items():
    records = {key: dict(row, file_metadata={'filename': key}, directory={'name': key}) for key, row in rows.items()}
    prepared[category] = SiteGenerator._filter_renderable_assets(records, category)
  return list(insight_rows(prepared, SiteGenerator.imdb_title_url))


@unittest.skipUnless(shutil.which('node'), 'Node is needed to exercise the browser queries')
class TestInsights(unittest.TestCase):
  def query(self, rows, **filters):
    return json.loads(subprocess.check_output(['node', '-e', QUERY], cwd=ROOT,
                                              input=json.dumps([rows, filters]), text=True))

  def review(self, rows):
    return json.loads(subprocess.check_output(['node', '-e', REVIEW], cwd=ROOT,
                                              input=json.dumps(rows), text=True))

  def test_dashboard_boundaries_and_missing_data(self):
    movies = {}
    for i, (votes, rating, minutes) in enumerate(zip(
        [999, 1000, 19999, 20000, 25000, 100000, 1000000],
        [3, 4, 5, 6, 7, 8, 10], [59, 60, 90, 105, 120, 150, 180])):
      movies[i] = dict(title=str(i), year=2020, votes=votes, rating=rating, running_time=str(minutes),
                       director='A' if i < 5 else 'B', languages=['French', ' french '],
                       media={'width': 1920, 'format': 'AVC', 'subtitles': ['en']})
    movies[7] = dict(title='Unknown', year=2021, rating='n/a', votes=0,
                     running_time='unknown', director='B', media={'width': 'n/a', 'format': 'Unknown'})
    show = dict(title='Show', year='2011-2021', running_time=999, creator='Lee',
                episodes=[{'part1': {}, 'part2': {}}, {'special': {}}])
    concert = dict(title='Live', year=2022, running_time=100, media={'duration_seconds': 6010})
    rows = project({'movies': movies, 'series': {'show': show}, 'live-music': {'live': concert}})
    self.assertNotIn('part1', json.dumps(rows))
    result = self.review(rows + [rows[0], rows[-2]])
    self.assertEqual(result['files'], 3)
    self.assertEqual(result['series'], ['Show'])
    self.assertEqual(result['years']['2011'], ['Show'])
    self.assertEqual(result['creators'], {'Lee': ['Show']})
    self.assertEqual(result['seconds'], 764 * 60 + 6010)
    self.assertEqual(result['lengths'], [['0'], ['1'], ['2', 'Live'], ['3'], ['4'], ['5'], ['6']])
    self.assertEqual(result['ratingBands'], [[str(i)] for i in range(7)])
    self.assertEqual(result['voteBands'], [['0'], ['1'], ['2', '3', '4'], ['5'], ['6']])
    self.assertEqual(result['rare'], ['1', '2'])
    self.assertEqual(result['high'], ['4', '5', '6'])
    self.assertAlmostEqual(result['mean'], 43 / 7)
    self.assertEqual(result['acclaim'], [['A', 5, 5]])
    self.assertEqual(result['multilingual'], [])
    titles = [str(i) for i in range(7)]
    self.assertEqual(result['widths'], {'1,920–3,839': titles})
    self.assertEqual(result['codecs'], {'AVC': titles})
    self.assertEqual(result['subtitled'], titles)
    self.assertIsNone(self.review([])['mean'])

  def test_editions_names_and_bridge_example(self):
    def film(title, cast, director=None):
      return dict(title=title, year=2001, stars=cast, director=director, genre=['Drama', 'Drama', 'Music'])

    a = dict(film('A', ['Alex', ' ALEX ', 'Unknown'], 'Alex'), url='http://imdb.com/title/tt001/')
    movies = {'a': a, 'b': film('B', 'Alex'), 'c': film('C', ['Jo']), 'd': film('D', ['jo']),
              'x': film('Bridge', ['Alex', 'Jo']), 'z': dict(film('No credits', None), genre=None)}
    rows = project({'movies': movies})
    self.assertEqual(rows[0]['stars'], ['Alex'])
    self.assertEqual(rows[0]['genre'], ['Drama', 'Music'])
    expected = reference(rows)
    self.assertEqual(expected['bridges'], {'Bridge': [4, [['A', 'B'], ['C', 'D']]]})
    movies.update(copy=dict(a, title='Other edition', url='https://www.imdb.com/title/tt001/?ref_=test'),
                  duplicate=movies['b'])
    self.assertEqual(self.query(project({'movies': movies})), expected)
    movies['y'] = film('Alternate route', ['Alex', 'Jo'])
    self.assertEqual(self.query(project({'movies': movies}))['bridges'], {})

  def test_filters_and_series(self):
    series = dict(title='Café: Noir', year='1999-2001', episodes=[{}, {}], creator='Jo',
                  rating=8, votes='1,500', stars=['Jo'], genre=['Drama', 'Crime'])
    rows = project({'series': {'show': series}})
    self.assertEqual(rows[0]['href'], './series/Caf%C3%A9%20Noir(1999).html')
    self.assertEqual(self.query(rows, search='missing || cafe noir', genre=['Drama','Crime'],
                                to='2001', rating='8', votes='1,500'), reference(rows))
    for filters in ({'to': '2000'}, {'from': '2000'}, {'genre': ['Drama', 'Comedy']}, {'category': 'movies'}):
      self.assertEqual(self.query(rows, **filters), reference([]))
    self.assertEqual(self.query([]), reference([]))

  def test_ties_and_identical_names(self):
    records = {
      i: dict(title=f'Feature {i}', year=2024, stars=['Zoe', 'Sam', 'Lee'], director=['Lee'],
              url=f'https://www.imdb.com/title/tt{i:07}/')
      for i in range(2)
    }
    rows = project({'movies': records})
    result = self.query(rows)
    self.assertEqual(list(result['pairs']), ['Sam × Lee', 'Zoe × Lee'])
    self.assertEqual(result, reference(rows))
    # Distinct IDs stay separate even when the displayed titles coincide.
    records[1]['title'] = records[0]['title']
    rows = project({'movies': records})
    self.assertNotEqual(rows[0]['href'], rows[1]['href'])
    self.assertEqual(len(self.query(rows)['titles']), 2)

  def test_seeded_catalog(self):
    rng = random.Random(748)
    records = {}
    for i in range(2400):
      # Islands with recurring teams and sparse cross-team credits.
      pool = [f'Person {i // 24}-{j:02}' for j in range(20)]
      records[i] = dict(title=f'Title {i:04}', year=rng.randrange(1930, 2027),
                        stars=rng.sample(pool, rng.randrange(7)), director=rng.sample(pool, rng.randrange(3)),
                        creator=rng.sample(pool, rng.randrange(2)), genre=rng.sample(list('ABCDEF'), rng.randrange(4)))
    for record in records.values():
      record.update(languages=rng.sample(['English', 'French', 'German'], rng.randrange(4)),
                    running_time=rng.randrange(30, 250), rating=rng.randrange(10, 101) / 10,
                    votes=rng.randrange(1, 100000))
    rows = project({'movies': records})
    expected = reference(rows)
    self.assertTrue(expected['pairs'] and expected['bridges'])
    self.assertEqual(self.query(rows), expected)
    result = self.review(rows)
    self.assertEqual(result['seconds'], sum(r['running_time'] * 60 for r in records.values()))
    self.assertAlmostEqual(result['mean'], sum(r['rating'] for r in records.values()) / len(records))
    for key, field in [('crossovers', 'genre'), ('duos', 'stars'), ('languages', 'languages'), ('billed', 'stars')]:
      groups = defaultdict(list)
      for r in records.values():
        names = r[field][:5] if field == 'stars' else r[field]
        if key in ('crossovers', 'duos'):
          names = [' + '.join(pair) for pair in itertools.combinations(sorted(names), 2)]
        for name in names:
          groups[name].append(r['title'])
      self.assertEqual(result[key], {k: v for k, v in groups.items() if key != 'duos' or len(v) > 1})
    self.assertEqual(result['selfDirected'], [r['title'] for r in records.values() if set(r['director']) & set(r['stars'])])
