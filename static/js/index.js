/* ═══════════════════════════════════════════════════════════════════════════
   MULTILINGUAL SUPPORT - SIMPLE SYSTEM
═══════════════════════════════════════════════════════════════════════════ */
let translations = {};
let currentLanguage = 'pl';

// Load translations from JSON file
async function loadTranslations(lang) {
  try {
    const response = await fetch(`/static/i18n/${lang}.json`);
    if (!response.ok) throw new Error(`Failed to load ${lang}`);
    translations = await response.json();
    currentLanguage = lang;
    
    // Save language to cookie
    document.cookie = `language=${lang}; max-age=31536000; path=/`;
    
    // Update HTML language attribute
    // 'cz' to nasz kod pliku tłumaczeń; standardowy kod języka to 'cs'
    document.documentElement.lang = lang === 'cz' ? 'cs' : lang;
    
    // Update all UI text
    updateUIText();
  } catch (error) {
    console.error('Translation load error:', error);
  }
}

function getTranslation(key) {
  const parts = key.split('.');
  let value = translations;
  for (const part of parts) {
    value = value?.[part];
  }
  return value || key;
}

function updateUIText() {
  document.querySelectorAll('[data-i18n]').forEach(element => {
    const key = element.getAttribute('data-i18n');
    const text = getTranslation(key);
    element.textContent = text;
  });
}

// Helper to get translated UI text
function getTrans(key) {
  return getTranslation(key) || key;
}

// Helper to get translated labels for COLS
function getColLabel(key) {
  const labels = {
    'rank': 'table.place',
    'comp_id': 'table.number',
    'name': 'table.competitor',
    'division': 'table.division',
    'category': 'table.category',
    'total_points': 'table.points',
    'total_time': 'table.time',
    'overall_hf': 'table.hf',
    'pct': 'table.percentage',
  };
  return getTrans(labels[key] || key);
}

function toggleLangPanel() {
  document.getElementById('lang-dropdown').classList.toggle('d-none');
}

function changeLanguage(lang) {
  // Update flag
  const flags = { pl: '🇵🇱', en: '🇬🇧', de: '🇩🇪', cz: '🇨🇿', fr: '🇫🇷' };
  document.getElementById('current-lang-flag').textContent = flags[lang] || '🇵🇱';
  
  // Update active button
  document.querySelectorAll('.lang-option').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.lang === lang);
  });
  
  // Load new translations
  loadTranslations(lang);
  
  // Close dropdown
  document.getElementById('lang-dropdown').classList.add('d-none');
  
  // Reload page to apply language changes completely
  // Small delay to allow cookie to be saved and translations to load
  setTimeout(() => {
    location.reload();
  }, 200);
}

// Initialize on page load
document.addEventListener('DOMContentLoaded', async () => {
  // Set data-i18n attributes for social media section if not already set
  const socialDescPara = document.querySelector('.social-section > p:nth-of-type(1)');
  if (socialDescPara && !socialDescPara.hasAttribute('data-i18n')) {
    socialDescPara.setAttribute('data-i18n', 'header.socialDesc');
  }
  
  const githubPara = document.querySelector('.social-section > p:nth-of-type(2)');
  if (githubPara && !githubPara.hasAttribute('data-i18n')) {
    githubPara.setAttribute('data-i18n', 'header.githubPrefix');
  }

  const savedLang = document.cookie.split('; ')
    .find(row => row.startsWith('language='))
    ?.split('=')[1] || 'pl';
  
  // Update flag for saved language
  const flags = { pl: '🇵🇱', en: '🇬🇧', de: '🇩🇪', cz: '🇨🇿', fr: '🇫🇷' };
  document.getElementById('current-lang-flag').textContent = flags[savedLang] || '🇵🇱';
  
  // Mark active button
  document.querySelectorAll('.lang-option').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.lang === savedLang);
  });
  
  // Load translations
  await loadTranslations(savedLang);
  
  // Load match and ranking lists after translations are loaded
  loadMatchList();
  loadRankingList();
  
  // Check for URL parameters and load if present
  checkURLParameters();
});


/* ═══════════════════════════════════════════════════════════════════════════
   STATE
═══════════════════════════════════════════════════════════════════════════ */
const G = {
  data:              null,
  sort:              { col: 'rank', dir: 'asc' },
  tab:               'overall',
  stageIdx:          0,
  mainTab:           'ranking',
  currentShareData:  null,  // { type: 'match'|'ranking', id: number }
};

/* ═══════════════════════════════════════════════════════════════════════════
   UPLOAD / SECTION VISIBILITY
═══════════════════════════════════════════════════════════════════════════ */
const $upload  = document.getElementById('sec-upload');
const $loading = document.getElementById('sec-loading');
const $results = document.getElementById('sec-results');

function show(which) {
  [$upload, $loading, $results].forEach(el => el.classList.add('d-none'));
  which.classList.remove('d-none');
}

function uploadErr(msg) {
  const el = document.getElementById('upload-err');
  el.textContent = 'Błąd: ' + msg;
  el.classList.remove('d-none');
}

/* ═══════════════════════════════════════════════════════════════════════════
   MAIN TAB SWITCHING (Ranking / Zawody)
═══════════════════════════════════════════════════════════════════════════ */
function switchMainTab(tabName) {
  G.mainTab = tabName;
  G.data = null;
  G.rankingInfo = null;
  G.rankingMatches = [];
  G.stageIdx = 0;
  G.sort = { col: 'rank', dir: 'asc' };
  
  // Resetuj filtry
  const allCheckbox = document.getElementById('f-div-all');
  const fCat = document.getElementById('f-cat');
  if (allCheckbox) {
    allCheckbox.checked = true;
    document.querySelectorAll('#f-div-options .form-check-input').forEach(ch => ch.checked = false);
    updateDivisionFilterLabel();
  }
  if (fCat) fCat.value = '';
  
  // Hide all tabs
  document.getElementById('tab-ranking').classList.add('d-none');
  document.getElementById('tab-matches').classList.add('d-none');
  
  // Show selected tab
  document.getElementById('tab-' + tabName).classList.remove('d-none');
  
  // Update button states
  document.getElementById('tbtn-ranking').classList.toggle('active', tabName === 'ranking');
  document.getElementById('tbtn-matches').classList.toggle('active', tabName === 'matches');
  
  // Załaduj listę zawodów/rankingów
  if (tabName === 'matches') {
    loadMatchList();
  } else if (tabName === 'ranking') {
    loadRankingList();
  }
}

/* ═══════════════════════════════════════════════════════════════════════════
   SAVED MATCHES
═══════════════════════════════════════════════════════════════════════════ */
function loadMatchList() {
  fetch('/api/matches')
    .then(r => r.json())
    .then(matches => {
      const container = document.getElementById('saved-matches');
      const noMatches = document.getElementById('no-matches');
      const list = document.getElementById('match-list');
      if (!matches.length) {
        container.classList.add('d-none');
        noMatches.classList.remove('d-none');
        return;
      }
      noMatches.classList.add('d-none');
      container.classList.remove('d-none');
      list.innerHTML = matches.map(m => `
        <div class="match-item" data-id="${m.id}">
          <div class="match-info">
            <div class="match-title">${esc(m.name)}</div>
            <div class="match-meta-sm">
              <i class="bi bi-calendar3"></i> ${esc(m.date || '–')}
              &nbsp;·&nbsp;${getTrans('lists.levelLabel')} L${m.level}
              &nbsp;·&nbsp;<i class="bi bi-clock"></i> ${esc(m.created_at)}
            </div>
          </div>
        </div>
      `).join('');
      list.querySelectorAll('.match-item').forEach(el => el.onclick = () => loadMatch(Number(el.dataset.id)));
    });
}

function loadMatch(id) {
  show($loading);
  fetch('/api/matches/' + id)
    .then(r => r.json())
    .then(d => { if (d.error) throw new Error(d.error); initResults(d); updateURLState('match', id); })
    .catch(e => { show($upload); uploadErr(e.message); });
}

function loadRankingList() {
  fetch('/api/rankings')
    .then(r => r.json())
    .then(rankings => {
      const container = document.getElementById('saved-rankings');
      const noRankings = document.getElementById('no-rankings');
      const list = document.getElementById('ranking-list');
      if (!rankings.length) {
        container.classList.add('d-none');
        noRankings.classList.remove('d-none');
        return;
      }
      noRankings.classList.add('d-none');
      container.classList.remove('d-none');
      list.innerHTML = rankings.map(r => `
        <div class="match-item" data-id="${r.id}">
          <div class="match-info">
            <div class="match-title">${esc(r.name)}</div>
            <div class="match-meta-sm">
              <i class="bi bi-list-ol"></i> ${r.match_count} ${r.match_count === 1 ? getTrans('lists.match') : getTrans('lists.matchPlural')}
              &nbsp;·&nbsp;<i class="bi bi-clock"></i> ${esc(r.created_at)}
            </div>
          </div>
        </div>
      `).join('');
      list.querySelectorAll('.match-item').forEach(el => el.onclick = () => loadRanking(Number(el.dataset.id)));
    });
}

