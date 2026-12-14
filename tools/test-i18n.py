#!/usr/bin/env python3
"""Vérifie le sélecteur de langue (jekyll-polyglot + thème Chirpy).

Chirpy embarque un build Bootstrap *tronqué* : beaucoup d'utilitaires
(.position-relative, .form-select, .px-3 ...) n'existent pas. Toute classe
utilisée dans le markup doit donc être présente dans la CSS réellement servie,
sinon la mise en page casse silencieusement.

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
    doc = read(page)
    start = doc.find("lang-switcher")
    if start == -1:
        return ""
    start = doc.rfind("<", 0, start)
    end = doc.find("</select>", start)
    return doc[start : end + len("</select>")] if end != -1 else doc[start : start + 2000]


def options(markup: str) -> list[tuple[str, bool]]:
    """[(url, selected)] dans l'ordre du markup."""
    out = []
    for tag in re.finditer(r"<option\b([^>]*)>", markup):
        attrs = tag.group(1)
        value = re.search(r'value="([^"]*)"', attrs)
        if value:
            out.append((html.unescape(value.group(1)), "selected" in attrs))
    return out


print(f"\nVérification du sélecteur de langue dans « {SITE} »\n")

if not SITE.is_dir():
    sys.exit(f"{SITE} n'existe pas — lance d'abord `bundle exec jekyll build`.")

css = css_text()

# ---------------------------------------------------------------- 1. classes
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


# ------------------------------------------------------- 2. bloc positionnant
print("\n2. Tout élément en position:absolute a un ancêtre positionné")

# Invariant réel : #sidebar est en position:fixed. Un enfant en
# position:absolute sans ancêtre positionné *dans le composant* se cale donc
# sur la barre latérale entière et flotte en son milieu.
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

check(bool(anchored), "au moins un élément positionné à vérifier")
for cls, positioned in anchored:
    check(
        positioned,
        f".{cls} (position:absolute) a un ancêtre positionné dans le composant",
        "sinon il se positionne par rapport à #sidebar (position:fixed)",
    )

# --------------------------------------------------- 3. variables résolvables
print("\n3. Aucune variable CSS non définie dans les styles du sélecteur")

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

# -------------------------------------------------------------- 4. les cibles
print("\n4. Le sélecteur pointe vers la même page dans l'autre langue")

cases = [
    ("index.html", "/", "/fr-FR/"),
    ("about/index.html", "/about/", "/fr-FR/about/"),
    ("fr-FR/index.html", "/", "/fr-FR/"),
    ("fr-FR/about/index.html", "/about/", "/fr-FR/about/"),
]

for rel, want_en, want_fr in cases:
    page = SITE / rel
    if not page.is_file():
        check(False, f"{rel} existe")
        continue
    opts = options(switcher_markup(page))
    urls = [u for u, _ in opts]
    check(
        urls == [want_en, want_fr],
        f"{rel} → {want_en} | {want_fr}",
        f"obtenu : {' | '.join(urls) if urls else '(aucune option)'}",
    )

# --------------------------------------------------------- 5. langue courante
print("\n5. La langue courante est bien pré-sélectionnée")

for rel, idx, label in [("index.html", 0, "en"), ("fr-FR/index.html", 1, "fr-FR")]:
    page = SITE / rel
    if not page.is_file():
        continue
    opts = options(switcher_markup(page))
    selected = [i for i, (_, sel) in enumerate(opts) if sel]
    check(
        selected == [idx],
        f"{rel} présélectionne « {label} »",
        f"index sélectionné(s) : {selected}",
    )

# ------------------------------------------------------------------ 6. no-js
print("\n6. Repli sans JavaScript")

check(
    "<noscript>" in switcher_markup(SITE / "index.html")
    or "<noscript>" in read(SITE / "index.html"),
    "un repli <noscript> est présent",
    "sans JS le <select> ne navigue pas du tout",
)

# ------------------------------------------------- 7. permaliens tous résolus
print("\n7. Aucun gabarit de permalien dans les URL publiées")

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
pages = sorted(SITE.rglob("*.html"))
for page in pages:
    for match in TEMPLATED_URL.finditer(read(page)):
        offenders.setdefault(str(page.relative_to(SITE)), set()).add(match.group(1))

check(
    not offenders,
    f"les {len(pages)} pages construites ne publient que des adresses résolues",
    "; ".join(f"{rel} → {', '.join(sorted(urls))}" for rel, urls in sorted(offenders.items())),
)

# ------------------------------------------------------------------- résultat
print(f"\n{'─' * 58}")
if failures:
    print(f"\033[31mÉCHEC\033[0m — {len(failures)}/{checks} vérification(s) en échec :")
    for f in failures:
        print(f"  • {f}")
    sys.exit(1)

print(f"\033[32mOK\033[0m — {checks} vérifications passées.")
