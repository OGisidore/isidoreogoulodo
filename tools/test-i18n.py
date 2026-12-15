#!/usr/bin/env python3
"""Vérifie le sélecteur de langue (jekyll-polyglot + thème Chirpy).

Deux familles de régressions, toutes deux invisibles en local :

* Chirpy embarque un build Bootstrap *tronqué* : beaucoup d'utilitaires
  (.position-relative, .form-select, .px-3 ...) n'existent pas. Toute classe
  utilisée dans le markup doit donc être présente dans la CSS réellement
  servie, sinon la mise en page casse silencieusement en production.
* Polyglot réécrit les `href` après rendu. Un lien vers une autre langue peut
  donc se retrouver ramené vers la langue courante, ou garder son `ferh=`
  d'échappement si la version de Polyglot ne le convertit pas dans cette passe.

Usage:
    python3 tools/test-i18n.py [dossier_de_build]   # défaut: _site
"""

import html
import re
import sys
from pathlib import Path

SITE = Path(sys.argv[1] if len(sys.argv) > 1 else "_site")

failures: list[str] = []
checks = 0


def check(ok: bool, label: str, detail: str = "") -> bool:
    global checks
    checks += 1
    if ok:
        print(f"  \033[32m✓\033[0m {label}")
    else:
        print(f"  \033[31m✗\033[0m {label}")
        if detail:
            print(f"      {detail}")
        failures.append(label)
    return ok


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def css_text() -> str:
    files = list((SITE / "assets" / "css").glob("*.css"))
    if not files:
        sys.exit(f"CSS introuvable dans {SITE}/assets/css — lance d'abord le build.")
    return "\n".join(read(f) for f in files)


def switcher_markup(page: Path) -> str:
    """Le <nav class="lang-switcher"> …</nav> de la page, vide s'il manque."""
    doc = read(page)
    start = doc.find('class="lang-switcher"')
    if start == -1:
        return ""
    start = doc.rfind("<", 0, start)
    end = doc.find("</nav>", start)
    return doc[start : end + len("</nav>")] if end != -1 else ""


ITEM = re.compile(r"<(a|span)\b([^>]*?)>([^<]*)</\1>", re.S)


def items(markup: str) -> list[tuple[str, str | None, bool]]:
    """[(code affiché, url ou None, actif)] dans l'ordre du markup.

    `url is None` signale un élément qui n'est pas un lien — c'est ainsi que la
    langue courante est rendue, pour ne pas pointer vers la page elle-même.
    """
    out = []
    for tag in ITEM.finditer(markup):
        attrs, text = tag.group(2), tag.group(3)
        if "lang-switcher__item" not in attrs:
            continue
        # `\bhref="` ne peut pas accrocher `hreflang="…"` : « href » y est suivi
        # de « lang= », pas de « =" ».
        href = re.search(r'\bhref="([^"]*)"', attrs)
        out.append(
            (
                html.unescape(text).strip(),
                html.unescape(href.group(1)) if href else None,
                "lang-switcher__item--active" in attrs,
            )
        )
    return out


print(f"\nVérification du sélecteur de langue dans « {SITE} »\n")

if not SITE.is_dir():
    sys.exit(f"{SITE} n'existe pas — lance d'abord `bundle exec jekyll build`.")

css = css_text()

# ---------------------------------------------------------------- 2. classes
print("1. Toute classe du markup existe dans la CSS servie")

home = SITE / "index.html"
markup = switcher_markup(home)
if not check(bool(markup), "le sélecteur est présent sur la page d'accueil"):
    sys.exit(1)

# Font Awesome est servi depuis son propre CDN : ses classes n'ont pas à
# figurer dans la feuille du thème.
EXTERNAL = re.compile(r"^(fas?|far|fab|fa-.*)$")

used: set[str] = set()
for attr in re.finditer(r'class="([^"]*)"', markup):
    used.update(attr.group(1).split())

local = {c for c in used if not EXTERNAL.match(c)}
defined = set(re.findall(r"\.(-?[_a-zA-Z][\w-]*)", css))
missing = sorted(c for c in local if c not in defined)
check(
    not missing,
    f"les {len(local)} classes locales utilisées sont toutes définies",
    f"classes sans aucune règle CSS : {', '.join(missing)}",
)


# ------------------------------------------------------ 2. spécificité d'ID
print("\n2. Les règles du composant battent celles du thème")

