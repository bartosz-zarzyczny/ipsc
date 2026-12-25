# Support multilingue

Autres langues : [Polski](MULTILINGUALITY.md) · [English](MULTILINGUALITY_ENG.md) · [Čeština](MULTILINGUALITY_CZ.md) · [Deutsch](MULTILINGUALITY_DE.md)

## Fonctionnement

La traduction se fait entièrement dans le navigateur. Le serveur ne fournit que des fichiers JSON statiques ; il n'y a ni bibliothèque i18n ni point d'accès pour changer de langue. La logique se trouve dans `static/js/index.js`.

1. À l'ouverture de la page, le script lit le cookie `language` (par défaut `pl`).
2. Il charge `/static/i18n/{lang}.json`.
3. Il remplace le texte de chaque élément portant l'attribut `data-i18n` ; les textes générés en JavaScript viennent de `getTrans()`.
4. Quand vous choisissez un drapeau, il enregistre le cookie (pour un an) et **recharge la page**.

Le paramètre d'URL `?lang=` et l'en-tête `Accept-Language` ne sont pas pris en charge.

## Langues prises en charge

| Code | Langue | Fichier |
|---|---|---|
| `pl` | Polski (par défaut) | `static/i18n/pl.json` |
| `en` | English | `static/i18n/en.json` |
| `de` | Deutsch | `static/i18n/de.json` |
| `cz` | Čeština | `static/i18n/cz.json` |
| `fr` | Français | `static/i18n/fr.json` |

## Ce qui n'est pas traduit

Restent en polonais quelle que soit la langue choisie :

- le panneau d'administration et la page de connexion,
- les messages d'erreur du serveur et la sortie du script CLI,
- certains textes écrits en dur sur la page publique (par exemple les en-têtes de colonnes des fichiers CSV).

## Modifier un texte

Les clés sont imbriquées et écrites avec des points dans le code :

```json
{
  "buttons": {
    "back": "Retour"
  }
}
```

```html
<span data-i18n="buttons.back">Wróć</span>
```

```javascript
const label = getTrans('buttons.back');
```

`data-i18n` remplace tout le contenu d'un élément : ne le placez pas sur un élément contenant une icône ou d'autres balises, entourez seulement le texte d'un `<span>`. Une clé manquante s'affiche sous son nom. Ajoutez chaque nouvelle clé aux cinq fichiers.

## Ajouter une langue

Exemple pour l'espagnol (`es`) :

1. Copiez `static/i18n/en.json` vers `static/i18n/es.json` et traduisez les valeurs (sans changer les clés).
2. Ajoutez un bouton dans `templates/index.html`, dans le bloc `lang-dropdown` :

   ```html
   <button class="lang-option" data-lang="es" data-action="change-lang">🇪🇸 ES</button>
   ```

3. Dans `static/js/index.js`, ajoutez le drapeau `es` aux deux objets `flags` (dans `changeLanguage()` et dans le gestionnaire `DOMContentLoaded`).

Ne supprimez pas la section des réseaux sociaux liée à la clé `header.social` — la [licence](LICENSE_FR.md) l'exige.

## Vérification

```bash
pip install -r requirements.txt
python3 app.py
```

1. Ouvrez `http://localhost:5000` et choisissez une langue avec le drapeau en haut à droite.
2. Après le rechargement, vérifiez les onglets, les filtres, les tableaux et l'export PDF.
3. Actualisez la page — le choix doit être conservé.

## Dépannage

| Problème | Solution |
|---|---|
| Le nom d'une clé apparaît sur la page | Ajoutez la clé au fichier de la langue. |
| Un texte ne change pas | Vérifiez l'attribut `data-i18n` ou l'appel à `getTrans()`. |
| Les traductions ne se chargent pas | Vérifiez dans la console du navigateur que le JSON existe et est valide. |
