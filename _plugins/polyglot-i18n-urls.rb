# frozen_string_literal: true

# Canonical et liens « alternate » par langue (jekyll-polyglot + jekyll-seo-tag).
#
# PROBLÈME CORRIGÉ
# Polyglot ajoute le préfixe de langue en réécrivant la sortie HTML, mais il
# épargne délibérément `rel="canonical"` (lookbehind explicite dans son
# `absolute_url_regex`). jekyll-seo-tag, lui, calcule le canonical depuis
# `page.url`, qui reste neutre côté Liquid. Résultat : /fr-FR/about/ se déclare
# canonique vers /about/ — chaque page française s'annonce comme un duplicata de
# l'anglaise, ce que les moteurs traitent en désindexant la version française.
#
# CE QUE FAIT CE GREFFON
#   * `canonical_url`    — renseigné pour chaque page ; jekyll-seo-tag lui donne
#                          la priorité sur son propre calcul, donc pas de doublon.
#   * `alternate_langs`  — table { langue => URL absolue }, consommée par
#                          _includes/metadata-hook.html pour les liens hreflang.
#
# `permalink_lang` est fourni par Polyglot pour les documents partageant un même
# `page_id` : il donne le permalien réel de chaque traduction, y compris quand
# les slugs diffèrent (/posts/create-ec2-instance-aws/ ↔ /posts/creer-instance-ec2/).

module PolyglotI18nUrls
  module_function

  # Chemin de `item` dans la langue demandée, sans préfixe de langue.
  def path_for(item, lang)
    translations = item.data['permalink_lang']
    path = (translations && translations[lang]) || item.url || '/'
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
