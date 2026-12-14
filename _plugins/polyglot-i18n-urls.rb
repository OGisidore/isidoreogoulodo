# frozen_string_literal: true

# Permaliens, canonical et liens « alternate » par langue
# (jekyll-polyglot + jekyll-seo-tag).
#
# ----------------------------------------------------------------------------
# PROBLÈME 1 — un canonical neutre désindexe la version française
#
# Polyglot ajoute le préfixe de langue en réécrivant la sortie HTML, mais il
# épargne délibérément `rel="canonical"` (lookbehind explicite dans son
# `absolute_url_regex`). jekyll-seo-tag, lui, calcule le canonical depuis
# `page.url`, qui reste neutre côté Liquid. Résultat : /fr-FR/about/ se déclare
# canonique vers /about/ — chaque page française s'annonce comme un duplicata de
# l'anglaise, ce que les moteurs traitent en désindexant la version française.
#
# Correction : `canonical_url` (prioritaire sur le calcul de jekyll-seo-tag,
# donc pas de doublon) et `alternate_langs`, table { langue => URL absolue }
# consommée par _includes/metadata-hook.html pour les liens hreflang.
#
# ----------------------------------------------------------------------------
# PROBLÈME 2 — Polyglot publie des permaliens NON RÉSOLUS dans `permalink_lang`
#
# `permalink_lang` est la table { langue => permalien } que Polyglot attache aux
# traductions d'une même page ; elle sert ici et dans
# _includes/language-switcher.html à viser la page équivalente plutôt que
# l'accueil, y compris quand les slugs diffèrent
# (/posts/create-ec2-instance-aws/ ↔ /posts/creer-instance-ec2/).
#
# Jusqu'à la 1.12, Polyglot ne la remplissait que pour les documents portant un
# `page_id` commun. Depuis la 1.13 (`assignPageLanguagePermalinks` →
# `find_translations`), il la remplit pour TOUS les documents : faute de
# `page_id`, il rapproche les documents par permalien. Et la valeur stockée est
# le permalien BRUT du front matter (`doc.data['permalink']`), jamais l'URL que
# Jekyll en déduit.
#
# Or les onglets du thème (_tabs/*.md) n'ont pas de permalien propre : ils
# héritent du gabarit `permalink: /:title/` déclaré dans `defaults`
# (_config.yml). `permalink_lang['en']` vaut donc littéralement « /:title/ »,
# que ses consommateurs recopient tel quel :
#
#     <a href="/:title/" hreflang="en">English</a>      ← 4 liens morts
#     <option value="/:title/">English</option>         ← sélecteur cassé
#     <link rel="canonical" href="https://…/:title/">   ← canonical cassé
#
# (htmlproofer : « internally linking to /:title/, which does not exist », sur
# /fr-FR/{about,archives,categories,tags}/ — les pages anglaises y échappent
# seulement parce que Polyglot ne convertit `ferh=` en `href=` que hors langue
# par défaut.)
#
# Correction à la source : avant que Polyglot ne lise les documents — même
# évènement `post_read`, mais `priority: :high`, donc exécuté avant lui —, tout
# permalien contenant encore un paramètre (`:title`, `:year`…) est remplacé par
# l'URL que Jekyll en a calculée. Tous les consommateurs reçoivent alors une
# vraie adresse, y compris les gabarits de Polyglot lui-même.
#
# Rappel : les versions des gemmes ne sont pas figées (Gemfile.lock est ignoré
# par git), donc la CI construit avec les dernières versions compatibles tandis
# qu'un poste de travail garde les siennes. Ce greffon doit rester correct avec
# les deux comportements de `permalink_lang` : c'est le cas, la table n'est lue
# qu'à travers `path_for`, qui écarte les gabarits non résolus.

module PolyglotI18nUrls
  module_function

  # Paramètres de permalien de Jekyll : `:title`, `:year`, `:categories`…
  # (toujours en minuscules, d'où l'absence de faux positif sur « https: »,
  # suivi de « // » et non d'une lettre).
  TEMPLATED_PERMALINK = /:[a-z_]+/

  def templated_permalink?(value)
    value.is_a?(String) && value.match?(TEMPLATED_PERMALINK)
  end

  # Remplace les gabarits de permalien par l'URL résolue. `item.url` calcule
  # cette URL à partir du gabarit puis la mémoïse : la réécriture ne peut donc
  # pas la contredire plus tard.
  def resolve_templated_permalinks(items)
    items.each do |item|
      next unless templated_permalink?(item.data['permalink'])

      item.data['permalink'] = item.url
    end
  end

  # Chemin de `item` dans la langue demandée, sans préfixe de langue.
  def path_for(item, lang)
    translations = item.data['permalink_lang']
    path = translations && translations[lang]
    # Ceinture et bretelles : si une version de Polyglot publie malgré tout un
    # gabarit, mieux vaut l'URL de la page courante qu'une adresse inexistante.
    path = nil if templated_permalink?(path)
    path = item.url || '/' if path.nil? || path.empty?
    path.start_with?('/') ? path : "/#{path}"
  end

  def absolute(site, lang, path)
    base = "#{site.config['url']}#{site.config['baseurl']}"
    prefix = lang == site.default_lang ? '' : "/#{lang}"
    "#{base}#{prefix}#{path}"
  end

  # Les gabarits ne concernent que le HTML ; inutile de toucher feed.xml,
  # sitemap.xml, les manifestes ou les scripts générés.
  def html?(item)
    url = item.url.to_s
    url.end_with?('/') || url.end_with?('.html')
  end
end

# `priority: :high` : Jekyll trie les gabarits d'un même évènement par priorité
# décroissante, donc ce bloc passe avant `hook_coordinate` de Polyglot, qui lit
# les permaliens pour construire `permalink_lang`.
Jekyll::Hooks.register :site, :post_read, priority: :high do |site|
  site.collections.each_value do |collection|
    PolyglotI18nUrls.resolve_templated_permalinks(collection.docs)
  end
  PolyglotI18nUrls.resolve_templated_permalinks(site.pages)
end

Jekyll::Hooks.register %i[pages documents], :pre_render do |item|
  site = item.site
  active = site.active_lang

  next if active.nil? || site.config['url'].to_s.empty?
  next unless PolyglotI18nUrls.html?(item)

  item.data['canonical_url'] =
    PolyglotI18nUrls.absolute(site, active, PolyglotI18nUrls.path_for(item, active))

  item.data['alternate_langs'] = site.languages.to_h do |lang|
    [lang, PolyglotI18nUrls.absolute(site, lang, PolyglotI18nUrls.path_for(item, lang))]
  end
end