function loadRanking(id) {
  show($loading);
  fetch('/api/rankings/' + id)
    .then(r => r.json())
    .then(async d => { if (d.error) throw new Error(d.error); await initRankingResults(d); updateURLState('ranking', id); })
    .catch(e => { show($upload); uploadErr(e.message); });
}

function resetUI() {
  G.data = null;
  G.rankingInfo = null;
  document.getElementById('upload-err').classList.add('d-none');
  // clear dynamic division/cat filter options
  const allCheckbox = document.getElementById('f-div-all');
  if (allCheckbox) {
    allCheckbox.checked = true;
  }
  document.getElementById('f-div-options').innerHTML = '';
  const fcat = document.getElementById('f-cat');
  if (fcat) {
    fcat.value = '';
  }
  // Show tab buttons again
  document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('d-none'));
  // Switch back to the appropriate tab based on current mainTab
  switchMainTab(G.mainTab || 'matches');
  show($upload);
  // Clear URL state
  window.history.pushState({}, '', window.location.pathname);
}

/* ═══════════════════════════════════════════════════════════════════════════
   URL SHARING
═══════════════════════════════════════════════════════════════════════════ */
function updateURLState(type, id) {
  const params = new URLSearchParams();
  params.set(type, id);

  const selectedDivs = getSelectedDivisions();
  if (selectedDivs.length) {
    params.set('div', selectedDivs.join(','));
  }

  const fcat = document.getElementById('f-cat');
  if (fcat && fcat.value) {
    params.set('cat', fcat.value);
  }

  const fsearchEl = document.getElementById('f-search');
  if (fsearchEl && fsearchEl.value.trim()) {
    params.set('search', fsearchEl.value.trim());
  }

  window.history.pushState({ type, id }, '', `${window.location.pathname}?${params.toString()}`);
  G.currentShareData = { type, id };
}

function copyCurrentURL(btn) {
  const url = window.location.href;
  
  // Try modern Clipboard API first
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(() => {
      showCopySuccess(btn);
    }).catch(err => {
      console.warn('Clipboard API failed:', err);
      fallbackCopy(url, btn);
    });
  } else {
    // Fallback for older browsers
    fallbackCopy(url, btn);
  }
}

function fallbackCopy(url, btn) {
  try {
    const textarea = document.createElement('textarea');
    textarea.value = url;
    textarea.style.position = 'fixed';
    textarea.style.opacity = '0';
    document.body.appendChild(textarea);
    textarea.select();
    
    if (document.execCommand('copy')) {
      showCopySuccess(btn);
    } else {
      throw new Error('execCommand failed');
    }
    
    document.body.removeChild(textarea);
  } catch (err) {
    console.error('Fallback copy failed:', err);
    alert('Nie udało się skopiować linka. Spróbuj ręcznie:\n\n' + url);
  }
}

function showCopySuccess(btn) {
  if (btn) {
    btn.classList.add('copied');
    setTimeout(() => btn.classList.remove('copied'), 1500);
  }
}

function checkURLParameters() {
  const params = new URLSearchParams(window.location.search);
  const matchId = params.get('match');
  const rankingId = params.get('ranking');
  const divisions = params.get('div') ? params.get('div').split(',').filter(Boolean) : [];
  const category = params.get('cat') || '';
  const search = params.get('search') || '';

  G.pendingURLParams = { divisions, category, search };

  if (matchId) {
    loadMatch(parseInt(matchId));
  } else if (rankingId) {
    loadRanking(parseInt(rankingId));
  }
}


/* ═══════════════════════════════════════════════════════════════════════════
   INIT RESULTS
═══════════════════════════════════════════════════════════════════════════ */
function initResults(data) {
  G.data    = data;
  G.rankingInfo = null;  // Reset ranking info when loading a new match
  G.sort    = { col: 'rank', dir: 'asc' };
  G.stageIdx = 0;

  // Show match meta info (for matches, not rankings)
  document.getElementById('match-meta-info').style.display = '';

  // Header
  document.getElementById('r-name').textContent   = data.match.name;
  document.getElementById('r-date').textContent   = data.match.date;
  document.getElementById('r-level').textContent  = data.match.level;
  document.getElementById('r-stages').textContent = data.stages.length;
  document.getElementById('r-comps').textContent  = data.competitors.length;
  document.title = data.match.name + ' — WinMSS';

  // Update i18n labels
  updateUIText();

  // Podium
  renderPodium(data);

  // Division filter (checkbox dropdown)
  const fdivOptions = document.getElementById('f-div-options');
  const allCheckbox = document.getElementById('f-div-all');
  fdivOptions.innerHTML = '';
  allCheckbox.checked = true;

  [...new Set(data.competitors.map(c => c.division))].sort().forEach(div => {
    const divId = `f-div-${String(div).replace(/\s+/g, '-')}`;
    const item = document.createElement('div');
    item.className = 'form-check';
    item.innerHTML = `
      <input class="form-check-input" type="checkbox" id="${esc(divId)}" value="${esc(div)}" checked>
      <label class="form-check-label" for="${esc(divId)}">${esc(div)}</label>
    `;
    fdivOptions.appendChild(item);
  });

  // Make sure checkbox events work
  const allInputs = fdivOptions.querySelectorAll('.form-check-input');
  allCheckbox.addEventListener('change', () => applyDivisionFilterSelects(allCheckbox));
  allInputs.forEach(ch => ch.addEventListener('change', () => applyDivisionFilterSelects(ch)));

  updateDivisionFilterLabel();

  // Category filter
  const fcat = document.getElementById('f-cat');
  const cats = [...new Set(data.competitors.map(c => c.category).filter(Boolean))].sort();
  cats.forEach(cat => {
    const opt = document.createElement('option');
    opt.value = opt.textContent = cat;
    fcat.appendChild(opt);
  });

  // Set filter onchange handlers to use applyFilters (not renderRankingTable)
  // fdiv is replaced by checkbox dropdown; event handlers are attached in init flow
  if (fcat) fcat.onchange = () => applyFilters();

  // Stage buttons
  const sb = document.getElementById('stage-btns');
  sb.innerHTML = data.stages.map((s, i) =>
    `<button class="sbtn${i === 0 ? ' active' : ''}" data-stage="${i}">${getTrans('table.stage')} ${i+1}/<small class="ms-1 opacity-60">${data.stages.length}</small></button>`
  ).join('');
  sb.querySelectorAll('.sbtn').forEach(b => b.onclick = () => selectStage(Number(b.dataset.stage), b));

  G.tab = 'overall';
  highlightTab('overall');

  if (G.pendingURLParams) {
    applyFiltersFromURL(G.pendingURLParams);
    G.pendingURLParams = null;
  }

  applyFilters();
  
  // Translate all dynamic elements
  updateUIText();
  
  show($results);
}

/* ═══════════════════════════════════════════════════════════════════════════
   INIT RANKING RESULTS
═══════════════════════════════════════════════════════════════════════════ */
async function fetchStandings(rankingId, divisions, category) {
  const params = new URLSearchParams();
  divisions.forEach(d => params.append('div', d));
  if (category) params.set('category', category);
  const res = await fetch(`/api/rankings/${rankingId}/standings?${params.toString()}`);
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || res.statusText);
  return body.standings;
}