# Chirpy pose des règles à spécificité d'ID sur de simples balises
# (`#sidebar ul { margin-bottom: 2rem }`, `#sidebar a { color: … }`). Une règle
# de classe seule ne peut pas les battre : le composant doit être scopé sous
# `#sidebar`, sinon ses propres déclarations sont ignorées en silence — c'est
# ainsi que la liste a hérité d'une marge basse de 32 px.
RULE = re.compile(r"([^{}]*)\{([^{}]*)\}")
# Les commentaires sont retirés : sinon le dernier d'entre eux se retrouve
# collé au sélecteur qui le suit, et pollue le message d'échec.
bare_css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

unscoped = sorted(
    {
        part.strip()
        for selector, _ in (m.groups() for m in RULE.finditer(bare_css))
        if "lang-switcher" in selector
        for part in selector.split(",")
        if "lang-switcher" in part and "#sidebar" not in part
    }
)
check(
    not unscoped,
    "toutes les règles du sélecteur sont scopées sous #sidebar",
    f"règles trop faibles : {'; '.join(unscoped)}",
)


def declarations(cls: str, pseudo: bool = False) -> str:
    """Déclarations des règles ciblant .cls, espaces retirés.

    Par défaut les pseudo-éléments (::after …) sont ignorés : leur bloc
    englobant est l'élément d'origine, pas un ancêtre, donc leur
    `position: absolute` ne dit rien du positionnement de l'élément lui-même.
    """
    out = []
    for match in re.finditer(rf"\.{re.escape(cls)}(?![\w-])([^{{,]*)\{{([^}}]*)\}}", css):
        selector_tail, body = match.groups()
        if pseudo or "::" not in selector_tail:
            out.append(body)
    return "".join(out).replace(" ", "")


# ------------------------------------------------------- 3. bloc positionnant
print("\n3. Tout élément en position:absolute a un ancêtre positionné")

# Invariant réel : #sidebar est en position:fixed. Un enfant en
# position:absolute sans ancêtre positionné *dans le composant* se cale donc
# sur la barre latérale entière et flotte en son milieu. Le rendu actuel n'en
# contient aucun ; la vérification reste en place pour la prochaine refonte.
stack: list[list[str]] = []
anchored: list[tuple[str, bool]] = []
for tag in re.finditer(r"<(/?)([a-zA-Z][\w-]*)([^>]*?)(/?)>", markup):
    closing, name, attrs, selfclose = tag.groups()
    if closing:
        if stack:
            stack.pop()
        continue
    attr_cls = re.search(r'class="([^"]*)"', attrs)
    classes = attr_cls.group(1).split() if attr_cls else []
    if not selfclose and name not in {"br", "img", "input", "hr", "meta", "link"}:
        stack.append(classes)
    for cls in classes:
        if "position:absolute" in declarations(cls):
            positioned = any(
                "position:relative" in declarations(a) or "position:absolute" in declarations(a)
                for ancestor in stack[:-1]
                for a in ancestor
            )
            anchored.append((cls, positioned))

if not anchored:
    print("  \033[33m–\033[0m aucun élément en position:absolute dans le composant")
for cls, positioned in anchored:
    check(
        positioned,
        f".{cls} (position:absolute) a un ancêtre positionné dans le composant",
        "sinon il se positionne par rapport à #sidebar (position:fixed)",
    )

# --------------------------------------------------- 4. variables résolvables
print("\n4. Aucune variable CSS non définie dans les styles du sélecteur")

switcher_css = "\n".join(
    m.group(0)
    for cls in local
    for m in re.finditer(rf"\.{re.escape(cls)}(?![\w-])[^{{]*\{{[^}}]*\}}", css)
)
used_vars = set(re.findall(r"var\(\s*(--[\w-]+)", switcher_css))
declared_vars = set(re.findall(r"(--[\w-]+)\s*:", css))
unresolved = sorted(v for v in used_vars if v not in declared_vars)
check(
    not unresolved,
    f"les {len(used_vars)} variables utilisées sont déclarées",
    f"variables jamais déclarées : {', '.join(unresolved)}",
)

# Bootstrap fige --bs-body-bg/--bs-body-color dans :root et Chirpy ne les
# redéfinit jamais par thème → couleurs figées en mode sombre.
mode_blind = sorted(v for v in used_vars if v.startswith("--bs-"))
check(
    not mode_blind,
    "les couleurs suivent le thème clair/sombre de Chirpy",
    f"variables Bootstrap insensibles au mode : {', '.join(mode_blind)}",
)

# -------------------------------------------------------------- 5. les cibles
print("\n5. Le sélecteur pointe vers la même page dans l'autre langue")

