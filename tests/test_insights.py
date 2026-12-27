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
      pool = [f'Person {i // 24}-{j}' for j in range(20)]
      records[i] = dict(title=f'Title {i:04}', year=rng.randrange(1930, 2027),
                        stars=rng.sample(pool, rng.randrange(4)), director=rng.sample(pool, rng.randrange(3)),
                        creator=rng.sample(pool, rng.randrange(2)), genre=rng.sample(list('ABCDEF'), rng.randrange(4)))
    rows = project({'movies': records})
    expected = reference(rows)
    self.assertTrue(expected['pairs'] and expected['bridges'])
    self.assertEqual(self.query(rows), expected)