async function initRankingResults(rankingData) {
  // Merge results from all matches in the ranking
  if (!rankingData.matches || rankingData.matches.length === 0) {
    uploadErr('Ranking nie zawiera żadnych zawodów');
    show($upload);
    return;
  }

  // Hide match meta info (for rankings, not matches)
  document.getElementById('match-meta-info').style.display = 'none';

  const topMatchesCount = rankingData.top_matches_count || 0; // 0 = wszystkie
  
  // Store matches metadata for column headers (with multiplier)
  G.rankingMatches = rankingData.matches.map(m => ({
    id: m.match.id,
    name: m.match.name,
    multiplier: m.match.multiplier ?? 1.0,
    competitors: m.competitors,
  }));

  // Collect any division color mappings from all staging matches
  G.division_colors = {};
  rankingData.matches.forEach(m => {
    if (m.division_colors) {
      Object.assign(G.division_colors, m.division_colors);
    }
  });

  // Klasyfikację liczy serwer (ranking.py)
  const merged = await fetchStandings(rankingData.id, [], '');

  // Store in G.data for ranking view
  G.data = merged;
  G.rankingRows = merged;
  G.rankingInfo = {
    id: rankingData.id,
    name: rankingData.name,
    date: rankingData.updated_at?.substring(0, 10) || '–',
    topMatchesCount: topMatchesCount,
    matchCount: rankingData.match_count,
  };

  // Set up title
  const topMatchesLabel = topMatchesCount > 0 
    ? ` (${topMatchesCount} najlepszych)`
    : ' (wszystkie)';
  document.title = rankingData.name + ' — WinMSS';

  // Set header for ranking
  document.getElementById('r-name').textContent = rankingData.name;
  document.getElementById('r-date').textContent = rankingData.updated_at?.substring(0, 10) || '–';
  document.getElementById('r-level').textContent = rankingData.match_count;
  document.getElementById('r-stages').textContent = rankingData.match_count;
  document.getElementById('r-comps').textContent = merged.length;

  // Update i18n labels
  updateUIText();

  // Hide podium for rankings
  document.getElementById('podium-row').innerHTML = '';

  // Populate division filter with checkbox dropdown (domyślnie wszystkie zaznaczone)
  const fdivOptions = document.getElementById('f-div-options');
  const allCheckbox = document.getElementById('f-div-all');
  fdivOptions.innerHTML = '';
  allCheckbox.checked = true;

  [...new Set(merged.map(c => c.division))].sort().forEach(div => {
    const divId = `f-div-${String(div).replace(/\s+/g, '-')}`;
    const item = document.createElement('div');
    item.className = 'form-check';
    item.innerHTML = `
      <input class="form-check-input" type="checkbox" id="${esc(divId)}" value="${esc(div)}" checked>
      <label class="form-check-label" for="${esc(divId)}">${esc(div)}</label>
    `;
    fdivOptions.appendChild(item);
  });

  const allInputs = fdivOptions.querySelectorAll('.form-check-input');
  allCheckbox.addEventListener('change', () => applyDivisionFilterSelects(allCheckbox));
  allInputs.forEach(ch => ch.addEventListener('change', () => applyDivisionFilterSelects(ch)));

  updateDivisionFilterLabel();

  // Populate category filter with available categories
  const fcat = document.getElementById('f-cat');
  fcat.innerHTML = `<option value="">— ${getTrans('filters.allCategories')} —</option>`;
  const categories = [...new Set(merged.map(c => c.category).filter(Boolean))].sort();
  categories.forEach(cat => {
    const opt = document.createElement('option');
    opt.value = opt.textContent = cat;
    fcat.appendChild(opt);
  });
  fcat.onchange = () => renderRankingTable();
  document.getElementById('stage-btns').innerHTML = '';

  // Hide tab bar for ranking
  document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.add('d-none'));

  if (G.pendingURLParams) {
    applyFiltersFromURL(G.pendingURLParams);
    G.pendingURLParams = null;
  }

  // Render ranking table
  await renderRankingTable();
  show($results);
}

function getSelectedDivisions() {
  const optionEls = document.querySelectorAll('#f-div-options .form-check-input');
  const allCheckbox = document.getElementById('f-div-all');
  if (allCheckbox && allCheckbox.checked) {
    // all
    return [];
  }
  const values = Array.from(optionEls)
    .filter(ch => ch.checked)
    .map(ch => ch.value);
  return values;
}

function updateDivisionFilterLabel() {
  const selected = getSelectedDivisions();
  const labelEl = document.getElementById('f-div-label');
  if (!labelEl) return;
  if (selected.length === 0) {
    labelEl.textContent = document.querySelector('[data-i18n="filters.allDivisions"]').textContent || 'Wszystkie dywizje';
  } else if (selected.length === 1) {
    labelEl.textContent = selected[0];
  } else {
    labelEl.textContent = `${selected.length} wybrane`;
  }
}

function updateFilterClearButtons() {
  const clearCategoryBtn = document.getElementById('clear-category-btn');
  const clearAllBtn = document.getElementById('f-clear-all');
  const fcat = document.getElementById('f-cat');
  const fsearch = document.getElementById('f-search');
  const allCheckbox = document.getElementById('f-div-all');

  const categoryActive = fcat && fcat.value;
  const searchActive = fsearch && fsearch.value.trim();
  const divisionActive = allCheckbox && !allCheckbox.checked;

  if (clearCategoryBtn) {
    clearCategoryBtn.style.display = categoryActive ? '' : 'none';
  }
  if (clearAllBtn) {
    clearAllBtn.style.display = (divisionActive || categoryActive || searchActive) ? '' : 'none';
  }
}

function applyDivisionFilterSelects(sourceCheckbox) {
  const allCheckbox = document.getElementById('f-div-all');
  const optionEls = document.querySelectorAll('#f-div-options .form-check-input');

  if (!allCheckbox || !optionEls.length) return;

  if (sourceCheckbox === allCheckbox) {
    optionEls.forEach(ch => ch.checked = false);
  } else {
    allCheckbox.checked = false;
    const anyChecked = Array.from(optionEls).some(ch => ch.checked);
    if (!anyChecked) allCheckbox.checked = true;
  }

  updateDivisionFilterLabel();
  updateFilterClearButtons();
  applyFilters();
}

function clearDivisionFilters(doApply = true) {
  const allCheckbox = document.getElementById('f-div-all');
  const optionEls = document.querySelectorAll('#f-div-options .form-check-input');
  if (!allCheckbox) return;
  allCheckbox.checked = true;
  optionEls.forEach(ch => ch.checked = false);
  updateDivisionFilterLabel();
  updateFilterClearButtons();
  if (doApply) applyFilters();
}

function clearCategoryFilter(doApply = true) {
  const fcat = document.getElementById('f-cat');
  if (!fcat) return;
  fcat.value = '';
  if (doApply) applyFilters();
}

function clearAllFilters() {
  clearDivisionFilters(false);
  clearCategoryFilter(false);
  const fsearch = document.getElementById('f-search');
  if (fsearch) {
    fsearch.value = '';
  }
  updateFilterClearButtons();
  applyFilters();
}

function applyFiltersFromURL({ divisions, category, search }) {
  if (Array.isArray(divisions) && divisions.length) {
    const allCheckbox = document.getElementById('f-div-all');
    const optionEls = document.querySelectorAll('#f-div-options .form-check-input');
    if (allCheckbox) allCheckbox.checked = false;
    optionEls.forEach(ch => {
      ch.checked = divisions.includes(ch.value);
    });
    const anyChecked = Array.from(optionEls).some(ch => ch.checked);
    if (!anyChecked && allCheckbox) allCheckbox.checked = true;
    updateDivisionFilterLabel();
  }

  const fcat = document.getElementById('f-cat');
  if (fcat && category) {
    fcat.value = category;
  }

  const fsearch = document.getElementById('f-search');
  if (fsearch) {
    fsearch.value = search || '';
  }

  applyFilters();
}

let rankingRequest = 0;

