#!/usr/bin/env python3
"""[DB-007] gen_shop_index.py — pre-renders the shop hub (grid, schema, SEO section).
DOES:   rewrites {en,it,sq}/shop/index.html in place: product cards, ItemList
        JSON-LD, crumb + delivery bar, below-grid SEO/FAQ section, schema
        descriptions — then asserts the result is internally consistent.

gen_shop_index.py
Pre-renders the shop grid into {en,it,sq}/shop/index.html so crawlers and non-JS
visitors see every product card and link. Before this the grid was six skeleton
divs hydrated by a cross-origin fetch, so the shop hub exposed ZERO product links.
Also regenerates the static ItemList JSON-LD from watches.json.

Card markup mirrors shop.js watchCard() exactly, so runtime hydration is a visual
no-op. RERUN AFTER ANY CATALOG CHANGE (add/remove/reprice a watch).

Run from the repo:  python gen_shop_index.py
Idempotent.
"""
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote

import catalog_stats
from contact import phone  # [CFG-010] en/it reach the owner, sq reaches his father
from shop_bits import (SWISS_BRANDS, card_price_html, cond_label, crumb_html, CRUMB_CSS,
                       delivery_bar_html, DELIVERY_CSS, NEXT_LANG, set_lang_button)
from shop_seo import (COPY as SEO_COPY, fill as seo_fill, seo_section_html, faq_jsonld,
                      brand_nav_html)

BASE = Path(__file__).parent
BOM = b"\xef\xbb\xbf"
# [DB-006] deleted ≠ sold (P125 W4): a SOLD watch stays fully visible with its
# badge; a DELETED (retired) entry leaves the grid, the ItemList and the brand
# pages entirely — its product page becomes a redirect stub. Data stays in
# watches.json forever; clearing the flag brings everything back.
# The phone filter button (2026-12-02): below 600 px the controls sit behind it (shared.css), so the
# first watch is on the first screen. shop.js toggles html.filters-open. Emitted here, beside the
# delivery bar, because this generator rewrites what stands before the controls on every run.
FILTERS_TOGGLE = {lg: ('<button type="button" class="filters-toggle" aria-expanded="false">'
                       '<i class="fas fa-search" aria-hidden="true"></i> ' + t + '</button>')
                  for lg, t in (("en", "Filter and sort"), ("it", "Filtra e ordina"),
                                ("sq", "Filtro dhe rendit"))}


W = [w for w in json.loads((BASE / "watches.json").read_text(encoding="utf-8-sig"))
     if not w.get("deleted")]
S = catalog_stats.load()

L = {
 "en": dict(sold="Sold out", cta="Enquire", ig="See on Instagram", ref="Ref.",
            cta_aria="Enquire about {n} via WhatsApp",
            wa="Hi\u2019s", was="Was ",
            msg="Hi, I\u2019m interested in the {b} {m}{r} listed on your website."),
 "it": dict(sold="Esaurito", cta="Richiedi", ig="Vedi su Instagram", ref="Rif.",
            cta_aria="Richiedi info su {n} via WhatsApp", was="Prima ",
            msg="Salve, sono interessato all'orologio {b} {m}{r} sul vostro sito."),
 "sq": dict(sold="Mbaroi stoku", cta="Pyesni", ig="Shiko n\u00eb Instagram", ref="Ref.",
            cta_aria="Pyesni per {n} ne WhatsApp", was="M\u00eb par\u00eb ",
            msg="Pershendetje, jam i interesuar per oren {b} {m}{r} ne faqen tuaj."),
}


_SIZES = {}


def img_size(rel):
    """[DB-007.a] Intrinsic dimensions for the card <img>. The container already sets
    aspect-ratio:1/1 so this is correctness rather than a layout-shift fix."""
    if not rel:
        return (0, 0)
    if rel not in _SIZES:
        try:
            from PIL import Image
            with Image.open(BASE / rel.lstrip("/")) as im:
                _SIZES[rel] = im.size
        except Exception:
            _SIZES[rel] = (0, 0)
    return _SIZES[rel]


