# Vícejazyčná podpora

Jiné jazyky: [Polski](MULTILINGUALITY.md) · [English](MULTILINGUALITY_ENG.md) · [Deutsch](MULTILINGUALITY_DE.md) · [Français](MULTILINGUALITY_FR.md)

## Jak to funguje

Překlady probíhají celé v prohlížeči. Server pouze poskytuje statické soubory JSON; nepoužívá se žádná knihovna i18n ani endpoint pro změnu jazyka. Logika je v `static/js/index.js`.

1. Po otevření stránky skript přečte cookie `language` (výchozí `pl`).
2. Stáhne `/static/i18n/{lang}.json`.
3. Nahradí text každého prvku s atributem `data-i18n`; texty generované v JavaScriptu získává přes `getTrans()`.
4. Po výběru vlajky uloží cookie (na rok) a **znovu načte stránku**.

Parametr `?lang=` v adrese a hlavička `Accept-Language` nejsou podporovány.

## Podporované jazyky

| Kód | Jazyk | Soubor |
|---|---|---|
| `pl` | Polski (výchozí) | `static/i18n/pl.json` |
| `en` | English | `static/i18n/en.json` |
| `de` | Deutsch | `static/i18n/de.json` |
| `cz` | Čeština | `static/i18n/cz.json` |
| `fr` | Français | `static/i18n/fr.json` |

## Co překlady nezahrnují

V polštině zůstávají bez ohledu na zvolený jazyk:

- administrační panel a přihlašovací stránka,
- chybové zprávy serveru a výstup skriptu CLI,
- některé napevno zapsané texty veřejné stránky (například záhlaví sloupců v souborech CSV).

## Změna textu

Klíče jsou vnořené a v kódu se zapisují s tečkou:

```json
{
  "buttons": {
    "back": "Zpět"
  }
}
```

```html
<span data-i18n="buttons.back">Wróć</span>
```

```javascript
const label = getTrans('buttons.back');
```

`data-i18n` nahradí celý obsah prvku, nepoužívejte ho proto na prvku s ikonou nebo jinými značkami — samotný text zabalte do `<span>`. Chybějící klíč se zobrazí jako svůj název. Každý nový klíč přidejte do všech pěti souborů.

## Přidání jazyka

Příklad pro španělštinu (`es`):

1. Zkopírujte `static/i18n/en.json` do `static/i18n/es.json` a přeložte hodnoty (klíče neměňte).
2. Přidejte tlačítko v `templates/index.html`, v bloku `lang-dropdown`:

   ```html
   <button class="lang-option" data-lang="es" data-action="change-lang">🇪🇸 ES</button>
   ```

3. V `static/js/index.js` doplňte vlajku `es` do obou objektů `flags` (v `changeLanguage()` a v obsluze `DOMContentLoaded`).

Neodstraňujte sekci sociálních sítí s klíčem `header.social` — vyžaduje ji [licence](LICENSE_CZ.md).

## Ověření

```bash
pip install -r requirements.txt
python3 app.py
```

1. Otevřete `http://localhost:5000` a vyberte jazyk vlajkou v pravém horním rohu.
2. Po načtení zkontrolujte záložky, filtry, tabulky a export PDF.
3. Obnovte stránku — volba by měla zůstat zapamatovaná.

## Řešení problémů

| Problém | Řešení |
|---|---|
| Na stránce je vidět název klíče | Přidejte klíč do souboru daného jazyka. |
| Text se nemění | Zkontrolujte atribut `data-i18n` nebo použití `getTrans()`. |
| Překlady se nenačítají | V konzoli prohlížeče ověřte, že JSON existuje a je platný. |
