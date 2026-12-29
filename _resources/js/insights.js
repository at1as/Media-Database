// Pure catalog queries. All indices refer to the current filtered, deduplicated list.
const Insights = (() => {
  const compare = new Intl.Collator('en', {numeric: true}).compare;
  const rank = (a, b) => b.count - a.count || compare(a.label, b.label);
  const fold = text => text.normalize('NFD').replace(/\p{M}|:/gu, '').toLowerCase();

  function matchingEditions(rows, {category, search = '', from, to, rating, votes, ...facets} = {}) {
    const terms = fold(search).split('||').map(s => s.replace(/\|/g, '').trim()).filter(Boolean);
    const fields = Object.entries(facets).filter(([, names]) => names.length);
    return rows.filter(row => {
      if (category && category !== row.category) return false;
      const start = parseInt(row.year, 10);
      const end = row.category === 'series' ? parseInt(row.year.slice(5), 10) : start;
      if ((from && !(start >= +from)) || (to && !(end <= +to))) return false;
      if ((rating && !(row.rating >= +rating)) || (votes && !(row.votes >= +votes.replace(/,/g, '')))) return false;
      if (terms.length && !terms.some(s => fold(row.title + ' ' + row.artist).includes(s))) return false;
      return fields.every(([k, names]) => names.every(name => row[k].includes(name)));
    });
  }

  function choices(rows, filters, key) {
    const ids = new Map();
    for (const row of matchingEditions(rows, filters)) {
      for (const label of row[key]) {
        if (filters[key].includes(label)) continue;
        if (!ids.has(label)) ids.set(label, new Set());
        ids.get(label).add(JSON.stringify(row.id));
      }
    }
    return Array.from(ids, ([label, titles]) => ({label, count: titles.size})).sort(rank);
  }

  function select(rows, filters) {
    const seen = new Set();
    return matchingEditions(rows, filters).filter(row => {
      const id = JSON.stringify(row.id);
      if (seen.has(id)) return false;
      seen.add(id);
      return true;
    }).sort((a, b) => compare(a.title, b.title) || compare(a.year, b.year));
  }

  function add(map, key, item) {
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(item);
  }

  function analyze(rows) {
    const genres = new Map(), decades = new Map(), directors = new Map(), people = new Map();
    rows.forEach((row, i) => {
      for (const g of row.genre.length ? row.genre : ['Unclassified']) add(genres, g, row);
      add(decades, /^\d{4}/.test(row.year) ? row.year.slice(0, 3) + '0s' : 'Unknown', row);
      for (const d of row.director) add(directors, d, row);
      for (const name of new Set([...row.stars, ...row.director, ...row.creator])) add(people, name, i);
    });
    const pairs = [];
    for (const [director, films] of directors) {
      if (films.length < 2) continue;
      const actors = new Map();
      for (const film of films) {
        for (const actor of film.stars) if (actor !== director) add(actors, actor, film);
      }
      for (const [actor, titles] of actors) {
        if (titles.length > 1) pairs.push({actor, director, label: actor + ' × ' + director, titles, count: titles.length});
      }
    }
    const groups = map => Array.from(map, ([label, titles]) => ({label, titles, count: titles.length}));
    return {
      genres: groups(genres).sort(rank), pairs: pairs.sort(rank),
      decades: groups(decades).sort((a, b) => compare(a.label, b.label)),
      bridges: bridges(rows, people).sort(rank)
    };
  }

  // Bipartite title/credit graph. A shared name needs one node, not a clique of titles.
  function bridges(rows, people) {
    const n = rows.length, edges = rows.map(() => []), names = [];
    for (const [name, titles] of people) {
      if (titles.length < 2) continue;
      const person = edges.length;
      names[person] = name;
      edges.push(titles);
      for (const t of titles) edges[t].push(person);
    }

    // Iterative low-link DFS. A child with low >= discovery cannot reach above
    // its parent. Count only title nodes in each split, including the remainder.
    const zeros = () => new Int32Array(edges.length);
    const order = zeros(), low = zeros(), next = zeros(), size = zeros(), split = zeros();
    const scores = new Float64Array(n), results = [];
    let clock = 0;
    for (let root = 0; root < n; root++) {
      if (order[root]) continue;
      const stack = [root], component = [];
      while (stack.length) {
        const v = stack[stack.length - 1];
        if (!order[v]) {
          order[v] = low[v] = ++clock;
          if (v < n) { size[v] = 1; component.push(v); }
        }
        if (next[v] < edges[v].length) {
          const w = edges[v][next[v]++];
          if (!order[w]) stack.push(w);
          else if (w !== stack[stack.length - 2]) low[v] = Math.min(low[v], order[w]);
          continue;
        }
        stack.pop();
        if (!stack.length) break;
        const parent = stack[stack.length - 1];
        size[parent] += size[v];
        low[parent] = Math.min(low[parent], low[v]);
        if (parent < n && low[v] >= order[parent]) {
          scores[parent] += split[parent] * size[v];
          split[parent] += size[v];
        }
      }
      for (const t of component) {
        const count = scores[t] + split[t] * (component.length - 1 - split[t]);
        if (count) results.push({label: rows[t].title, title: rows[t], count, groups: () => explain(t)});
      }
    }
    return results;

    // Materialize the actual sides only when the reader opens a bridge.
    function explain(t) {
      const seen = new Set([t]), groups = [];
      for (const start of edges[t]) {
        if (seen.has(start)) continue;
        const titles = [], via = [], queue = new Set([start]);
        for (const v of queue) {
          seen.add(v);
          if (v < n) titles.push(rows[v]);
          else if (edges[v].includes(t)) via.push(names[v]);
          for (const w of edges[v]) if (!seen.has(w)) queue.add(w);
        }
        groups.push({titles, via});
      }
      return groups.sort((a, b) => a.titles.length - b.titles.length);
    }
  }

  // Each aggregate carries the actual matching rows for the title browser.
  function group(rows, labels) {
    const groups = new Map();
    for (const row of rows) {
      for (const label of labels(row)) if (label) add(groups, label, row);
    }
    return Array.from(groups, ([label, titles]) => ({label, titles, count: titles.length})).sort(rank);
  }

  function pairsOf(names) {
    const labels = [], sorted = [...names].sort(compare);
    sorted.forEach((name, i) => {
      for (const other of sorted.slice(i + 1)) labels.push(name + ' + ' + other);
    });
    return labels;
  }

  function bands(rows, value, starts, labels) {
    return starts.map((min, i) => {
      const titles = rows.filter(t => value(t) != null && value(t) >= min && value(t) < (starts[i + 1] ?? Infinity));
      return {label: labels[i], titles, count: titles.length};
    });
  }

  function review(rows) {
    const single = rows.filter(t => t.category !== 'series');
    const series = rows.filter(t => t.episodeFiles > 0).sort((a, b) => b.episodeFiles - a.episodeFiles);
    const timed = single.filter(t => t.seconds > 0).sort((a, b) => b.seconds - a.seconds);
    const dated = rows.filter(t => /^(18|19|20|21)\d\d/.test(t.year));
    const years = group(dated, t => [t.year.slice(0, 4)]).sort((a, b) => +a.label - +b.label);
    const rated = rows.filter(t => t.rating != null)
      .sort((a, b) => b.rating - a.rating || b.votes - a.votes || compare(a.title, b.title));
    const voted = rows.filter(t => t.votes > 0).sort((a, b) => b.votes - a.votes);
    const languages = group(rows, t => t.languages);
    const recurring = labels => group(rows, labels).filter(e => e.count > 1);
    const billing = t => t.stars.slice(0, 5);
    const ratingBands = bands(rated, t => t.rating, [0,4,5,6,7,8,9], ['<4','4s','5s','6s','7s','8s','9+']);
    const voteBands = bands(voted, t => t.votes, [0,1000,10000,100000,1000000],
      ['<1k','1k–10k','10k–100k','100k–1m','1m+']);
    const lengths = bands(timed, t => t.seconds / 60, [0,60,90,105,120,150,180],
      ['<60','60–89','90–104','105–119','120–149','150–179','180+']);
    const directors = group(rows, t => t.director);
    const acclaim = directors.map(e => {
      const titles = e.titles.filter(t => t.rating != null);
      return {label: e.label, titles, count: titles.length, score: average(titles)};
    }).filter(e => e.count >= 5).sort((a, b) => b.score - a.score || rank(a, b));
    return {
      single, series, timed, dated, years, rated, voted, languages, directors, acclaim,
      lengths, ratingBands, voteBands,
      seconds: timed.reduce((sum, t) => sum + t.seconds, 0),
      files: series.reduce((sum, t) => sum + t.episodeFiles, 0),
      high: rated.filter(t => t.votes >= 25000),
      rare: rated.filter(t => t.votes >= 1000 && t.votes < 20000),
      billed: group(rows, billing), duos: recurring(t => pairsOf(billing(t))),
      creators: group(rows.filter(t => t.category === 'series'), t => t.creator),
      selfDirected: rows.filter(t => t.director.some(d => t.stars.includes(d))),
      crossovers: group(rows, t => pairsOf(t.genre)),
      multilingual: rows.filter(t => t.languages.length > 1),
      widths: bands(single, t => t.width, [0, 1280, 1920, 3840], ['<1,280', '1,280–1,919', '1,920–3,839', '3,840+']),
      codecs: group(single, t => [t.codec]), extensions: group(single, t => [t.extension]),
      depths: group(single, t => [t.depth]),
      subtitled: single.filter(t => t.subtitles),
    };
  }

  function average(titles) {
    return titles.length ? titles.reduce((sum, t) => sum + t.rating, 0) / titles.length : null;
  }

  return {select, choices, analyze, review, average, fold};
})();
if (typeof module !== 'undefined') module.exports = Insights;
