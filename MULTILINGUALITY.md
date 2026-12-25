# Wielojęzyczność

Inne języki: [English](MULTILINGUALITY_ENG.md) · [Čeština](MULTILINGUALITY_CZ.md) · [Deutsch](MULTILINGUALITY_DE.md) · [Français](MULTILINGUALITY_FR.md)

## Jak to działa

Tłumaczenia działają w całości w przeglądarce. Serwer udostępnia tylko statyczne pliki JSON; nie ma biblioteki i18n ani endpointów do zmiany języka. Logika jest w `static/js/index.js`.

1. Po otwarciu strony skrypt czyta ciasteczko `language` (domyślnie `pl`).
2. Pobiera `/static/i18n/{lang}.json`.
3. Podmienia tekst każdego elementu z atrybutem `data-i18n`; teksty generowane w JavaScripcie pobiera przez `getTrans()`.
4. Po wyborze flagi zapisuje ciasteczko (na rok) i **przeładowuje stronę**.

Parametr `?lang=` w adresie i nagłówek `Accept-Language` nie są obsługiwane.

## Obsługiwane języki

| Kod | Język | Plik |
|---|---|---|
| `pl` | Polski (domyślny) | `static/i18n/pl.json` |
| `en` | English | `static/i18n/en.json` |
| `de` | Deutsch | `static/i18n/de.json` |
| `cz` | Čeština | `static/i18n/cz.json` |
| `fr` | Français | `static/i18n/fr.json` |

## Czego nie obejmują tłumaczenia

Po polsku, niezależnie od wybranego języka, są:

- panel administracyjny i strona logowania,
- komunikaty błędów serwera i wyniki skryptu CLI,
- część tekstów strony publicznej wpisanych na stałe (np. nagłówki kolumn w plikach CSV).

## Zmiana tekstu

Klucze są zagnieżdżone i w kodzie zapisywane z kropką:

```json
{
  "buttons": {
    "back": "Wróć"
  }
}
```

```html
<span data-i18n="buttons.back">Wróć</span>
```

```javascript
const label = getTrans('buttons.back');
```

`data-i18n` zastępuje całą zawartość elementu, więc nie stawiaj go na elemencie z ikoną lub innymi znacznikami — owiń sam tekst w `<span>`. Brakujący klucz wyświetla się jako jego nazwa. Każdy nowy klucz dodaj do wszystkich pięciu plików.

## Dodanie języka

Przykład dla hiszpańskiego (`es`):

1. Skopiuj `static/i18n/en.json` do `static/i18n/es.json` i przetłumacz wartości (bez zmiany kluczy).
2. Dodaj przycisk w `templates/index.html`, w bloku `lang-dropdown`:

   ```html
   <button class="lang-option" data-lang="es" data-action="change-lang">🇪🇸 ES</button>
   ```

3. W `static/js/index.js` dopisz flagę `es` do obu obiektów `flags` (w `changeLanguage()` i w obsłudze `DOMContentLoaded`).

Nie usuwaj sekcji mediów społecznych z klucza `header.social` — wymaga tego [licencja](LICENSE.md).

## Sprawdzenie

```bash
pip install -r requirements.txt
python3 app.py
```

1. Otwórz `http://localhost:5000` i wybierz język flagą w prawym górnym rogu.
2. Po przeładowaniu sprawdź zakładki, filtry, tabele i eksport PDF.
3. Odśwież stronę — wybór powinien zostać zapamiętany.

## Rozwiązywanie problemów

| Problem | Rozwiązanie |
|---|---|
| Na stronie widać nazwę klucza | Dodaj klucz do pliku danego języka. |
| Tekst się nie zmienia | Sprawdź atrybut `data-i18n` albo użycie `getTrans()`. |
| Tłumaczenia się nie ładują | Sprawdź w konsoli przeglądarki, czy JSON istnieje i jest poprawny. |
