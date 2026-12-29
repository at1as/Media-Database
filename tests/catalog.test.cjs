const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const Insights = require('../_resources/js/insights.js');

function filters(fields) {
  const events = {addEventListener() {}};
  const context = {window: events, document: {...events, documentElement: {lang: "en"}, getElementById: id => fields[id]}};
  vm.runInNewContext(fs.readFileSync(require.resolve('../_resources/js/common.js'), 'utf8'), context);
  return context;
}

function series(year, votes = '2,000') {
  const cells = [{}, {innerHTML: '7'}, {textContent: votes},
    {children: [{textContent: 'Room ¾'}]}, {textContent: year}];
  return {cells, querySelector: () => cells[4]};
}

test('series vote thresholds distinguish unknown, zero and comma-formatted counts', () => {
  const rows = [' ', 'None', 'NaN', '1234x', '0', '1,000'].map(v => series('2024', v));
  const threshold = {value: '1,000'};
  const {match_series_rows} = filters({'vote-search': threshold});
  assert.deepEqual(match_series_rows(rows), rows.slice(-1));
  threshold.value = '0';
  assert.deepEqual(match_series_rows(rows), rows.slice(-2));
  threshold.value = '';
  assert.deepEqual(match_series_rows(rows), rows);
});

test('series To counts and matches require a known end including same-year runs', () => {
  const rows = ['2017', '2017-', '2017-2017', '2017-2020', '2017-2022'].map(y => series(y));
  const results = {querySelector: () => true, querySelectorAll: () => rows};
  const ui = filters({results, 'year-max-search': {value: '2020'}});
  assert.equal(ui.build_year_option_counts(['2020']).max['2020'], 2);
  assert.deepEqual(ui.match_series_rows(rows), rows.slice(2, 4));
});

test('title search normalizes three quarters', () => {
  const field = {value: '3/4'};
  const ui = filters({'title-search': field});
  assert.equal(ui.match_series_rows([series('2017')]).length, 1);
  field.value = '1/3';
  assert.equal(ui.match_series_rows([series('2017')]).length, 0);
});

test('structured names survive enhanced and native selection intact', () => {
  const items = ['Smith, Jr.', 'Actor (2)'];
  const field = {multiple: true, tomselect: {items}};
  const ui = filters({'cast-search': field});
  const row = series('2024');
  row.cells[6] = {dataset: {performers: JSON.stringify(items)}};
  assert.equal(ui.match_series_rows([row]).length, 1);
  delete field.tomselect;
  field.selectedOptions = items.map(value => ({value}));
  assert.equal(ui.match_series_rows([row]).length, 1);
  field.selectedOptions = [{value: 'Smith'}];
  assert.equal(ui.match_series_rows([row]).length, 0);
});

test('Insights includes alternate editions once per ID for each candidate', () => {
  const rows = [['a', 'A'], ['a', 'B'], ['a', 'B'], ['b', 'B']].map(([id, genre], i) =>
    ({id, title: String(i), year: '2015', genre: [genre], category: 'movies'}));
  const filters = {genre: []};
  assert.deepEqual(Insights.select(rows, filters), [rows[0], rows[3]]);
  assert.deepEqual(Insights.choices(rows, filters, 'genre'),
    [{label: 'B', count: 2}, {label: 'A', count: 1}]);
  filters.genre.push('B');
  assert.deepEqual(Insights.select(rows, filters), [rows[1], rows[3]]);
  assert.deepEqual(Insights.choices(rows, filters, 'genre'), []);
});
