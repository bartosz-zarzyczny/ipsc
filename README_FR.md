# IPSC — Résultats IPSC

Application web qui publie les résultats de compétitions de tir IPSC à partir de fichiers WinMSS `.cab` : résultats d'une compétition, classement sur plusieurs compétitions, export CSV et PDF. Elle s'adresse aux organisateurs qui veulent importer le fichier WinMSS et envoyer un lien aux compétiteurs.

Autres langues : [Polski](README.md) · [English](README_ENG.md) · [Čeština](README_CZ.md) · [Deutsch](README_DE.md)

## Démarrage rapide (Docker)

```bash
cp .env_copy .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # collez le résultat dans .env après SECRET_KEY=
docker compose up -d --build
docker compose logs | grep "Hasło startowe"                 # mot de passe de l'utilisateur admin
```

1. Ouvrez `http://localhost:3000/admin` et connectez-vous avec `admin`.
2. Changez le mot de passe (onglet **Użytkownicy** / Utilisateurs).
3. Créez un classement (onglet **Ranking**), puis importez le fichier `.cab` (onglet **Zawody** / Compétitions).
4. Les résultats sont publics sur `http://localhost:3000/`.

## Prérequis

| Mode d'exécution | Prérequis |
|---|---|
| Docker (recommandé) | Docker avec Docker Compose |
| En local | Python 3.10+ et un outil d'extraction `.cab` : sous Windows, `expand.exe` du système suffit ; sous Linux et macOS il faut `cabextract` (`sudo apt install cabextract`, `brew install cabextract`) |

Le navigateur charge Bootstrap, les icônes et html2pdf depuis un CDN (cdn.jsdelivr.net, cdnjs.cloudflare.com) ; il lui faut donc un accès à Internet.

## Exécution en local

```bash
pip install -r requirements.txt
python3 app.py          # Windows : python app.py
```

L'application écoute sur le port **5000** sur toutes les interfaces (elle est donc visible sur le réseau local) et ouvre le navigateur. Il s'agit du serveur de développement de Flask ; pour publier sur Internet, utilisez Docker.

Le fichier `.env` n'est pas lu dans ce mode. Sans la variable `SECRET_KEY`, l'application génère une clé aléatoire au démarrage : il faut se reconnecter après un redémarrage. Le mot de passe initial s'affiche dans le terminal sur une ligne contenant « Hasło startowe ».

## Exécution avec Docker

Le conteneur exécute `gunicorn` (1 processus, 4 threads) avec un utilisateur sans droits root (UID 10001). N'ajoutez pas de processus : la limite de tentatives de connexion est comptée en mémoire d'un seul processus.

### Docker Compose

```bash
docker compose up -d --build   # démarrage en arrière-plan
docker compose logs -f         # journaux
docker compose down            # arrêt
```

L'application est disponible sur le port **3000**. Les données sont écrites dans `./data` sur l'hôte. Sous Linux, ces fichiers appartiennent ensuite à l'UID 10001 — si vous voulez ensuite lancer l'application sans Docker sur les mêmes données, rétablissez le propriétaire (`sudo chown -R "$USER" data`).

### Sans Compose

```bash
docker build -t ipsc:latest .
docker run -d --name ipsc-app -p 3000:5000 \
  -v "$(pwd)/data:/app/data" --env-file .env ipsc:latest
docker logs ipsc-app 2>&1 | grep "Hasło startowe"
```

L'image définit `FLASK_ENV=production` : elle ne démarre pas sans `SECRET_KEY`.

### Plusieurs instances sur un serveur

Chaque instance a besoin de son **propre répertoire de données**, de son port, de son nom de conteneur et de son nom de projet (`-p`). Sans `DATA_DIR` distinct, les instances partageraient la même base.

```bash
CONTAINER_NAME=ipsc-app-1 PORT=3001 DATA_DIR=./data-1 docker compose -p ipsc1 up -d
CONTAINER_NAME=ipsc-app-2 PORT=3002 DATA_DIR=./data-2 docker compose -p ipsc2 up -d
docker compose -p ipsc1 logs -f
```

Les navigateurs ne séparent pas les cookies par port : sur le même nom d'hôte, se connecter à une instance vous déconnecte de l'autre.

## Variables d'environnement