# (page, code actif, {code → URL attendue} pour les autres langues)
cases = [
    ("index.html", "EN", {"FR": "/fr-FR/"}),
    ("about/index.html", "EN", {"FR": "/fr-FR/about/"}),
    ("fr-FR/index.html", "FR", {"EN": "/"}),
    ("fr-FR/about/index.html", "FR", {"EN": "/about/"}),
]

for rel, want_active, want_links in cases:
    page = SITE / rel
    if not page.is_file():
        check(False, f"{rel} existe")
        continue
    found = items(switcher_markup(page))
    active = [code for code, _, is_active in found if is_active]
    links = {code: url for code, url, is_active in found if not is_active}
    expected = " | ".join(f"{c}→{u}" for c, u in want_links.items())
    check(
        active == [want_active] and links == want_links,
        f"{rel} : {want_active} actif, {expected}",
        f"obtenu : actif={active or '(aucun)'}, liens={links or '(aucun)'}",
    )

# ------------------------------------- 6. aucun lien ramené vers sa propre langue
print("\n6. Sur toutes les pages, chaque lien sort bien de la langue courante")

# La régression à attraper : Polyglot réécrit `href="/…"` en
# `href="/<lang>/…"` dans la passe française, ce qui ramenait TOUS les liens du
# sélecteur vers la page courante.
pages = sorted(SITE.rglob("*.html"))
PREFIX = re.compile(r"^/fr-FR(?=/|$)")

self_links: dict[str, list[str]] = {}
with_switcher = 0
for page in pages:
    markup_page = switcher_markup(page)
    if not markup_page:
        continue
    with_switcher += 1
    page_is_fr = PREFIX.search("/" + str(page.relative_to(SITE))) is not None
    for code, url, is_active in items(markup_page):
        if is_active or url is None:
            continue
        target_is_fr = bool(PREFIX.match(url))
        if target_is_fr == page_is_fr:
            self_links.setdefault(str(page.relative_to(SITE)), []).append(f"{code}→{url}")

check(with_switcher > 0, f"{with_switcher} page(s) portent le sélecteur")
check(
    not self_links,
    "aucun lien ne pointe vers la langue de la page qui le porte",
    "; ".join(f"{rel} → {', '.join(urls)}" for rel, urls in sorted(self_links.items())),
)

# ------------------------------------------------------------------ 7. sans JS
print("\n7. Le sélecteur fonctionne sans JavaScript")

home_markup = switcher_markup(home)
check(
    "<script" not in home_markup,
    "le composant n'embarque aucun script",
)
check(
    all(url for _, url, is_active in items(home_markup) if not is_active),
    "chaque langue inactive est un lien <a href> ordinaire",
    "sans href, seul du JS pourrait naviguer",
)
check(
    any(is_active and url is None for _, url, is_active in items(home_markup)),
    "la langue courante est marquée et n'est pas un lien vers elle-même",
)

# ----------------------------------------- 8. le voisin de rangée est intact
print("\n8. Le sélecteur de thème partage la rangée sans dommage")

# `_includes/sidebar.html` est une copie vendorisée du thème, qui n'existe que
# pour y insérer le sélecteur de langue. Une copie figée se désynchronise en
# silence : celle-ci datait de Chirpy 7.3, où le bouton de thème était un
# simple `<i class="fas fa-adjust">`. En 7.6 c'est un menu de trois icônes
# portant `data-theme-mode`, et la CSS du thème masque (`display: none`) toute
# icône de `#mode-toggle` dépourvue de cet attribut : le bouton restait là, en
# 28 × 28 px, mais vide. Le `Gemfile` autorisant `~> 7.3` sans `Gemfile.lock`
# versionné, la CI suit la dernière 7.x — la dérive est donc invisible en
# local comme en production.
TOGGLE = re.compile(r'<button[^>]*id="mode-toggle".*?</button>', re.S)

home_doc = read(home)
toggle = TOGGLE.search(home_doc)
if check(toggle is not None, "le bouton de thème est présent"):
    icons = re.findall(r"<i\b[^>]*>", toggle.group(0))
    keyed = [i for i in icons if "data-theme-mode=" in i]
    check(
        bool(icons) and len(keyed) == len(icons),
        f"ses {len(icons)} icône(s) portent toutes `data-theme-mode`",
        "une icône sans cet attribut est masquée par la CSS du thème : "
        "la copie de _includes/sidebar.html a dérivé, resynchronise-la",
    )

# ------------------------------------------------- 9. permaliens tous résolus
print("\n9. Aucun gabarit de permalien dans les URL publiées")