async function renderRankingTable() {
  // Defensywna kontrola - G.data powinno być tablicą dla rankingu
  if (!Array.isArray(G.data)) {
    console.error('renderRankingTable: G.data is not an array', G.data);
    return;
  }

  const info = G.rankingInfo;
  const requestNo = ++rankingRequest;
  let filtered;
  try {
    filtered = await fetchStandings(info.id, getSelectedDivisions(), document.getElementById('f-cat').value);
  } catch (e) {
    uploadErr(e.message);
    show($upload);
    return;
  }
  // Odpowiedź na nieaktualne filtry albo widok już zamknięty
  if (requestNo !== rankingRequest || info !== G.rankingInfo) return;
  G.rankingRows = filtered;

  // Update count
  document.getElementById('f-count').textContent = `${filtered.length} ${getTrans('results.competitors')}`;

  // Build header with match names
  let headerHTML = `<th style="width: 30px; text-align: center; padding: 7px 2px !important">${getTrans('table.place')}</th>`;
  headerHTML += `<th style="width: 200px">${getTrans('table.competitor')}</th>`;
  
  const topMatchesCount = G.rankingInfo.topMatchesCount;
  const totalMatches = G.rankingMatches.length;
  const bestLabel = getTrans('results.best') || 'best';
  const allLabel = getTrans('results.all') || 'all';
  const topLabel = topMatchesCount > 0 ? ` (${bestLabel} ${topMatchesCount} ${getTrans('results.of')} ${totalMatches})` : ` (${allLabel})`;
  
  G.rankingMatches.forEach(m => {
    headerHTML += `<th style="text-align: center; width: 130px; font-size: 0.85rem; vertical-align: top; line-height: 1.3; padding: 8px 4px !important" title="${esc(m.name)}">
      <span class="match-name-truncated">${esc(m.name)}</span>
    </th>`;
  });
  
  headerHTML += `<th style="text-align: center; font-weight: bold; width: 180px">${getTrans('results.total')}${topLabel}</th>`;
  
  document.getElementById('overall-head').innerHTML = headerHTML;

  // Build body rows
  let bodyHTML = filtered.map((c, index) => {
    const rowClass = c.rank === 1 ? 'tr-1' : c.rank === 2 ? 'tr-2' : c.rank === 3 ? 'tr-3' : '';
    let row = `<tr class="${rowClass}">
      <td class="fw-bold" style="width: 30px; text-align: center; padding: 6px 2px">${c.rank}</td>
      <td title="${esc(c.name)}">
        <div><span class="competitor-name-truncated">${esc(c.name)}</span>${c.female ? ' <i class="bi bi-gender-female text-danger"></i>' : ''}</div>
        <div class="small text-muted">${divBadge(c.division)}</div>
      </td>`;
    
    // Add per-match percentages
    G.rankingMatches.forEach(m => {
      const result = c.match_results.find(r => r.match_id === m.id);
      const pct = result ? (result.is_disq ? getTrans('results.dsq') : result.multiplied_pct.toFixed(1) + '%') : '–';
      const pctNum = result?.multiplied_pct || 0;
      
      const bgColor = pctNum > 0 ? Math.min(100, pctNum) : 0;
      const opacity = bgColor / 100;
      
      row += `<td style="text-align: center; background: rgba(26, 95, 180, ${opacity * 0.2})">
        <strong>${pct}</strong>
      </td>`;
    });
    
    // Add total
    const totalPct = c.total_pct.toFixed(1);
    row += `<td style="text-align: center; background: rgba(26, 95, 180, 0.15); font-weight: bold">
      ${totalPct}%
    </td>`;
    
    row += '</tr>';
    return row;
  }).join('');

  document.getElementById('overall-body').innerHTML = bodyHTML || `<tr><td colspan="100" class="text-center text-muted py-4">${getTrans('messages.noResults')}</td></tr>`;
  
  // Translate all dynamic elements
  updateUIText();

  if (G.currentShareData && G.currentShareData.type && G.currentShareData.id) {
    updateURLState(G.currentShareData.type, G.currentShareData.id);
  }
}

/* ═══════════════════════════════════════════════════════════════════════════
   PODIUM CARDS
═══════════════════════════════════════════════════════════════════════════ */
function renderPodium(data) {
  const active = data.competitors.filter(c => !c.is_disq);

  const dsqCount  = data.competitors.filter(c => c.is_disq).length;
  const divCounts = {};
  data.competitors.forEach(c => { divCounts[c.division] = (divCounts[c.division]||0)+1; });
  const divSummary = Object.entries(divCounts)
    .sort((a,b) => b[1]-a[1])
    .map(([d,n]) => `<span class="me-1">${divBadge(d)} ${n}</span>`).join('');

  // Summary stat card
  let html = `
    <div class="col-md-12 col-lg-12">
      <div class="card shadow-sm">
        <div class="card-body py-2 px-3 d-flex flex-wrap align-items-center gap-4">
          <div><span class="text-muted small">${getTrans('meta.competitors')}</span><br><span class="stat-num">${data.competitors.length}</span></div>
          <div><span class="text-muted small">${getTrans('meta.stages')}</span><br><span class="stat-num">${data.stages.length}</span></div>
          ${dsqCount ? `<div><span class="text-muted small">${getTrans('meta.disqualified')}</span><br><span class="stat-num text-danger">${dsqCount}</span></div>` : ''}
          <div class="ms-auto">${divSummary}</div>
        </div>
      </div>
    </div>`;

  document.getElementById('podium-row').innerHTML = html;
}

/* ═══════════════════════════════════════════════════════════════════════════
   FILTERS & SORT
═══════════════════════════════════════════════════════════════════════════ */
function getFiltered() {
  const searchEl = document.getElementById('f-search');
  const s   = searchEl ? searchEl.value.toLowerCase() : '';
  const divs = getSelectedDivisions();
  const cat = document.getElementById('f-cat').value;
  return G.data.competitors.filter(c =>
    (!s || c.name.toLowerCase().includes(s)) &&
    (!divs.length || divs.includes(c.division)) &&
    (!cat || c.category === cat)
  );
}

function getFilteredRankingCompetitors() {
  const searchEl = document.getElementById('f-search');
  const searchStr = searchEl ? searchEl.value.toLowerCase() : '';
  const rows = G.rankingRows || [];
  return searchStr ? rows.filter(c => c.name.toLowerCase().includes(searchStr)) : rows;
}

function applyFilters() {
  if (!G.data) return;
  
  // Określ typ danych na podstawie struktury G.data
  const isRanking = Array.isArray(G.data);
  const isMatch = G.data.competitors && typeof G.data === 'object';
  
  if (isRanking && G.rankingInfo) {
    // To ranking - render ranking table
    renderRankingTable();
    return;
  }
  
  if (isMatch) {
    // To zwykły match - render normal view
    const filtered = getFiltered();
    document.getElementById('f-count').textContent =
      filtered.length === G.data.competitors.length
        ? `${filtered.length} ${getTrans('results.competitors')}`
        : `${filtered.length} / ${G.data.competitors.length}`;

    const selectedDivs = getSelectedDivisions();
    const singleDivision = selectedDivs.length === 1;
    if (singleDivision && G.sort.col === 'rank') { G.sort.col = 'div_rank'; G.sort.dir = 'asc'; }
    if (!singleDivision && G.sort.col === 'div_rank') { G.sort.col = 'rank'; G.sort.dir = 'asc'; }

    if (G.tab === 'overall')   renderOverall(filtered);
    if (G.tab === 'divisions') renderDivisions(filtered);
    if (G.tab === 'stages')    renderStage(G.stageIdx, filtered);

    if (G.currentShareData && G.currentShareData.type && G.currentShareData.id) {
      updateURLState(G.currentShareData.type, G.currentShareData.id);
    }
  }

  updateFilterClearButtons();
}

function doSort(col) {
  if (G.sort.col === col) {
    G.sort.dir = G.sort.dir === 'asc' ? 'desc' : 'asc';
  } else {
    G.sort.col = col;
    G.sort.dir = (col === 'rank' || col === 'comp_id') ? 'asc' : 'desc';
  }
  applyFilters();
}

function sorted(list, divRankMap) {
  const { col, dir } = G.sort;
  const sign = dir === 'asc' ? 1 : -1;
  return [...list].sort((a, b) => {
    if (a.is_disq && !b.is_disq) return 1;
    if (!a.is_disq && b.is_disq) return -1;
    let va, vb;
    if (col === 'div_rank' && divRankMap) {
      va = a.is_disq ? 99999 : (divRankMap[a.comp_id] ?? 99999);
      vb = b.is_disq ? 99999 : (divRankMap[b.comp_id] ?? 99999);
    } else {
      va = a[col]; vb = b[col];
      if (col === 'name') { va = va.toLowerCase(); vb = vb.toLowerCase(); }
      if (col === 'rank') {
        va = a.is_disq ? 99999 : (typeof va === 'number' ? va : 99999);
        vb = b.is_disq ? 99999 : (typeof vb === 'number' ? vb : 99999);
      }
    }
    return va < vb ? -sign : va > vb ? sign : 0;
  });
}

function sortArrow(col) {
  if (G.sort.col !== col)     return '<i class="bi bi-arrow-down-up text-muted opacity-25 ms-1 small"></i>';
  return G.sort.dir === 'asc' ? '<i class="bi bi-arrow-up text-primary ms-1 small"></i>'
                               : '<i class="bi bi-arrow-down text-primary ms-1 small"></i>';
}

/* ═══════════════════════════════════════════════════════════════════════════
   OVERALL TABLE
═══════════════════════════════════════════════════════════════════════════ */

