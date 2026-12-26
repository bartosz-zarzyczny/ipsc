  function showAdminTab(tabName) {
    const button = document.getElementById(tabName + '-tab');
    if (!button) {
      return;
    }

    const tab = bootstrap.Tab.getOrCreateInstance(button);
    tab.show();
  }

  window.addEventListener('load', function() {
    const tab = new URLSearchParams(window.location.search).get('tab');
    if (!tab) {
      return;
    }
    showAdminTab(tab);
  });
  
  // Inicjalizuj DOM elements dla divisions zaraz po załadowaniu strony
  window.addEventListener('load', function() {
    setTimeout(() => {
      initializeDOMElements();
    }, 100);
  });
  
  // ========================================================================
  // Competitors Tab
  // ========================================================================
  
  const competitorsMatchSelect = document.getElementById('competitorsMatchSelect');
  const competitorsList = document.getElementById('competitorsList');
  const competitorsContainer = document.getElementById('competitorsContainer');
  const noCompetitorsMessage = document.getElementById('noCompetitorsMessage');
  
  competitorsMatchSelect.addEventListener('change', async function() {
    const matchId = this.value;
    
    if (!matchId) {
      competitorsContainer.style.display = 'none';
      noCompetitorsMessage.style.display = 'none';
      competitorsList.innerHTML = '';
      return;
    }
    
    try {
      const response = await fetch(`/admin/api/competitors/${matchId}`);
      if (!response.ok) {
        alert('Błąd wczytywania zawodników');
        return;
      }
      
      const data = await response.json();
      const competitors = data.competitors || [];
      
      if (competitors.length === 0) {
        competitorsContainer.style.display = 'none';
        noCompetitorsMessage.style.display = 'block';
        return;
      }
      
      // Zbuduj tabelę zawodników
      renderCompetitorsTable(matchId, competitors);
      showRegionListStatus(data.region_list, competitors);
      competitorsContainer.style.display = 'block';
      noCompetitorsMessage.style.display = 'none';
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd wczytywania zawodników');
    }
  });
  
  function getCsrfToken() {
    return document.querySelector('meta[name="csrf-token"]').getAttribute('content');
  }

  function createIcon(iconClass) {
    const icon = document.createElement('i');
    icon.className = iconClass;
    return icon;
  }

  function createActionButton(buttonClass, iconClass, label, onClick) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = buttonClass;
    button.appendChild(createIcon(iconClass));
    if (label) {
      button.appendChild(document.createTextNode(` ${label}`));
    }
    button.addEventListener('click', onClick);
    return button;
  }

  function clearElement(element) {
    while (element.firstChild) {
      element.removeChild(element.firstChild);
    }
  }

  function escapeSelectorValue(value) {
    if (window.CSS && typeof window.CSS.escape === 'function') {
      return window.CSS.escape(String(value));
    }
    return String(value).replace(/\\/g, '\\\\').replace(/"/g, '\\"');
  }

  function showRegionListStatus(list, competitors) {
    const status = document.getElementById('regionListStatus');
    const outside = competitors.filter(c => c.on_region_list === false).length;
    let text = '';
    if (list && list.error) {
      text = `${list.error}. Zawodnicy nie zostali sprawdzeni.`;
    } else if (list && list.enabled) {
      text = `Spoza listy regionu (oznaczeni na fioletowo): ${outside} z ${competitors.length}.`;
    }
    status.textContent = text;
  }

  function renderCompetitorsTable(matchId, competitors) {
    // Kategorie domyślne dostępne zawsze
    const defaultCategories = ['Senior', 'Super Senior', 'Grand Senior', 'Junior', 'Lady', 'Senior Lady'];
    
    // Zbierz wszystkie dostępne kategorie z zawodników
    const categoriesSet = new Set(defaultCategories);
    competitors.forEach(c => {
      if (c.category) categoriesSet.add(c.category);
    });
    const categories = Array.from(categoriesSet).sort();

    clearElement(competitorsList);

    competitors.forEach((c, idx) => {
      const row = document.createElement('tr');
      if (c.on_region_list === false) {
        row.className = 'not-on-region-list';
        row.title = 'Nie ma na liście zawodników regionu';
      }

      const indexCell = document.createElement('td');
      indexCell.textContent = String(idx + 1);
      row.appendChild(indexCell);

      const compIdCell = document.createElement('td');
      compIdCell.className = 'text-muted small';
      compIdCell.textContent = String(c.comp_id ?? '');
      row.appendChild(compIdCell);

      const firstNameCell = document.createElement('td');
      const firstNameInput = document.createElement('input');
      firstNameInput.type = 'text';
      firstNameInput.className = 'form-control form-control-sm competitor-firstName';
      firstNameInput.value = c.firstname || '';
      firstNameInput.dataset.compId = String(c.comp_id ?? '');
      firstNameInput.dataset.matchId = String(matchId);
      firstNameInput.placeholder = 'Imię';
      firstNameCell.appendChild(firstNameInput);
      row.appendChild(firstNameCell);

      const lastNameCell = document.createElement('td');
      const lastNameInput = document.createElement('input');
      lastNameInput.type = 'text';
      lastNameInput.className = 'form-control form-control-sm competitor-lastName';
      lastNameInput.value = c.lastname || '';
      lastNameInput.dataset.compId = String(c.comp_id ?? '');
      lastNameInput.dataset.matchId = String(matchId);
      lastNameInput.placeholder = 'Nazwisko';
      lastNameCell.appendChild(lastNameInput);
      row.appendChild(lastNameCell);

      const divisionCell = document.createElement('td');
      divisionCell.textContent = c.division || '';
      row.appendChild(divisionCell);

      const categoryCell = document.createElement('td');
      const categorySelect = document.createElement('select');
      categorySelect.className = 'form-control form-control-sm competitor-category';
      categorySelect.dataset.compId = String(c.comp_id ?? '');
      categorySelect.dataset.matchId = String(matchId);

      const emptyOption = document.createElement('option');
      emptyOption.value = '';
      categorySelect.appendChild(emptyOption);

      categories.forEach(cat => {
        const option = document.createElement('option');
        option.value = cat;
        option.textContent = cat;
        option.selected = c.category === cat;
        categorySelect.appendChild(option);
      });

      categoryCell.appendChild(categorySelect);
      row.appendChild(categoryCell);

      const actionsCell = document.createElement('td');
      actionsCell.className = 'text-end';
      const fullName = `${c.firstname || ''} ${c.lastname || ''}`.trim();

      actionsCell.appendChild(
        createActionButton('btn btn-sm btn-success', 'bi bi-check-lg', 'Zapisz', () => {
          saveCompetitor(String(matchId), String(c.comp_id ?? ''));
        })
      );
      actionsCell.appendChild(document.createTextNode(' '));
      actionsCell.appendChild(
        createActionButton('btn btn-sm btn-danger', 'bi bi-trash', 'Usuń', () => {
          deleteCompetitor(String(matchId), String(c.comp_id ?? ''), fullName);
        })
      );

      row.appendChild(actionsCell);
      // Podpisy pól w widoku na telefon (admin.css)
      ['Lp.', 'ID', 'Imię', 'Nazwisko', 'Dywizja', 'Kategoria'].forEach((label, i) => {
        row.children[i].dataset.label = label;
      });
      competitorsList.appendChild(row);
    });
  }
  
  async function saveCompetitor(matchId, compId) {
    const safeCompId = escapeSelectorValue(compId);
    const firstNameInput = document.querySelector(`input.competitor-firstName[data-comp-id="${safeCompId}"]`);
    const lastNameInput = document.querySelector(`input.competitor-lastName[data-comp-id="${safeCompId}"]`);
    const categorySelect = document.querySelector(`select.competitor-category[data-comp-id="${safeCompId}"]`);
    
    if (!firstNameInput || !lastNameInput) {
      alert('Nie znaleziono pol do edycji');
      return;
    }
    
    const firstname = firstNameInput.value.trim();
    const lastname = lastNameInput.value.trim();
    const category = categorySelect ? categorySelect.value : '';
    
    if (!firstname || !lastname) {
      alert('Imię i nazwisko nie mogą być puste');
      return;
    }
    
    try {
      const response = await fetch(`/admin/api/competitors/${matchId}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrfToken(),
        },
        body: JSON.stringify({
          comp_id: compId,
          firstname: firstname,
          lastname: lastname,
          category: category,
        }),
      });
      
      const data = await response.json();
      
      if (!response.ok) {
        alert(`Błąd: ${data.error || 'Nie udało się zapisać zmian'}`);
        return;
      }
      
      alert('Zawodnik zaktualizowany');
      // Odśwież listę zawodników
      competitorsMatchSelect.dispatchEvent(new Event('change'));
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas zapisywania');
    }
  }
  
  async function deleteCompetitor(matchId, compId, compName) {
    if (!confirm(`Czy na pewno usunąć zawodnika "${compName}"?`)) {
      return;
    }
    
    try {
      const response = await fetch(`/admin/api/competitors/${matchId}/${compId}`, {
        method: 'DELETE',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': getCsrfToken(),
        },
      });
      
      const data = await response.json();
      
      if (!response.ok) {
        alert(`Błąd: ${data.error || 'Nie udało się usunąć zawodnika'}`);
        return;
      }
      
      alert('Zawodnik usunięty');
      // Odśwież listę zawodników
      competitorsMatchSelect.dispatchEvent(new Event('change'));
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas usuwania');
    }
  }
  
  // ========================================================================
  // Łączenie zawodników w rankingu
  // ========================================================================

  const identityRanking = document.getElementById('identityRanking');
  const identityFilter = document.getElementById('identityFilter');
  const identityRows = document.getElementById('identityRows');
  const identitySave = document.getElementById('identitySave');
  let identityPersons = [];
  let identitySelected = new Map(); // "match_id/comp_id" → start

  function textElement(tag, className, text) {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
  }

  async function identityRequest(path, options) {
    const response = await fetch(`/admin/api/rankings/${identityRanking.value}/identities${path}`, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || response.statusText);
    }
    return data;
  }

  async function loadIdentities() {
    identitySelected = new Map();
    identityPersons = [];
    const rankingId = identityRanking.value;
    if (rankingId) {
      try {
        const data = await identityRequest('');
        if (rankingId !== identityRanking.value) return;
        identityPersons = data.persons;
      } catch (err) {
        alert(`Błąd: ${err.message}`);
      }
    }
    renderIdentities();
  }

  function renderIdentities() {
    const needle = identityFilter.value.trim().toLowerCase();
    clearElement(identityRows);
    identitySave.disabled = identitySelected.size === 0;

    identityPersons
      .filter(p => !needle || [p.name, ...p.entries.map(e => e.name)].some(n => n.toLowerCase().includes(needle)))
      .forEach(person => {
        const row = document.createElement('tr');

        const nameCell = document.createElement('td');
        nameCell.appendChild(textElement('div', 'fw-semibold', person.name));
        nameCell.appendChild(textElement('div', 'small text-muted', person.division));
        if (person.group_id !== null) {
          nameCell.appendChild(textElement('span', 'badge bg-info text-dark', 'ustawione ręcznie'));
        }
        if (person.needs_review) {
          nameCell.appendChild(textElement('span', 'badge bg-warning text-dark', 'do rozstrzygnięcia'));
        }
        row.appendChild(nameCell);

        const entriesCell = document.createElement('td');
        person.entries.forEach(entry => {
          const key = `${entry.match_id}/${entry.comp_id}`;
          const label = textElement('label', 'form-check mb-0 small', '');
          const box = document.createElement('input');
          box.type = 'checkbox';
          box.className = 'form-check-input identity-entry';
          box.checked = identitySelected.has(key);
          box.addEventListener('change', () => {
            if (box.checked) {
              identitySelected.set(key, { match_id: entry.match_id, comp_id: entry.comp_id });
            } else {
              identitySelected.delete(key);
            }
            identitySave.disabled = identitySelected.size === 0;
          });
          label.appendChild(box);
          const details = [entry.match_name, entry.name, entry.division, entry.category, `nr ${entry.comp_id}`];
          label.appendChild(textElement('span', 'form-check-label', details.filter(Boolean).join(' · ')));
          entriesCell.appendChild(label);
        });
        row.appendChild(entriesCell);

        const actionsCell = textElement('td', 'text-end', '');
        if (person.group_id !== null) {
          actionsCell.appendChild(createActionButton(
            'btn btn-sm btn-outline-secondary identity-undo', 'bi bi-arrow-counterclockwise', 'Cofnij',
            () => undoIdentity(person.group_id)
          ));
        }
        row.appendChild(actionsCell);
        identityRows.appendChild(row);
      });
  }

  async function saveIdentity() {
    identitySave.disabled = true;
    try {
      await identityRequest('', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({ entries: Array.from(identitySelected.values()) }),
      });
    } catch (err) {
      alert(`Błąd: ${err.message}`);
      identitySave.disabled = false;
      return;
    }
    await loadIdentities();
  }

  async function undoIdentity(groupId) {
    try {
      await identityRequest(`/${groupId}`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': getCsrfToken() },
      });
    } catch (err) {
      alert(`Błąd: ${err.message}`);
    }
    await loadIdentities();
  }

  if (identityRanking) {
    identityRanking.addEventListener('change', loadIdentities);
    identityFilter.addEventListener('input', renderIdentities);
    identitySave.addEventListener('click', saveIdentity);
  }

  // ========================================================================
  // Divisions Mapping Tab
  // ========================================================================
  
  let availableDivisions = [];
  let standardDivisionsMap = {}; // {id: name}
  
  // Zmienne będą zainicjalizowane podczas ładowania
  let divisionsMatchSelect;
  let divisionsMappingList;
  let divisionsContainer;
  let noDivisionsMessage;
  
  function initializeDOMElements() {
    divisionsMatchSelect = document.getElementById('divisionsMatchSelect');
    divisionsMappingList = document.getElementById('divisionsMappingList');
    divisionsContainer = document.getElementById('divisionsContainer');
    noDivisionsMessage = document.getElementById('noDivisionsMessage');
    
    if (!divisionsMatchSelect) {
      console.error('Nie znaleziono elementów divisions');
      return;
    }
    
    // Dodaj listener do selektora zawodów
    divisionsMatchSelect.addEventListener('change', () => {
      handleDivisionsMatchChange();
    });
    
    console.log('✓ Elementy divisions zainicjalizowane');
  }
  
  // Załaduj sve podatke o zavodima pri učitavanju
  async function initializeDivisionsTab() {
    try {
      // Najpierw wczytaj standardowe dywizje.
      console.log('🔄 Inicjalizacja zakładki Mapowanie Dywizji...');
      const response = await fetch('/admin/api/divisions-mapping');
      if (!response.ok) {
        console.error('❌ Błąd HTTP wczytywania mapowań dywizji:', response.status);
        return;
      }
      
      const data = await response.json();
      console.log('📦 Odpowiedź API:', data);
      console.log('📊 standard_divisions type:', typeof data.standard_divisions, 'length:', Array.isArray(data.standard_divisions) ? data.standard_divisions.length : 'N/A');
      
      availableDivisions = data.standard_divisions || [];
      console.log(`✅ Załadowano dywizje: ${availableDivisions.length} pozycji`);
      console.log('Dywizje:', availableDivisions);
      
      // Kreiraj mapu standardnih dywizja za lakši pristup
      standardDivisionsMap = {};
      availableDivisions.forEach(div => {
        standardDivisionsMap[div.id] = div.name;
      });
      console.log('✓ Standardowe dywizje załadowane');
    } catch (err) {
      console.error('❌ Błąd inicjalizacji:', err);
    }
  }
  
  function getRandomDivisionColor() {
    const palette = [
      '#e74c3c', '#8e44ad', '#3498db', '#16a085', '#f39c12', '#d35400', '#2c3e50', '#27ae60', '#2980b9', '#7f8c8d'
    ];
    return palette[Math.floor(Math.random() * palette.length)];
  }

  // Obsługuj zmianę selektora zawodów
  async function handleDivisionsMatchChange() {
    const matchId = divisionsMatchSelect.value;
    
    if (!matchId) {
      divisionsContainer.style.display = 'none';
      noDivisionsMessage.style.display = 'none';
      divisionsMappingList.innerHTML = '';
      return;
    }
    
    try {
      // Upewnij się że dostępne dywizje są załadowane
      if (availableDivisions.length === 0) {
        console.log('⚠️  Przeładowuję dostępne dywizje...');
        const response = await fetch('/admin/api/divisions-mapping');
        if (!response.ok) {
          console.error('❌ Błąd HTTP wczytywania mapowań dywizji:', response.status);
          return;
        }
        const data = await response.json();
        console.log('📦 Odpowiedź API (reload):', data);
        console.log('📊 standard_divisions length:', Array.isArray(data.standard_divisions) ? data.standard_divisions.length : 'NOT ARRAY');
        
        availableDivisions = data.standard_divisions || [];
        standardDivisionsMap = {};
        console.log(`✅ Załadowano dywizje po reloadzie: ${availableDivisions.length}`);
        availableDivisions.forEach(div => {
          standardDivisionsMap[div.id] = div.name;
        });
      }
      
      // Pobierz mapowania
      const mappingsResponse = await fetch(`/admin/api/divisions-mapping?match_id=${encodeURIComponent(matchId)}`);
      const mappingsData = await mappingsResponse.json();
      const currentMappings = mappingsData.mappings || {};
      
      console.log(`Mapowania dla zawodów ${matchId}:`, currentMappings);
      console.log(`Dostępne dywizje ${availableDivisions.length}:`, availableDivisions);
      
      // Zbierz unikalne dywizje z wybranego zawodu
      const competitorsResponse = await fetch(`/admin/api/competitors/${matchId}`);
      if (!competitorsResponse.ok) {
        console.warn(`Brak danych zawodników dla zawodów ID ${matchId}`);
        divisionsContainer.style.display = 'none';
        noDivisionsMessage.style.display = 'block';
        return;
      }
      const competitorsData = await competitorsResponse.json();
      const competitors = competitorsData.competitors || [];
      
      const divisionsInMatch = new Set();
      competitors.forEach(comp => {
        if (comp.division) {
          divisionsInMatch.add(comp.division);
        }
      });
      
      const divisions = Array.from(divisionsInMatch).sort();
      console.log(`Dywizje w zawodach: ${divisions.join(', ')}`);
      
      if (divisions.length === 0) {
        divisionsContainer.style.display = 'none';
        noDivisionsMessage.style.display = 'block';
        return;
      }
      
      noDivisionsMessage.style.display = 'none';
      clearElement(divisionsMappingList);

      divisions.forEach(div => {
        const mappingInfo = currentMappings[div] || {};
        const mappedId = mappingInfo.mapped_division_id;
        const mappedColor = mappingInfo.color || getRandomDivisionColor();
        const mappedName = mappedId ? standardDivisionsMap[mappedId] : '';

        // Debug: wypisz co się buduje
        console.log(`🔨 Building row for: ${div}, mappedId: ${mappedId}, mappedName: ${mappedName}, color: ${mappedColor}`);
        console.log(`   Available divisions for options: ${availableDivisions.length}`);

        const row = document.createElement('tr');

        const sourceCell = document.createElement('td');
        sourceCell.className = 'fw-semibold';
        sourceCell.textContent = div;
        row.appendChild(sourceCell);

        const selectCell = document.createElement('td');
        const select = document.createElement('select');
        select.className = 'form-select form-select-sm division-mapping-select';
        select.dataset.source = div;
        select.addEventListener('change', () => updateDivisionMapping(select));

        const emptyOption = document.createElement('option');
        emptyOption.value = '';
        emptyOption.textContent = '— brak mapowania —';
        select.appendChild(emptyOption);

        availableDivisions.forEach(stdDiv => {
          const option = document.createElement('option');
          option.value = String(stdDiv.id);
          option.textContent = stdDiv.name;
          option.selected = Boolean(mappedId) && (mappedId == stdDiv.id || parseInt(mappedId, 10) == stdDiv.id);
          select.appendChild(option);
        });

        selectCell.appendChild(select);
        row.appendChild(selectCell);

        const colorCell = document.createElement('td');
        const colorInput = document.createElement('input');
        colorInput.type = 'color';
        colorInput.className = 'form-control form-control-color form-control-sm division-color-input';
        colorInput.dataset.source = div;
        colorInput.value = mappedColor;
        colorInput.title = 'Wybierz kolor oznaczenia dywizji';
        colorInput.addEventListener('change', () => updateDivisionMapping(colorInput));
        colorCell.appendChild(colorInput);
        row.appendChild(colorCell);

        const actionsCell = document.createElement('td');
        actionsCell.className = 'text-end';
        actionsCell.appendChild(
          createActionButton('btn btn-sm btn-outline-danger', 'bi bi-x-lg', 'Wyczyść', () => {
            clearDivisionMapping(div);
          })
        );
        row.appendChild(actionsCell);

        divisionsMappingList.appendChild(row);
      });
      
      console.log('✓ Selectorami zbudowane pomyślnie');
      divisionsContainer.style.display = 'block';
    } catch (err) {
      console.error('Błąd przy zmianie zawodów:', err);
      noDivisionsMessage.style.display = 'block';
    }
  };
  
  async function updateDivisionMapping(elem) {
    const matchId = divisionsMatchSelect.value;
    const sourceDiv = elem.getAttribute('data-source');

    const row = elem.closest('tr');
    if (!row) return;

    const select = row.querySelector('.division-mapping-select');
    const colorInput = row.querySelector('.division-color-input');

    const mappedDivisionId = select ? select.value : null;
    const mappedDivisionColor = colorInput ? colorInput.value : null;

    try {
      const response = await fetch('/admin/api/divisions-mapping', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({
          match_id: matchId,
          source_division: sourceDiv,
          mapped_division_id: mappedDivisionId || null,
          mapped_division_color: mappedDivisionColor || null
        })
      });

      let data;
      try {
        data = await response.json();
      } catch (e) {
        data = { error: await response.text() };
      }
      if (!response.ok) {
        console.error('API error:', response.status, data);
        alert(`Błąd: ${data.error || 'Nie udało się zapisać mapowania'}`);
        return;
      }

      // Odśwież widok
      divisionsMatchSelect.dispatchEvent(new Event('change'));
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas zapisywania mapowania');
    }
  }
  
  async function saveAllDivisionMappings() {
    const matchId = divisionsMatchSelect.value;
    if (!matchId) {
      alert('Wybierz najpierw zawody.');
      return;
    }

    const rows = Array.from(document.querySelectorAll('#divisionsMappingList tr'));
    if (!rows.length) {
      alert('Brak dywizji do zapisania.');
      return;
    }

    const saves = rows.map(async row => {
      const sourceDiv = row.querySelector('.division-mapping-select')?.getAttribute('data-source');
      const mappedDivisionId = row.querySelector('.division-mapping-select')?.value || null;
      const mappedDivisionColor = row.querySelector('.division-color-input')?.value || null;

      if (!sourceDiv) return {ok:true};

      const response = await fetch('/admin/api/divisions-mapping', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({
          match_id: matchId,
          source_division: sourceDiv,
          mapped_division_id: mappedDivisionId || null,
          mapped_division_color: mappedDivisionColor || null
        })
      });
      if (response.ok) return {ok:true};
      let data;
      try {
        data = await response.json();
      } catch (_e) {
        data = { error: await response.text() };
      }
      return {ok:false, data};
    });

    const results = await Promise.all(saves);
    const failed = results.filter(r => !r.ok);
    if (failed.length > 0) {
      console.error('Niektóre zapisy się nie powiodły:', failed);
      alert(`Niektóre ustawienia nie mogły zostać zapisane (${failed.length}/${results.length}). Sprawdź konsolę.`);
      return;
    }

    alert('Wszystkie mapowania zostały zapisane.');
    divisionsMatchSelect.dispatchEvent(new Event('change'));
  }

  async function copyDivisionMappings() {
    const targetId = divisionsMatchSelect.value;
    const sourceId = document.getElementById('divisionsMatchCopySelect').value;

    if (!targetId) {
      alert('Wybierz najpierw zawody docelowe do mapowania.');
      return;
    }
    if (!sourceId) {
      alert('Wybierz zawody źródłowe do skopiowania mapowania.');
      return;
    }
    if (sourceId === targetId) {
      alert('Źródłowe i docelowe zawody nie mogą być takie same.');
      return;
    }

    try {
      const response = await fetch('/admin/api/divisions-mapping/copy', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({ source_match_id: sourceId, target_match_id: targetId })
      });
      let data;
      try {
        data = await response.json();
      } catch (parseErr) {
        const text = await response.text();
        console.error('Nieprawidłowy JSON w odpowiedzi:', text);
        throw new Error(`Serwer zwrócił nieprawidłową odpowiedź: ${response.status}`);
      }
      if (!response.ok) {
        alert(`Błąd kopiowania: ${data.error || 'Nie udało się skopiować mapowania'}`);
        return;
      }
      alert(data.message || 'Mapowania zostały skopiowane');
      // Przeładuj widok docelowego zawodów
      divisionsMatchSelect.dispatchEvent(new Event('change'));
    } catch (err) {
      console.error('Błąd kopiowania mapowania:', err);
      alert(err.message || 'Błąd po stronie serwera przy kopiowaniu mapowania');
    }
  }

  async function clearDivisionMapping(sourceDiv) {
    if (!confirm(`Wyczyścić mapowanie dla "${sourceDiv}"?`)) return;
    const matchId = divisionsMatchSelect.value;
    
    try {
      const response = await fetch('/admin/api/divisions-mapping', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({
          match_id: matchId,
          source_division: sourceDiv,
          mapped_division_id: null,
          mapped_division_color: null
        })
      });
      
      if (!response.ok) {
        alert('Błąd podczas czyszczenia mapowania');
        return;
      }
      
      // Odśwież widok
      divisionsMatchSelect.dispatchEvent(new Event('change'));
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas czyszczenia mapowania');
    }
  }
  
  // Wczytaj mapowania dywizji gdy zakładka się pokaże
  document.getElementById('divisions-tab').addEventListener('shown.bs.tab', function() {
    initializeDOMElements();
    initializeDivisionsTab();
  });
  
  // Edytowanie Standardowych Dywizji
  async function loadStandardDivisions() {
    try {
      const response = await fetch('/admin/api/standard-divisions');
      if (!response.ok) {
        console.error('Błąd ładowania dywizji');
        return;
      }
      
      const data = await response.json();
      const divisions = data.standard_divisions || [];
      
      const table = document.getElementById('standardDivisionsTable');
      const loadingMsg = document.getElementById('divisionsLoadingMsg');
      
      if (divisions.length === 0) {
        table.innerHTML = '<tr><td colspan="4" class="text-muted text-center">Brak dywizji</td></tr>';
        loadingMsg.style.display = 'none';
        return;
      }

      clearElement(table);

      divisions.forEach(div => {
        const row = document.createElement('tr');

        const idCell = document.createElement('td');
        idCell.className = 'fw-semibold';
        idCell.textContent = `#${div.id}`;
        row.appendChild(idCell);

        const nameCell = document.createElement('td');
        nameCell.textContent = div.name;
        row.appendChild(nameCell);

        const descriptionCell = document.createElement('td');
        const descriptionSmall = document.createElement('small');
        descriptionSmall.className = 'text-muted';
        descriptionSmall.textContent = div.description || '—';
        descriptionCell.appendChild(descriptionSmall);
        row.appendChild(descriptionCell);

        const actionsCell = document.createElement('td');
        actionsCell.className = 'text-end';
        actionsCell.appendChild(
          createActionButton('btn btn-sm btn-outline-warning', 'bi bi-pencil', '', () => {
            editDivision(div.id, div.name, div.description || '');
          })
        );
        actionsCell.appendChild(document.createTextNode(' '));
        actionsCell.appendChild(
          createActionButton('btn btn-sm btn-outline-danger', 'bi bi-trash', '', () => {
            confirmDeleteDivision(div.id, div.name);
          })
        );
        row.appendChild(actionsCell);

        table.appendChild(row);
      });
      
      loadingMsg.style.display = 'none';
    } catch (err) {
      console.error('Błąd:', err);
    }
  }
  
  async function addNewDivision() {
    const idInput = document.getElementById('newDivisionId');
    const nameInput = document.getElementById('newDivisionName');
    
    const id = idInput.value.trim();
    const name = nameInput.value.trim();
    
    if (!id || !name) {
      alert('Wpisz ID i nazwę dywizji');
      return;
    }
    
    try {
      const response = await fetch('/admin/api/standard-divisions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({
          id: parseInt(id),
          name: name,
          description: ''
        })
      });
      
      const data = await response.json();
      if (!response.ok) {
        alert(`Błąd: ${data.error || 'Nie udało się dodać dywizji'}`);
        return;
      }
      
      idInput.value = '';
      nameInput.value = '';
      loadStandardDivisions(); // Odśwież listę
      alert(`✓ Dywizja "${name}" dodana`);
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas dodawania dywizji');
    }
  }
  
  function editDivision(id, name, description) {
    const newName = prompt(`Zmień nazwę dywizji #${id}:`, name);
    if (newName === null) return;
    
    if (!newName.trim()) {
      alert('Nazwa nie może być pusta');
      return;
    }
    
    const newDescription = prompt(`Opis dywizji #${id}:`, description || '');
    
    saveDivisionUpdate(id, newName.trim(), newDescription || '');
  }
  
  async function saveDivisionUpdate(id, name, description) {
    try {
      const response = await fetch(`/admin/api/standard-divisions/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCsrfToken() },
        body: JSON.stringify({
          name: name,
          description: description
        })
      });
      
      const data = await response.json();
      if (!response.ok) {
        alert(`Błąd: ${data.error || 'Nie udało się zaktualizować'}`);
        return;
      }
      
      loadStandardDivisions(); // Odśwież listę
      alert('✓ Dywizja zaktualizowana');
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas aktualizacji');
    }
  }
  
  function confirmDeleteDivision(id, name) {
    if (!confirm(`Czy na pewno usunąć dywizję "${name}"?`)) return;
    deleteDivision(id);
  }
  
  async function deleteDivision(id) {
    try {
      const response = await fetch(`/admin/api/standard-divisions/${id}`, {
        method: 'DELETE',
        headers: { 'X-CSRFToken': getCsrfToken() }
      });
      
      const data = await response.json();
      if (!response.ok) {
        alert(`Błąd: ${data.error || 'Nie udało się usunąć'}`);
        return;
      }
      
      loadStandardDivisions(); // Odśwież listę
      alert('✓ Dywizja usunięta');
    } catch (err) {
      console.error('Błąd:', err);
      alert('Błąd podczas usuwania');
    }
  }
  
  // Załaduj dywizje gdy zakładka się pokaże
  document.getElementById('standard-divisions-tab').addEventListener('shown.bs.tab', function() {
    loadStandardDivisions();
  });
  
  // Funkcja do otwarcia modalu edycji zawodów
  window.openEditMatchModal = function(button) {
    const matchId = button.getAttribute('data-match-id');
    const matchName = button.getAttribute('data-match-name');
    const rankingIds = (button.getAttribute('data-ranking-ids') || '').split(',').filter(x => x);
    const rawMultiplier = parseFloat(button.getAttribute('data-multiplier'));
    const multiplier = Number.isNaN(rawMultiplier) ? 1.0 : rawMultiplier;
    const level = button.getAttribute('data-level') || '1';
    
    document.getElementById('editMatchId').value = matchId;
    document.getElementById('editMatchName').textContent = matchName;
    document.getElementById('editMatchMultiplier').value = multiplier;
    document.getElementById('editMatchLevel').value = level;
    
    document.querySelectorAll('#editMatchModal input[name="ranking_ids"]').forEach(checkbox => {
      checkbox.checked = rankingIds.includes(checkbox.value);
    });
  };

  // Przyciski z atrybutem data-action (CSP nie dopuszcza atrybutów onclick w HTML)
  const ADMIN_ACTIONS = {
    'edit-match':     button => window.openEditMatchModal(button),
    'copy-divisions': () => copyDivisionMappings(),
    'save-divisions': () => saveAllDivisionMappings(),
    'add-division':   () => addNewDivision(),
  };
  document.querySelectorAll('[data-action]').forEach(button => {
    button.onclick = () => ADMIN_ACTIONS[button.dataset.action](button);
  });