# [DB-007.b] card — one static product card, in that language
# DOES:   mirrors shop.js watchCard() byte for byte (sold overlay, Swiss tag, sale
#         badge, Lek-first price for SQ, WhatsApp CTA) so runtime hydration is a
#         visual no-op. gen_brand_pages imports this for its grids too.
def card(w, lang):
    w = catalog_stats.sale_view(w)  # [DB-027] mirrored by IWSale.view in renderWatches
    t = L[lang]
    swiss = " Swiss Watch" if w["brand"] in SWISS_BRANDS else ""
    name = f'{w["brand"]} {w["model"]}'
    alt = name + swiss
    webp = re.sub(r"\.jpe?g$", ".webp", w["image"], flags=re.I)
    iw, ih = img_size(w.get("image", ""))
    dims = f' width="{iw}" height="{ih}"' if iw else ""
    img = (f'<a href="/{lang}/shop/{w["id"]}.html" aria-label="{alt}"><picture>'
           f'<source srcset="{webp}" type="image/webp">'
           f'<img src="{w["image"]}" alt="{alt}" loading="lazy"{dims}></picture></a>') if w.get("image") else \
          '<div class="watch-img-placeholder"><i class="fas fa-clock" aria-hidden="true"></i></div>'
    sold_ov = f'<div class="sold-overlay">{t["sold"]}</div>' if w.get("sold") else ""
    if w.get("sold"):
        cta = f'<span class="sold-pill">{t["sold"]}</span>'
    else:
        # No reference is a data gap, not a value. "(Ref. N/A)" went out in the
        # message that IS the checkout on this site. The segment is dropped
        # instead; mirrored by waMsg() in all three shop.js.
        ref = w.get("reference")
        msg = t["msg"].format(b=w["brand"], m=w["model"],
                              r=f" ({t['ref']} {ref})" if ref else "")
        url = (f"https://api.whatsapp.com/send?phone={phone(lang)['wa']}&text="
               + quote(msg, safe=""))
        cta = (f'<a href="{url}" target="_blank" rel="noopener noreferrer" class="watch-cta" '
               f'data-fb-contact="1" aria-label="{t["cta_aria"].format(n=name)}">'
               f'<i class="fab fa-whatsapp" aria-hidden="true"></i> {t["cta"]}</a>')
    swiss_tag = ('<span style="font-size:.65rem;letter-spacing:.08em;text-transform:uppercase;'
                 'color:#5b6b93;font-weight:500;margin-left:.4rem;vertical-align:middle">Swiss</span>'
                 ) if w["brand"] in SWISS_BRANDS else ""
    # A sale is an originalPrice ABOVE the price. The badge was a typed "-10%" on every card,
    # right only for the one discounted watch there was; pct_off is the one definition, and
    # shop.js's pctOff() mirrors it.
    op = w.get("originalPrice")
    on_sale = bool(op and w.get("price") and op > w["price"])
    sale = (f'<span class="sale-badge">\u2212{catalog_stats.badge_pct(w)}%</span>'
            if on_sale else "")
    was = (f'<p class="was-price-line">{t["was"]}{catalog_stats.was_text(w, lang)}</p>'
           if on_sale else "")
    iws = catalog_stats.sale_attr(w, lang)
    # SQ leads with Lek; mirrored by shop.js. Single definition in shop_bits.
    price = card_price_html(w["price"], w.get("currency"), lang)
    sold_cls = " sold-card" if w.get("sold") else ""
    desc = w[f"description_{lang}"]
    ref_line = f'<p class="watch-ref">{t["ref"]} {w["reference"]}</p>' if w.get("reference") else ""
    parts = [
        f'<article class="watch-card{sold_cls}">',
        f'<div class="watch-card-img">{img}{sold_ov}',
        f'<span class="watch-badge">{cond_label(w["condition"], lang)}</span>{sale}</div>',
        '<div class="watch-card-body">',
        f'<p class="watch-brand">{w["brand"]}{swiss_tag}</p>',
        f'<h2 class="watch-model">{w["model"]}</h2>',
        ref_line,
        f'<p class="watch-desc">{desc}</p>',
        '<div class="watch-card-footer"><div>',
        f'<p class="watch-price"{iws}>{price}</p>{was}</div>',
        '<a href="https://instagram.com/iglisiwatch" target="_blank" rel="noopener noreferrer" '
        f'class="watch-ig-link" aria-label="{t["ig"]}">'
        '<i class="fab fa-instagram" aria-hidden="true"></i></a>',
        cta,
        '</div></div></article>',
    ]
    return "".join(parts)


# [DB-007.h] list_entry — one ItemList element, a Product only when the watch has a price
# WHY:    Google rejects a Product with none of offers, review or aggregateRating, and a watch
#         on "price on request" can honestly carry none of them (the reviews are of the shop).
#         Search Console listed the unpriced Cortebert as an invalid product snippet
#         (2026-10-06), so an unpriced watch is listed by its page url and name only, the
#         same way its own product page now describes itself as an ItemPage.
def list_entry(i, item, w):
    if w.get("price"):
        return {"@type": "ListItem", "position": i, "item": item}
    return {"@type": "ListItem", "position": i, "url": item["url"], "name": item["name"]}


# [DB-007.c] itemlist — the ItemList JSON-LD payload, rebuilt from watches.json
# DOES:   one ListItem per UNSOLD watch, a Product when it has a price (list_entry; sold
#         cards stay visible in HTML but never in schema); keeps the old block's non-list
#         fields via dict(old).
def itemlist(lang, old):
    items = []
    for i, w in enumerate([catalog_stats.sale_view(x) for x in W if not x.get("sold")], 1):
        item = {
            "@type": "Product",
            "name": f'{w["brand"]} {w["model"]}' + (" Swiss Watch" if w["brand"] in SWISS_BRANDS else ""),
            # The per-item URL, which is what a crawler follows out of a summary page.
            # The arrivals ItemList below has always emitted it and this one never did,
            # so the site's two ItemList builders disagreed about the same watches.
            "url": f'https://watch.al/{lang}/shop/{w["id"]}.html',
            "description": w[f"description_{lang}"],
            "brand": {"@type": "Brand", "name": w["brand"]},
            "image": "https://watch.al" + re.sub(r"\.jpe?g$", ".webp", w["image"], flags=re.I),
        }
        # sku only when there IS one. This was w.get("reference", ""), so eleven watches
        # published an EMPTY identifier, which is worse than publishing none: it asserts
        # the product has a stock number and that the number is the empty string. The
        # product pages already omit the key in the same situation.
        if w.get("reference"):
            item["sku"] = w["reference"]
            # the reference is a manufacturer part number and is honest as both
            item["mpn"] = w["reference"]
        # A watch with no price ships NO Offer at all, exactly as gen_product_pages does
        # (see its "would publish a false price" note). This used to be str(w["price"])
        # unconditionally, so the unpriced Cortebert published price "0" in the ItemList on
        # all three shop indexes while its own product page correctly omitted the Offer and
        # its card read "price on request". Two gates enforce that rule on the product page
        # and neither looked at the index, so a false zero sat on the three highest-traffic
        # shop pages. Falsy, not None: the field is an int 0.
        if w.get("price"):
            item["offers"] = {
                "@type": "Offer", "priceCurrency": w.get("currency", "EUR"),
                "price": str(w["price"]),
                "availability": "https://schema.org/InStock",
                # computed, not typed: see gen_product_pages, which owns the same field
                # on the product pages. The comment that used to sit here claimed this
                # equalled scripts/add-price-valid-until.VALID_UNTIL. It did not - that
                # script said 2026-12-31 and this said 2027-12-31, a year apart for one
                # catalogue.
                "priceValidUntil": (catalog_stats.SALE["last_day"] if w.get("regularPrice")
                                    else f"{date.today().year + 1}-12-31"),
                "itemCondition": "https://schema.org/NewCondition",
                "seller": {"@type": "Organization", "name": "Iglisi Watch"},
                "url": f'https://watch.al/{lang}/shop/{w["id"]}.html',
            }
        items.append(list_entry(i, item, w))
    new = dict(old)
    new["numberOfItems"] = len(items)
    new["itemListElement"] = items
    return new