function renderOverall(list) {
  // Czy aktywne są filtry?
  const divFilter = getSelectedDivisions();
  const catFilter = document.getElementById('f-cat').value;

  // Gdy filtr dywizji aktywny → punkty per-division; bez filtra → globalne
  let ptsField = divFilter.length ? 'total_points_in_division' : 'total_points_overall';
  let getPoints = c => c[ptsField] ?? c.total_points;

  // Jeśli filtr kategorii aktywny, oblicz percentages na bazie kategorii
  if (catFilter) {
    list = list.map(c => {
      if (c.category !== catFilter) return c;
      const compCopy = JSON.parse(JSON.stringify(c));
      
      // Oblicz max w kategorii (w podziale jeśli jest)
      let categoryComps = G.data.competitors
        .filter(comp => comp.category === catFilter && comp.division === c.division && !comp.is_disq);
      
      if (!divFilter.length) {
        categoryComps = G.data.competitors.filter(comp => comp.category === catFilter && !comp.is_disq);
      }
      
      const categoryMaxPts = categoryComps.reduce((mx, comp) => Math.max(mx, getPoints(comp)), 0);
      
      if (categoryMaxPts > 0) {
        const basePts = getPoints(c);
        const categoryPct = (basePts / categoryMaxPts * 100).toFixed(1);
        // Przechowaj recalculowaną wartość
        compCopy._categoryPct = categoryPct;
      }
      
      return compCopy;
    });
  }

  // Miejsce w dywizji — buduj PRZED sorted() żeby można sortować wg div_rank (tylko dla jednej dywizji)
  const divRankMap = {};
  if (divFilter.length === 1) {
    const activeSorted = [...list.filter(c => !c.is_disq)].sort((a,b) => getPoints(b) - getPoints(a));
    activeSorted.forEach((c, i) => { divRankMap[c.comp_id] = i + 1; });
  }

  let data = sorted(list, divRankMap);

  // Przefiltruj dane na dywizję jeśli jest aktywny filtr
  if (divFilter.length) {
    data = data.filter(c => divFilter.includes(c.division));
  }

  // Najlepsze punkty w aktualnie filtrowanej liście (do obliczenia % lidera)
  let bestPts = data.filter(c => !c.is_disq).reduce((mx, c) => Math.max(mx, getPoints(c)), 0);
  
  // Jeśli filtr kategorii, używaj recalculowanego max
  if (catFilter) {
    const categoryComps = data.filter(c => c.category === catFilter && !c.is_disq);
    bestPts = categoryComps.reduce((mx, c) => {
      return Math.max(mx, c._categoryPct ? parseFloat(c._categoryPct) : getPoints(c));
    }, 0);
  }

  // Head with translated labels
  const headLabels = [
    `<th data-sort="rank" title="${getTrans('table.place')}">${getTrans('table.place')}${sortArrow('rank')}</th>`,
    `<th data-sort="comp_id" title="${getTrans('table.number')}">${getTrans('table.number')}${sortArrow('comp_id')}</th>`,
    `<th data-sort="name" title="${getTrans('table.competitor')}">${getTrans('table.competitor')}${sortArrow('name')}</th>`,
    `<th data-sort="division" title="${getTrans('table.division')}">${getTrans('table.division')}${sortArrow('division')}</th>`,
    `<th data-sort="category" title="${getTrans('table.category')}">${getTrans('table.category')}${sortArrow('category')}</th>`,
    `<th data-sort="total_points" title="${getTrans('table.points')}">${getTrans('table.points')}${sortArrow('total_points')}</th>`,
    `<th data-sort="total_time" title="${getTrans('table.time')}">${getTrans('table.time')}${sortArrow('total_time')}</th>`,
    `<th data-sort="overall_hf" title="${getTrans('table.hf')}">${getTrans('table.hf')}${sortArrow('overall_hf')}</th>`,
    `<th data-sort="pct" title="${getTrans('table.percentage')}">${getTrans('table.percentage')}${sortArrow('pct')}</th>`,
  ];
  document.getElementById('overall-head').innerHTML = headLabels.join('') + `<th title="${getTrans('table.expand')}"><i class="bi bi-chevron-down"></i></th>`;
  document.querySelectorAll('#overall-head th[data-sort]').forEach(th => th.onclick = () => doSort(th.dataset.sort));

  // Body
  document.getElementById('overall-body').innerHTML = data.map((c, index) => {
    const cPts = getPoints(c);
    const rc  = c.is_disq ? 'tr-dsq' : index === 0 ? 'tr-1' : index === 1 ? 'tr-2' : index === 2 ? 'tr-3' : '';
    const rnk = c.is_disq ? `<span class="badge bg-danger">${getTrans('results.dsq')}</span>` : rankEmoji(index + 1);
    
    // Oblicz procent - jeśli kategoria filtrowana, używaj recalkulowanego procentu
    let localPct = 0;
    if (catFilter && c._categoryPct !== undefined) {
      localPct = parseFloat(c._categoryPct);
    } else if (bestPts > 0) {
      localPct = cPts / bestPts * 100;
    }
    
    const pct = c.is_disq ? '-' : `<div class="pct-wrap"><div class="pct-bar"><div class="pct-fill" style="width:${localPct}%"></div></div><span>${localPct.toFixed(1)}%</span></div>`;
    const hf  = c.is_disq ? '-' : `<span class="hf">${c.overall_hf.toFixed(4)}</span>`;
    const fem = c.female   ? ' <i class="bi bi-gender-female text-danger" title="Kobieta"></i>' : '';

    return `<tr class="${rc} expandable" data-uid="${esc(c.comp_id)}">
      <td>${rnk}</td>
      <td class="text-muted">${esc(c.comp_id)}</td>
      <td>${esc(c.name)}${fem}</td>
      <td>${divBadge(c.division)}</td>
      <td>${catBadge(c.category)}</td>
      <td>${c.is_disq ? '-' : cPts.toFixed(4)}</td>
      <td>${c.is_disq ? '-' : c.total_time.toFixed(2)+'s'}</td>
      <td>${hf}</td>
      <td>${pct}</td>
      <td class="text-muted text-center"><i class="bi bi-chevron-down small"></i></td>
    </tr>`;
  }).join('');
  document.querySelectorAll('#overall-body tr.expandable').forEach(tr =>
    tr.onclick = () => toggleDetail(tr, Number(tr.dataset.uid)));
  
  // Translate all dynamic elements
  updateUIText();
}

/* Stage-detail sub-row (click to expand) */
function toggleDetail(row, compId) {
  const next = row.nextElementSibling;
  if (next && next.classList.contains('tr-detail')) { next.remove(); return; }

  const c = G.data.competitors.find(x => x.comp_id === compId);
  if (!c) return;

  const stageRows = G.data.stages.map((s, i) => {
    const sc = c.stage_scores[i];
    if (!sc)       return `<tr><td>${esc(s.name)}</td><td colspan="11" class="text-muted">–</td></tr>`;
    if (sc.disq)   return `<tr class="table-danger"><td>${esc(s.name)}</td><td colspan="11">DSQ</td></tr>`;
    const stgBest = getStageMaxHF(i, c.division);
    const stgPct  = stgBest > 0 ? (sc.hf / stgBest * 100).toFixed(1) : '–';
    return `<tr>
      <td>${esc(s.name)}</td>
      <td class="alpha">${sc.A}</td><td class="charlie">${sc.B}</td>
      <td class="charlie">${sc.C}</td><td class="delta">${sc.D}</td>
      <td class="${sc.M  > 0 ? 'miss':''}">${sc.M}</td>
      <td class="${sc.PE > 0 ? 'proc':''}">${sc.PE}</td>
      <td>${sc.pts.toFixed(4)}</td><td>${sc.time.toFixed(2)}s</td>
      <td class="hf">${sc.hf.toFixed(4)}</td>
      <td>${stgPct}%</td>
    </tr>`;
  }).join('');

  const detail = document.createElement('tr');
  detail.className = 'tr-detail stage-sub';
  const divFilter = getSelectedDivisions();
  const totalCols = 9 + (divFilter.length ? 1 : 0) + 1;
  detail.innerHTML = `<td colspan="${totalCols}">
    <div style="padding:8px 12px">
      <table class="table table-sm table-bordered mb-0" style="font-size:.8rem">
        <thead class="table-light"><tr>
          <th>${getTrans('table.stage')}</th><th>${getTrans('table.alpha')}</th><th>${getTrans('table.beta')}</th><th>${getTrans('table.charlie')}</th><th>${getTrans('table.delta')}</th>
          <th>${getTrans('table.misses')}</th><th>${getTrans('table.procedural')}</th><th>${getTrans('table.points')}</th><th>${getTrans('table.time')}</th><th>${getTrans('table.hf')}</th><th>${getTrans('table.percentageDivision')}</th>
        </tr></thead>
        <tbody>${stageRows}</tbody>
      </table>
    </div>
  </td>`;
  row.insertAdjacentElement('afterend', detail);
}

