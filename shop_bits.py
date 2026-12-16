#!/usr/bin/env python3
"""[DB-014] shop_bits.py — shared HTML building blocks for the three shop generators.
DOES:   one definition each of the price strings (Lek-first for SQ), the visible
        shop breadcrumb + its BreadcrumbList, the delivery reassurance bar, the
        open-now indicator, and the retired-watch redirect stub.

shop_bits.py
Shared building blocks for the three shop generators (gen_product_pages.py,
gen_shop_index.py, gen_brand_pages.py).

Anything here that is also produced at runtime by shop.js / watch.js MUST be kept
byte-identical in both places, otherwise the static HTML and the rendered page
disagree (that bug was found and fixed in Session B and must not come back).

Kept here so there is exactly one definition of:
  * the Lek conversion and the price string, including the Albanian Lek-first order
  * the shop breadcrumb (labels, brand slugs, markup)
  * the "open now" walk-in indicator
"""

import re

from catalog_stats import LEK_RATE, lek, nfmt, slugify  # one definition, see catalog_stats.py

# Brands that have a landing page. Others fall back to a breadcrumb without a
# brand level, because a non-final BreadcrumbList item needs a real URL.
# Watches marked Swiss Made on the physical watch, owner-verified with the case
# in hand, never inferred from a dial photo. Cortébert joined Hislon 2026-08-24.
# The three shop.js copies carry a hand-mirrored array of this set.
SWISS_BRANDS = {"Hislon", "Cortébert"}

# The condition and sold words a card or a product page prints, per language. English is the
# catalogue's own word. Mirrors condMap in it/ and sq/shop/shop.js (the repainted card) and
# L.sold in stock-live.js (the live sold flip). Until 2026-10-15 the static Italian and
# Albanian cards and every product page printed the English "New", 367 times, so the HTML
# Google reads first said New on pages whose visitors were shown Nuovo or I ri.
COND_LABEL = {"it": {"New": "Nuovo", "Pre-owned": "Usato"},
              "sq": {"New": "I ri", "Pre-owned": "I përdorur"}}
SOLD_LABEL = {"en": "Sold out", "it": "Esaurito", "sq": "Mbaroi stoku"}


def cond_label(cond, lang):
    """[DB-014.i] The condition word in the page's language; a value with no entry passes as written."""
    return COND_LABEL.get(lang, {}).get(cond, cond)


# The header's language button cycles en -> sq -> it -> en (CONFIG.langs in shared.js), which
# rewrites its href to the next language's hreflang twin when it runs. The href in the HTML is
# what a crawler and a visitor without JS follow, so it must already be that twin. The brand
# pages and New Arrivals are cloned from the shop index and kept its link to the next
# language's SHOP INDEX until 2026-10-15. verify-sitemap holds every sitemap page to it.
NEXT_LANG = {"en": "sq", "sq": "it", "it": "en"}
_LANG_BUTTON = re.compile(r'(<a href=")[^"]*("[^>]*data-action="toggle-lang")')


def set_lang_button(html, path):
    """[DB-014.j] Point every header language button at `path`, the page's next-language twin."""
    out, n = _LANG_BUTTON.subn(lambda m: m.group(1) + path + m.group(2), html)
    assert n >= 1, "no language button (a[data-action=toggle-lang]) found"
    return out

# BRAND_SLUGS is DERIVED from BRANDS, at the bottom of this file. It used to be a
# literal here, and it drifted exactly as the comment above BRANDS warned it would:
# Casio and Citizen were added to BRANDS, their hub pages were built, and this dict
# was not touched. crumb_html and crumb_jsonld read this dict, so for months every
# Casio and Citizen product page shipped a three-step breadcrumb with no brand in it
# and no link to its own hub, while every other brand shipped four:
#     Home > Shop > Casio A159WA
#     Home > Shop > Hislon > Hislon Classic
# That is why casio.html had one inbound link in the whole repository. A third copy
# of the same mapping lived in tools/gates/audit-watches.py and was also eight
# entries long, so the gate was blind to precisely the two brands that were broken.
# Both are gone. There is one list now, and it is BRANDS.

# Breadcrumb labels. watch.js carries the same strings; change both together.
CRUMBS = {
    "en": {"home": "Home", "shop": "Shop"},
    "it": {"home": "Home", "shop": "Negozio"},
    "sq": {"home": "Kryefaqja", "shop": "Dyqani"},
}


# A watch with no price yet. ONE home, because it is rendered in four places
# that must agree byte for byte: price_html and card_price_html below, the
# product-page template in scripts/make-new-watch-pages.py, and watchCard() in
# each {lang}/shop/shop.js. Both renderers here used to return the ENGLISH
# string in all three languages while shop.js returned the translated one, so an
# Albanian card said "Price on request" until hydration and "Çmimi me kërkesë"
# after it. Nothing caught it because no watch was priceless until the Cortébert
# rectangular arrived unpriced on 2026-08-25.
PRICE_ON_REQUEST = {
    "en": "Price on request",
    "it": "Prezzo su richiesta",
    "sq": "Çmimi me kërkesë",
}


