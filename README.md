# blog.isidoreogoulodo.com

Portfolio et blog personnel d'Isidore OGOULODO — site [Jekyll][jekyll] bilingue
(anglais / français) bâti sur le thème [Chirpy][chirpy] et [jekyll-polyglot][polyglot],
déployé sur GitHub Pages.

[![Build and Deploy](https://github.com/OGisidore/isidoreogoulodo/actions/workflows/pages-deploy.yml/badge.svg)](https://github.com/OGisidore/isidoreogoulodo/actions/workflows/pages-deploy.yml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)][mit]

## Démarrer

```shell
bundle install          # dépendances Ruby
bash tools/run.sh       # serveur local avec rechargement → http://127.0.0.1:4000
bash tools/test.sh      # build de production + htmlproofer + test i18n
```

## Écrire un article

Un article vit dans `_posts/<langue>/` ; le dossier détermine sa langue
(`lang_from_path: true`).

```text
_posts/en/2026-05-01-create-ec2-instance.md
_posts/fr-FR/2026-05-01-creer-instance-ec2.md
```

Deux clés de front matter font le lien entre les traductions :

| Clé             | Rôle                                                                          |
| --------------- | ----------------------------------------------------------------------------- |
| `page_id`       | Identifiant **commun** aux traductions d'un même article. C'est lui qui permet au sélecteur de langue et aux liens `hreflang` de viser la bonne page même quand les slugs diffèrent. |
| `lang-exclusive`| Restreint l'article aux langues listées, au lieu de le publier en repli partout. |
| `permalink`     | URL sans préfixe de langue ; Polyglot ajoute `/fr-FR/` lui-même.                |

Le nom de fichier doit porter la même date que le champ `date` du front matter.

## Traduire un onglet

Les onglets suivent la même règle que les articles : un dossier par langue, un
`page_id` commun, un `lang-exclusive` pour que l'une ne serve pas de repli à
l'autre.

```text
_tabs/en/about.md       page_id: tab-about   lang-exclusive: ['en']
_tabs/fr-FR/about.md    page_id: tab-about   lang-exclusive: ['fr-FR']
```

Sans `lang-exclusive`, Polyglot sert la version par défaut en repli : la page
française s'affiche alors avec un titre traduit mais un corps anglais, ce qui
ne saute pas aux yeux. `tools/test-i18n.py` compare donc les deux corps.

Les onglets `archives`, `categories` et `tags` n'ont pas de prose : leur contenu
vient du thème, déjà traduit. Seul leur titre est localisé, par
`_data/locales/<langue>.yml` du thème — d'où « À propos » dans le menu français
même avant cette traduction.

## Ajouter une langue

1. Ajouter le code à `languages:` dans `_config.yml` (il doit correspondre à un
   fichier de `_data/locales/` du thème, par ex. `es-ES.yml`).
2. Créer `_posts/<code>/` et `_tabs/<code>/`.
3. Ajouter un bloc dans [`_data/lang_switcher.yml`](_data/lang_switcher.yml).

Rien d'autre à modifier : le sélecteur et les liens `hreflang` se déduisent de là.

Une réserve : `tagline` dans `_config.yml` est globale et s'affiche donc en
anglais sous le titre, quelle que soit la langue.

## Quatre pièges à connaître

Ces quatre comportements ont déjà causé des bugs invisibles en local. Les relire
avant toute modification de la barre latérale ou des URL.

**1. Chirpy ne sert pas le même CSS en local et en production.** En
développement, Bootstrap complet est chargé depuis un CDN ; en production, Chirpy
bascule sur son propre build réduit (`_sass/main.bundle.scss`) et retire le CDN.
`.form-select`, `.form-label`, `.position-relative`, `.px-3`, `.mb-2`,
`.text-uppercase` et `.fw-semibold` n'y existent pas. Une interface qui s'appuie
dessus s'affiche correctement en local et casse une fois déployée — d'où le
`JEKYLL_ENV=production` de `tools/test.sh` et le test
[`tools/test-i18n.py`](tools/test-i18n.py), qui vérifie que toute classe utilisée
par le sélecteur de langue existe réellement dans la feuille servie.

**2. Polyglot réécrit les `href` après rendu.** Dans la passe française, tout
`href="/…"` devient `href="/fr-FR/…"` — sauf s'il commence déjà par un code de
langue connu. Un lien vers l'anglais est donc ramené vers la page courante. Pour
y échapper, écrire `ferh="…"` : Polyglot le restitue en `href="…"` sans y
toucher.

Attention, `ferh=` n'est pas gratuit : Polyglot ne le convertit **dans la passe
`default_lang`** que depuis la 1.13, et le `Gemfile` autorise `~> 1.8`. Le
sélecteur n'émet donc `ferh=` que hors langue par défaut — là où la réécriture a
lieu —, et un `href` ordinaire ailleurs. Côté Liquid, `page.url` reste toujours
neutre (`/about/`, jamais `/fr-FR/about/`).

**3. Le thème pose des règles à spécificité d'ID sur de simples balises.**
`#sidebar ul { margin-bottom: 2rem }`, `#sidebar a { color: … }` : une règle de
classe seule ne les bat pas, et la déclaration du composant est ignorée en
silence — c'est ainsi que la liste du sélecteur a hérité d'une marge basse de
32 px qui la décalait de la rangée d'icônes. Tout ce qui s'insère dans la barre
latérale doit donc être scopé sous `#sidebar`.
[`tools/test-i18n.py`](tools/test-i18n.py) vérifie que c'est bien le cas.

**4. Six fichiers du thème sont recopiés ici, et dérivent en silence.**
`_includes/{lang,metadata-hook,search-loader,sidebar}.html` et
`_layouts/{default,home}.html` écrasent ceux de Chirpy. Le `Gemfile` autorise
`~> 7.3` et `Gemfile.lock` est ignoré par git : la CI construit donc avec la
dernière 7.x, pendant qu'un poste de travail garde la sienne. Une copie figée
se désynchronise sans rien signaler.

C'est arrivé à `sidebar.html` : la copie datait de la 7.3, où le sélecteur de
thème était un simple `<i class="fas fa-adjust">`. En 7.6 c'est un menu de
trois icônes portant `data-theme-mode`, et la CSS du thème masque toute icône
de `#mode-toggle` qui n'a pas cet attribut — le bouton restait là, en
28 × 28 px, mais vide. `tools/test-i18n.py` garde désormais ce cas, mais lui
seul : après une montée de version, comparer chaque copie à son original.

```console
$ diff _includes/sidebar.html "$(bundle show jekyll-theme-chirpy)/_includes/sidebar.html"
```

## Structure

```text
_tabs/<langue>/about.md          la page À propos, une par langue
_data/lang_switcher.yml          libellés du sélecteur de langue
_includes/language-switcher.html le sélecteur (barre latérale)
_includes/sidebar.html           copie du thème, pour y insérer le sélecteur
_includes/metadata-hook.html     liens hreflang (point d'extension de Chirpy)
_includes/search-loader.html     recherche, index par langue
_plugins/polyglot-i18n-urls.rb   canonical + alternates par langue
tools/test-i18n.py               test de non-régression du sélecteur
```

## Licence

[MIT][mit] — thème [Chirpy][chirpy] © Cotes Chung.

[jekyll]: https://jekyllrb.com/
[chirpy]: https://github.com/cotes2020/jekyll-theme-chirpy/
[polyglot]: https://github.com/untra/polyglot
[mit]: LICENSE