SCRIPT_RE = re.compile(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', re.S)
GRID_RE = re.compile(r'(<div class="shop-grid" id="shopGrid"[^>]*>)(.*?)(\n    </div>)', re.S)

# [DB-007.e] the New Arrivals row.
# WHY:    a newly listed watch used to be announced NOWHERE. It appeared at the bottom of this
#         grid, which renders in catalogue order (oldest first), behind seventy older cards.
# HOW:    ordered by the `added` date on the record, which was backfilled from the commit that
#         first introduced each id. NOT by list position: gen_article_cta:117 promises its own
#         picking is "independent of how watches.json is sorted", and a feature that silently
#         depends on list order would break the first time anything re-sorts the file.
# WHERE:  its own <section> OUTSIDE #shopGrid, because shop.js replaces that grid's innerHTML
#         wholesale on every filter change and would wipe the row on first interaction.
# CHURN:  this row moves whenever stock does, which is the point, but it is why the recency idea
#         is confined to a handful of generated pages rather than sprinkled through the article
#         corpus. See the same reasoning at gen_article_cta:120-134.
NEW_N = 6
NEW_TITLE = {"en": "New Arrivals", "it": "Nuovi Arrivi", "sq": "Të Sapoardhura"}
NEW_SUB = {
    "en": "The most recent watches on the counter, newest first.",
    "it": "Gli orologi arrivati pi&ugrave; di recente sul banco, dal pi&ugrave; nuovo.",
    "sq": "Orët më të fundit në banak, duke nisur nga më e reja.",
}
SEE_ALL = {"en": "See them all.", "it": "Vedili tutti.",
           "sq": "Shihini të gjitha."}
NEW_RE = re.compile(r'\s*<section id="newArrivals".*?</section>\n', re.S)
# Same strip-before-insert contract as NEW_RE. Without it a second build stacks a second
# copy of the brand nav rather than replacing the first.
BRAND_NAV_RE = re.compile(r'\s*<nav class="brand-nav".*?</nav>\n', re.S)


def arrivals():
    """The newest live watches, newest first. Ties inside one day keep append order, latest
    first, because two watches listed the same day were still added in a known sequence."""
    live = [(i, w) for i, w in enumerate(W) if not w.get("sold") and w.get("added")]
    live.sort(key=lambda p: (p[1]["added"], p[0]), reverse=True)
    return [w for _, w in live[:NEW_N]]


# [DB-007.g] the dedicated New Arrivals page, {lang}/shop/new.html.
# Built by cloning the shop index the same way gen_brand_pages clones it, because that page
# already carries the header, filters chrome, footer and CSP this site needs and cloning is the
# established pattern rather than a new one. It sits at the SAME depth as the shop index, so
# unlike the brand hubs it needs no ../ asset rewriting.
NEW_PAGE_N = 12
PAGE = {
 "en": dict(
   title="New Arrivals: The Latest Watches at Iglisi Watch, Durr&euml;s",
   desc="The most recently listed watches on our counter in Durr&euml;s, newest first. Every one "
        "is brand new with a 1-year guarantee and cash on delivery anywhere in Albania.",
   h1="New Arrivals",
   intro="These are the watches that most recently joined the counter, newest first. Everything "
         "here is brand new, carries our 1-year guarantee, and can be paid for at the door "
         "anywhere in Albania. Bracelets are sized free at the counter, and you are welcome to "
         "come in for that even if you ordered online.",
   crumb="New Arrivals", home="Home", shop="Shop"),
 "it": dict(
   title="Nuovi Arrivi: Gli Ultimi Orologi da Iglisi Watch, Durazzo",
   desc="Gli orologi aggiunti pi&ugrave; di recente al nostro banco a Durazzo, dal pi&ugrave; "
        "nuovo. Ognuno &egrave; nuovo, con garanzia di 1 anno e pagamento alla consegna in tutta "
        "l&rsquo;Albania.",
   h1="Nuovi Arrivi",
   intro="Questi sono gli orologi arrivati pi&ugrave; di recente sul banco, dal pi&ugrave; nuovo. "
         "Tutto qui &egrave; nuovo, ha la nostra garanzia di 1 anno e si paga alla consegna in "
         "tutta l&rsquo;Albania. I bracciali si adattano gratis al banco, e siete i benvenuti a "
         "passare anche se avete ordinato online.",
   crumb="Nuovi Arrivi", home="Home", shop="Negozio"),
 "sq": dict(
   title="T&euml; Sapoardhura: Or&euml;t m&euml; t&euml; Fundit te Iglisi Watch, Durr&euml;s",
   desc="Or&euml;t e shtuara m&euml; s&euml; fundmi n&euml; banakun ton&euml; n&euml; "
        "Durr&euml;s, duke nisur nga m&euml; e reja. &Ccedil;do or&euml; &euml;sht&euml; e re me "
        "garanci 1-vje&ccedil;are dhe pages&euml; n&euml; dor&euml;zim kudo n&euml; "
        "Shqip&euml;ri.",
   h1="T&euml; Sapoardhura",
   intro="K&euml;to jan&euml; or&euml;t q&euml; iu shtuan banakut m&euml; s&euml; fundmi, duke "
         "nisur nga m&euml; e reja. Gjithçka k&euml;tu &euml;sht&euml; e re, ka garancin&euml; "
         "ton&euml; 1-vje&ccedil;are dhe paguhet n&euml; dor&euml;zim kudo n&euml; "
         "Shqip&euml;ri. Byzylyk&euml;t p&euml;rshtaten falas te banaku, dhe jeni t&euml; "
         "mir&euml;pritur t&euml; kaloni edhe n&euml;se keni porositur online.",
   crumb="T&euml; Sapoardhura", home="Kryefaqja", shop="Dyqani"),
}


def new_page_items():
    live = [(i, w) for i, w in enumerate(W) if not w.get("sold") and w.get("added")]
    live.sort(key=lambda p: (p[1]["added"], p[0]), reverse=True)
    return [w for _, w in live[:NEW_PAGE_N]]


def build_new_page(lang, src):
    ui = PAGE[lang]
    items = new_page_items()
    url = f"https://watch.al/{lang}/shop/new.html"
    img = "https://watch.al" + re.sub(r"\.jpe?g$", ".webp", items[0]["image"], flags=re.I)
    plain = lambda s: re.sub(r"&[a-z]+;", lambda m: {
        "&euml;": "ë", "&Euml;": "Ë", "&egrave;": "è", "&ugrave;": "ù",
        "&ccedil;": "ç", "&Ccedil;": "Ç", "&rsquo;": "’",
        "&eacute;": "é", "&agrave;": "à"}.get(m.group(0), m.group(0)), s)

    # every JSON-LD block from the clone goes; the shop index's FAQPage and ItemList describe the
    # whole catalogue and would be a lie on a page showing part of it
    html = SCRIPT_RE.sub("", src)
    ld = {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": plain(ui["h1"]), "description": plain(ui["desc"]), "url": url,
    }
    crumbs = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": ui["home"],
             "item": f"https://watch.al/{lang}/"},
            {"@type": "ListItem", "position": 2, "name": ui["shop"],
             "item": f"https://watch.al/{lang}/shop/"},
            {"@type": "ListItem", "position": 3, "name": plain(ui["crumb"]), "item": url},
        ]}
    # the ItemList on THIS page is the arrivals, not the catalogue
    els = []
    for i, w in enumerate(map(catalog_stats.sale_view, items), 1):
        item = {"@type": "Product",
                "name": f'{w["brand"]} {w["model"]}'
                        + (" Swiss Watch" if w["brand"] in SWISS_BRANDS else ""),
                "url": f'https://watch.al/{lang}/shop/{w["id"]}.html',
                "image": "https://watch.al" + re.sub(r"\.jpe?g$", ".webp", w["image"],
                                                     flags=re.I)}
        if w.get("price"):
            item["offers"] = {"@type": "Offer", "priceCurrency": w.get("currency", "EUR"),
                              "price": str(w["price"]),
                              "availability": "https://schema.org/InStock"}
        els.append(list_entry(i, item, w))
    ld["mainEntity"] = {"@type": "ItemList", "numberOfItems": len(els), "itemListElement": els}
    blocks = "".join(
        '  <script type="application/ld+json">\n  '
        + json.dumps(d, indent=2, ensure_ascii=False).replace("\n", "\n  ")
        + "\n  </script>\n" for d in (ld, crumbs))
    html = html.replace("</head>", blocks + "</head>", 1)

    for pat, rep in [
        (r"<title>[^<]*</title>", "<title>%s</title>" % ui["title"]),
        (r'(<meta name="description" content=")[^"]*(")', r"\g<1>" + ui["desc"] + r"\g<2>"),
        (r'(<meta property="og:title" content=")[^"]*(")', r"\g<1>" + ui["title"] + r"\g<2>"),
        (r'(<meta property="og:description" content=")[^"]*(")', r"\g<1>" + ui["desc"] + r"\g<2>"),
        (r'(<meta property="og:url" content=")[^"]*(")', r"\g<1>" + url + r"\g<2>"),
        (r'(<meta property="og:image" content=")[^"]*(")', r"\g<1>" + img + r"\g<2>"),
        (r'(<meta name="twitter:title" content=")[^"]*(")', r"\g<1>" + ui["title"] + r"\g<2>"),
        (r'(<meta name="twitter:description" content=")[^"]*(")',
         r"\g<1>" + ui["desc"] + r"\g<2>"),
        (r'(<link rel="canonical" href=")[^"]*(")', r"\g<1>" + url + r"\g<2>"),
    ]:
        html = re.sub(pat, rep, html, count=1)
    for lg in ("en", "it", "sq"):
        html = re.sub(rf'(<link rel="alternate" hreflang="{lg}"\s+href=")[^"]*(")',
                      r"\g<1>" + f"https://watch.al/{lg}/shop/new.html" + r"\g<2>", html, count=1)
    html = re.sub(r'(<link rel="alternate" hreflang="x-default"\s+href=")[^"]*(")',
                  r"\g<1>" + "https://watch.al/en/shop/new.html" + r"\g<2>", html, count=1)
    # cloned from the shop index, the language button pointed at the next language's shop
    # index; a visitor without JS and a crawler's first read now get this page's own twin
    html = set_lang_button(html, f"/{NEXT_LANG[lang]}/shop/new.html")

    cards = "\n        ".join(card(w, lang) for w in items)
    body = (
      '<main id="main-content">\n'
      f'    <nav class="shop-crumb" aria-label="Breadcrumb"><div class="breadcrumb-inner">'
      f'<a href="/{lang}/">{ui["home"]}</a>'
      f'<i class="fas fa-chevron-right" aria-hidden="true"></i>'
      f'<a href="/{lang}/shop/">{ui["shop"]}</a>'
      f'<i class="fas fa-chevron-right" aria-hidden="true"></i>'
      f'<span aria-current="page">{ui["crumb"]}</span></div></nav>\n'
      '    <section style="max-width:80rem;margin:0 auto;padding:2rem 1.5rem 0">\n'
      f'      <h1 style="font-size:2rem;margin:0 0 .75rem">{ui["h1"]}</h1>\n'
      f'      <p style="max-width:46rem;color:#555;margin:0 0 1.75rem">{ui["intro"]}</p>\n'
      '      <div class="shop-grid">\n        ' + cards + '\n      </div>\n'
      f'      <p style="margin:2rem 0 0"><a href="/{lang}/shop/" '
      f'style="color:var(--accent-gold);text-decoration:underline;text-underline-offset:3px">'
      f'{ui["shop"]}</a></p>\n'
      '    </section>\n  </main>')
    i, j = html.index("<main"), html.index("</main>") + len("</main>")
    html = html[:i] + body + html[j:]
    # shop.js would hydrate the grid from the FULL catalogue and wipe the arrivals
    html = re.sub(r'\s*<script src="shop\.js[^>]*></script>', "", html)
    # Without shop.js these are static cards, and nothing marked a sold watch here
    # until the next regen. stock-live.js flips them from the CRM feed, exactly as
    # on the brand pages (gen_brand_pages.py, same anchor on any ?v=).
    if '<script src="/stock-live.js' not in html:
        html = re.sub(r'(<script src="/shared\.js\?v=\d+" defer></script>)',
                      r'\1\n  <script src="/stock-live.js?v=3" defer></script>',
                      html, count=1)
    assert '<script src="/stock-live.js' in html, f"{lang}: new.html stock-live.js missing"
    return html


