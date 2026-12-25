# Multilingual support

Other languages: [Polski](MULTILINGUALITY.md) · [Čeština](MULTILINGUALITY_CZ.md) · [Deutsch](MULTILINGUALITY_DE.md) · [Français](MULTILINGUALITY_FR.md)

## How it works

Translation happens entirely in the browser. The server only serves static JSON files; there is no i18n library and no endpoint for changing the language. The logic is in `static/js/index.js`.

1. When the page opens, the script reads the `language` cookie (default `pl`).
2. It fetches `/static/i18n/{lang}.json`.
3. It replaces the text of every element with a `data-i18n` attribute; texts generated in JavaScript come from `getTrans()`.
4. When you choose a flag, it stores the cookie (for one year) and **reloads the page**.

The `?lang=` URL parameter and the `Accept-Language` header are not supported.

## Supported languages

| Code | Language | File |
|---|---|---|
| `pl` | Polski (default) | `static/i18n/pl.json` |
| `en` | English | `static/i18n/en.json` |
| `de` | Deutsch | `static/i18n/de.json` |
| `cz` | Čeština | `static/i18n/cz.json` |
| `fr` | Français | `static/i18n/fr.json` |

## What is not translated

The following stay in Polish whatever language you choose:

- the admin panel and the login page,
- server error messages and the output of the CLI script,
- some hard-coded texts on the public page (for example column headers in CSV files).

## Changing a text

Keys are nested and written with dots in the code:

```json
{
  "buttons": {
    "back": "Back"
  }
}
```

```html
<span data-i18n="buttons.back">Wróć</span>
```

```javascript
const label = getTrans('buttons.back');
```

`data-i18n` replaces the whole content of an element, so do not put it on an element that contains an icon or other tags — wrap the text alone in a `<span>`. A missing key is shown as its name. Add every new key to all five files.

## Adding a language

Example for Spanish (`es`):

1. Copy `static/i18n/en.json` to `static/i18n/es.json` and translate the values (leave the keys).
2. Add a button in `templates/index.html`, inside the `lang-dropdown` block:

   ```html
   <button class="lang-option" data-lang="es" data-action="change-lang">🇪🇸 ES</button>
   ```

3. In `static/js/index.js` add the `es` flag to both `flags` objects (in `changeLanguage()` and in the `DOMContentLoaded` handler).

Do not remove the social media section behind the `header.social` key — the [license](LICENSE_EN.md) requires it.

## Checking

```bash
pip install -r requirements.txt
python3 app.py
```

1. Open `http://localhost:5000` and choose a language with the flag in the top right corner.
2. After the reload check the tabs, filters, tables and PDF export.
3. Refresh the page — the choice should be remembered.

## Troubleshooting

| Problem | Solution |
|---|---|
| A key name appears on the page | Add the key to that language file. |
| A text does not change | Check the `data-i18n` attribute or the use of `getTrans()`. |
| Translations do not load | Check in the browser console that the JSON exists and is valid. |