# Polyglot >= 1.13 remplit `permalink_lang` pour tous les documents, avec le
# permalien BRUT du front matter. Les onglets (_tabs/*.md) héritant du gabarit
# `permalink: /:title/` (_config.yml → defaults), leurs consommateurs ont publié
# des URL littérales « /:title/ ». Voir _plugins/polyglot-i18n-urls.rb.
PLACEHOLDERS = (
    "title",
    "year",
    "month",
    "day",
    "slug",
    "categories",
    "collection",
    "name",
    "path",
    "output_ext",
    "i_day",
    "i_month",
    "short_year",
    "y_day",
)
# `ferh=` est l'échappatoire de Polyglot : un href qu'il ne doit pas préfixer.
TEMPLATED_URL = re.compile(
    r'(?:href|ferh|src|value)="([^"]*:(?:' + "|".join(PLACEHOLDERS) + r')[^"]*)"'
)

offenders: dict[str, set[str]] = {}
for page in pages:
    for match in TEMPLATED_URL.finditer(read(page)):
        offenders.setdefault(str(page.relative_to(SITE)), set()).add(match.group(1))

check(
    not offenders,
    f"les {len(pages)} pages construites ne publient que des adresses résolues",
    "; ".join(f"{rel} → {', '.join(sorted(urls))}" for rel, urls in sorted(offenders.items())),
)

# ----------------------------------------------------- 10. `ferh=` tous convertis
print("\n10. Aucun `ferh=` résiduel dans la sortie")

# Polyglot ne restitue `ferh=` en `href=` que dans les passes qu'il traite ; un
# `ferh=` laissé tel quel est un lien mort et muet. Le composant n'émet donc
# `ferh=` que hors langue par défaut — ce test garde la règle honnête.
leftovers = sorted(
    str(page.relative_to(SITE)) for page in pages if 'ferh="' in read(page)
)
check(
    not leftovers,
    "tous les `ferh=` ont été convertis en `href=` par Polyglot",
    f"pages concernées : {', '.join(leftovers)}",
)

# ------------------------------------------------- 11. l'onglet À propos traduit
print("\n11. L'onglet À propos a bien une version par langue")

# Sans `lang-exclusive`, Polyglot sert la version par défaut en repli : la page
# française s'affichait en anglais, titre traduit mais corps anglais. Le test
# compare les corps plutôt que les titres, que le thème localise tout seul
# depuis `_data/locales`, et qui passaient donc déjà.
BODY = re.compile(r'<div class="content">(.*?)</div>', re.S)


def body(rel: str) -> str:
    page = SITE / rel
    if not page.is_file():
        return ""
    found = BODY.search(read(page))
    return " ".join(found.group(1).split()) if found else ""


en_body, fr_body = body("about/index.html"), body("fr-FR/about/index.html")
check(bool(en_body) and bool(fr_body), "les deux pages À propos ont un corps")
check(
    bool(en_body) and bool(fr_body) and en_body != fr_body,
    "le corps de /fr-FR/about/ diffère de celui de /about/",
    "identiques : la version française retombe sur l'anglaise "
    "(`lang-exclusive` manquant dans _tabs/<lang>/about.md ?)",
)

# ------------------------------------------ 12. la biographie ne déborde plus
print("\n12. La biographie ne déborde pas sur la navigation")

# Chirpy fige `#sidebar .site-subtitle { height: 3rem }`, une réserve pour deux
# lignes, et laisse `overflow: visible` : une biographie de trois lignes sort de
# sa boîte et passe sous la première entrée du menu. Notre règle la libère, mais
# à spécificité ÉGALE — c'est l'ordre dans la feuille qui tranche. D'où ce test :
# il ne vérifie pas la règle, il vérifie qu'elle arrive bien après celle du thème.
SUBTITLE = re.compile(r"#sidebar\s+\.site-subtitle[^{]*\{([^}]*)\}")

rules = [(m.start(), m.group(1).replace(" ", "")) for m in SUBTITLE.finditer(css)]
if check(bool(rules), "la règle du sous-titre est dans la feuille servie"):
    last = max(rules, key=lambda r: r[0])[1]
    fixed = [pos for pos, decl in rules if "height:3rem" in decl]
    check(
        not fixed or "height:auto" in last,
        "la hauteur figée du thème est bien relâchée en dernier",
        f"dernière règle appliquée : {last or '(vide)'}",
    )

# ------------------------------------------------------------------- résultat
print(f"\n{'─' * 58}")
if failures:
    print(f"\033[31mÉCHEC\033[0m — {len(failures)}/{checks} vérification(s) en échec :")
    for f in failures:
        print(f"  • {f}")
    sys.exit(1)

print(f"\033[32mOK\033[0m — {checks} vérifications passées.")