def home_strip(lang):
    """[DB-007.f] The Just Arrived line on the three language homepages.

    The homepages are HAND-WRITTEN and no generator owns their markup (CLAUDE.md says so
    outright), which is exactly why this strip is generated into a marker region rather than
    typed: a hand-typed "just arrived" naming three watches is false the day the fourth lands.
    Same contract as gen_stats' data-stat spans, which is the existing precedent for a generator
    reaching into these files.

    It lists NAMES and links only, no prices. A price here would have to be paired with its Lek
    twin to satisfy verify-stats check E, and the product page already owns the price.
    """
    label = {"en": "Just Arrived", "it": "Appena Arrivati", "sq": "Sapo Ardhur"}[lang]
    links = " ".join(
        f'<a href="/{lang}/shop/{w["id"]}.html" class="underline hover:no-underline">'
        f'{w["brand"]} {w["model"]}</a>'
        + ("" if i == len(arrivals()[:4]) - 1 else '<span class="text-gray-400"> &middot; </span>')
        for i, w in enumerate(arrivals()[:4]))
    return (f'<a href="/{lang}/shop/new.html" class="gold font-semibold tracking-widest uppercase text-xs">'
            f'{label}</a><span class="text-gray-400"> &middot; </span>'
            f'<span class="text-sm">{links}</span>')