| Variable | Valeur par défaut | Description |
|---|---|---|
| `SECRET_KEY` | aucune | Clé qui signe la session. **Obligatoire** avec `FLASK_ENV=production` (Docker). |
| `FLASK_ENV` | `production` dans Docker | `production` rend `SECRET_KEY` obligatoire. |
| `SESSION_COOKIE_SECURE` | `0` | `1` uniquement si l'application n'est accessible qu'en HTTPS. |
| `SESSION_LIFETIME_HOURS` | `12` | La session expire après ce nombre d'heures d'inactivité. |
| `TRUSTED_PROXY_COUNT` | `0` | Nombre de reverse proxys devant l'application. |
| `PORT` | `3000` | Compose uniquement : port sur l'hôte. |
| `DATA_DIR` | `./data` | Compose uniquement : répertoire de l'hôte monté en `/app/data`. |
| `CONTAINER_NAME` | `ipsc-app` | Compose uniquement : nom du conteneur. |
| `GUNICORN_CMD_ARGS` | aucune | Image uniquement : options gunicorn supplémentaires (elles ne remplacent pas celles du `CMD` du `Dockerfile`). Compose ne transmet pas cette variable. |

Compose lit les variables dans le fichier `.env` placé à côté de `docker-compose.yml`. Ne l'ajoutez pas au dépôt.

### Reverse proxy

Définissez `TRUSTED_PROXY_COUNT=1` (ou le nombre de proxys) ; le proxy doit transmettre les en-têtes `Host`, `X-Forwarded-For` et `X-Forwarded-Proto`. Sinon tous les utilisateurs partagent la même limite de connexion. En HTTPS, définissez aussi `SESSION_COOKIE_SECURE=1`. L'application accepte des fichiers jusqu'à 100 Mo — le proxy peut nécessiter une limite propre plus élevée.

## Interface publique (`/`)

- Onglets **Classement** (par défaut) et **Compétitions**. Thème clair ou sombre (par défaut selon l'appareil).
- Divisions en onglets (la plus nombreuse en premier) ou « Toutes les divisions » ; recherche et filtre de catégorie. Quand une catégorie est choisie, les pourcentages sont calculés par rapport au meilleur de cette catégorie.
- Vue d'un classement : tableau avec le résultat de chaque compétition et le total ; les résultats non comptés sont barrés.
- Vue d'une compétition : tableau des résultats (▸ affiche les parcours d'un compétiteur) et vue par parcours.
- Un clic sur un compétiteur l'ajoute au graphique de comparaison (3 au plus).
- **Copier l'URL** — lien avec les paramètres `match` ou `ranking`, `div` (`*` = toutes), `cat`, `search`, `view`.
- Export **CSV** (UTF-8 avec BOM) et **PDF** (A4 portrait, un tableau par division) ; les deux respectent les filtres.
- L'ancienne apparence de la page reste disponible sous `/klasyczny` pendant une période de transition.
- Langues de l'interface : PL, EN, DE, CZ, FR — voir [MULTILINGUALITY_FR.md](MULTILINGUALITY_FR.md). Le panneau d'administration et les messages du serveur sont en polonais.

## Panneau d'administration (`/admin`)

Le panneau a un menu latéral (en haut sur téléphone). L'import se fait en trois étapes : **1. Plik** (fichier) → **2. Dywizje** (divisions : aperçu et résultats collés) → **3. Publikacja** (résumé et **Importuj**). Les colonnes du classement portent les noms des compétitions (jusqu'à 3 lignes, nom complet au survol).

### Connexion et comptes

Au premier démarrage, un compte `admin` est créé avec un mot de passe aléatoire, affiché une seule fois dans le journal sur une ligne contenant « Hasło startowe ». Les nouveaux mots de passe comptent au moins 8 caractères. La connexion est limitée à 10 tentatives par minute et par adresse. Tous les comptes ont les mêmes droits.

> **Votre instance date de l'ancienne documentation ?** Les anciens README indiquaient un compte par défaut fixe avec son mot de passe. Si ce compte existe encore, changez le mot de passe ou supprimez le compte — il reste dans l'historique git, considérez-le donc comme divulgué.

### Onglets

Le panneau est en polonais ; le nom polonais de l'onglet est indiqué en premier.

