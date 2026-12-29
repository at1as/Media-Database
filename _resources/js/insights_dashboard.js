// Fixed dashboard. All panels read the same selection, including their drill-downs.
function renderDashboard(rows, stats, ui) {
  const {element: el, button, showTitles, browse, titleLink, format, total} = ui;
  const $ = selector => document.querySelector(selector);
  const d = Insights.review(rows);
  const percent = (n, base) => (100 * n / base).toFixed(1).replace(/\.0$/, '') + '%';
  const byCount = (a, b) => b.count - a.count;
  const colors = ['#778aff', '#48cbb4', '#ffa364', '#ed789f', '#bf90ff', '#8291aa'];
  const duration = seconds => Math.floor(seconds / 3600) + 'h ' + Math.floor(seconds % 3600 / 60) + 'm';

  function open(label, titles, text, cls, back) {
    const b = button(text, () => showTitles(label, titles, back), cls);
    b.setAttribute('aria-label', label + ', ' + total(titles.length));
    return b;
  }

  function describeMetric(control, metric) {
    control.setAttribute('aria-label', control.getAttribute('aria-label') + ', ' + metric);
  }

  function card(id, title, note, available = true) {
    const panel = $('#' + id);
    panel.hidden = !available;
    const heading = el('h2', title);
    panel.replaceChildren(heading);
    if (note) panel.append(el('p', note));
    return panel;
  }

  function all(panel, entries, render) {
    const heading = panel.querySelector('h2'), title = heading.textContent.trim();
    const link = button('View all ›', () => browse(title, entries, render));
    link.setAttribute('aria-label', 'View all ' + title);
    heading.append(link);
  }

  function poster(t, lazy = true) {
    const box = el('span', null, 'poster');
    box.setAttribute('aria-hidden', 'true');
    box.dataset.initial = t.title.slice(0, 1);
    if (t.poster) {
      const img = el('img');
      img.alt = '';
      img.decoding = 'async';
      img.loading = lazy ? 'lazy' : 'eager';
      img.onerror = () => img.remove();
      img.src = t.poster;
      box.append(img);
    }
    return box;
  }

  function hero() {
    const mix = $('#mix'), figures = $('#figures'), montage = $('#montage');
    figures.replaceChildren();
    mix.replaceChildren();
    montage.replaceChildren();
    const covers = rows.filter(t => t.poster).sort((a, b) => b.votes - a.votes).slice(0, 15);
    for (const t of covers) montage.append(poster(t, false));
    montage.hidden = !covers.length;
    for (const [category, label] of Object.entries({movies: 'Movies', series: 'Series', standup: 'Standup', 'live-music': 'Live Music'})) {
      const titles = rows.filter(t => t.category === category);
      if (titles.length) {
        const b = open(label, titles, label);
        b.prepend(el('b', format(titles.length)));
        mix.append(b);
      }
    }
    function metric(name, value, titles, color, path) {
      if (!titles.length) return;
      const b = open(name, titles, null);
      const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      icon.setAttribute('viewBox', '0 0 24 24');
      icon.setAttribute('aria-hidden', 'true');
      const line = document.createElementNS(icon.namespaceURI, 'path');
      line.setAttribute('d', path);
      icon.append(line);
      icon.style.color = color;
      const label = el('span', name);
      label.prepend(icon);
      b.removeAttribute('aria-label');
      b.append(label, el('strong', value));
      figures.append(b);
    }
    const first = d.years[0]?.label, last = d.years.at(-1)?.label;
    metric('Release years', first === last ? first : first + '–' + last, d.dated, 'var(--blue)',
      'M3 5h18v16H3zM3 10h18M8 3v4M16 3v4');
    metric('IMDb average', Insights.average(d.rated)?.toFixed(2) + ' / 10', d.rated, 'var(--amber)',
      'M12 2l3 6.3 7 1-5 5 1.2 7-6.2-3.4-6.2 3.4 1.2-7-5-5 7-1z');
    metric('Standalone runtime', d.seconds < 3600 ? duration(d.seconds) : format(Math.round(d.seconds / 3600)) + ' h',
      d.timed, 'var(--mint)', 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2');
    metric('Series files', format(d.files), d.series, 'var(--purple)',
      'M2 5h20v14H2zM8 22h8M9 2h6');
    metric('Languages', format(d.languages.length), rows.filter(t => t.languages.length), 'var(--pink)',
      'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2a17 17 0 0 0 0 20 17 17 0 0 0 0-20');
  }

  function timeline() {
    const years = d.years, chart = $('#year-chart');
    chart.replaceChildren();
    if (!years.length) return chart.append(el('p', 'No known release years.'));
    const peak = [...years].sort(byCount)[0];
    const first = +years[0].label, last = +years.at(-1).label;
    const lookup = new Map(years.map(e => [+e.label, e]));
    const bars = el('div', null, 'year-bars'), axis = el('div', null, 'year-axis');
    const readout = el('div', null, 'readout');
    const unit = peak.count > 100 ? 5 : 1;
    const tick = unit * Math.ceil(peak.count / (4 * unit));
    for (let i = 0; i <= 4; i++) {
      const line = el('span', format(i * tick));
      line.style.bottom = (25 * i) + '%';
      axis.append(line);
    }
    const show = e => {
      const details = open(e.label, e.titles, total(e.count));
      readout.replaceChildren(el('strong', e.label), details, el('span', e.count === peak.count ? 'Peak year' : ''));
      readout.classList.toggle('peak', e.count === peak.count);
    };
    show(peak);
    const step = [1, 2, 5, 10, 20, 50].find(n => (last - first) / n <= 10);
    const controls = [];
    for (let year = first; year <= last; year++) {
      const e = lookup.get(year);
      const bar = e ? open(String(year), e.titles, null) : el('span');
      if (e) {
        controls.push(bar);
        bar.tabIndex = e === peak ? 0 : -1;
        bar.setAttribute('aria-describedby', 'bar-keys');
        bar.classList.toggle('peak', e.count === peak.count);
        bar.onmouseenter = () => show(e);
        bar.onfocus = () => {
          for (const b of controls) b.tabIndex = b === bar ? 0 : -1;
          show(e);
        };
        bar.title = year + ' · ' + total(e.count);
        const fill = el('i');
        fill.style.height = (25 * e.count / tick) + '%';
        bar.append(fill);
      }
      if (year % step === 0 || first === last) {
        const label = el('small', year);
        if (last - first > 5 * step && year % (2 * step)) label.className = 'minor';
        bar.append(label);
      }
      bars.append(bar);
    }
    bars.onkeydown = event => {
      const index = controls.indexOf(event.target);
      const next = {ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: controls.length - 1}[event.key];
      if (next != null) {
        event.preventDefault();
        controls[next]?.focus();
      }
    };
    chart.onmouseleave = () => { if (!bars.contains(document.activeElement)) show(peak); };
    chart.append(readout, axis, bars);
  }

  function ring() {
    const panel = $('#decades'), box = panel.querySelector('.chart');
    const decades = [...stats.decades].sort(byCount);
    const parts = decades.slice(0, 5);
    if (decades.length > 5) {
      const titles = decades.slice(5).flatMap(e => e.titles);
      parts.push({label: 'Other', count: titles.length, titles});
    }
    const circle = el('div', null, 'ring'), legend = el('div', null, 'legend');
    const lead = parts[0];
    const center = open(lead.label, lead.titles, null);
    center.append(el('strong', percent(lead.count, rows.length)), el('small', lead.label));
    describeMetric(center, percent(lead.count, rows.length));
    circle.append(center);
    const ends = [];
    let angle = 0;
    const stops = parts.map((e, i) => {
      const start = angle;
      angle += 360 * e.count / rows.length;
      ends.push(angle);
      const b = open(e.label, e.titles, e.label);
      b.style.setProperty('--swatch', colors[i]);
      b.append(el('b', format(e.count)));
      b.title = percent(e.count, rows.length);
      legend.append(b);
      return colors[i] + ' ' + start + 'deg ' + angle + 'deg';
    });
    circle.style.background = 'conic-gradient(' + stops.join(',') + ')';
    // Each sector has an equivalent keyboard-accessible button in the key.
    circle.onclick = event => {
      if (event.target !== circle) return;
      const r = circle.getBoundingClientRect();
      const radians = Math.atan2(event.clientX - r.left - r.width / 2, r.top + r.height / 2 - event.clientY);
      const degrees = (radians * 180 / Math.PI + 360) % 360;
      legend.children[ends.findIndex(end => degrees < end)]?.click();
    };
    box.replaceChildren(circle, legend);
    panel.querySelector('h2 button')?.remove();
    if (decades.length > 5) all(panel, decades, (e, back) => ranked(e, back));
  }

  function records() {
    const box = $('#records');
    box.replaceChildren();
    if (rows.length < 2) return;
    function record(label, value, winners) {
      const first = winners[0];
      const b = open(label + ' · ' + value, winners, null);
      const copy = el('span');
      copy.append(el('small', label), el('strong', value), el('span',
        first.title + (winners.length > 1 ? ' + ' + format(winners.length - 1) + ' more' : '')));
      if (first.poster) b.append(poster(first));
      b.append(copy);
      box.append(b);
    }
    const first = d.years[0], most = d.voted[0]?.votes;
    if (d.years.length > 1) record('Earliest release', first.label, first.titles);
    if (most) record('Most IMDb votes', format(most), d.voted.filter(t => t.votes === most));
    const count = Math.max(0, ...d.multilingual.map(t => t.languages.length));
    if (count) record('Most languages', format(count) + ' languages', d.multilingual.filter(t => t.languages.length === count));
  }

  function ranked(e, back, metric = format(e.count)) {
    const b = open(e.label, e.titles, e.label, 'ranked', back);
    b.append(el('b', metric));
    if (metric !== format(e.count)) describeMetric(b, metric);
    return b;
  }

  function ranking(id, title, note, entries, limit = 6, score = false) {
    const panel = card(id, title, note);
    const render = (e, back) => {
      const b = ranked(e, back, score ? '★ ' + e.score.toFixed(2) : format(e.count));
      if (score) b.insertBefore(el('small', total(e.count)), b.lastChild);
      else b.style.setProperty('--size', (100 * e.count / entries[0].count) + '%');
      return b;
    };
    if (!entries.length) panel.append(el('p', 'No qualifying titles in this selection.', 'quiet'));
    if (entries.length > limit) all(panel, entries, render);
    for (const e of entries.slice(0, limit)) panel.append(render(e));
  }

  function matrix(panel, labels, entries, color, totals = false) {
    const grid = el('div', null, 'matrix');
    grid.style.setProperty('--n', labels.length);
    grid.style.setProperty('--heat', color);
    grid.append(el('span'));
    for (const col of labels) grid.append(el('small', col));
    for (const e of entries) {
      const name = open(e.label, e.titles, e.label);
      if (totals) name.append(el('small', format(e.count)));
      grid.append(name);
      for (const cell of e.cells) {
        const text = e.label + ' · ' + cell.label;
        const square = cell.titles.length ? open(text, cell.titles, cell.text) : el('span', '–');
        square.title = text + ' · ' + total(cell.titles.length);
        square.style.setProperty('--intensity', Math.round(cell.fraction * 100) + '%');
        if (cell.fraction > .47) square.className = 'hot';
        grid.append(square);
      }
    }
    panel.append(grid);
  }

  function taste() {
    const genres = $('#genres'), box = genres.querySelector('.chart');
    genres.querySelector('h2 button')?.remove();
    box.replaceChildren();
    const periods = stats.decades.filter(e => e.label !== 'Unknown').slice(-6);
    const entries = stats.genres.slice(0, 8).map(e => ({
      ...e, cells: periods.map(period => {
        const titles = period.titles.filter(t => t.genre.includes(e.label) || (!t.genre.length && e.label === 'Unclassified'));
        const fraction = titles.length / period.count;
        return {label: period.label, titles, fraction, text: Math.round(100 * fraction) + '%'};
      })
    }));
    if (periods.length) matrix(box, periods.map(e => e.label), entries, 'var(--heat-mint)', true);
    else for (const e of entries) box.append(ranked(e));
    all(genres, stats.genres, (e, back) => ranked(e, back));
    ranking('crossovers', 'Genre pairings', 'Titles carrying both tags.', d.crossovers, 8);
    const panel = card('languages', 'Languages', '', d.languages.length);
    if (!d.languages.length) return;
    all(panel, d.languages, (e, back) => ranked(e, back));
    const summary = open('Multiple languages', d.multilingual, null, 'language-summary');
    summary.append(el('strong', format(d.multilingual.length)), el('span',
      d.multilingual.length === 1 ? 'title lists multiple languages' : 'titles list multiple languages'));
    summary.disabled = !d.multilingual.length;
    const grid = el('div', null, 'language-list');
    for (const e of d.languages.slice(0, 10)) grid.append(ranked(e));
    panel.append(summary, grid);
  }

  function histogram(panel, entries, unit) {
    const box = el('div', null, 'histogram');
    const max = Math.max(...entries.map(e => e.count), 1);
    for (const e of entries) {
      const b = open(e.label + ' ' + unit, e.titles, null);
      b.disabled = !e.count;
      const bar = el('i');
      bar.style.height = 100 * e.count / max + '%';
      bar.append(el('b', format(e.count)));
      b.append(bar, el('small', e.label));
      box.append(b);
    }
    panel.append(box);
  }

  function scores() {
    const dist = card('distribution', 'Rating distribution', 'IMDb ratings grouped by whole number.');
    if (d.rated.length) {
      const elite = d.rated.filter(t => t.rating >= 8);
      const summary = open('Rated 8 or higher', elite, null, 'highlight');
      summary.append(el('strong', percent(elite.length, d.rated.length)), el('span', 'rated 8 or higher'));
      describeMetric(summary, percent(elite.length, d.rated.length));
      summary.disabled = !elite.length;
      dist.append(summary);
      histogram(dist, d.ratingBands, 'rating');
    } else dist.append(el('p', 'No ratings recorded.'));
    const popularity = card('popularity', 'Rating vs. popularity', 'Title counts by IMDb score and vote bracket.');
    const cells = [...d.ratingBands].reverse().map(e => {
      const rated = e.titles.filter(t => t.votes);
      const inBand = new Set(rated);
      return {...e, titles: rated, label: e.label, cells: d.voteBands.map(b => {
        const titles = b.titles.filter(t => inBand.has(t));
        return {label: b.label + ' votes', titles, text: format(titles.length)};
      })};
    }).filter(e => e.titles.length);
    const max = Math.max(...cells.flatMap(e => e.cells.map(c => c.titles.length)));
    for (const row of cells) for (const c of row.cells) c.fraction = Math.sqrt(c.titles.length / max);
    if (cells.length) matrix(popularity, d.voteBands.map(e => e.label), cells, 'var(--heat-gold)');
    else popularity.append(el('p', 'No titles with ratings and vote counts.'));
  }

  function shelf(parent, title, note, titles, caption) {
    if (!titles.length) return;
    const head = el('h3', title);
    if (titles.length > 6) head.append(open(title, titles, 'View all ›'));
    const rail = el('div', null, 'rail');
    for (const t of titles.slice(0, 6)) {
      const link = titleLink(t);
      link.className = 'feature';
      link.replaceChildren(poster(t), el('strong', t.title), el('small', caption(t)));
      describeMetric(link, caption(t));
      rail.append(link);
    }
    parent.append(head, el('p', note), rail);
  }

  function people() {
    const cameos = $('#cameos');
    cameos.replaceChildren();
    if (d.selfDirected.length) {
      const b = open('Directors in the cast', d.selfDirected, total(d.selfDirected.length));
      cameos.append('A director also appears in the cast of ', b, '.');
    }
    ranking('billed', 'Familiar faces', 'Appearances in the first five cast credits.', d.billed);
    ranking('directors', 'Prolific directors', 'Titles per director.', d.directors);
    ranking('acclaim', 'Highest-rated directors', 'Mean IMDb rating across at least five rated titles.', d.acclaim, 6, true);
    ranking('duos', 'Cast reunions', 'Co-stars in the first five credits of multiple titles.', d.duos);
    const creators = d.creators.length;
    ranking('contributors', creators ? 'Series creators' : 'In front of the camera',
      creators ? 'Series per credited creator.' : 'Directors credited in their own cast.',
      creators ? d.creators : d.directors.map(e => {
        const titles = e.titles.filter(t => t.stars.includes(e.label));
        return {...e, titles, count: titles.length};
      }).filter(e => e.count).sort(byCount), 5);
  }

  function runtime() {
    const runtimes = card('runtime', 'Runtime distribution', 'Minutes per standalone title. Series are excluded.', d.timed.length);
    if (d.timed.length) {
      const highlight = open('Total standalone runtime', d.timed, null, 'highlight');
      const days = Math.floor(d.seconds / 86400);
      highlight.append(el('strong', days ? format(days) + (days === 1 ? ' day' : ' days') : duration(d.seconds)),
        el('span', (days ? '+ ' + duration(d.seconds % 86400) + ' ' : '') + 'across ' + total(d.timed.length)));
      describeMetric(highlight, duration(d.seconds));
      runtimes.append(highlight);
      histogram(runtimes, d.lengths, 'minutes');
    }
    const longest = card('longest', 'Longest runtimes', 'Standalone titles, ordered by length.', d.timed.length);
    for (const t of d.timed.slice(0, 5)) {
      const link = titleLink(t);
      link.lastChild.textContent = duration(t.seconds);
      describeMetric(link, duration(t.seconds));
      longest.append(link);
    }
    const shows = card('episodes', '', '', d.files);
    shows.replaceChildren();
    shelf(shows, 'The biggest series', 'Saved episode files, including parts and specials. Each series still counts as one title.',
      d.series, t => format(t.episodeFiles) + (t.episodeFiles === 1 ? ' file' : ' files'));
  }

  function technical() {
    const scope = d.single;
    const files = $('#files');
    files.hidden = !scope.some(t => t.width || t.extension || t.codec || t.depth || t.subtitles != null);
    if (files.hidden) return;
    ranking('widths', 'Frame width', 'Pixels across, including cropped video.', d.widths.filter(e => e.count).sort(byCount));
    ranking('codecs', 'Video codecs', 'Saved video stream format.', d.codecs);
    ranking('extensions', 'File types', 'Extensions of the selected editions.', d.extensions);
    const facts = card('technical', 'More file details', 'Standalone titles with saved file metadata. Series files are excluded.');
    const groups = el('div', null, 'facts');
    facts.hidden = !d.depths.length && !d.subtitled.length;
    for (const e of d.depths) groups.append(ranked({...e, label: 'Bit depth · ' + e.label}));
    if (d.subtitled.length) groups.append(ranked({label: 'Tagged subtitle tracks', count: d.subtitled.length, titles: d.subtitled}));
    facts.append(groups);
  }

  hero();
  timeline();
  ring();
  records();
  taste();
  scores();
  const picks = card('picks', '', '', d.high.length || d.rare.length);
  picks.replaceChildren();
  const badge = t => '★ ' + t.rating.toFixed(1) + '  ·  ' + format(t.votes) + ' votes';
  shelf(picks, 'The crowd favorites', 'Highest IMDb ratings with at least 25,000 votes.', d.high, badge);
  shelf(picks, 'Under the radar', 'Highest IMDb ratings with 1,000 to 19,999 votes.', d.rare, badge);
  people();
  runtime();
  technical();
  $('#length').hidden = !d.timed.length && !d.files;
  for (const a of document.querySelectorAll('#jump a')) a.hidden = $(a.hash).hidden;
}