def price_html(price, currency, lang, small="1.1rem"):
    """[DB-014.a] Product-page price line.

    Albanian customers judge the Lek figure, so SQ leads with Lek and shows EUR
    second. EN/IT keep EUR first. Mirrored in watch.js.
    """
    if not price:
        return PRICE_ON_REQUEST[lang]
    eur = f"€{price}"
    l = lek(price, currency)
    if not l:
        return eur
    sec = f'<span style="font-size:{small};color:#6b6b6b;font-weight:500;margin-left:.5rem">'
    if lang == "sq":
        return f'{nfmt(l, lang)} L{sec}· {eur}</span>'
    return f'{eur}{sec}· {nfmt(l, lang)} L</span>'


def card_price_html(price, currency, lang):
    """[DB-014.b] Grid-card price line (smaller secondary text). Mirrored in shop.js."""
    if not price:
        # A span, not a bare string. The phrase must not inherit the tag's 1.45rem
        # display serif: at that size it runs ~190px in EN and ~220px in IT, which
        # overflows the 344px card footer in the 3-column desktop grid and wraps the
        # Enquire button onto its own row. Mirrored by fmt() in all three shop.js.
        return f'<span class="por">{PRICE_ON_REQUEST[lang]}</span>'
    eur = ("€" if currency == "EUR" else str(currency)) + nfmt(price, lang)
    l = lek(price, currency)
    if not l:
        return eur
    sec = '<span style="font-size:.78rem;color:#6b6b6b;font-weight:400">'
    if lang == "sq":
        return f'{nfmt(l, lang)} L{sec} · {eur}</span>'
    return f'{eur}{sec} · {nfmt(l, lang)} L</span>'


CRUMB_CSS = (
    "<style>"
    ".shop-crumb{max-width:80rem;margin:0 auto;padding:1rem 1.5rem 0;font-size:.8rem;"
    "color:var(--text-secondary,#4a4a4a);display:flex;align-items:center;gap:.5rem;flex-wrap:wrap}"
    ".shop-crumb a{color:var(--accent-gold-accessible,#7a6240);text-decoration:underline;"
    "text-underline-offset:2px}"
    ".shop-crumb a:hover{color:var(--accent-gold,#b4945c)}"
    ".shop-crumb i{font-size:.65rem;color:#bbb}"
    ".shop-crumb [aria-current]{color:var(--text-primary,#2a2a2a);font-weight:600}"
    "</style>"
)


def crumb_html(lang, brand=None, leaf=None):
    """[DB-014.c] Visible breadcrumb for shop pages.

    Deliberately NOT class="breadcrumb": shared.css force-hides that
    (`.breadcrumb{display:none!important}`) sitewide, so reusing it would render nothing.
    """
    c = CRUMBS[lang]
    sep = '<i class="fas fa-chevron-right" aria-hidden="true"></i>'
    parts = [f'<a href="/{lang}/">{c["home"]}</a>', sep,
             f'<a href="/{lang}/shop/">{c["shop"]}</a>']
    slug = BRAND_SLUGS.get(brand or "")
    if brand and slug and leaf:
        parts += [sep, f'<a href="/{lang}/shop/brand/{slug}.html">{brand}</a>']
    tail = leaf if leaf else brand
    if tail:
        parts += [sep, f'<span aria-current="page">{tail}</span>']
    return ('<nav class="shop-crumb" aria-label="Breadcrumb">' + "".join(parts) + "</nav>")


# --- delivery reassurance bar ---------------------------------------------------
# The three objections a buyer outside Durres has before they will click a card:
# what does delivery cost, when do I pay, and what if it is wrong. All three are
# answered in full on {lang}/shop/delivery.html, which this bar links to.
# Icons are limited to the 64 glyphs in the subsetted font (fa-truck is not one).
DELIVERY_CSS = (
    "<style>"
    ".shop-deliv{max-width:80rem;margin:.75rem auto 0;padding:.7rem 1.5rem;font-size:.82rem;"
    "display:flex;align-items:center;gap:.5rem 1.4rem;flex-wrap:wrap;"
    "color:var(--text-secondary,#4a4a4a)}"
    ".shop-deliv-in{display:flex;align-items:center;gap:.5rem 1.4rem;flex-wrap:wrap;"
    "background:#f7f5f0;border-left:3px solid var(--accent-gold,#b4945c);border-radius:0 .5rem .5rem 0;"
    "padding:.6rem 1rem;width:100%}"
    ".shop-deliv span{display:inline-flex;align-items:center;gap:.4rem}"
    ".shop-deliv i{color:var(--accent-gold-accessible,#7a6240);font-size:.8rem}"
    ".shop-deliv a{color:var(--accent-gold-accessible,#7a6240);text-decoration:underline;"
    "text-underline-offset:2px;font-weight:600;margin-left:auto;display:inline-flex;"
    "align-items:center;gap:.35rem;white-space:nowrap}"
    ".shop-deliv a:hover{color:var(--accent-gold,#b4945c)}"
    "@media(max-width:640px){.shop-deliv a{margin-left:0}}"
    "</style>"
)