| Onglet | Ce que vous pouvez faire |
|---|---|
| **Zawody** (Compétitions) | Importer un fichier `.cab` dans un classement choisi (le classement doit exister) ; modifier le niveau, le multiplicateur et les classements associés ; supprimer une compétition. |
| **Ranking** (Classements) | Ajouter, modifier et supprimer un classement (seul un classement vide peut être supprimé) ; définir le nombre de meilleures compétitions (0 = toutes) ; fusionner et séparer des compétiteurs. |
| **Zawodnicy** (Compétiteurs) | Corriger prénom, nom et catégorie (la catégorie peut aussi être effacée) ; retirer un compétiteur d'une compétition. |
| **Użytkownicy** (Utilisateurs) | Changer votre mot de passe, ajouter et supprimer des comptes (pas le dernier) ; voir les comptes dont le mot de passe est encore stocké en SHA-256. |
| **Mapowanie Dywizji** (Mappage des divisions) | Pour une compétition, associer les divisions du fichier aux divisions standard, choisir une couleur `#RRGGBB`, copier les mappages d'une autre compétition. |
| **Edytowanie Dywizji** (Édition des divisions) | Ajouter, modifier et supprimer les divisions standard (une division utilisée dans un mappage ne peut pas être supprimée). |

### Divisions à l'importation

Un fichier `.cab` ne contient qu'un numéro de division (`DivId`), et en pistolet, PCC et mini rifle un même numéro peut désigner des divisions différentes. Après **Dalej** (importer), le panneau affiche un aperçu ; rien n'est enregistré avant **Importuj**.

- **Szablon dywizji** (modèle de divisions) traduit `DivId` en division. Le modèle par défaut est « Strzelba » (fusil à pompe), l'autre « Pistolet / PCC / Mini Rifle ».
- **Wklej wyniki** (coller les résultats, facultatif) : sur la page des résultats complets, Ctrl+A, Ctrl+C, puis Ctrl+V dans le champ. Chaque compétiteur reçoit sa division d'après son prénom et son nom (le temps départage les homonymes). Un en-tête avec les colonnes `Name` et `Div` est requis. Le texte n'est pas conservé.
- Priorité : résultats → choix dans l'aperçu → modèle → nom par défaut.
- Les avertissements (autre type d'arme, `DivId` absent du modèle) ne bloquent pas l'importation — le bouton devient **Importuj mimo to** (importer quand même).
- **Zapisz jako szablon** (enregistrer comme modèle) crée un modèle à partir de l'attribution en cours, ou complète celui du même nom.
- « PC Optic » désigne « PCC Optics ». Les variantes Mini Rifle sont réunies sous « Mini Rifle » quand la compétition n'en compte qu'une. Votre propre choix de nom est mémorisé.
- Compétitions déjà importées : **Mapowanie Dywizji** → choisir la compétition → « Szablon i wklejone wyniki ». L'enregistrement supprime les attributions manuelles de divisions de cette compétition (les couleurs restent).
- Les modèles se modifient dans le même onglet, carte « Szablony importu ».

### Fusionner et séparer des compétiteurs

WinMSS ne fournit pas d'identifiant permanent ; le classement relie donc les participations par nom et division. Les corrections se font dans l'onglet **Ranking**, section « Łączenie i rozdzielanie zawodników » (fusion et séparation des compétiteurs) :

- les participations cochées sont une seule personne (par exemple une faute de frappe ou un changement de nom) ;
- les participations non cochées de la même ligne sont quelqu'un d'autre (par exemple un homonyme) ;
- **Cofnij** (Annuler) rétablit le rapprochement automatique ;
- **Do rozstrzygnięcia** (À arbitrer) signale une nouvelle participation qui correspond à plusieurs personnes définies à la main ou entre en conflit avec une autre de la même compétition.

### Réglages de la liste des compétiteurs de la région

Dans la liste des compétiteurs d'une compétition (onglet **Zawodnicy**), les personnes absentes de la [liste de la région](https://ipsc-pl.org/zawodnicy) sont marquées en violet. Le prénom et le nom sont comparés (sans tenir compte des accents ni de l'ordre). Adresse et interrupteur : « Lista zawodników regionu » dans cet onglet ; les réglages sont dans `data/lista.json`. Le serveur doit avoir accès à ce site.

## Calcul du classement

- Résultat d'une compétition = points dans la division ÷ meilleur de la division × 100 × multiplicateur de la compétition (un multiplicateur de 0 est valide).
- Le total comprend les N meilleurs résultats (0 = tous).
- Une DSQ ne concerne que la compétition où elle a eu lieu. Un compétiteur sans aucun résultat valide sort du classement.
- Des résultats égaux donnent la même place (1, 1, 3).
- Si différents types d'armes se retrouvent sous un même nom de division, le nom reçoit un suffixe, par exemple « Open (shotgun) ».

