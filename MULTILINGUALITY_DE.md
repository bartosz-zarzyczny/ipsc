# Mehrsprachigkeit

Andere Sprachen: [Polski](MULTILINGUALITY.md) · [English](MULTILINGUALITY_ENG.md) · [Čeština](MULTILINGUALITY_CZ.md) · [Français](MULTILINGUALITY_FR.md)

## Funktionsweise

Die Übersetzung findet vollständig im Browser statt. Der Server liefert nur statische JSON-Dateien; es gibt keine i18n-Bibliothek und keinen Endpunkt zum Sprachwechsel. Die Logik steht in `static/js/index.js`.

1. Beim Öffnen der Seite liest das Skript das Cookie `language` (Standard `pl`).
2. Es lädt `/static/i18n/{lang}.json`.
3. Es ersetzt den Text jedes Elements mit dem Attribut `data-i18n`; in JavaScript erzeugte Texte kommen aus `getTrans()`.
4. Nach Wahl einer Flagge speichert es das Cookie (für ein Jahr) und **lädt die Seite neu**.

Der URL-Parameter `?lang=` und der Header `Accept-Language` werden nicht unterstützt.

## Unterstützte Sprachen

| Code | Sprache | Datei |
|---|---|---|
| `pl` | Polski (Standard) | `static/i18n/pl.json` |
| `en` | English | `static/i18n/en.json` |
| `de` | Deutsch | `static/i18n/de.json` |
| `cz` | Čeština | `static/i18n/cz.json` |
| `fr` | Français | `static/i18n/fr.json` |

## Was nicht übersetzt wird

Unabhängig von der gewählten Sprache bleiben auf Polnisch:

- das Admin-Panel und die Anmeldeseite,
- Fehlermeldungen des Servers und die Ausgabe des CLI-Skripts,
- einige fest eingetragene Texte der öffentlichen Seite (z. B. Spaltenüberschriften in CSV-Dateien).

## Einen Text ändern

Die Schlüssel sind verschachtelt und werden im Code mit Punkten geschrieben:

```json
{
  "buttons": {
    "back": "Zurück"
  }
}
```

```html
<span data-i18n="buttons.back">Wróć</span>
```

```javascript
const label = getTrans('buttons.back');
```

`data-i18n` ersetzt den gesamten Inhalt eines Elements; setzen Sie es daher nicht auf ein Element mit Icon oder anderen Tags, sondern fassen Sie nur den Text in ein `<span>`. Ein fehlender Schlüssel wird mit seinem Namen angezeigt. Fügen Sie jeden neuen Schlüssel in alle fünf Dateien ein.

## Eine Sprache hinzufügen

Beispiel für Spanisch (`es`):

1. Kopieren Sie `static/i18n/en.json` nach `static/i18n/es.json` und übersetzen Sie die Werte (Schlüssel unverändert).
2. Fügen Sie in `templates/index.html` im Block `lang-dropdown` eine Schaltfläche hinzu:

   ```html
   <button class="lang-option" data-lang="es" data-action="change-lang">🇪🇸 ES</button>
   ```

3. Ergänzen Sie in `static/js/index.js` die Flagge `es` in beiden `flags`-Objekten (in `changeLanguage()` und im `DOMContentLoaded`-Handler).

Entfernen Sie den Social-Media-Abschnitt mit dem Schlüssel `header.social` nicht — die [Lizenz](LICENSE_DE.md) verlangt ihn.

## Prüfen

```bash
pip install -r requirements.txt
python3 app.py
```

1. Öffnen Sie `http://localhost:5000` und wählen Sie oben rechts über die Flagge eine Sprache.
2. Prüfen Sie nach dem Neuladen Tabs, Filter, Tabellen und PDF-Export.
3. Laden Sie die Seite neu — die Wahl sollte erhalten bleiben.

## Fehlerbehebung

| Problem | Lösung |
|---|---|
| Auf der Seite steht der Name eines Schlüssels | Ergänzen Sie den Schlüssel in der Datei der Sprache. |
| Ein Text ändert sich nicht | Prüfen Sie das Attribut `data-i18n` bzw. die Verwendung von `getTrans()`. |
| Übersetzungen werden nicht geladen | Prüfen Sie in der Browserkonsole, ob die JSON-Datei existiert und gültig ist. |
