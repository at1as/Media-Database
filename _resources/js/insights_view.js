(() => {
  const $ = selector => document.querySelector(selector);
  const rows = JSON.parse($('#catalog').textContent);
  const dialog = $('dialog'), content = $('#content');
  const kinds = {movies: 'Movie', series: 'Series', standup: 'Standup', 'live-music': 'Live Music'};
  const facets = {genre: 'Genres', languages: 'Languages', stars: 'Cast', director: 'Directors', creator: 'Creators'};
  const numeric = {rating: '#rating-search', votes: '#vote-search', from: '#year-min-search', to: '#year-max-search'};
  const filters = {};
  const format = n => n.toLocaleString('en-US');
  const total = n => format(n) + (n === 1 ? ' title' : ' titles');
  let selected, timer;

  function element(tag, text, cls) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }

  function button(text, onClick, cls) {
    const el = element('button', text, cls);
    el.onclick = onClick;
    return el;
  }

  function openPanel(title, back) {
    $('#dialog-title').textContent = title;
    $('#back').hidden = !back;
    $('#back').onclick = back || null;
    content.replaceChildren();
    if (!dialog.open) dialog.showModal();
    $('#close').focus();
    content.scrollTop = 0;
  }

  $('#close').onclick = () => dialog.close();
  $('#example').onclick = $('#guide').onclick = () => {
    openPanel('How it works');
    content.append($('#method').content.cloneNode(true));
  };

  // Large lists stay navigable without creating thousands of controls at once.
  function list(parent, items, render) {
    const box = element('div'), more = button('Show more', append, 'more');
    let index = 0;
    function append() {
      const start = index, end = Math.min(start + 60, items.length);
      for (; index < end; index++) box.append(render(items[index]));
      more.hidden = index === items.length;
      if (start) (box.children[start].querySelector('button') || box.children[start]).focus();
    }
    append();
    parent.append(box, more);
  }

  function browse(title, entries, render) {
    const search = element('input'), matches = element('div');
    search.type = 'search';
    search.placeholder = 'Search ' + title.toLowerCase();
    search.setAttribute('aria-label', search.placeholder);
    function update() {
      const query = Insights.fold(search.value);
      const items = query ? entries.filter(e => Insights.fold(e.label).includes(query)) : entries;
      matches.replaceChildren();
      if (!items.length) matches.append(element('p', 'No matches.'));
      list(matches, items, item => render(item, show));
    }
    function show() {
      openPanel(title);
      content.append(search, matches);
      search.focus();
    }
    search.oninput = update;
    show();
    update();
  }

  function titleLink(row) {
    const link = element('a', null, 'title-link');
    link.href = row.href + '?dark=' + Number(document.documentElement.classList.contains('dark-theme'));
    link.target = '_blank';
    link.rel = 'noopener';
    link.append(element('strong', row.title), element('span', kinds[row.category] + ' · ' + row.year + ' ↗'));
    link.setAttribute('aria-label', [row.title, kinds[row.category], row.year, 'opens in a new tab'].join(', '));
    return link;
  }

  function showTitles(label, titles, back) {
    openPanel(label, back);
    content.append(element('p', total(titles.length) + ' in this selection'));
    list(content, titles, row => {
      const link = titleLink(row), facts = [];
      if (row.rating != null) facts.push('IMDb ' + row.rating.toFixed(1));
      if (row.votes) facts.push(format(row.votes) + ' votes');
      if (row.seconds) facts.push(format(Math.round(row.seconds / 60)) + ' min');
      if (row.episodeFiles) facts.push(format(row.episodeFiles) + (row.episodeFiles === 1 ? ' file' : ' files'));
      if (facts.length) {
        link.firstChild.append(element('small', facts.join(' · ')));
        link.setAttribute('aria-label', link.getAttribute('aria-label') + ', ' + facts.join(', '));
      }
      return link;
    });
  }

  function showBridge(entry, back) {
    openPanel('Bridge title', back);
    const groups = entry.groups();
    content.append(titleLink(entry.title), element('p', 'Removing this title disconnects ' +
      format(entry.count) + (entry.count === 1 ? ' pair' : ' pairs') + ' of other titles. Each pair spans two groups below.'));
    for (const group of groups) {
      const names = group.via.slice(0, 2).join(', ') + (group.via.length > 2 ? ' and others' : '');
      const box = element('details'), summary = element('summary', total(group.titles.length) + ' via ' + names);
      box.append(summary);
      list(box, group.titles, row => {
        const link = titleLink(row);
        const shared = group.via.filter(name => row.stars.includes(name) || row.creator.includes(name) || row.director.includes(name));
        if (shared.length) link.firstChild.append(element('small', ' via ' + shared.join(', ')));
        return link;
      });
      box.open = group.titles.length <= 5;
      content.append(box);
    }
  }

  function renderRow(key, entry, back) {
    const row = button(null, () => key === 'bridges' ? showBridge(entry, back) : showTitles(entry.label, entry.titles, back), 'row ' + key);
    const label = element('span', entry.label), count = element('b', format(entry.count));
    if (key === 'pairs') {
      row.append(element('span', entry.actor), element('small', '×'), element('span', entry.director), count);
    } else {
      row.append(label, element('small', entry.title.year), count);
    }
    const unit = key === 'bridges' ? 'disconnected pairs' : 'titles';
    row.setAttribute('aria-label', entry.label + ', ' + format(entry.count) + ' ' + unit);
    return row;
  }

  function panel(key, entries) {
    const section = $('#' + key), chart = section.querySelector('.chart'), heading = section.querySelector('h2');
    heading.querySelector('button')?.remove();
    chart.replaceChildren();
    if (!entries.length) {
      chart.append(element('p', key === 'pairs' ? 'No repeated pairs in this selection.' : 'No bridge titles in this selection.'));
      return;
    }
    const title = heading.textContent.trim();
    const limit = 5;
    if (entries.length > limit) {
      const more = button('View all ›', () => browse(title, entries, (entry, back) => renderRow(key, entry, back)));
      more.setAttribute('aria-label', 'View all ' + title);
      heading.append(more);
    }
    const labels = element('div', null, 'columns ' + key);
    for (const label of key === 'pairs' ? ['Actor', '', 'Director', 'Titles'] : ['Title', 'Year', 'Score']) {
      labels.append(element('span', label));
    }
    chart.append(labels);
    for (const entry of entries.slice(0, limit)) chart.append(renderRow(key, entry));
  }

  function refresh() {
    clearTimeout(timer);
    const active = $('#active');
    active.replaceChildren();
    for (const key in numeric) {
      const input = $(numeric[key]);
      filters[key] = input.value.trim();
      if (filters[key]) active.append(button(input.parentElement.firstChild.textContent + ' ' + filters[key] + ' ×',
        () => { input.value = ''; refresh(); }));
    }
    for (const key in facets) {
      for (const value of filters[key]) active.append(button(facets[key] + ' · ' + value + ' ×', () => {
        filters[key] = filters[key].filter(v => v !== value);
        refresh();
      }));
    }
    filters.search = $('#title-search').value;
    filters.category = $('#scope').value;
    for (const el of document.querySelectorAll('#scopes button')) el.setAttribute('aria-pressed', el.value === filters.category);
    if (filters.category) active.prepend(button($('#scope').selectedOptions[0].textContent + ' ×',
      () => { $('#scope').value = ''; refresh(); }));
    if (filters.search) active.append(button('Search · ' + filters.search + ' ×',
      () => { $('#title-search').value = ''; refresh(); }));
    if (active.childElementCount) {
      active.append(button('Clear all filters', () => {
        for (const key in facets) filters[key] = [];
        for (const el of document.querySelectorAll('main input, #scope')) el.value = '';
        refresh();
        ($('#advanced').hidden ? $('#filters-button') : $('#title-search')).focus();
      }, 'clear'));
    }
    selected = Insights.select(rows, filters);
    $('#total').replaceChildren(element('strong', format(selected.length)), element('span', selected.length === 1 ? 'title' : 'titles'));
    $('#total').setAttribute('aria-label', 'View ' + format(selected.length) + (selected.length === 1 ? ' owned title' : ' owned titles'));
    $('#total').disabled = !selected.length;
    $('#empty').hidden = !!selected.length;
    if (!rows.length) $('#empty').textContent = 'No saved titles in this catalog yet.';
    $('.panels').hidden = !selected.length;
    $('#jump').hidden = !selected.length;
    $('#filters-button').classList.toggle('filtered', !!active.childElementCount);
    if (!selected.length) {
      for (const id of ['#mix', '#figures', '#montage']) $(id).replaceChildren();
    } else {
      const result = Insights.analyze(selected);
      panel('pairs', result.pairs);
      panel('bridges', result.bridges);
      renderDashboard(selected, result, {element, button, showTitles, browse, titleLink, format, total});
    }
    activeChapter();
  }

  function choose(key) {
    const tally = new Map();
    for (const row of selected) {
      for (const name of row[key]) tally.set(name, (tally.get(name) || 0) + 1);
    }
    const choices = Array.from(tally, ([label, count]) => ({label, count}))
      .filter(e => !filters[key].includes(e.label))
      .sort((a, b) => b.count - a.count || a.label.localeCompare(b.label, 'en'));
    browse(facets[key], choices, ({label, count}, back) => {
      const row = element('div', null, 'choice');
      const apply = button(label, () => {
        filters[key].push(label);
        dialog.close();
        refresh();
      }, 'title-link');
      const preview = button(format(count) + ' ›', () => showTitles(label, selected.filter(t => t[key].includes(label)), back));
      preview.setAttribute('aria-label', 'View ' + total(count) + ' for ' + label);
      row.append(apply, preview);
      return row;
    });
  }

  for (const key in facets) {
    filters[key] = [];
    $('#facets').append(button(facets[key] + ' +', () => choose(key)));
  }
  $('#total').onclick = () => showTitles('Owned titles', selected);
  $('#scopes').onclick = event => {
    if (event.target.matches('button')) { $('#scope').value = event.target.value; refresh(); }
  };
  $('#scope').onchange = refresh;
  for (const id of ['#title-search', ...Object.values(numeric)]) {
    $(id).oninput = () => { clearTimeout(timer); timer = setTimeout(refresh, 160); };
  }
  for (const id of ['#filters-button', '#menu']) {
    const toggle = $(id);
    toggle.onclick = () => {
      const open = toggle.getAttribute('aria-expanded') !== 'true';
      toggle.setAttribute('aria-expanded', open);
      if (id === '#filters-button') {
        $('#advanced').hidden = !open;
        if (open) $('#advanced').scrollIntoView({block: 'nearest'});
      }
    };
  }
  const links = [...document.querySelectorAll('#jump a')];
  function activeChapter() {
    const bottom = window.scrollY + innerHeight >= document.documentElement.scrollHeight - 2;
    const current = links.filter(a => !a.hidden && (bottom || $(a.hash).getBoundingClientRect().top <= 110)).pop() || links[0];
    if (current.hasAttribute('aria-current')) return;
    for (const a of links) a.removeAttribute('aria-current');
    current.setAttribute('aria-current', 'location');
    const jump = $('#jump');
    if (jump.scrollWidth > jump.clientWidth) {
      jump.scrollLeft = current.offsetLeft - jump.offsetLeft - (jump.clientWidth - current.offsetWidth) / 2;
    }
  }
  new MutationObserver(() => {
    const dark = Number(document.documentElement.classList.contains('dark-theme'));
    for (const link of document.querySelectorAll('.feature, a.title-link')) link.search = '?dark=' + dark;
  }).observe(document.documentElement, {attributes: true, attributeFilter: ['class']});
  window.addEventListener('scroll', activeChapter, {passive: true});
  refresh();
})();