Détails (en polonais) : [spec/flows/ranking-calculation.md](spec/flows/ranking-calculation.md).

## Import depuis WinMSS

L'archive doit contenir `THEMATCH.XML`, `MEMBER.XML`, `ENROLLED.XML`, `STAGE.XML`, `SCORE.XML`. Facultatifs : `CLUB.XML`, `SQUAD.XML`. Les autres fichiers sont ignorés. Limites : fichier envoyé de 100 Mo, 200 fichiers et 100 Mo après extraction, 120 s pour l'extraction. Détails (en polonais) : [spec/flows/cab-parsing.md](spec/flows/cab-parsing.md).

Le niveau de la compétition est lu dans son nom (par exemple « Level 2 », « L3 ») ; à défaut, L1 est retenu.

### Divisions (`DivId`)

| DivId | Nom | DivId | Nom |
|---|---|---|---|
| 1 | Open | 8 | Classic |
| 2 | Standard | 9 | Revolver |
| 3 | Standard S2 | 10 | Open |
| 4 | Modified | 11 | Standard |
| 5 | Production | 12 | Standard Manual |
| 6 | Production Optics | 13 | Modified |
| 7 | Prod. Optics Carry | autres | `Div<id>` |

Seules les divisions fusil à pompe (10–13) ont été vérifiées sur un fichier réel. Les noms 1–9 ne sont pas vérifiés. Dictionnaire : `DIVISION_NAMES` dans `winmss_results.py`.

### Catégories (`CatId`)

`0` aucune · `1` Lady · `2` Junior · `3` Senior · `4` Super Senior · `5` Super Junior · autres `Cat<id>`. Le panneau permet aussi Grand Senior et Senior Lady.

## Script CLI

```bash
python3 winmss_results.py                          # WinMSS.cab du répertoire courant
python3 winmss_results.py match.cab --overall      # classement général uniquement
python3 winmss_results.py --stages                 # avec le détail des épreuves
python3 winmss_results.py --stage-detail           # classement par épreuve
python3 winmss_results.py --csv resultats.csv      # export CSV
```

La CLI n'utilise ni la base ni les mappages, et ne lit pas le niveau dans le nom (elle affiche toujours L1).

## API

Publique (sans connexion) :

| Méthode et chemin | Description |
|---|---|
| `GET /api/matches` | Liste des compétitions |
| `GET /api/matches/{id}` | Résultats d'une compétition |
| `GET /api/rankings` | Liste des classements |
| `GET /api/rankings/{id}` | Classement avec les données des compétitions |
| `GET /api/rankings/{id}/standings?div=…&category=…` | Classement calculé par le serveur (`div` répétable) |

Nécessitent une session administrateur (et un jeton CSRF pour les requêtes qui modifient des données) :

| Méthode et chemin | Description |
|---|---|
| `DELETE /api/matches/{id}` | Supprimer une compétition |
| `GET`, `POST /admin/api/competitors/{matchId}` | Lister et modifier les compétiteurs |
| `DELETE /admin/api/competitors/{matchId}/{compId}` | Retirer un compétiteur |
| `GET`, `POST /admin/api/rankings/{id}/identities` | Personnes d'un classement et fusion |
| `DELETE /admin/api/rankings/{id}/identities/{groupId}` | Annuler une fusion |
| `GET`, `POST /admin/api/divisions-mapping` | Mappages des divisions |
| `POST /admin/api/divisions-mapping/copy` | Copier les mappages |
| `GET`, `POST /admin/api/standard-divisions` | Divisions standard |
| `PUT`, `DELETE /admin/api/standard-divisions/{id}` | Modifier et supprimer une division |
| `POST /admin/api/import/preview` | Aperçu de l'importation (n'enregistre rien) |
| `POST /admin/api/matches/{id}/divisions` | Modèle et résultats collés pour une compétition enregistrée |
| `GET`, `POST /admin/api/import-templates` | Modèles d'importation |
| `PUT`, `DELETE /admin/api/import-templates/{id}` | Modifier et supprimer un modèle |
| `DELETE /admin/api/division-aliases` | Oublier un nom de division mémorisé |
| `POST /admin/config/region-list` | Réglages de la liste des compétiteurs de la région |