# Wording is a summary of {lang}/shop/delivery.html and must not outrun it:
# delivery for 3 euro (owner, 2026-12-07), pay the courier, the 1-year guarantee.
# The 30-day return is gone (owner, 2026-12-07: "return is 1 year that's the
# guarantee not 30 days"). No figure that is not on that page.
DELIVERY_BAR = {
    "en": (("fas fa-map-marker-alt", "Delivery anywhere in Albania: &euro;3"),
           ("fas fa-euro-sign", "Pay the courier when it arrives"),
           ("fas fa-shield-alt", "1-year guarantee on every watch"),
           "How ordering works"),
    "it": (("fas fa-map-marker-alt", "Consegna in tutta l&rsquo;Albania: &euro;3"),
           ("fas fa-euro-sign", "Pagate il corriere alla consegna"),
           ("fas fa-shield-alt", "Garanzia di 1 anno su ogni orologio"),
           "Come funziona l&rsquo;ordine"),
    "sq": (("fas fa-map-marker-alt", "D&euml;rges&euml; kudo n&euml; Shqip&euml;ri: 300 lek&euml;"),
           ("fas fa-euro-sign", "Paguani korrierin kur mb&euml;rrin"),
           ("fas fa-shield-alt", "Garanci 1-vje&ccedil;are p&euml;r &ccedil;do or&euml;"),
           "Si funksionon porosia"),
}


def delivery_bar_html(lang):
    """[DB-014.d] Slim reassurance strip linking to the delivery, payment and returns page."""
    *points, link = DELIVERY_BAR[lang]
    items = "".join(
        f'<span><i class="{icon}" aria-hidden="true"></i>{text}</span>' for icon, text in points)
    return ('<div class="shop-deliv"><div class="shop-deliv-in">' + items
            + f'<a href="/{lang}/shop/delivery.html">{link}'
              '<i class="fas fa-chevron-right" aria-hidden="true"></i></a></div></div>')


def crumb_jsonld(lang, page_url, brand=None, leaf=None):
    """[DB-014.e] BreadcrumbList matching crumb_html exactly. watch.js builds the same shape."""
    c = CRUMBS[lang]
    items = [
        {"@type": "ListItem", "position": 1, "name": c["home"],
         "item": f"https://watch.al/{lang}/"},
        {"@type": "ListItem", "position": 2, "name": c["shop"],
         "item": f"https://watch.al/{lang}/shop/"},
    ]
    slug = BRAND_SLUGS.get(brand or "")
    if brand and slug and leaf:
        items.append({"@type": "ListItem", "position": 3, "name": brand,
                      "item": f"https://watch.al/{lang}/shop/brand/{slug}.html"})
    tail = leaf if leaf else brand
    if tail:
        items.append({"@type": "ListItem", "position": len(items) + 1, "name": tail,
                      "item": page_url})
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": items}


# --- open-now walk-in indicator -------------------------------------------------
# Mon-Sat 08:30-13:30 and 16:30-20:30, closed Sunday (the owner's Google profile from
# 2026-12-04; matches the LocalBusiness openingHoursSpecification, two windows). "am" is the
# morning window's text and "break" the 13:30-16:30 gap; shared.js picks by the minute.
# Uses Europe/Tirane so a visitor abroad still sees the shop's real state, and degrades
# to the plain hours line when JS is unavailable.
OPEN_NOW_TEXT = {
    "en": {"fallback": "Mon to Sat, 8:30 to 13:30 and 16:30 to 20:30",
           "am": "Open now, until 13:30", "open": "Open now, until 20:30",
           "break": "Opens again today at 16:30", "soon": "Opens today at 8:30",
           "tomorrow": "Opens tomorrow at 8:30", "monday": "Opens Monday at 8:30"},
    "it": {"fallback": "Lun-Sab, 8:30-13:30 e 16:30-20:30",
           "am": "Aperto ora, fino alle 13:30", "open": "Aperto ora, fino alle 20:30",
           "break": "Riapre oggi alle 16:30", "soon": "Apre oggi alle 8:30",
           "tomorrow": "Apre domani alle 8:30", "monday": "Apre lunedì alle 8:30"},
    "sq": {"fallback": "Hën-Sht, 8:30-13:30 dhe 16:30-20:30",
           "am": "Hapur tani, deri 13:30", "open": "Hapur tani, deri 20:30",
           "break": "Rihapet sot në 16:30", "soon": "Hapet sot në 8:30",
           "tomorrow": "Hapet nesër në 8:30", "monday": "Hapet të hënën në 8:30"},
}