/* ═══════════════════════════════════════════════════════════════════════════
   DIVISIONS TAB
═══════════════════════════════════════════════════════════════════════════ */
function renderDivisions(list) {
  const catFilter = document.getElementById('f-cat').value;
  
  const byDiv = {};
  list.forEach(c => { (byDiv[c.division] = byDiv[c.division]||[]).push(c); });

  let html = '';
  for (const div of Object.keys(byDiv).sort()) {
    const comps  = byDiv[div];
    const active = comps.filter(c => !c.is_disq).sort((a,b) => (b.total_points_in_division || b.total_points) - (a.total_points_in_division || a.total_points));
    
    // Jeśli filtr kategorii, oblicz bestPts dla całej kategorii, a nie tylko dywizji
    let bestPts = 0;
    if (catFilter) {
      const categoryComps = list.filter(c => c.category === catFilter && c.division === div && !c.is_disq);
      bestPts = categoryComps.length > 0 
        ? Math.max(...categoryComps.map(c => c.total_points_in_division || c.total_points))
        : 0;
    } else {
      bestPts = active[0]?.total_points_in_division || active[0]?.total_points || 0;
    }
    
    const disq   = comps.filter(c => c.is_disq);

    html += `<div class="mb-4">
      <div class="d-flex align-items-center gap-2 px-1 py-2 border-bottom">
        ${divBadge(div, 'lg')}
        <span class="fw-semibold">${esc(div)}</span>
        <span class="badge bg-secondary">${comps.length}</span>
      </div>
      <div class="table-responsive">
      <table class="res-table">
        <thead><tr>
          <th>${getTrans('table.divisionRank')}</th><th>${getTrans('table.place')}</th><th>${getTrans('table.competitor')}</th><th>${getTrans('table.category')}</th>
          <th>${getTrans('table.points')}</th><th>${getTrans('table.time')}</th><th>${getTrans('table.hf')}</th><th>${getTrans('table.percentage')}</th><th>${getTrans('table.percentageDivision')}</th>
        </tr></thead>
        <tbody>`;

    active.forEach((c, i) => {
      const divPct = bestPts > 0 ? ((c.total_points_in_division || c.total_points) / bestPts * 100).toFixed(2) : '–';
      const rc = i===0?'tr-1':i===1?'tr-2':i===2?'tr-3':'';
      html += `<tr class="${rc}">
        <td>${rankEmoji(i+1)}</td>
        <td class="text-muted">${c.rank}</td>
        <td>${esc(c.name)}${c.female?' <i class="bi bi-gender-female text-danger"></i>':''}</td>
        <td>${catBadge(c.category)}</td>
        <td>${(c.total_points_in_division || c.total_points).toFixed(4)}</td>
        <td>${c.total_time.toFixed(2)}s</td>
        <td><span class="hf">${c.overall_hf.toFixed(4)}</span></td>
        <td><div class="pct-wrap"><div class="pct-bar"><div class="pct-fill" style="width:${c.pct}%"></div></div>${c.pct.toFixed(1)}%</div></td>
        <td><div class="pct-wrap"><div class="pct-bar"><div class="pct-fill" style="width:${divPct}%"></div></div>${divPct}%</div></td>
      </tr>`;
    });
    disq.forEach(c => {
      html += `<tr class="tr-dsq"><td><span class="badge bg-danger">${getTrans('results.dsq')}</span></td>
        <td>${getTrans('results.dsq')}</td><td>${esc(c.name)}</td><td>${catBadge(c.category)}</td>
        <td colspan="5" class="text-danger fst-italic">${getTrans('results.disqualified')}</td></tr>`;
    });

    html += `</tbody></table></div></div>`;
  }

  document.getElementById('div-content').innerHTML = html || `<p class="text-muted p-3">${getTrans('messages.noResults')}</p>`;
  
  // Translate all dynamic elements
  updateUIText();
}