HOME_RE = re.compile(r'(<div data-new-arrivals[^>]*>)(.*?)(</div>)', re.S)


# [DB-027] home_prices — the prices of the watches the homepages feature
# WHY:    six cards, two hero watches and their eight Offers are typed into three hand-written pages.
#         A sale has to reach them, and has to leave them again.
# DOES:   finds each watch by its link and writes its price, was-line, ribbon and Offer from
#         watches.json through sale_view, whatever stood there. Out of a sale it writes exactly the
#         bytes the pages were typed with, so it changes nothing.
HOME_CARD_RE = re.compile(r'<article class="watch-card.*?</article>', re.S)
HOME_HERO_RE = re.compile(r'<a class="hero-watch".*?</a>', re.S)
HOME_PRICE_RE = re.compile(
    r'(?:<div>)?<p class="watch-price"[^>]*>.*?</p>(?:<p class="was-price-line">.*?</p></div>)?', re.S)
HOME_BADGE_RE = re.compile(r'\n\s*<span class="sale-badge">.*?</span>')
HOME_OFFER_RE = re.compile(
    r'"price": "\d+",(?P<mid>(?:(?!"@type": "Product").)*?)"priceValidUntil": "[0-9-]+",'
    r'(?P<end>(?:(?!"@type": "Product").)*?"url": "https://watch\.al/[a-z]{2}/shop/(?P<id>[a-z0-9.-]+)\.html")',
    re.S)