def open_now_html(lang):
    """[DB-014.f] Walk-in indicator. The strings ride on data attributes and shared.js does the
    work.

    It used to carry its own inline <script>, which never ran once: these pages set
    script-src 'self' with no unsafe-inline and no nonce, so the browser refused it
    on all 186 pages that had it. A page cannot fix that itself; the logic has to
    live in a file the CSP already trusts.
    """
    t = OPEN_NOW_TEXT[lang]
    data = " ".join(f'data-on-{k}="{v}"' for k, v in t.items() if k != "fallback")
    return (
        f'<p class="open-now" id="openNow" data-open-now {data}>'
        f'<span class="open-dot" aria-hidden="true"></span>'
        f'<span class="open-txt">{t["fallback"]}</span></p>'
        "<style>"
        ".open-now{display:inline-flex;align-items:center;gap:.5rem;font-size:.85rem;"
        "font-weight:600;color:var(--text-secondary,#4a4a4a);margin:.35rem 0 0}"
        ".open-dot{width:.5rem;height:.5rem;border-radius:50%;background:#bbb;flex:none}"
        ".open-now.is-open .open-dot{background:#2a9d5c;box-shadow:0 0 0 3px rgba(42,157,92,.18)}"
        ".open-now.is-open{color:#1a7a3f}"
        ".open-now.is-shut .open-dot{background:#c0392b}"
        "</style>"
    )


# [DB-006] the retired-watch stub (P125 W4) — lives HERE because
# gen_product_pages runs its page loop at module level and cannot be imported
# without regenerating every page; tests import this module instead.
STUB_TEXT = {
    "en": ("This watch is no longer available.", "Browse the shop"),
    "it": ("Questo orologio non è più disponibile.", "Vai al negozio"),
    "sq": ("Kjo orë nuk është më në katalog.", "Shiko dyqanin"),
}


def stub_html(w, lang):
    """[DB-014.g] noindex + instant refresh + canonical to the shop (the watch-29 pattern).
    gen_sitemap drops noindex pages by its own generic rule; the data never
    leaves watches.json, and clearing the flag regenerates the full page."""
    name = f'{w.get("brand", "")} {w.get("model", "")}'.strip() or w["id"]
    text, link = STUB_TEXT[lang]
    target = f"/{lang}/shop/"
    return (
        f'<!DOCTYPE html>\n<html lang="{lang}" dir="ltr">\n<head>\n'
        '  <meta charset="UTF-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'  <title>{name} | Iglisi Watch</title>\n'
        '  <meta name="robots" content="noindex, follow">\n'
        f'  <meta http-equiv="refresh" content="0; url={target}">\n'
        f'  <link rel="canonical" href="https://watch.al{target}">\n'
        '</head>\n<body>\n'
        f'  <p>{text} <a href="{target}">{link}</a>.</p>\n'
        '</body>\n</html>\n'
    )


# [DB-014.h] BRANDS — slug to display name for every brand with a hub page.
# Lives here rather than in gen_brand_pages because shop_seo needs it too, to
# link the hubs from the shop index, and gen_brand_pages imports gen_shop_index,
# which imports shop_seo. Two copies of this list would drift the day a brand is
# added and only one of them was edited.
BRANDS = [
    ("daniel-klein", "Daniel Klein"),
    ("navimarine", "Navimarine"),
    ("hislon", "Hislon"),
    ("philippe-lauren", "Philippe Lauren"),
    ("bigotti", "Bigotti"),
    ("cortebert", "Cortébert"),
    ("pulsar", "Pulsar"),
    ("polotime", "POLOTIME"),
    ("casio", "Casio"),
    ("citizen", "Citizen"),
]

# Display name -> slug, derived so it can never again disagree with BRANDS. Declared
# after BRANDS rather than beside the other constants at the top because it needs
# BRANDS to exist; crumb_html and crumb_jsonld resolve it at call time, not at import,
# so the order is safe. The assert is the point of the whole exercise: catalog_stats
# .slugify is the accent-folding authority every token and filename already uses, and
# if a future brand's slug stops agreeing with it, the build stops here rather than
# shipping a breadcrumb that quietly drops the brand.
BRAND_SLUGS = {name: slug for slug, name in BRANDS}
assert all(slugify(name) == slug for slug, name in BRANDS), \
    "BRANDS slug disagrees with catalog_stats.slugify: " + ", ".join(
        "%s -> %s, expected %s" % (name, slug, slugify(name))
        for slug, name in BRANDS if slugify(name) != slug)
