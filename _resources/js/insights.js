// Pure catalog queries. All indices refer to the current filtered, deduplicated list.
const Insights = (() => {
  const compare = new Intl.Collator('en', {numeric: true}).compare;
  const rank = (a, b) => b.count - a.count || compare(a.label, b.label);
  const fold = text => text.normalize('NFD').replace(/\p{M}|:/gu, '').toLowerCase();

  function select(rows, {category, search = '', from, to, rating, votes, ...facets} = {}) {
    const terms = fold(search).split('||').map(s => s.replace(/\|/g, '').trim()).filter(Boolean);
    const fields = Object.entries(facets).filter(([, names]) => names.length);
    const seen = new Set();
    return rows.filter(row => {
      if (category && category !== row.category) return false;
      const start = parseInt(row.year, 10);
      const end = row.category === 'series' ? parseInt(row.year.slice(5), 10) : start;
      if ((from && !(start >= +from)) || (to && !(end <= +to))) return false;
      if ((rating && !(row.rating >= +rating)) || (votes && !(row.votes >= +votes.replace(/,/g, '')))) return false;
      if (terms.length && !terms.some(s => fold(row.title + ' ' + row.artist).includes(s))) return false;
      if (!fields.every(([k, names]) => names.every(name => row[k].includes(name)))) return false;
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

  return {select, analyze, fold};
})();
if (typeof module !== 'undefined') module.exports = Insights;
