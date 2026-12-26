// Import zawodów: podgląd dywizji, szablony i wyniki wklejone jako tekst.
// Skrypt działa obok admin.js; bez JavaScriptu formularz importu wysyła się od razu.
(function () {
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const SOURCE_LABELS = {
    results: 'z wyników',
    choice: 'wybór ręczny',
    template: 'z szablonu',
    parser: 'nazwa domyślna'
  };
  let templates = [];
  let aliases = {};
  let standardDivisions = [];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  async function request(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: {
        'X-CSRFToken': csrf,
        'X-Requested-With': 'XMLHttpRequest',
        ...(options.headers || {})
      }
    });
    let body = {};
    try { body = await response.json(); } catch (error) { /* np. strona błędu */ }
    if (!response.ok) throw new Error(body.error || `Błąd serwera (${response.status})`);
    return body;
  }

  function sendJson(url, method, data) {
    return request(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data)
    });
  }

  async function loadTemplates() {
    const data = await request('/admin/api/import-templates');
    templates = data.templates;
    aliases = data.aliases;
    standardDivisions = data.standard_divisions.map(d => d.name);
  }

  function divisionSelect(selected, label) {
    const select = el('select', 'form-select form-select-sm');
    select.setAttribute('aria-label', label);
    const names = standardDivisions.includes(selected) || !selected
      ? standardDivisions
      : [selected, ...standardDivisions];
    for (const name of names) {
      const option = el('option', '', name);
      option.value = name;
      option.selected = name === selected;
      select.appendChild(option);
    }
    return select;
  }

  function table(headings) {
    const wrapper = el('div', 'table-responsive');
    const node = el('table', 'table table-sm align-middle mb-2 small');
    const head = el('tr');
    for (const heading of headings) head.appendChild(el('th', '', heading));
    node.appendChild(el('thead', 'table-light')).appendChild(head);
    const body = node.appendChild(el('tbody'));
    wrapper.appendChild(node);
    return { wrapper, body };
  }

  function addRow(body, cells) {
    const row = body.appendChild(el('tr'));
    for (const content of cells) {
      const cell = row.appendChild(el('td'));
      if (content instanceof Node) cell.appendChild(content);
      else cell.textContent = content;
    }
    return row;
  }

  // Podgląd planu: ostrzeżenia, dywizje według DivId i nazwy z wklejonych wyników
  function renderPlan(container, plan, choices, onChange) {
    container.replaceChildren();
    const results = plan.results;
    let summary = `${plan.match.name} — ${plan.firearm}, L${plan.match.level}`;
    if (results) summary += `. Dopasowano ${results.matched} z ${results.total} zawodników.`;
    container.appendChild(el('p', 'fw-semibold mb-2', summary));

    if (plan.warnings.length) {
      const box = container.appendChild(el('div', 'alert alert-warning small mb-2'));
      box.setAttribute('role', 'alert');
      for (const warning of plan.warnings) box.appendChild(el('div', '', warning));
    }

    const divisions = table(['DivId', 'Zawodników', 'Dywizja', 'Skąd']);
    for (const item of plan.divisions) {
      let value;
      if (item.choosable) {
        value = divisionSelect(item.selected, `Dywizja dla DivId ${item.div_id}`);
        value.addEventListener('change', () => {
          choices.div_ids[item.div_id] = value.value;
          onChange();
        });
      } else {
        value = Object.entries(item.assigned).map(([name, count]) =>
          Object.keys(item.assigned).length > 1 ? `${name} (${count})` : name).join(', ');
      }
      addRow(divisions.body, [item.div_id, item.count, value, SOURCE_LABELS[item.source]]);
    }
    container.appendChild(divisions.wrapper);

    if (plan.names.length) {
      const names = table(['Nazwa w wynikach', 'Zawodników', 'Dywizja w aplikacji']);
      for (const item of plan.names) {
        const select = divisionSelect(item.division, `Dywizja dla nazwy ${item.source}`);
        select.addEventListener('change', () => {
          choices.names[item.source] = select.value;
          onChange();
        });
        addRow(names.body, [item.source, item.count, select]);
      }
      container.appendChild(names.wrapper);
    }

    if (results) {
      for (const [title, list] of [
        ['Zawodnicy bez dopasowania', results.unmatched_competitors],
        ['Wiersze wyników bez zawodnika w pliku', results.unknown_rows]
      ]) {
        if (list.length && results.rows) {
          const details = container.appendChild(el('details', 'small mb-2'));
          details.appendChild(el('summary', '', `${title} (${list.length})`));
          details.appendChild(el('div', 'text-muted', list.join(', ')));
        }
      }
    }
  }

  function fillTemplateSelect(select, keepValue) {
    const value = keepValue ?? select.value;
    select.replaceChildren();
    for (const template of templates) {
      const option = el('option', '', template.name);
      option.value = String(template.id);
      select.appendChild(option);
    }
    const none = el('option', '', '— bez szablonu —');
    none.value = '';
    none.defaultSelected = select.id === 'matchTemplate';  // dla form.reset()
    select.appendChild(none);
    select.value = value;
    if (select.selectedIndex < 0) select.selectedIndex = 0;
  }

  // ---------------------------------------------------------------------------
  // Panel z podglądem, wspólny dla importu i zapisanych zawodów
  // ---------------------------------------------------------------------------

  function createPanel({ inputs, preview, result, actions, url, formData, onConfirm, onPlan = () => {} }) {
    let choices = { names: {}, div_ids: {} };
    let sequence = 0;

    function reset() {
      sequence += 1;
      choices = { names: {}, div_ids: {} };
      preview.classList.add('d-none');
      onPlan(null);
    }

    async function show() {
      const current = ++sequence;
      const data = formData();
      data.set('choices', JSON.stringify(choices));
      onPlan(null);
      try {
        await loadTemplates();
        const plan = await request(url(), { method: 'POST', body: data });
        if (current !== sequence) return;  // w międzyczasie zmieniono dane
        renderPlan(result, plan, choices, show);
        actions.textContent = plan.warnings.length ? onConfirm.warningLabel : onConfirm.label;
        actions.disabled = false;
        onPlan(plan);
      } catch (error) {
        if (current !== sequence) return;
        result.replaceChildren(el('div', 'alert alert-danger small mb-2', error.message));
        actions.disabled = true;
      }
      preview.classList.remove('d-none');
    }

    for (const input of inputs) {
      input.addEventListener('input', reset);
      input.addEventListener('change', reset);
    }
    return { show, reset, choices: () => JSON.stringify(choices) };
  }

  const uploadForm = document.getElementById('uploadForm');
  if (uploadForm) {
    // Kreator: 1. plik → 2. dywizje → 3. publikacja
    const next = document.getElementById('uploadNext');
    const summary = document.getElementById('uploadSummary');
    let typing;

    function goTo(step) {
      uploadForm.dataset.current = String(step);
      [...document.getElementById('wizardSteps').children].forEach((item, i) => {
        item.className = i + 1 === step ? 'on' : (i + 1 < step ? 'done' : '');
        item.toggleAttribute('aria-current', i + 1 === step);
      });
    }

    function summarise(plan) {
      next.disabled = !plan;
      summary.replaceChildren();
      if (!plan) return;
      const ranking = uploadForm.elements.ranking_id;
      const count = plan.divisions.reduce((sum, item) => sum + item.count, 0);
      summary.appendChild(el('p', 'fw-semibold mb-1', plan.match.name));
      summary.appendChild(el('p', 'text-muted', [
        `${count} zawodników`, plan.firearm, `L${plan.match.level}`,
        `ranking: ${ranking.options[ranking.selectedIndex].text}`
      ].join(' · ')));
      if (plan.warnings.length) {
        const box = summary.appendChild(el('div', 'alert alert-warning small'));
        for (const warning of plan.warnings) box.appendChild(el('div', '', warning));
      }
    }

    const panel = createPanel({
      inputs: ['file', 'template_id', 'results'].map(name => uploadForm.elements[name]),
      preview: document.getElementById('uploadPreview'),
      result: document.getElementById('uploadPlan'),
      actions: document.getElementById('uploadConfirm'),
      url: () => '/admin/api/import/preview',
      formData: () => new FormData(uploadForm),
      onConfirm: { label: 'Importuj', warningLabel: 'Importuj mimo to' },
      onPlan: summarise
    });

    uploadForm.classList.add('wizard');
    goTo(1);
    uploadForm.addEventListener('submit', event => {
      event.preventDefault();
      goTo(2);
      panel.show();
    });
    // Po wklejeniu wyników podgląd odświeża się sam
    uploadForm.elements.results.addEventListener('input', () => {
      clearTimeout(typing);
      typing = setTimeout(() => panel.show(), 500);
    });
    // Ranking nie zmienia dywizji, ale pojawia się w podsumowaniu
    uploadForm.elements.ranking_id.addEventListener('change', panel.reset);
    uploadForm.querySelectorAll('[data-goto]').forEach(button => {
      button.addEventListener('click', () => goTo(Number(button.dataset.goto)));
    });
    document.getElementById('uploadConfirm').addEventListener('click', () => {
      if (!uploadForm.reportValidity()) return;
      uploadForm.elements.choices.value = panel.choices();
      uploadForm.submit();  // nie wywołuje zdarzenia submit
    });
  }

  // ---------------------------------------------------------------------------
  // Zapisane zawody (zakładka „Mapowanie Dywizji”)
  // ---------------------------------------------------------------------------

  const matchSelect = document.getElementById('divisionsMatchSelect');
  const matchCard = document.getElementById('matchDivisionsCard');
  if (matchSelect && matchCard) {
    const form = document.getElementById('matchDivisionsForm');
    const status = document.getElementById('matchDivisionsStatus');
    const apply = document.getElementById('matchDivisionsApply');
    let applying = false;
    const panel = createPanel({
      inputs: ['template_id', 'results'].map(name => form.elements[name]),
      preview: document.getElementById('matchDivisionsPreview'),
      result: document.getElementById('matchDivisionsPlan'),
      actions: apply,
      url: () => `/admin/api/matches/${encodeURIComponent(matchSelect.value)}/divisions`,
      formData: () => new FormData(form),
      onConfirm: { label: 'Zapisz dywizje', warningLabel: 'Zapisz mimo to' }
    });

    form.addEventListener('submit', event => {
      event.preventDefault();
      status.textContent = '';
      panel.show();
    });

    apply.addEventListener('click', async () => {
      const data = new FormData(form);
      data.set('choices', panel.choices());
      data.set('apply', '1');
      apply.disabled = true;
      try {
        const matchId = matchSelect.value;
        const saved = await request(`/admin/api/matches/${encodeURIComponent(matchId)}/divisions`,
          { method: 'POST', body: data });
        status.textContent = `Zapisano. Zmieniono dywizję ${saved.changed} zawodnikom.`;
        form.reset();
        panel.reset();
        await refreshTemplates();
        applying = true;
        matchSelect.dispatchEvent(new Event('change'));  // odświeża tabelę mapowań
        applying = false;
      } catch (error) {
        status.textContent = error.message;
        apply.disabled = false;
      }
    });

    matchSelect.addEventListener('change', () => {
      matchCard.classList.toggle('d-none', !matchSelect.value);
      if (applying) return;
      status.textContent = '';
      form.reset();
      panel.reset();
    });
  }

  // ---------------------------------------------------------------------------
  // Edytor szablonów i zapamiętane nazwy
  // ---------------------------------------------------------------------------

  const editor = document.getElementById('templateEditor');
  const picker = document.getElementById('templatePicker');
  const rows = document.getElementById('templateRows');
  const editorStatus = document.getElementById('templateStatus');

  function addTemplateRow(entry = { div_id: '', division: '', ambiguous: false }) {
    const divId = el('input', 'form-control form-control-sm');
    divId.type = 'number';
    divId.min = '1';
    divId.value = entry.div_id;
    divId.dataset.field = 'div_id';
    divId.setAttribute('aria-label', 'DivId');
    const division = divisionSelect(entry.division, 'Dywizja');
    division.dataset.field = 'division';
    const ambiguous = el('input', 'form-check-input');
    ambiguous.type = 'checkbox';
    ambiguous.checked = entry.ambiguous;
    ambiguous.dataset.field = 'ambiguous';
    ambiguous.setAttribute('aria-label', 'Niejednoznaczny');
    const remove = el('button', 'btn btn-sm btn-outline-danger', 'Usuń');
    remove.type = 'button';
    const row = addRow(rows, [divId, division, ambiguous, remove]);
    remove.addEventListener('click', () => row.remove());
  }

  function showTemplate() {
    const template = templates.find(t => String(t.id) === picker.value);
    editor.elements.name.value = template ? template.name : '';
    editor.elements.firearm_id.value = template && template.firearm_id ? template.firearm_id : '';
    rows.replaceChildren();
    (template ? template.divisions : []).forEach(addTemplateRow);
    document.getElementById('templateDelete').disabled = !template;
  }

  function renderAliases() {
    const list = document.getElementById('aliasList');
    list.replaceChildren();
    for (const [source, division] of Object.entries(aliases)) {
      const item = list.appendChild(el('li', 'list-group-item d-flex justify-content-between align-items-center'));
      item.appendChild(el('span', '', `${source} → ${division}`));
      const remove = item.appendChild(el('button', 'btn btn-sm btn-outline-danger', 'Usuń'));
      remove.type = 'button';
      remove.addEventListener('click', () => editorAction(async () => {
        await sendJson('/admin/api/division-aliases', 'DELETE', { source });
        await refreshTemplates();
      }));
    }
  }

  async function refreshTemplates(selected) {
    await loadTemplates();
    for (const select of document.querySelectorAll('select[name="template_id"]')) {
      fillTemplateSelect(select);
    }
    const value = selected ?? picker.value;
    picker.replaceChildren();
    for (const template of templates) {
      const option = el('option', '', template.name);
      option.value = String(template.id);
      picker.appendChild(option);
    }
    const fresh = el('option', '', '+ nowy szablon');
    fresh.value = 'new';
    picker.appendChild(fresh);
    picker.value = String(value);
    if (picker.selectedIndex < 0) picker.selectedIndex = 0;
    showTemplate();
    renderAliases();
  }

  async function editorAction(action) {
    editorStatus.textContent = '';
    try {
      await action();
    } catch (error) {
      editorStatus.textContent = error.message;
    }
  }

  if (editor) {
    picker.addEventListener('change', showTemplate);
    document.getElementById('templateAddRow').addEventListener('click', () => addTemplateRow());

    editor.addEventListener('submit', event => {
      event.preventDefault();
      editorAction(async () => {
        const data = {
          name: editor.elements.name.value,
          firearm_id: editor.elements.firearm_id.value || null,
          divisions: [...rows.children].map(row => ({
            div_id: row.querySelector('[data-field="div_id"]').value,
            division: row.querySelector('[data-field="division"]').value,
            ambiguous: row.querySelector('[data-field="ambiguous"]').checked
          }))
        };
        const isNew = picker.value === 'new';
        const saved = await sendJson(
          isNew ? '/admin/api/import-templates' : `/admin/api/import-templates/${picker.value}`,
          isNew ? 'POST' : 'PUT', data);
        await refreshTemplates(saved.id);
        editorStatus.textContent = 'Zapisano szablon.';
      });
    });

    document.getElementById('templateDelete').addEventListener('click', () => {
      if (!confirm(`Usunąć szablon „${editor.elements.name.value}”?`)) return;
      editorAction(async () => {
        await request(`/admin/api/import-templates/${picker.value}`, { method: 'DELETE' });
        await refreshTemplates('');
        editorStatus.textContent = 'Usunięto szablon.';
      });
    });

    document.getElementById('divisions-tab').addEventListener('shown.bs.tab',
      () => editorAction(() => refreshTemplates()));
    if (document.getElementById('divisions').classList.contains('active')) {
      editorAction(() => refreshTemplates());
    }
  }
})();