def home_prices(html, lang):
    by_id = {w["id"]: catalog_stats.sale_view(w) for w in W}

    def find(block):
        m = re.search(rf'href="/{lang}/shop/([a-z0-9.-]+)\.html"', block)
        assert m and m.group(1) in by_id, f"{lang}: a homepage watch is not in the catalogue"
        return by_id[m.group(1)]

    def figures(w):
        return f'\u20ac{w["price"]}', f'{catalog_stats.nfmt(catalog_stats.lek(w["price"]), lang)} L'

    def one_card(m):
        block, w = m.group(0), find(m.group(0))
        op = w.get("originalPrice")
        on = bool(op and op > w["price"])
        eur, lk = figures(w)
        price = (f'<p class="watch-price"{catalog_stats.sale_attr(w, lang)}>{eur}'
                 f'<span style="font-size:.78rem;color:#6b6b6b;font-weight:400"> &middot; {lk}</span></p>')
        if on:
            price = (f'<div>{price}<p class="was-price-line">{L[lang]["was"]}'
                     f'\u20ac{op}</p></div>')   # these pages lead with the euro in all three languages
        block, n = HOME_PRICE_RE.subn(lambda _: price, block)
        assert n == 1, f"{lang}: {w['id']} has {n} price lines on the homepage"
        block = HOME_BADGE_RE.sub("", block)
        if on:
            block, n = re.subn(r'(\n(\s*)<span class="watch-badge">[^<]*</span>)',
                               lambda b: f'{b.group(1)}\n{b.group(2)}<span class="sale-badge">'
                                         f'\u2212{catalog_stats.badge_pct(w)}%</span>', block, count=1)
            assert n == 1, f"{lang}: {w['id']} has no badge line on the homepage"
        return block

    def one_hero(m):
        w = find(m.group(0))
        eur, lk = figures(w)
        op = w.get("originalPrice")
        old = (f' <s class="hw-was">\u20ac{op}</s>'
               if op and op > w["price"] else "")
        new = (f'<span class="hw-price"{catalog_stats.sale_attr(w, lang)}>{eur}'
               f'<small> &middot; {lk}</small>{old}</span>')
        out, n = re.subn(r'<span class="hw-price"[^>]*>.*?</small>(?: <s class="hw-was">[^<]*</s>)?</span>',
                         lambda _: new, m.group(0), flags=re.S)
        assert n == 1, f"{lang}: hero {w['id']} has {n} price lines"
        return out

    def one_offer(m):
        w = by_id[m.group("id")]
        until = (catalog_stats.SALE["last_day"] if w.get("regularPrice")
                 else f"{date.today().year + 1}-12-31")
        return (f'"price": "{w["price"]}",{m.group("mid")}"priceValidUntil": "{until}",{m.group("end")}')

    html = HOME_CARD_RE.sub(one_card, html)
    html = HOME_HERO_RE.sub(one_hero, html)
    html, n = HOME_OFFER_RE.subn(one_offer, html)
    assert n == 8, f"{lang}: {n} homepage Offers rewritten, expected 8"
    return html


def arrivals_html(lang):
    cards = "\n        ".join(card(w, lang) for w in arrivals())
    return (
        '\n    <section id="newArrivals" style="max-width:80rem;margin:0 auto;'
        'padding:1.5rem 1.5rem 0">\n'
        f'      <h2 style="font-size:1.25rem;margin:0 0 .25rem"><a href="/{lang}/shop/new.html" '
        f'style="color:inherit;text-decoration:none">{NEW_TITLE[lang]}</a></h2>\n'
        f'      <p style="font-size:.85rem;color:#888;margin:0 0 1rem">{NEW_SUB[lang]} '
        f'<a href="/{lang}/shop/new.html" style="color:var(--accent-gold);'
        f'text-decoration:underline;text-underline-offset:3px">{SEE_ALL[lang]}</a></p>\n'
        '      <div class="shop-grid">\n        ' + cards + '\n      </div>\n'
        '    </section>\n')