Les formulaires du panneau (`/admin/...`) et les contrats complets sont décrits dans [spec/openapi.yaml](spec/openapi.yaml). Les erreurs JSON ont la forme `{"error": "…", "code": "…"}`.

## Données et sauvegarde

```
data/
├── config.json          # instance_id généré au premier démarrage
└── {instance_id}.db     # base SQLite (mode WAL)
```

Sauvegardez tout le répertoire de données, application arrêtée (en mode WAL, des fichiers `-wal` et `-shm` accompagnent la base). La base et les fichiers `.cab` contiennent des données personnelles.

| Table | Contenu |
|---|---|
| `users` | Comptes ; mots de passe en PBKDF2-SHA256 (les anciens condensats SHA-256 sont remplacés à la connexion) |
| `matches` | Métadonnées (`name`, `date`, `level`, `multiplier`) et résultats dans `data_json` |
| `rankings`, `ranking_matches` | Classements et compétitions associées |
| `ranking_identities` | Fusion manuelle : clé (`ranking_id`, `match_id`, `comp_id`), `group_id` |
| `standard_divisions` | Divisions standard |
| `division_mappings` | Clé (`match_id`, `source_division`), `mapped_division_id`, `color` |
| `import_templates`, `template_divisions` | Modèles d'importation (`DivId` → division) |
| `division_aliases` | Noms de divisions mémorisés depuis les résultats collés |

La version du schéma (actuellement 3) est dans `PRAGMA user_version` ; les migrations s'exécutent automatiquement au démarrage. Une base neuve reçoit les divisions : Modified, Open, Standard, Standard Manual, Classic, Rewolwer, Mini Rifle, Optics, Production, Production Optics, Mini Rifle Open, Mini Rifle Standard, PCC Optics, PCC Standard, Karabin Open, Karabin Standard, PC Iron.

## Mise à jour depuis une ancienne version

1. Sauvegardez le répertoire `data/`.
2. Définissez `SECRET_KEY` (obligatoire dans Docker) et reconstruisez l'image : `docker compose up -d --build`. Le port Compose par défaut est 3000.
3. La base migre automatiquement. Tout le monde doit se reconnecter.
4. Vérifiez les anciens imports : noms contenant des entités (comme `&apos;`) — réimportez le fichier ; niveau erroné — corrigez-le dans le panneau ; compétitions vides — supprimez-les. Un nouvel import crée une nouvelle compétition : il faut l'associer, mapper ses divisions et refaire les fusions manuelles.
5. Changez le mot de passe si l'instance utilise les identifiants de l'ancienne documentation.

Chemins supprimés : `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`. Les traductions sont sous `/static/i18n/{lang}.json`, les fichiers s'importent dans le panneau ; l'application ne détecte plus seule `WinMSS.cab`.

## Développement et tests

```bash
pip install -r requirements-dev.txt        # nécessite Python 3.11+
python3 -m pytest tests/ --cov             # seuil de couverture 85 % (.coveragerc)
```

Les tests navigateur utilisent Edge sous Windows ; sous Linux, installez `cabextract` et exécutez `python -m playwright install --with-deps chromium`. Règle du projet : spec → test → code ([README_SSD.md](README_SSD.md), en polonais).

```
app.py                 # configuration Flask, en-têtes de sécurité
routes/                # public.py, admin.py, admin_api.py, common.py
database.py            # SQLite, migrations, utilisateurs
ranking.py             # classement et fusion des compétiteurs
match_import.py        # prepare_match() : .cab → données de compétition
winmss_results.py      # analyseur .cab et CLI
templates/  static/    # HTML, JavaScript (static/js/), traductions (static/i18n/)
spec/                  # openapi.yaml, schémas, ADR, descriptions des flux
tests/
```

La Content-Security-Policy n'autorise pas les scripts intégrés au HTML : utilisez les attributs `data-action` et `data-confirm` au lieu de `onclick`.

## Sécurité

Pour signaler une vulnérabilité : [SECURITY.md](SECURITY.md).

## Licence

Le logiciel est fourni **gratuitement**, « en l'état » — conditions complètes dans [LICENSE_FR.md](LICENSE_FR.md).

- **Aucune garantie** — l'auteur n'est pas responsable des erreurs ni des dommages.
- Vous l'utilisez **à vos propres risques**.
- **Obligation de conservation** — la section « Suivez-nous sur les réseaux sociaux » avec les liens de l'auteur doit rester visible sur la page principale de l'application.
