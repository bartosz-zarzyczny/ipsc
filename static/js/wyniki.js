// Strona z wynikami: lista rankingów i zawodów, tabele, wykres porównawczy, eksport.
(function () {
  const $ = selector => document.querySelector(selector);
  const ALL = '*';
  const MAX_SERIES = 3;
  const LANGUAGES = ['pl', 'en', 'de', 'cz', 'fr'];

  let texts = {};
  let state = null;       // otwarty ranking albo zawody; null = strona startowa
  let homeTab = 'rankings';
  let request = 0;        // odpowiedzi na nieaktualne żądania są pomijane

  const esc = value => String(value ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  // Kolor trafia do atrybutu style — przyjmujemy wyłącznie #RRGGBB
  const safeColor = color => (/^#[0-9a-fA-F]{6}$/.test(color) ? color : '');

  const shorten = (text, max) => (text.length > max ? `${text.slice(0, Math.max(1, max - 1)).trimEnd()}…` : text);

  function t(key, values = {}) {
    let text = key.split('.').reduce((node, part) => node?.[part], texts) || key;
    for (const [name, value] of Object.entries(values)) text = text.replace(`{${name}}`, value);
    return text;
  }

  async function getJson(url) {
    const response = await fetch(url);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || response.statusText);
    return body;
  }

  function showError(error) {
    $('#error').textContent = `${t('messages.error')}: ${error.message || error}`;
    $('#error').hidden = false;
  }

  function cookie(name) {
    return document.cookie.split('; ').find(row => row.startsWith(`${name}=`))?.split('=')[1];
  }

  async function setLanguage(lang) {
    if (!LANGUAGES.includes(lang)) lang = 'pl';
    texts = await getJson(`/static/i18n/${lang}.json`);
    document.cookie = `language=${lang}; max-age=31536000; path=/`;
    document.documentElement.lang = lang === 'cz' ? 'cs' : lang;
    $('#lang').value = lang;
    document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
    $('#search').placeholder = t('filters.search');
  }

  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
  }

  // ── Strona startowa ──────────────────────────────────────────────────────

  async function showHome() {
    state = null;
    const current = ++request;
    $('#view').hidden = true;
    $('#home').hidden = false;
    document.title = t('header.title');
    document.querySelectorAll('[data-home]').forEach(
      button => button.classList.toggle('on', button.dataset.home === homeTab));
    try {
      const rankings = homeTab === 'rankings';
      const items = await getJson(rankings ? '/api/rankings' : '/api/matches');
      if (current !== request) return;
      $('#home-list').innerHTML = items.map(item => `
        <button type="button" class="card" data-${rankings ? 'ranking' : 'match'}="${Number(item.id)}">
          <span><strong>${esc(item.name)}</strong><span class="muted">${esc(rankings
            ? `${item.match_count} ${t(item.match_count === 1 ? 'lists.match' : 'lists.matchPlural')}`
            : `${item.date || '–'} · ${t('lists.levelLabel')} L${item.level}`)}</span></span>
          <span class="muted">→</span>
        </button>`).join('')
        || `<p class="hint">${esc(t(rankings ? 'app.noRankings' : 'app.noMatches'))}</p>`;
    } catch (error) {
      showError(error);
    }
  }

  // ── Otwieranie widoku ────────────────────────────────────────────────────

  async function open(type, id, params = new URLSearchParams()) {
    const current = ++request;
    $('#error').hidden = true;
    try {
      const data = await getJson(`/api/${type === 'ranking' ? 'rankings' : 'matches'}/${id}`);
      const next = {
        type, id, data,
        category: params.get('cat') || '',
        search: params.get('search') || '',
        mode: params.get('view') === 'stages' ? 'stages' : 'results',
        stage: 0, sort: null, selected: Array(MAX_SERIES).fill(null), open: new Set(), rows: []
      };
      if (type === 'ranking') {
        next.all = (await getJson(`/api/rankings/${id}/standings`)).standings;
      } else {
        next.all = data.competitors;
      }
      if (current !== request) return;

      const counts = {};
      next.all.forEach(c => { counts[c.division] = (counts[c.division] || 0) + 1; });
      next.divisions = Object.keys(counts).sort((a, b) => counts[b] - counts[a] || a.localeCompare(b));
      const wanted = (params.get('div') || '').split(',').filter(Boolean);
      const known = wanted.filter(d => next.divisions.includes(d));
      next.division = known.length ? known : (wanted[0] === ALL ? [] : next.divisions.slice(0, 1));
      next.categories = [...new Set(next.all.flatMap(c => c.categories || [c.category]).filter(Boolean))].sort();
      next.colors = type === 'ranking'
        ? Object.assign({}, ...data.matches.map(m => m.division_colors || {}))
        : data.division_colors || {};

      state = next;
      $('#home').hidden = true;
      $('#view').hidden = false;
      $('#search').value = state.search;
      await refresh();
      window.scrollTo(0, 0);
    } catch (error) {
      showError(error);
      showHome();
    }
  }

  async function refresh() {
    const view = state;
    const current = ++request;
    if (view.type === 'ranking') {
      const params = new URLSearchParams();
      view.division.forEach(d => params.append('div', d));
      if (view.category) params.set('category', view.category);
      try {
        const body = await getJson(`/api/rankings/${view.id}/standings?${params}`);
        if (current !== request || view !== state) return;
        view.rows = body.standings;
      } catch (error) {
        showError(error);
        return;
      }
    } else {
      view.rows = matchRows();
    }
    render();
    writeUrl();
  }

  function writeUrl() {
    const params = new URLSearchParams();
    params.set(state.type, state.id);
    params.set('div', state.division.length ? state.division.join(',') : ALL);
    if (state.category) params.set('cat', state.category);
    if (state.search) params.set('search', state.search);
    if (state.mode === 'stages') params.set('view', 'stages');
    const url = `${location.pathname}?${params}`;
    const sameView = new URLSearchParams(location.search).get(state.type) === String(state.id);
    history[sameView ? 'replaceState' : 'pushState']({}, '', url);
  }

  // ── Wyliczenia ───────────────────────────────────────────────────────────

  const single = () => state.division.length === 1;
  const inFilter = c => (!state.division.length || state.division.includes(c.division))
    && (!state.category || c.category === state.category);

  // Zawodnicy zawodów w bieżącym filtrze, z miejscem i procentem względem lidera
  function matchRows() {
    const points = c => (state.division.length
      ? c.total_points_in_division || c.total_points
      : c.total_points_overall ?? c.total_points);
    const rows = state.data.competitors.filter(inFilter);
    const active = rows.filter(c => !c.is_disq).sort((a, b) => points(b) - points(a));
    const best = active.length ? points(active[0]) : 0;
    return [...active, ...rows.filter(c => c.is_disq)].map((c, i) => ({
      ...c,
      key: String(c.comp_id),
      place: c.is_disq ? null : i + 1,
      shownPoints: points(c),
      shownPct: c.is_disq || !best ? 0 : points(c) / best * 100
    }));
  }

  // % na torze: względem najlepszego HF w dywizji (i kategorii, gdy wybrana)
  function stagePct(competitor, index) {
    const score = competitor.stage_scores[index];
    if (!score || score.disq) return null;
    const best = state.category
      ? Math.max(0, ...state.data.competitors
        .filter(c => c.category === state.category && c.division === competitor.division)
        .map(c => (c.stage_scores[index] && !c.stage_scores[index].disq ? c.stage_scores[index].hf : 0)))
      : state.data.stages[index].max_hf_by_div?.[competitor.division] || 0;
    return best > 0 ? score.hf / best * 100 : null;
  }

  // Które starty wchodzą do sumy (tak jak _sum_best w ranking.py)
  function countedResults(row) {
    const top = state.data.top_matches_count || 0;
    const valid = row.match_results.filter(r => !r.is_disq)
      .sort((a, b) => b.multiplied_pct - a.multiplied_pct);
    return new Set(top > 0 ? valid.slice(0, top) : valid);
  }

  const rowKey = row => (state.type === 'ranking' ? `${row.name}|${row.division}` : row.key);

  function visibleRows() {
    const needle = state.search.trim().toLowerCase();
    let rows = state.rows.filter(r => !needle || r.name.toLowerCase().includes(needle));
    if (state.sort) {
      const { read, dir } = state.sort;
      rows = [...rows].sort((a, b) => {
        const x = read(a), y = read(b);
        if (x === null || y === null) return (x === null) - (y === null);
        return (typeof x === 'string' ? x.localeCompare(y) : x - y) * dir;
      });
    }
    return rows;
  }

  // ── Kolumny tabeli ───────────────────────────────────────────────────────
  // {head, cls, read (sortowanie), cell (HTML), cellClass}

  function nameCell(row) {
    const slot = state.selected.findIndex(s => s && s.key === rowKey(row));
    const dot = slot >= 0 ? `<span class="dot" style="background:var(--s${slot + 1})"></span>` : '';
    const female = row.female ? ' <span title="Lady">♀</span>' : '';
    const badge = row.category ? `<span class="badge">${esc(row.category)}</span>` : '';
    return `${dot}${esc(row.name)}${female}${badge}`;
  }

  const meter = pct => `<span class="meter"><i style="width:${Math.min(100, pct)}%"></i></span>${pct.toFixed(1)}%`;

  function columns() {
    const nameColumn = { head: t('table.competitor'), cls: 'name', read: r => r.name, cell: nameCell };
    const divisionColumn = { head: t('table.division'), cls: 'text', read: r => r.division, cell: r => esc(r.division) };

    if (state.type === 'ranking') {
      const best = state.data.matches.map(m => Math.max(0, ...state.rows.flatMap(row => row.match_results
        .filter(r => r.match_id === m.match.id && !r.is_disq).map(r => r.multiplied_pct))));
      return [
        { head: '#', cls: 'pos', read: r => (single() ? r.division_rank : r.rank), cell: r => (single() ? r.division_rank : r.rank) },
        nameColumn,
        ...(single() ? [] : [divisionColumn]),
        ...state.data.matches.map((m, i) => {
          const find = row => row.match_results.find(r => r.match_id === m.match.id);
          return {
            head: m.match.name,
            title: m.match.name,
            cls: 'match',
            read: row => { const r = find(row); return r && !r.is_disq ? r.multiplied_pct : null; },
            cell: row => {
              const r = find(row);
              if (!r) return '–';
              return r.is_disq ? esc(t('results.dsq')) : r.multiplied_pct.toFixed(1);
            },
            cellClass: row => {
              const r = find(row);
              if (!r || r.is_disq) return '';
              if (!countedResults(row).has(r)) return 'out';
              return single() && r.multiplied_pct === best[i] ? 'best' : '';
            }
          };
        }),
        { head: t('results.total'), cls: 'sum', read: r => r.total_pct, cell: r => r.total_pct.toFixed(1) }
      ];
    }

    const position = {
      head: '#', cls: 'pos', read: r => r.place,
      cell: r => (r.is_disq ? esc(t('results.dsq')) : r.place)
    };

    if (state.mode === 'stages') {
      const score = r => r.stage_scores[state.stage];
      const of = (head, field, format = v => v) => ({
        head,
        read: r => (score(r) && !score(r).disq ? score(r)[field] : null),
        cell: r => (score(r) && !score(r).disq ? format(score(r)[field]) : '–')
      });
      return [
        { ...position, cell: (r, i) => (r.is_disq || !score(r) || score(r).disq ? '–' : i + 1) },
        nameColumn,
        ...(single() ? [] : [divisionColumn]),
        of('A', 'A'), of('B', 'B'), of('C', 'C'), of('D', 'D'),
        of(t('table.misses'), 'M'), of(t('table.noShoot'), 'NS'), of(t('table.procedural'), 'PE'),
        of(t('table.points'), 'pts', v => v.toFixed(2)),
        of(t('table.time'), 'time', v => v.toFixed(2)),
        of('HF', 'hf', v => v.toFixed(4)),
        {
          head: '%', cls: 'sum', read: r => stagePct(r, state.stage),
          cell: r => { const p = stagePct(r, state.stage); return p === null ? '–' : p.toFixed(1); }
        }
      ];
    }

    const unless = (read, format) => r => (r.is_disq ? '–' : format(read(r)));
    return [
      position,
      nameColumn,
      ...(single() ? [] : [divisionColumn]),
      { head: t('table.number'), read: r => r.comp_id, cell: r => esc(r.comp_id) },
      { head: t('table.points'), read: r => (r.is_disq ? null : r.shownPoints), cell: unless(r => r.shownPoints, v => v.toFixed(2)) },
      { head: t('table.time'), read: r => (r.is_disq ? null : r.total_time), cell: unless(r => r.total_time, v => v.toFixed(2)) },
      { head: 'HF', read: r => (r.is_disq ? null : r.overall_hf), cell: unless(r => r.overall_hf, v => v.toFixed(4)) },
      { head: t('table.percentage'), read: r => (r.is_disq ? null : r.shownPct), cell: unless(r => r.shownPct, meter) },
      {
        head: '', cls: 'sum',
        cell: r => `<button type="button" class="expand" data-expand="${esc(r.key)}" aria-expanded="${state.open.has(r.key)}" aria-label="${esc(t('table.expand'))}">${state.open.has(r.key) ? '▾' : '▸'}</button>`
      }
    ];
  }

  function detailRow(row, span) {
    const scores = state.data.stages.map((stage, i) => {
      const s = row.stage_scores[i];
      if (!s || s.disq) {
        return `<tr><td class="text">${esc(stage.name)}</td><td colspan="10">${s ? esc(t('results.dsq')) : '–'}</td></tr>`;
      }
      const pct = stagePct(row, i);
      return `<tr><td class="text">${esc(stage.name)}</td>
        <td>${s.A}</td><td>${s.B}</td><td>${s.C}</td><td>${s.D}</td><td>${s.M}</td><td>${s.NS}</td><td>${s.PE}</td>
        <td>${s.pts.toFixed(2)}</td><td>${s.time.toFixed(2)}</td><td>${s.hf.toFixed(4)}</td>
        <td>${pct === null ? '–' : meter(pct)}</td></tr>`;
    }).join('');
    const heads = ['A', 'B', 'C', 'D', t('table.misses'), t('table.noShoot'), t('table.procedural'),
      t('table.points'), t('table.time'), 'HF', t('table.percentageDivision')];
    return `<tr class="detail"><td colspan="${span}"><div class="scroll"><table>
      <thead><tr><th class="text">${esc(t('table.stage'))}</th>${heads.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead>
      <tbody>${scores}</tbody></table></div></td></tr>`;
  }

  // ── Rysowanie ────────────────────────────────────────────────────────────

  function render() {
    const ranking = state.type === 'ranking';
    const { data } = state;
    const name = ranking ? data.name : data.match.name;
    document.title = `${name} — WinMSS`;
    $('#title').textContent = name;
    if (ranking) {
      const top = data.top_matches_count || 0;
      $('#subtitle').textContent = `${data.matches.length} ${t(data.matches.length === 1 ? 'lists.match' : 'lists.matchPlural')} · `
        + (top > 0 ? t('app.counted', { n: top }) : t('app.allCounted'));
    } else {
      const disq = data.competitors.filter(c => c.is_disq).length;
      $('#subtitle').textContent = [
        data.match.date, `${t('meta.level')} L${data.match.level}`,
        `${data.stages.length} ${t('meta.stageCountSuffix')}`,
        `${data.competitors.length} ${t('meta.competitorCountSuffix')}`,
        disq ? `${disq} ${t('results.dsq')}` : ''
      ].filter(Boolean).join(' · ');
    }

    $('#category').innerHTML = `<option value="">${esc(t('filters.allCategories'))}</option>`
      + state.categories.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    $('#category').value = state.category;
    $('#category').hidden = !state.categories.length;

    $('#divisions').innerHTML = state.divisions.map(division => {
      const color = safeColor(state.colors[division]);
      const dot = color ? `<span class="dot" style="background:${color}"></span>` : '';
      return `<button type="button" data-division="${esc(division)}" class="${state.division.includes(division) ? 'on' : ''}">${dot}${esc(division)}</button>`;
    }).join('')
      + `<button type="button" data-division="${ALL}" class="${state.division.length ? '' : 'on'}">${esc(t('filters.allDivisions'))}</button>`;

    $('#modes').hidden = ranking;
    $('#modes').innerHTML = ranking ? '' : [['results', t('app.results')], ['stages', t('tabs.stages')]]
      .map(([mode, label]) => `<button type="button" data-mode="${mode}" class="${state.mode === mode ? 'on' : ''}">${esc(label)}</button>`)
      .join('');
    const stages = !ranking && state.mode === 'stages';
    $('#stages').hidden = !stages;
    $('#stages').innerHTML = stages ? data.stages.map((stage, i) =>
      `<button type="button" data-stage="${i}" class="${state.stage === i ? 'on' : ''}" title="${esc(stage.name)}">${esc(t('table.stage'))} ${i + 1}</button>`).join('') : '';

    $('#columns').innerHTML = ranking ? data.matches.map(m => `
      <li><button type="button" data-match="${Number(m.match.id)}">${esc(m.match.name)} (${esc(m.match.date || '–')})${m.match.multiplier !== 1 ? ` ×${esc(m.match.multiplier)}` : ''}</button></li>`).join('') : '';

    $('#hint').textContent = t(ranking ? 'app.hintRanking' : 'app.hintMatch', { n: MAX_SERIES });
    renderTable();
    renderChart();
  }

  function renderTable() {
    const cols = columns();
    let rows = visibleRows();
    // W widoku toru domyślna kolejność to wynik na torze
    if (state.mode === 'stages' && state.type === 'match' && !state.sort) {
      const hf = r => (r.stage_scores[state.stage] && !r.stage_scores[state.stage].disq && !r.is_disq
        ? r.stage_scores[state.stage].hf : -1);
      rows = [...rows].sort((a, b) => hf(b) - hf(a));
    }
    const head = cols.map((c, i) => `<th class="${c.cls || ''}" ${c.read ? `data-sort="${i}" tabindex="0"` : ''} title="${esc(c.title || '')}">${c.cls === 'match' ? `<span class="clamp">${esc(c.head)}</span>` : esc(c.head)}${state.sort?.column === i ? (state.sort.dir > 0 ? ' ↑' : ' ↓') : ''}</th>`).join('');
    const body = rows.map((row, i) => {
      const key = rowKey(row);
      const place = state.type === 'ranking' ? (single() ? row.division_rank : row.rank) : row.place;
      const classes = ['pick', place <= 3 && place ? 'top3' : '', row.is_disq ? 'dsq' : '',
        state.selected.some(s => s && s.key === key) ? 'sel' : ''].join(' ');
      const cells = cols.map(c => `<td class="${c.cls || ''} ${c.cellClass ? c.cellClass(row) : ''}">${c.cell(row, i)}</td>`).join('');
      const detail = state.type === 'match' && state.mode === 'results' && state.open.has(key)
        ? detailRow(row, cols.length) : '';
      return `<tr class="${classes}" data-key="${esc(key)}" tabindex="0">${cells}</tr>${detail}`;
    }).join('');
    $('#table').innerHTML = `<thead><tr>${head}</tr></thead><tbody>${body
      || `<tr><td colspan="${cols.length}" class="text">${esc(t('messages.noResults'))}</td></tr>`}</tbody>`;
    state.columns = cols;
  }

  // ── Wykres ───────────────────────────────────────────────────────────────

  function series() {
    return state.selected.map((selected, slot) => {
      if (!selected) return null;
      const row = state.rows.find(r => rowKey(r) === selected.key);
      if (!row) return null;
      let values, hollow = [];
      if (state.type === 'ranking') {
        const counted = countedResults(row);
        const results = state.data.matches.map(m => row.match_results.find(r => r.match_id === m.match.id));
        values = results.map(r => (r && !r.is_disq ? r.multiplied_pct : null));
        hollow = results.map(r => Boolean(r) && !counted.has(r));
      } else {
        values = state.data.stages.map((_, i) => stagePct(row, i));
      }
      return { key: selected.key, name: row.name, color: `var(--s${slot + 1})`, values, hollow };
    }).filter(Boolean);
  }

  function renderChart() {
    const lines = series();
    const values = lines.flatMap(s => s.values).filter(v => v !== null);
    $('#chart-panel').hidden = !lines.length;
    $('#tip').hidden = true;
    if (!lines.length) return;

    $('#legend').innerHTML = lines.map(s =>
      `<button type="button" data-remove="${esc(s.key)}" title="${esc(t('app.remove'))}"><span class="dot" style="background:${s.color}"></span>${esc(s.name)} ✕</button>`).join('');

    const ranking = state.type === 'ranking';
    const labels = (ranking ? state.data.matches.map(m => [m.match.name, m.match.name])
      : state.data.stages.map((s, i) => [`T${i + 1}`, s.name]));
    const svg = $('#chart');
    const width = svg.clientWidth || 600, height = 220;
    // Nazwy zawodów pod osią są dłuższe niż T1, T2 — potrzebują marginesów
    const left = ranking ? 60 : 36, right = ranking ? 60 : 44, topPad = 10, bottom = 24;
    const high = Math.max(100, Math.ceil(Math.max(0, ...values) / 10) * 10);
    let low = values.length ? Math.max(0, Math.floor((Math.min(...values) - 3) / 10) * 10) : 0;
    if (high - low < 20) low = high - 20;
    const step = Math.max(10, Math.ceil((high - low) / 50) * 10);
    const x = i => (labels.length === 1 ? (left + width - right) / 2 : left + i * (width - left - right) / (labels.length - 1));
    const y = v => topPad + (high - v) / (high - low) * (height - topPad - bottom);

    let out = '';
    for (let v = high; v >= low; v -= step) {
      out += `<line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="0" y="${y(v) + 4}">${v}%</text>`;
    }
    const every = Math.ceil(labels.length / Math.max(1, Math.floor((width - left - right) / (ranking ? 70 : 34))));
    const room = Math.min(120, every * (width - left - right) / Math.max(1, labels.length - 1) - 8);
    labels.forEach(([short, full], i) => {
      if (i % every === 0) out += `<text x="${x(i)}" y="${height - 4}" text-anchor="middle"><title>${esc(full)}</title>${esc(shorten(short, Math.floor(room / 6.5)))}</text>`;
    });

    for (const line of lines) {
      // Brak startu albo DSQ przerywa linię
      let path = '', pen = 'M';
      line.values.forEach((v, i) => {
        if (v === null) { pen = 'M'; return; }
        path += `${pen}${x(i)} ${y(v)}`;
        pen = 'L';
      });
      out += `<path d="${path}" fill="none" stroke="${line.color}" stroke-width="2"/>`;
      line.values.forEach((v, i) => {
        if (v !== null) {
          out += `<circle cx="${x(i)}" cy="${y(v)}" r="4.5" fill="${line.hollow[i] ? 'var(--soft)' : line.color}" stroke="${line.color}" stroke-width="2"/>`;
        }
      });
    }

    // Opisy na końcach linii, rozsunięte, żeby się nie nakładały
    const ends = lines.map(line => {
      const last = line.values.reduce((found, v, i) => (v === null ? found : i), -1);
      return last < 0 ? null : { value: line.values[last], y: y(line.values[last]) };
    }).filter(Boolean).sort((a, b) => a.y - b.y);
    ends.forEach((end, i) => {
      if (i && end.y - ends[i - 1].y < 14) end.y = ends[i - 1].y + 14;
      out += `<text x="${width - right + 8}" y="${end.y + 4}">${end.value.toFixed(1)}</text>`;
    });
    out += `<line id="cross" y1="${topPad}" y2="${height - bottom}" stroke="var(--muted)" visibility="hidden"/>`;

    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    svg.setAttribute('height', height);
    svg.setAttribute('aria-label', lines.map(s => s.name).join(', '));
    svg.innerHTML = out;

    const tip = $('#tip');
    svg.onpointermove = svg.onpointerdown = event => {
      const box = svg.getBoundingClientRect();
      const ratio = (event.clientX - box.left - left) / (width - left - right);
      const i = Math.max(0, Math.min(labels.length - 1, Math.round(ratio * (labels.length - 1))));
      const cross = $('#cross');
      cross.setAttribute('x1', x(i));
      cross.setAttribute('x2', x(i));
      cross.setAttribute('visibility', 'visible');
      tip.innerHTML = `<b>${esc(labels[i][1])}</b>` + lines.map(s => `<div><span class="dot" style="background:${s.color}"></span>${esc(s.name)}: <b>${s.values[i] === null ? '–' : `${s.values[i].toFixed(1)}%`}</b>${s.hollow[i] && s.values[i] !== null ? ` (${esc(t('app.notCounted'))})` : ''}</div>`).join('');
      tip.hidden = false;
      const at = x(i) + 24;
      tip.style.left = `${Math.max(4, at + tip.offsetWidth > width ? x(i) - tip.offsetWidth : at)}px`;
      tip.style.top = `${svg.parentElement.offsetHeight - 8}px`;
      tip.style.zIndex = 3;
    };
    svg.onpointerleave = () => {
      tip.hidden = true;
      $('#cross').setAttribute('visibility', 'hidden');
    };
  }

  function toggleSeries(key) {
    const at = state.selected.findIndex(s => s && s.key === key);
    if (at >= 0) {
      state.selected[at] = null;
    } else {
      const free = state.selected.indexOf(null);
      if (free < 0) return;
      state.selected[free] = { key };  // kolor trzyma się zawodnika, nie kolejności
    }
    renderTable();
    renderChart();
  }

  // ── Eksport ──────────────────────────────────────────────────────────────

  // Arkusz traktuje tekst zaczynający się od = + - @ jako formułę
  function csvCell(value) {
    let text = String(value ?? '');
    if (typeof value === 'string' && /^[=+\-@\t\r]/.test(text) && !/^-?\d+(\.\d+)?%?$/.test(text)) text = `'${text}`;
    return `"${text.replace(/"/g, '""')}"`;
  }

  const fileName = extension => `${(state.type === 'ranking' ? state.data.name : state.data.match.name)
    .replace(/[^\p{L}\p{N}\s_-]/gu, '').trim() || 'wyniki'}.${extension}`;

  function exportTable() {
    const head = [t('table.place'), t('table.number'), t('table.competitor'), t('table.division'), t('table.category')];
    const rows = visibleRows();
    if (state.type === 'ranking') {
      return [
        [...head, ...state.data.matches.map(m => m.match.name), t('results.total')],
        ...rows.map(row => [single() ? row.division_rank : row.rank, row.comp_id ?? '', row.name, row.division, row.category,
          ...state.data.matches.map(m => {
            const r = row.match_results.find(x => x.match_id === m.match.id);
            return r ? (r.is_disq ? t('results.dsq') : `${r.multiplied_pct.toFixed(2)}%`) : '';
          }),
          `${row.total_pct.toFixed(2)}%`])
      ];
    }
    return [
      [...head, ...state.data.stages.flatMap(s => [`${s.name} ${t('table.points')}`, `${s.name} ${t('table.time')}`, `${s.name} HF`]),
        t('table.points'), t('table.time'), 'HF', t('table.percentage')],
      ...rows.map(row => [row.is_disq ? t('results.dsq') : row.place, row.comp_id, row.name, row.division, row.category,
        ...state.data.stages.flatMap((_, i) => {
          const s = row.stage_scores[i];
          if (!s) return ['', '', ''];
          return s.disq ? [t('results.dsq'), '', ''] : [s.pts.toFixed(4), s.time.toFixed(2), s.hf.toFixed(4)];
        }),
        ...(row.is_disq ? [t('results.dsq'), '', '', ''] : [row.shownPoints.toFixed(4), row.total_time.toFixed(2),
          row.overall_hf.toFixed(4), `${row.shownPct.toFixed(2)}%`])])
    ];
  }

  function downloadCsv() {
    const csv = exportTable().map(row => row.map(csvCell).join(',')).join('\r\n');
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' }));
    link.download = fileName('csv');
    link.click();
    URL.revokeObjectURL(link.href);
  }

  function downloadPdf() {
    if (!window.html2pdf) return showError(new Error('PDF'));
    const rows = visibleRows();
    const ranking = state.type === 'ranking';
    const cell = 'border:1px solid #ddd;padding:3px;font-size:9px;text-align:center';
    const tables = [...new Set(rows.map(r => r.division))].sort().map(division => {
      const inDivision = rows.filter(r => r.division === division);
      // W dywizji: miejsce i procent liczone w tej dywizji
      const points = r => r.total_points_in_division || r.total_points;
      if (!ranking) inDivision.sort((a, b) => a.is_disq - b.is_disq || points(b) - points(a));
      const best = ranking ? 0 : Math.max(0, ...inDivision.filter(r => !r.is_disq).map(points));
      const head = ['#', t('table.competitor'), t('table.category'), ...(ranking
        ? [...state.data.matches.map(m => shorten(m.match.name, 40)), t('results.total')]
        : [t('table.points'), t('table.time'), 'HF', t('table.percentageDivision')])];
      const body = inDivision.map((r, i) => [
        ...(ranking ? [r.division_rank] : [r.is_disq ? t('results.dsq') : i + 1]),
        r.name, r.category || '-',
        ...(ranking
          ? [...state.data.matches.map(m => {
            const x = r.match_results.find(y => y.match_id === m.match.id);
            return x ? (x.is_disq ? t('results.dsq') : x.multiplied_pct.toFixed(1)) : '-';
          }), r.total_pct.toFixed(1)]
          : r.is_disq ? ['-', '-', '-', '-']
            : [points(r).toFixed(2), r.total_time.toFixed(2), r.overall_hf.toFixed(4), `${(best ? points(r) / best * 100 : 0).toFixed(2)}%`])
      ]);
      return `<h2 style="font-size:13px;margin:12px 0 6px">${esc(division)} (${inDivision.length})</h2>
        <table style="width:100%;border-collapse:collapse">
          <thead><tr>${head.map(h => `<th style="${cell};background:#eee">${esc(h)}</th>`).join('')}</tr></thead>
          <tbody>${body.map(r => `<tr style="page-break-inside:avoid">${r.map((v, i) => `<td style="${cell}${i === 1 ? ';text-align:left' : ''}">${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody>
        </table>`;
    }).join('');
    const element = document.createElement('div');
    element.innerHTML = `<div style="font-family:Arial,sans-serif;color:#222;background:#fff;padding:8px">
      <h1 style="font-size:18px;text-align:center;margin:0">${esc($('#title').textContent)}</h1>
      <p style="font-size:11px;text-align:center;color:#666">${esc($('#subtitle').textContent)}</p>${tables}</div>`;
    window.html2pdf().set({
      margin: 8, filename: fileName('pdf'), image: { type: 'jpeg', quality: 0.98 },
      html2canvas: { scale: 2 }, jsPDF: { orientation: ranking && state.data.matches.length > 6 ? 'landscape' : 'portrait', unit: 'mm', format: 'a4' }
    }).from(element).save();
  }

  async function copyLink() {
    const button = $('#share');
    try {
      await navigator.clipboard.writeText(location.href);
      button.textContent = t('app.copied');
    } catch (error) {
      window.prompt(t('buttons.copyUrl'), location.href);  // strona po http bez schowka
    }
    setTimeout(() => { button.textContent = t('buttons.copyUrl'); }, 1500);
  }

  // ── Zdarzenia ────────────────────────────────────────────────────────────

  function fromUrl() {
    const params = new URLSearchParams(location.search);
    for (const type of ['match', 'ranking']) {
      const id = parseInt(params.get(type), 10);
      if (id > 0) return open(type, id, params);
    }
    return showHome();
  }

  function goHome() {
    history.pushState({}, '', location.pathname);
    showHome();
  }

  function sortBy(column) {
    const dir = state.sort?.column === column ? -state.sort.dir
      : ['#', t('table.competitor'), t('table.division')].includes(state.columns[column].head) ? 1 : -1;
    state.sort = { column, dir, read: state.columns[column].read };
    renderTable();
  }

  function bind() {
    document.addEventListener('click', event => {
      const target = event.target.closest('button, th[data-sort], tr.pick, a#brand');
      if (!target) return;
      const data = target.dataset;
      if (target.id === 'brand') { event.preventDefault(); goHome(); }
      else if (data.home) { homeTab = data.home; showHome(); }
      else if (data.ranking) open('ranking', Number(data.ranking));
      else if (data.match) open('match', Number(data.match));
      else if (target.id === 'back') goHome();
      else if (target.id === 'share') copyLink();
      else if (target.id === 'pdf') downloadPdf();
      else if (target.id === 'csv') downloadCsv();
      else if (target.id === 'theme') {
        const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
        localStorage.setItem('theme', theme);
        setTheme(theme);
      } else if (!state) return;
      else if (data.division) {
        state.division = data.division === ALL ? [] : [data.division];
        state.sort = null;
        state.selected.fill(null);
        refresh();
      } else if (data.mode) { state.mode = data.mode; state.sort = null; render(); writeUrl(); }
      else if (data.stage) { state.stage = Number(data.stage); render(); }
      else if (data.sort) sortBy(Number(data.sort));
      else if (data.expand) {
        if (!state.open.delete(data.expand)) state.open.add(data.expand);
        renderTable();
      } else if (data.remove) toggleSeries(data.remove);
      else if (data.key) toggleSeries(data.key);
    });

    document.addEventListener('keydown', event => {
      if (event.key !== 'Enter' || !state) return;
      if (event.target.matches('tr.pick')) toggleSeries(event.target.dataset.key);
      else if (event.target.matches('th[data-sort]')) sortBy(Number(event.target.dataset.sort));
    });

    $('#search').addEventListener('input', () => {
      if (!state) return;
      state.search = $('#search').value;
      renderTable();
      writeUrl();
    });
    $('#category').addEventListener('change', () => {
      state.category = $('#category').value;
      refresh();
    });
    $('#lang').addEventListener('change', async () => {
      await setLanguage($('#lang').value);
      if (state) render(); else showHome();
    });
    window.addEventListener('popstate', fromUrl);
    window.addEventListener('resize', () => { if (state) renderChart(); });
  }

  setTheme(localStorage.getItem('theme')
    || (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));
  bind();
  setLanguage(cookie('language')).then(fromUrl).catch(showError);
})();