# [DB-007.d] main — the per-language rewrite pipeline + sanity block
# DOES:   steps 1-8 rewrite one shop index in place (grid, ItemList, crumb/delivery,
#         SEO section, FAQ LD, metas, schema descs, dead tag removal), preserving
#         each file's BOM and line endings; the sanity block then re-reads the file
#         and asserts cards/links/schema/FAQ visibility all agree.
def main():
    for lang in ("en", "it", "sq"):
        f = BASE / lang / "shop" / "index.html"
        raw = f.read_bytes()
        bom = raw.startswith(BOM)
        text = raw[len(BOM):].decode("utf-8") if bom else raw.decode("utf-8")
        eol = "\r\n" if "\r\n" in text else "\n"
        norm = text.replace("\r\n", "\n")
    
        # 1. pre-render the grid (replace skeleton, or refresh a previous pre-render)
        m = GRID_RE.search(norm)
        assert m, f"{lang}: shopGrid block not found"
        cards = "\n      " + "\n      ".join(card(w, lang) for w in W) + "\n    "
        norm = norm[:m.start(2)] + cards + norm[m.end(2):]

        # 1b. the New Arrivals row, above the count line and the grid. Strip any previous
        #     render first so repeated builds replace it instead of stacking copies.
        norm = NEW_RE.sub("\n", norm)
        anchor = '\n    <p class="shop-count"'
        assert norm.count(anchor) == 1, f"{lang}: shop-count anchor x{norm.count(anchor)}"
        norm = norm.replace(anchor, arrivals_html(lang) + anchor, 1)

        # 1c. the brand nav, above the grid. These ten links used to render only inside
        #     #shop-seo, which is BELOW the grid, so the shop index reached its own brand
        #     hubs only after eighty-eight product cards. Same strip-then-insert shape as
        #     New Arrivals above, and it goes OUTSIDE #shopGrid for the same reason: shop.js
        #     replaces that div's innerHTML on every filter click and would wipe it.
        norm = BRAND_NAV_RE.sub("\n", norm)
        norm = norm.replace(anchor, brand_nav_html(lang, W) + anchor, 1)
    
        # 2. regenerate the static ItemList JSON-LD from watches.json
        done = False
        for s in SCRIPT_RE.finditer(norm):
            body = s.group(1)
            if not body.strip():
                continue
            d = json.loads(body)
            if isinstance(d, dict) and d.get("@type") == "ItemList":
                payload = json.dumps(itemlist(lang, d), indent=2, ensure_ascii=False)
                payload = "\n  " + payload.replace("\n", "\n  ") + "\n  "
                norm = norm[:s.start(1)] + payload + norm[s.end(1):]
                done = True
                break
        assert done, f"{lang}: ItemList not found"

        # 3. visible Home > Shop crumb, placed on the LIGHT content area just above the
        #    filter controls. It must NOT go above the hero: a pale band between the dark
        #    sticky header and the dark hero cuts the top of the page in half.
        #    Directly under it sits the delivery bar: delivery for 3 euro, pay on arrival,
        #    the 1-year guarantee, linking to shop/delivery.html. It answers the three
        #    objections a buyer outside Durres has before they will open a card.
        norm = re.sub(r'<style>\.shop-crumb.*?</nav>', "", norm, flags=re.S)   # drop any old copy
        norm = re.sub(r'<nav class="shop-crumb".*?</nav>', "", norm, flags=re.S)
        norm = re.sub(r'<style>\.shop-deliv.*?</style>', "", norm, flags=re.S)
        norm = re.sub(r'<div class="shop-deliv">.*?</div></div>', "", norm, flags=re.S)
        norm = re.sub(r'<button type="button" class="filters-toggle".*?</button>', "", norm, flags=re.S)
        anchor = '<div class="shop-controls">'
        assert norm.count(anchor) == 1, f"{lang}: shop-controls anchor x{norm.count(anchor)}"
        norm = norm.replace(anchor, CRUMB_CSS + crumb_html(lang)
                            + DELIVERY_CSS + delivery_bar_html(lang) + FILTERS_TOGGLE[lang] + anchor, 1)

        # 4. below-grid geo lead + FAQ section, just before </main>
        sec = seo_section_html(lang, W)
        old_sec = re.search(r'<section id="shop-seo".*?</section>', norm, re.S)
        if old_sec:
            norm = norm[:old_sec.start()] + sec + norm[old_sec.end():]
        else:
            i = norm.index("</main>")
            norm = norm[:i] + sec + "\n  " + norm[i:]

        # 5. FAQPage JSON-LD matching the visible FAQ byte for byte
        faq_tag = ('<script type="application/ld+json" id="ld-shop-faq">'
                   + json.dumps(faq_jsonld(lang, W), ensure_ascii=False) + "</script>")
        old_faq = re.search(r'<script type="application/ld\+json" id="ld-shop-faq">.*?</script>', norm, re.S)
        if old_faq:
            norm = norm[:old_faq.start()] + faq_tag + norm[old_faq.end():]
        else:
            i = norm.index("</head>")
            norm = norm[:i] + faq_tag + "\n" + norm[i:]

        # 6. meta + og description with the COD/Tirana hooks (titles untouched)
        desc = seo_fill(SEO_COPY[lang]["desc"], W, lang)
        norm = re.sub(r'(<meta name="description" content=")[^"]*(")',
                      lambda m: m.group(1) + desc + m.group(2), norm, count=1)
        norm = re.sub(r'(<meta property="og:description" content=")[^"]*(")',
                      lambda m: m.group(1) + desc + m.group(2), norm, count=1)

        # 7. refresh the stale schema descriptions from live data.
        #    Replacements change block lengths, so matches are applied in REVERSE
        #    document order: earlier spans stay valid while later ones are rewritten.
        for s in reversed(list(SCRIPT_RE.finditer(norm))):
            body = s.group(1)
            if not body.strip():
                continue
            d = json.loads(body)
            changed = False
            if isinstance(d, dict) and "@graph" in d:
                for node in d["@graph"]:
                    ts = node.get("@type")
                    if ts == "LocalBusiness" or (isinstance(ts, list) and "LocalBusiness" in ts):
                        node["description"] = seo_fill(SEO_COPY[lang]["biz_desc"], W, lang)
                        changed = True
                # the @graph carried a FAQPage whose 8 questions were never visible on the
                # page (Google requires FAQ content to be visible) and which would duplicate
                # the visible ld-shop-faq block. Drop it; ld-shop-faq is the only FAQPage.
                pruned = [n for n in d["@graph"] if n.get("@type") != "FAQPage"]
                if len(pruned) != len(d["@graph"]):
                    d["@graph"] = pruned
                    changed = True
            elif isinstance(d, dict) and d.get("@type") == "CollectionPage":
                d["description"] = seo_fill(SEO_COPY[lang]["coll_desc"], W, lang)
                # numberOfItems was hand-typed as 30 and had been wrong since the
                # catalogue passed 30. It is not a valid CollectionPage property
                # either (schema.org puts it on ItemList), and the sibling
                # ItemList block on this same page already publishes the real
                # count. Drop it rather than generate it: a second copy of a
                # number is a second thing that can go stale.
                d.pop("numberOfItems", None)
                changed = True
            if changed:
                payload = json.dumps(d, indent=2, ensure_ascii=False)
                payload = "\n  " + payload.replace("\n", "\n  ") + "\n  "
                norm = norm[:s.start(1)] + payload + norm[s.end(1):]

        # 8. drop the empty shop-ld-list tag: the static ItemList above is the single
        #    source of truth now (shop.js no longer injects a runtime duplicate)
        norm = re.sub(r'\s*<script type="application/ld\+json" id="shop-ld-list"></script>', "", norm)

        out = norm.replace("\n", eol) if eol == "\r\n" else norm
        f.write_bytes((BOM if bom else b"") + out.encode("utf-8"))
    
        # sanity
        chk = f.read_text(encoding="utf-8-sig")
        for b in SCRIPT_RE.findall(chk):
            if b.strip():
                json.loads(b)
        n_cards = chk.count('<article class="watch-card')
        # shop/ also holds delivery.html, which is a page not a product. Count product
        # links against the catalog ids rather than "everything under shop/".
        linked = set(re.findall(rf'href="/{lang}/shop/([a-z0-9.-]+)\.html"', chk))
        ids = {w["id"] for w in W}
        assert ids <= linked, f"{lang}: unlinked products {sorted(ids - linked)}"
        # `delivery` and `new` are PAGES under shop/, not products, so neither is a stray link
        stray = sorted(linked - ids - {"delivery", "new"})
        assert not stray, f"{lang}: stray shop links {stray}"
        n_links = len(ids)
        il = [json.loads(b) for b in SCRIPT_RE.findall(chk) if b.strip() and '"ItemList"' in b][0]
        # the New Arrivals row re-renders NEW_N of the same watches above the grid, so the page
        # legitimately carries more cards than the catalogue has watches
        assert n_cards == len(W) + len(arrivals()), \
            f"{lang}: {n_cards} cards != {len(W)} + {len(arrivals())} arrivals"
        assert "delivery" in linked, f"{lang}: delivery page not linked from the shop index"
        # itemlist() excludes sold, so this must compare against the live count, not
        # len(W). It asserted len(W) and would have crashed the first time a watch
        # was marked sold.
        assert il["numberOfItems"] == len(il["itemListElement"]) == S.n, f"{lang}: ItemList count"
        assert "\u2014" not in chk.split("</head>")[1].replace('watch-ref">Ref. \u2014', ""), f"{lang}: em dash"
        body_html = chk.split("</head>")[1]
        n_faq_vis = body_html.count('<details class="faq-item"')
        fd = [json.loads(b) for b in SCRIPT_RE.findall(chk) if b.strip() and '"FAQPage"' in b]
        fd = [d for d in fd if d.get("@type") == "FAQPage"]  # top-level only; @graph FAQ is pruned
        assert len(fd) == 1 and len(fd[0]["mainEntity"]) == n_faq_vis == 6, f"{lang}: FAQ sync"
        assert '"FAQPage"' not in json.dumps([json.loads(b) for b in SCRIPT_RE.findall(chk)
                                              if b.strip() and "@graph" in b]), f"{lang}: graph FAQ left"
        stripped = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body_html))
        for q in fd[0]["mainEntity"]:
            probe = re.sub(r"\s+", " ", q["acceptedAnswer"]["text"])[:60]
            assert probe in stripped, f"{lang}: FAQ answer not visible: {probe[:40]}"
        assert 'class="shop-crumb"' in chk, f"{lang}: crumb missing"
        assert "shop-ld-list" not in chk, f"{lang}: empty ld tag still present"
        print(f"{lang}/shop/index.html: {n_cards} cards, {n_links} links, "
              f"ItemList {il['numberOfItems']}, FAQ {n_faq_vis}, crumb OK")

    # --- the dedicated New Arrivals page, cloned from the index just written ------------------
    for lang in ("en", "it", "sq"):
        src = (BASE / lang / "shop" / "index.html").read_text(encoding="utf-8-sig")
        html = build_new_page(lang, src)
        p = BASE / lang / "shop" / "new.html"
        old = p.read_text(encoding="utf-8-sig") if p.exists() else None
        if old != html:
            p.write_bytes(html.encode("utf-8"))
        chk = p.read_text(encoding="utf-8-sig")
        assert chk.count('rel="canonical"') == 1 and f"/{lang}/shop/new.html" in chk, \
            f"{lang}: new.html canonical"
        assert len(re.findall(r'rel="alternate" hreflang=', chk)) == 4, \
            f"{lang}: new.html hreflang set is not four"
        for b in SCRIPT_RE.findall(chk):
            if b.strip():
                json.loads(b)
        print(f"{lang}/shop/new.html: {chk.count('<article class=\"watch-card')} cards")

    # --- the Just Arrived line on the three hand-written homepages ---------------------------
    for lang in ("en", "it", "sq"):
        f = BASE / lang / "index.html"
        raw = f.read_bytes()
        bom = raw.startswith(BOM)
        eol = "\r\n" if b"\r\n" in raw else "\n"
        norm = raw.decode("utf-8-sig").replace("\r\n", "\n")
        m = HOME_RE.search(norm)
        assert m, f"{lang}: no <div data-new-arrivals> region on the homepage"
        norm = norm[:m.start(2)] + home_strip(lang) + norm[m.end(2):]
        norm = home_prices(norm, lang)
        f.write_bytes((BOM if bom else b"") + norm.replace("\n", eol).encode("utf-8"))
        chk = f.read_text(encoding="utf-8-sig")
        for w in arrivals()[:4]:
            assert f'/{lang}/shop/{w["id"]}.html' in chk, \
                f"{lang}: homepage strip lost {w['id']}"
        print(f"{lang}/index.html: Just Arrived line rebuilt")


if __name__ == "__main__":
    main()
    print("SHOP GRID PRE-RENDERED")