/* ═══════════════════════════════════════════════════════════════════════════
   STAGES TAB
═══════════════════════════════════════════════════════════════════════════ */
function selectStage(idx, btn) {
  document.querySelectorAll('.sbtn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  renderStage(idx, getFiltered());
}

function renderStage(idx, filtered) {
  G.stageIdx = idx;
  if (!G.data) return;
  const stage  = G.data.stages[idx];
  const list   = filtered || getFiltered();
  const catFilter = document.getElementById('f-cat').value;

  const pairs = list
    .map(c => ({ c, sc: c.stage_scores[idx] }))
    .filter(x => x.sc !== null && x.sc !== undefined);

  const active = pairs.filter(x => !x.sc.disq).sort((a,b) => b.sc.hf - a.sc.hf);
  const disq   = pairs.filter(x => x.sc.disq);

  document.getElementById('stage-head').innerHTML = `
    <th>${getTrans('table.stage')}&nbsp;#</th><th>#&nbsp;${getTrans('table.place')}</th><th>${getTrans('table.competitor')}</th><th>${getTrans('table.division')}</th><th>${getTrans('table.category')}</th>
    <th>${getTrans('table.alpha')}</th><th>${getTrans('table.beta')}</th><th>${getTrans('table.charlie')}</th><th>${getTrans('table.delta')}</th>
    <th>${getTrans('table.misses')}</th><th>${getTrans('table.noShoot')}</th><th>${getTrans('table.procedural')}</th>
    <th>${getTrans('table.points')}</th><th>${getTrans('table.time')}</th><th>${getTrans('table.hf')}</th><th>${getTrans('table.percentageDivision')}</th>`;

  let rows = active.map((x, i) => {
    const { c, sc } = x;
    
    // Jeśli kategoria filtrowana, oblicz max HF dla tej kategorii+dywizji
    let divBestHF = 0;
    if (catFilter) {
      const categoryCompsInDiv = pairs.filter(p => p.c.category === catFilter && p.c.division === c.division && !p.sc.disq);
      divBestHF = Math.max(...categoryCompsInDiv.map(p => p.sc.hf), 0);
    } else {
      divBestHF = getStageMaxHF(idx, c.division);
    }
    
    const pct = divBestHF > 0 ? (sc.hf / divBestHF * 100).toFixed(2) : '–';
    const rc  = i===0?'tr-1':i===1?'tr-2':i===2?'tr-3':'';
    return `<tr class="${rc}">
      <td>${rankEmoji(i+1)}</td>
      <td class="text-muted">${typeof c.rank === 'number' ? c.rank : getTrans('results.dsq')}</td>
      <td>${esc(c.name)}${c.female?' <i class="bi bi-gender-female text-danger"></i>':''}</td>
      <td>${divBadge(c.division)}</td>
      <td>${catBadge(c.category)}</td>
      <td class="${sc.A>0?'alpha':''}">${sc.A}</td>
      <td class="${sc.B>0?'charlie':''}">${sc.B}</td>
      <td class="${sc.C>0?'charlie':''}">${sc.C}</td>
      <td class="${sc.D>0?'delta':''}">${sc.D}</td>
      <td class="${sc.M>0?'miss':''}"> ${sc.M}</td>
      <td class="${sc.NS>0?'miss':''}"> ${sc.NS}</td>
      <td class="${sc.PE>0?'proc':''}"> ${sc.PE}</td>
      <td>${sc.pts.toFixed(4)}</td>
      <td>${sc.time.toFixed(2)}s</td>
      <td><span class="hf">${sc.hf.toFixed(4)}</span></td>
      <td><div class="pct-wrap"><div class="pct-bar"><div class="pct-fill" style="width:${pct}%"></div></div>${pct}%</div></td>
    </tr>`;
  }).join('');

  rows += disq.map(x => {
    const { c } = x;
    return `<tr class="tr-dsq">
      <td><span class="badge bg-danger">${getTrans('results.dsq')}</span></td>
      <td>${typeof c.rank === 'number' ? c.rank : getTrans('results.dsq')}</td>
      <td>${esc(c.name)}</td>
      <td>${divBadge(c.division)}</td><td>${catBadge(c.category)}</td>
      <td colspan="11" class="text-danger fst-italic">${getTrans('results.disqualified')}</td>
    </tr>`;
  }).join('');

  document.getElementById('stage-body').innerHTML = rows;
  
  // Translate all dynamic elements
  updateUIText();
}

/* ═══════════════════════════════════════════════════════════════════════════
   TAB SWITCHING
═══════════════════════════════════════════════════════════════════════════ */
function switchTab(tab) {
  G.tab = tab;
  highlightTab(tab);
  const ids = ['overall','divisions','stages'];
  ids.forEach(id => {
    const el = document.getElementById('tab-' + id);
    el.classList.toggle('d-none', id !== tab);
  });
  applyFilters();
}

function highlightTab(tab) {
  ['overall','divisions','stages'].forEach(id => {
    document.getElementById('tbtn-' + id).classList.toggle('active', id === tab);
  });
}

/* ═══════════════════════════════════════════════════════════════════════════
   CSV EXPORT (client-side)
═══════════════════════════════════════════════════════════════════════════ */
// Arkusz traktuje tekst zaczynający się od = + - @ jako formułę
function csvCell(v) {
  let s = String(v ?? '');
  if (typeof v === 'string' && /^[=+\-@\t\r]/.test(s) && !/^-?\d+(\.\d+)?%?$/.test(s)) s = "'" + s;
  return `"${s.replace(/"/g,'""')}"`;
}

function downloadCSV() {
  if (!G.data) return;

  // Determine if this is a ranking or match
  const isRanking = Array.isArray(G.data) && G.rankingInfo;
  
  let csv, filename;
  
  if (isRanking) {
    // Generate CSV for ranking data (respects active filters)
    const filtered = getFilteredRankingCompetitors();
    const head = [
      'Miejsce','Nr','Zawodnik','Dywizja','Kategoria','Płeć',
      'Liczba meczów','Łączny % (najlepsze mecze)'
    ];

    const rows = filtered.map(c => [
      c.rank,
      c.comp_id || '',
      c.name || '',
      c.division || '',
      c.category || '',
      c.female ? 'K' : 'M',
      c.match_results.filter(r => !r.is_disq).length,
      (c.total_pct || 0).toFixed(2) + '%'
    ]);

    csv = [head, ...rows]
      .map(r => r.map(csvCell).join(','))
      .join('\r\n');

    filename = (G.rankingInfo.name.replace(/[^\w\s-]/g,'').trim() || 'ranking') + '.csv';
  } else {
    // Generate CSV for match data (respects active filters)
    const filtered = getFiltered();
    const { stages } = G.data;
    const sn = stages.map(s => s.name);

    const head = [
      'Miejsce','Nr','Zawodnik','Dywizja','Kategoria','Płeć','Eskwadra',
      ...sn.flatMap(n => [`${n} Pkt`,`${n} Czas`,`${n} HF`]),
      'Pkt łącznie','Czas łącznie','HF Overall','% lidera'
    ];

    const rows = filtered.map(c => [
      c.is_disq ? 'DSQ' : c.rank,
      c.comp_id, c.name, c.division, c.category,
      c.female ? 'K' : 'M', c.squad,
      ...c.stage_scores.flatMap(sc =>
        sc == null        ? ['','','']
        : sc.disq         ? ['DSQ','','DSQ']
        : [sc.pts.toFixed(4), sc.time.toFixed(2), sc.hf.toFixed(4)]
      ),
      c.is_disq ? 'DSQ' : c.total_points.toFixed(4),
      c.is_disq ? '' : c.total_time.toFixed(2),
      c.is_disq ? 'DSQ' : c.overall_hf.toFixed(4),
      c.is_disq ? 'DSQ' : c.pct.toFixed(2) + '%',
    ]);

    csv = [head, ...rows]
      .map(r => r.map(csvCell).join(','))
      .join('\r\n');

    filename = (G.data.match.name.replace(/[^\w\s-]/g,'').trim() || 'wyniki') + '.csv';
  }

  const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
}

/* ═══════════════════════════════════════════════════════════════════════════
   PDF EXPORT (client-side) - with html2pdf
═══════════════════════════════════════════════════════════════════════════ */
function downloadPDF() {
  if (!G.data) return;

  // Determine if this is a ranking or match
  const isRanking = Array.isArray(G.data) && G.rankingInfo;
  
  let htmlContent;
  let filename;
  
  if (isRanking) {
    htmlContent = generateRankingPDFContent();
    filename = (G.rankingInfo.name.replace(/[^\w\s-]/g,'').trim() || 'ranking') + '.pdf';
  } else {
    htmlContent = generateMatchPDFContent();
    filename = (G.data.match.name.replace(/[^\w\s-]/g,'').trim() || 'wyniki') + '.pdf';
  }

  const element = document.createElement('div');
  element.innerHTML = htmlContent;
  
  const opt = {
    margin: [8, 8, 8, 8],
    filename: filename,
    image: { type: 'jpeg', quality: 0.98 },
    html2canvas: { scale: 2, useCORS: true, allowTaint: true },
    jsPDF: { orientation: 'portrait', unit: 'mm', format: 'a4' }
  };
  
  html2pdf().set(opt).from(element).save();
}

function generateRankingPDFContent() {
  const filteredAll = getFilteredRankingCompetitors();

  let html = `
    <style>
      @media print {
        table { border-collapse: collapse; }
        tbody tr { page-break-inside: avoid; }
        table { page-break-inside: avoid; }
      }
    </style>
    <div style="font-family: Arial, sans-serif; padding: 12px; color: #333;">
      <h1 style="text-align: center; margin: 0 0 6px 0; color: #1a5276; font-size: 20px;">${esc(G.rankingInfo.name)}</h1>
      <p style="text-align: center; color: #666; margin: 0 0 16px 0; font-size: 12px;">
        ${getTrans('meta.date')}: ${esc(G.rankingInfo.date)} | ${getTrans('meta.matches')}: ${G.rankingInfo.matchCount}
      </p>
  `;

  // Get unique divisions from filtered data only
  const divisions = [...new Set(filteredAll.map(c => c.division))].sort();

  // Build a table for each division
  divisions.forEach((div, divIdx) => {
    const competitors = filteredAll
      .filter(c => c.division === div)
      .sort((a, b) => a.division_rank - b.division_rank);

    html += `
      <div style="page-break-after: auto; margin-bottom: 16px;">
        <h2 style="font-size: 14px; margin: 0 0 8px 0; padding-bottom: 4px; border-bottom: 2px solid ${getDivisionColor(div)};">
          ${esc(div)} (${competitors.length})
        </h2>
        <table style="width: 100%; border-collapse: collapse; margin-bottom: 12px; page-break-inside: avoid;">
          <thead>
            <tr style="background-color: #f0f0f0; border-bottom: 2px solid #999;">
              <th style="padding: 5px 4px; text-align: center; border: 1px solid #ddd; font-size: 11px;">${getTrans('table.place')}</th>
              <th style="padding: 5px 4px; text-align: left; border: 1px solid #ddd; font-size: 11px;">${getTrans('table.competitor')}</th>
              <th style="padding: 5px 4px; text-align: center; border: 1px solid #ddd; font-size: 10px;">${getTrans('table.category')}</th>
    `;

    // Add match column headers
    G.rankingMatches.forEach(m => {
      html += `<th style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 9px;">
        ${esc(m.name.substring(0, 12))}
      </th>`;
    });

    html += `
              <th style="padding: 5px 4px; text-align: center; border: 1px solid #ddd; font-weight: bold; background-color: #e8f0f8; font-size: 11px;">
                ${getTrans('results.total')}
              </th>
            </tr>
          </thead>
          <tbody>
    `;

    // Add active competitors
    competitors.forEach(c => {
      const bgColor = c.division_rank === 1 ? '#ffd700' : c.division_rank === 2 ? '#c0c0c0' : c.division_rank === 3 ? '#cd7f32' : '#ffffff';
      html += `<tr style="background-color: ${bgColor}; border-bottom: 1px solid #ddd; page-break-inside: avoid;">
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-weight: bold; font-size: 11px;">${c.division_rank}</td>
        <td style="padding: 4px 2px; text-align: left; border: 1px solid #ddd; font-size: 11px;">
          ${esc(c.name)}${c.female ? ' ♀' : ''}
        </td>
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px;">
          ${c.category ? esc(c.category) : '-'}
        </td>
      `;

      // Add per-match percentages
      G.rankingMatches.forEach(m => {
        const result = c.match_results.find(r => r.match_id === m.id);
        const pct = result ? (result.is_disq ? getTrans('results.dsq') : result.multiplied_pct.toFixed(1) + '%') : '-';
        const opacity = (result?.multiplied_pct || 0) / 100;
        const bgOpacity = Math.min(0.3, opacity * 0.2);
        html += `<td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px; background-color: rgba(26, 95, 180, ${bgOpacity});">
          <strong>${pct}</strong>
        </td>`;
      });

      html += `
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-weight: bold; background-color: #e8f0f8; font-size: 11px;">
          ${c.total_pct.toFixed(1)}%
        </td>
      </tr>`;
    });

    html += `
          </tbody>
        </table>
      </div>
    `;
  });

  html += `</div>`;
  return html;
}

function generateMatchPDFContent() {
  const { match, stages } = G.data;
  const filteredAll = getFiltered();
  
  let html = `
    <style>
      @media print {
        table { border-collapse: collapse; }
        tbody tr { page-break-inside: avoid; }
        table { page-break-inside: avoid; }
      }
    </style>
    <div style="font-family: Arial, sans-serif; padding: 12px; color: #333;">
      <h1 style="text-align: center; margin: 0 0 6px 0; color: #1a5276; font-size: 20px;">${esc(match.name)}</h1>
      <p style="text-align: center; color: #666; margin: 0 0 16px 0; font-size: 12px;">
        ${getTrans('meta.date')}: ${esc(match.date)} | ${getTrans('meta.level')}: L${esc(match.level)} | ${getTrans('meta.stages')}: ${stages.length} | ${getTrans('meta.competitors')}: ${filteredAll.length}
      </p>
  `;

  // Get unique divisions from filtered data only
  const divisions = [...new Set(filteredAll.map(c => c.division))].sort();

  // Build a table for each division
  divisions.forEach((div, divIdx) => {
    const competitorsInDiv = filteredAll
      .filter(c => c.division === div && !c.is_disq)
      .sort((a, b) => (b.total_points_in_division || b.total_points) - (a.total_points_in_division || a.total_points));
    
    const disqInDiv = filteredAll.filter(c => c.division === div && c.is_disq);

    const activeSorted = filteredAll.filter(c => c.division === div && !c.is_disq)
      .sort((a, b) => (b.total_points_in_division || b.total_points) - (a.total_points_in_division || a.total_points));
    const bestPts = activeSorted[0]?.total_points_in_division || activeSorted[0]?.total_points || 0;

    html += `
      <div style="page-break-after: auto; margin-bottom: 16px;">
        <h2 style="font-size: 14px; margin: 0 0 8px 0; padding-bottom: 4px; border-bottom: 2px solid ${getDivisionColor(div)};">
          ${esc(div)} (${competitorsInDiv.length + disqInDiv.length})
        </h2>
        <table style="width: 100%; border-collapse: collapse; margin-bottom: 12px; page-break-inside: avoid;">
          <thead>
            <tr style="background-color: #f0f0f0; border-bottom: 2px solid #999;">
              <th style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px;">Dyw.</th>
              <th style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px;">Og.</th>
              <th style="padding: 4px 2px; text-align: left; border: 1px solid #ddd; font-size: 11px;">${getTrans('table.competitor')}</th>
              <th style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px;">${getTrans('table.category')}</th>
              <th style="padding: 4px 2px; text-align: right; border: 1px solid #ddd; font-size: 10px;">${getTrans('table.points')}</th>
              <th style="padding: 4px 2px; text-align: right; border: 1px solid #ddd; font-size: 10px;">${getTrans('table.time')}</th>
              <th style="padding: 4px 2px; text-align: right; border: 1px solid #ddd; font-size: 10px;">${getTrans('table.hf')}</th>
              <th style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px;">${getTrans('table.percentageDivision')}</th>
            </tr>
          </thead>
          <tbody>
    `;

    // Add active competitors
    competitorsInDiv.forEach((c, idx) => {
      const bgColor = idx === 0 ? '#ffd700' : idx === 1 ? '#c0c0c0' : idx === 2 ? '#cd7f32' : '#ffffff';
      const pts = c.total_points_in_division || c.total_points;
      const divPct = bestPts > 0 ? (pts / bestPts * 100).toFixed(2) : '-';
      
      html += `<tr style="background-color: ${bgColor}; border-bottom: 1px solid #ddd; page-break-inside: avoid;">
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-weight: bold; font-size: 11px;">${idx + 1}</td>
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; color: #999; font-size: 10px;">${c.rank}</td>
        <td style="padding: 4px 2px; text-align: left; border: 1px solid #ddd; font-size: 11px;">
          ${esc(c.name)}${c.female ? ' ♀' : ''}
        </td>
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-size: 10px;">
          ${c.category ? esc(c.category) : '-'}
        </td>
        <td style="padding: 4px 2px; text-align: right; border: 1px solid #ddd; font-family: monospace; font-size: 10px;">
          ${pts.toFixed(4)}
        </td>
        <td style="padding: 4px 2px; text-align: right; border: 1px solid #ddd; font-size: 10px;">
          ${c.total_time.toFixed(2)}s
        </td>
        <td style="padding: 4px 2px; text-align: right; border: 1px solid #ddd; font-family: monospace; font-size: 10px;">
          ${c.overall_hf.toFixed(4)}
        </td>
        <td style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-weight: bold; font-size: 10px;">
          ${divPct}%
        </td>
      </tr>`;
    });

    // Add disqualified competitors
    disqInDiv.forEach(c => {
      html += `<tr style="background-color: #ffe8e8; color: #c0392b; border-bottom: 1px solid #ddd; page-break-inside: avoid;">
        <td colspan="3" style="padding: 4px 2px; text-align: left; border: 1px solid #ddd; font-weight: bold; font-size: 11px;">
          ${getTrans('results.dsq')} - ${esc(c.name)}${c.female ? ' ♀' : ''}
        </td>
        <td colspan="5" style="padding: 4px 2px; text-align: center; border: 1px solid #ddd; font-style: italic; font-size: 10px;">
          ${getTrans('results.disqualified')}
        </td>
      </tr>`;
    });

    html += `
          </tbody>
        </table>
      </div>
    `;
  });

  html += `</div>`;
  return html;
}

function getDivisionColor(div) {
  if (G.division_colors && G.division_colors[div]) {
    return safeColor(G.division_colors[div], '#888');
  }
  if (G.data && G.data.division_colors && G.data.division_colors[div]) {
    return safeColor(G.data.division_colors[div], '#888');
  }

  const colors = {
    'Open':            '#c0392b',
    'Standard':        '#1a5276',
    'Standard Manual': '#6c3483',
    'Modified':        '#1e8449',
  };
  return safeColor(colors[div], '#888');
}

function getCustomDivisionColor(div) {
  if (G.division_colors && G.division_colors[div]) {
    return safeColor(G.division_colors[div], '#555');
  }
  if (G.data && G.data.division_colors && G.data.division_colors[div]) {
    return safeColor(G.data.division_colors[div], '#555');
  }
  return safeColor(DIV_BG[div], '#555');
}

/* ═══════════════════════════════════════════════════════════════════════════
   HELPERS
═══════════════════════════════════════════════════════════════════════════ */
function getStageMaxHF(stageIdx, division) {
  const mhf = G.data.stages[stageIdx].max_hf_by_div;
  return (mhf && mhf[division]) || 0;
}

function esc(s) {
  return String(s ?? '')
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}

// Kolor trafia do atrybutu style — przyjmujemy wyłącznie #RRGGBB
function safeColor(color, fallback) {
  return typeof color === 'string' && /^#[0-9a-fA-F]{6}$/.test(color) ? color : fallback;
}

const DIV_BG = {
  'Open':            '#c0392b',
  'Standard':        '#1a5276',
  'Standard Manual': '#6c3483',
  'Modified':        '#1e8449',
};
function divBadge(div, size) {
  const bg = getCustomDivisionColor(div);
  const fs = size === 'lg' ? 'font-size:.85rem;padding:4px 12px' : 'font-size:.74rem';
  return `<span class="badge-div" style="background:${bg};${fs}">${esc(div)}</span>`;
}

const CAT_BG = {
  'Lady':        '#b03a8c',
  'Senior':      '#c87b20',
  'Super Senior':'#6c757d',
  'Junior':      '#0a7a8e',
  'Super Junior':'#20a070',
};
function catBadge(cat) {
  const bg = CAT_BG[cat];
  if (!bg) return '';
  return `<span class="badge-cat" style="background:${bg}">${esc(cat)}</span>`;
}

function rankEmoji(r) {
  if (r === 1) return '🥇&nbsp;<strong>1</strong>';
  if (r === 2) return '🥈&nbsp;<strong>2</strong>';
  if (r === 3) return '🥉&nbsp;<strong>3</strong>';
  return r;
}

/* ═══════════════════════════════════════════════════════════════════════════
   OBSŁUGA PRZYCISKÓW (CSP nie dopuszcza atrybutów onclick w HTML)
═══════════════════════════════════════════════════════════════════════════ */
const ACTIONS = {
  'toggle-lang':     () => toggleLangPanel(),
  'change-lang':     el => changeLanguage(el.dataset.lang),
  'main-tab':        el => switchMainTab(el.dataset.tab),
  'result-tab':      el => switchTab(el.dataset.tab),
  'copy-url':        el => copyCurrentURL(el),
  'download-pdf':    () => downloadPDF(),
  'download-csv':    () => downloadCSV(),
  'reset':           () => resetUI(),
  'clear-divisions': () => clearDivisionFilters(),
  'clear-category':  () => clearCategoryFilter(),
  'clear-all':       () => clearAllFilters(),
};
document.querySelectorAll('[data-action]').forEach(el => {
  el.onclick = () => ACTIONS[el.dataset.action](el);
});
document.getElementById('f-cat').onchange = () => applyFilters();
