#!/usr/bin/env python3
"""[DB-017] gen_product_pages.py — static product-page renderer (RUNS ON IMPORT).
DOES:   rewrites every {lang}/shop/{watch-id}.html in place from watches.json:
        hero div, specs/buy/related sections, crumb, titles/metas/JSON-LD,
        WhatsApp deep links; deleted watches become redirect stubs.
NOTES:  the page loop at the bottom is MODULE-LEVEL — importing this file
        regenerates all pages. Edit comments/docstrings only, never structure.

gen_product_pages.py
Pre-renders product page body content (H1, price, description, CTA, trust row)
into static HTML so AI crawlers and non-JS environments see real content.

watch.js continues to run for real users (progressive enhancement):
it overwrites #watch-content at runtime, so there is no functional change
for browsers — only crawlers and view-source benefit.

Run from repo root:  python gen_product_pages.py
Idempotent: safe to run multiple times.
"""
import hashlib
import json
import re
from datetime import date
import urllib.parse
from pathlib import Path

from catalog_stats import (REVIEWS, SALE, badge_pct, lek, nfmt, pct_off, sale_attr, sale_view,
                           was_text)
from contact import phone  # [CFG-010] en/it reach the owner, sq reaches his father
from shop_bits import (PRICE_ON_REQUEST, SOLD_LABEL, SWISS_BRANDS, cond_label, crumb_html,
                       crumb_jsonld, CRUMB_CSS, open_now_html,
                       price_html as shared_price_html, stub_html)

BASE = Path(__file__).parent

watches = json.loads((BASE / "watches.json").read_text(encoding="utf-8-sig"))

# --------------------------------------------------------------- reviews --
# [DB-017.a] The shape a per-watch customer review takes in watches.json.
# NOTHING READS IT YET, and that is deliberate. The field is defined and
# validated now so the first real review has somewhere to go that was decided in
# advance, instead of being invented in a hurry by whoever collects it.
#
#   "reviews": [
#     {
#       "author":  "Ardit Hoxha",      the name the customer gave, not initials
#       "rating":  5,                  integer, 1 to 5
#       "date":    "2026-08-27",       ISO, the day it was written
#       "body_en": "...",              one per language, like description_*
#       "body_it": "...",
#       "body_sq": "..."
#     }
#   ]
#
# All 3 languages are required because description_en/_it/_sq already work that
# way, and a review that exists on one language's page and not the others makes
# the 3 versions of a product disagree about what a customer said.
#
# TWO RULES FOR WHOEVER WIRES THIS UP, both from Google's own documentation and
# both easy to get wrong from the best of intentions:
#
#   1. A review may only be marked up if a visitor can SEE it on that page.
#      Emitting review JSON-LD with nothing rendered is not a shortcut to stars,
#      it is grounds for a manual action. Build the visible block FIRST.
#   2. aggregateRating is REQUIRED once more than one review is marked up, and
#      it has to be computed from them rather than typed. Leaving it out is
#      precisely what put 8 items in the invalid column on the about pages, and
#      a typed figure that disagrees with the reviews under it is worse again.
#
# Why this field is worth having at all: a per-product review can earn stars
# where a shop review never will. The reviewed entity is the watch, not Iglisi
# Watch, so it is not self-serving, and self-serving is the rule that makes the
# about pages ineligible no matter how correct their markup becomes.
REVIEW_KEYS = ("author", "rating", "date", "body_en", "body_it", "body_sq")


def check_reviews(items):
    """Fail the build on a malformed review rather than shipping one.

    Silent today, because no watch carries the field. The day one does, a
    missing language or a rating of 6 stops the build instead of reaching a
    page and then a search result.
    """
    seen = 0
    for w in items:
        revs = w.get("reviews")
        if not revs:
            continue
        assert isinstance(revs, list), "%s: reviews must be a list" % w.get("id")
        for i, r in enumerate(revs):
            where = "%s review %d" % (w.get("id"), i)
            missing = [k for k in REVIEW_KEYS if not str(r.get(k, "")).strip()]
            assert not missing, "%s: missing %s" % (where, missing)
            assert isinstance(r["rating"], int) and 1 <= r["rating"] <= 5,                 "%s: rating %r is not an integer 1 to 5" % (where, r["rating"])
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(r["date"])),                 "%s: date %r is not ISO yyyy-mm-dd" % (where, r["date"])
            seen += 1
    return seen


REVIEWS_ON_FILE = check_reviews(watches)

# slug -> category, read from the blog manifest rather than guessed, so the reading
# strip can prefer commercial articles without holding a second opinion about which
# ones those are. blog_index_data is a bare data module: no imports, no functions.
from blog_index_data import ARTICLES as _BLOG_ARTICLES  # noqa: E402
CATS = {a["slug"]: a["cat"] for a in _BLOG_ARTICLES}


# [DB-017.b] Title display budget. Google renders roughly 60 characters; past that
# the tail is cut in the SERP although the whole string is still indexed.
# audit-watches check 9 holds its own copy of this number on purpose.
TITLE_BUDGET = 60

# brand+model is not unique for the Hislon Classic / Classic Queen families, so those
# titles get the reference appended to stay distinct.
DUP_NAMES = {}
for _w in watches:
    _n = f'{_w["brand"]} {_w["model"]}'.strip()
    DUP_NAMES[_n] = DUP_NAMES.get(_n, 0) + 1

LANGS = {
    "en": {
        "desc_key": "description_en",
        # the snippet lead (meta_desc_for): price, town, payment and guarantee come FIRST,
        # because Google and every chat preview cut near 155 characters, and the old
        # tail that named the shop and the town started around character 256
        "desc_lead": "€{eur} ({lek} L) in Durrës, cash on delivery across Albania, 1-year guarantee. ",
        # A watch on sale says so in the snippet and in every WhatsApp or Facebook preview,
        # still opening with its own price (verify-product-pages check 11)
        "desc_lead_sale": "€{eur} ({lek} L), {pct}% off, in Durrës, cash on delivery across Albania, 1-year guarantee. ",
        "desc_lead_por": "Price on request in Durrës, cash on delivery across Albania, 1-year guarantee. ",
        "desc_lead_sold": "Sold out. Ask us in Durrës for a similar watch, with cash on delivery across Albania. ",
        "swiss_desc_prefix": "Swiss watch by {brand}. ",
        # the descriptor (descriptor()): who it is for, then what kind of watch
        "dsc_gender": {"men": "Men's", "women": "Women's", "unisex": ""},
        "dsc_type": {"chronograph": "Chronograph", "moonphase": "Moonphase Watch",
                     "digital": "Digital Watch", "sport": "Sport Watch", "dress": "Dress Watch"},
        "dsc_watch": "Watch",
        "dsc_gender_first": True,
        "back_href": "/en/shop/",
        "back_label": "Back to shop",
        "ref_label": "Ref.",
        "sold_text": SOLD_LABEL["en"],
        "was_label": "Was",
        "cta_label": "Order on WhatsApp",
        "ig_label": "Instagram",
        "swiss_label": "Swiss Brand",
        "trust": [
            ('<span class="trust-item" style="color:#1a7a3f;font-weight:600">'
             '<i class="fas fa-euro-sign" aria-hidden="true" style="color:#1a7a3f"></i>'
             " Cash on delivery</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-shield-alt" aria-hidden="true"></i>'
             " 1-year guarantee</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-star" aria-hidden="true"></i>'
             " Brand new &amp; genuine</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-clock" aria-hidden="true"></i>'
             " Mon–Sat 8:30–13:30 and 16:30–20:30</span>"),
        ],
        "title_tail": "Buy in Durrës, Albania",
        # [DB-017.b] the fallback tail, used when the full one will not fit the
        # 60-char display budget. The town is never dropped, only shortened.
        "title_tail_short": "Durrës, Albania",
        "specs_h": "Details",
        "spec_brand": "Brand",
        "spec_gender": "For",
        "gender_val": {"men": "Men", "women": "Women", "unisex": "Men and women"},
        "spec_ref": "Reference",
        "spec_cond": "Condition",
        "spec_price": "Price",
        "spec_avail": "Availability",
        "avail_val": "In stock in Durrës",
        "buy_h": "Delivery, payment and guarantee",
        "buy_items": [
            "1-year guarantee on every watch we sell.",
            "Cash on delivery anywhere in Albania, including Tirana.",
            "Delivery €3 (300 Lek), usually 1 to 2 days.",
            "Try it on first at our workshop on Rruga Aleksander Goga, Durrës.",
        ],
        "related_h": "What else we would show you at the counter",
        "reading_h": "Worth reading before you decide",
    },
    "it": {
        "desc_key": "description_it",
        "desc_lead": "€{eur} ({lek} L) a Durazzo, pagamento alla consegna in tutta l’Albania, garanzia di 1 anno. ",
        "desc_lead_sale": "€{eur} ({lek} L), sconto del {pct}%, a Durazzo, pagamento alla consegna in tutta l’Albania, garanzia di 1 anno. ",
        "desc_lead_por": "Prezzo su richiesta a Durazzo, pagamento alla consegna in tutta l’Albania, garanzia di 1 anno. ",
        "desc_lead_sold": "Esaurito. Chiedeteci a Durazzo un orologio simile, con pagamento alla consegna in tutta l’Albania. ",
        "swiss_desc_prefix": "Orologio svizzero {brand}. ",
        "dsc_gender": {"men": "da Uomo", "women": "da Donna", "unisex": ""},
        "dsc_type": {"chronograph": "Cronografo", "moonphase": "Orologio con Fasi Lunari",
                     "digital": "Orologio Digitale", "sport": "Orologio Sportivo",
                     "dress": "Orologio Elegante"},
        "dsc_watch": "Orologio",
        "dsc_gender_first": False,
        "back_href": "/it/shop/",
        "back_label": "Torna al negozio",
        "ref_label": "Rif.",
        "sold_text": SOLD_LABEL["it"],
        "was_label": "Prima",
        "cta_label": "Ordina su WhatsApp",
        "ig_label": "Instagram",
        "swiss_label": "Marchio Svizzero",
        "trust": [
            ('<span class="trust-item" style="color:#1a7a3f;font-weight:600">'
             '<i class="fas fa-euro-sign" aria-hidden="true" style="color:#1a7a3f"></i>'
             " Pagamento alla consegna</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-shield-alt" aria-hidden="true"></i>'
             " Garanzia 1 anno</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-star" aria-hidden="true"></i>'
             " Nuovo &amp; originale</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-clock" aria-hidden="true"></i>'
             " Lun–Sab 8:30–13:30 e 16:30–20:30</span>"),
        ],
        "title_tail": "Orologi a Durazzo",
        "title_tail_short": "Durazzo",
        "specs_h": "Dettagli",
        "spec_brand": "Marca",
        "spec_gender": "Tipo",
        "gender_val": {"men": "Da uomo", "women": "Da donna", "unisex": "Da uomo e da donna"},
        "spec_ref": "Riferimento",
        "spec_cond": "Condizione",
        "spec_price": "Prezzo",
        "spec_avail": "Disponibilità",
        "avail_val": "Disponibile a Durazzo",
        "buy_h": "Consegna, pagamento e garanzia",
        "buy_items": [
            "Garanzia di 1 anno su ogni orologio che vendiamo.",
            "Pagamento alla consegna in tutta l’Albania, Tirana inclusa.",
            "Consegna €3 (300 Lek), di solito da 1 a 2 giorni.",
            "Provalo prima nel nostro laboratorio in Rruga Aleksander Goga, Durazzo.",
        ],
        "related_h": "Cosa vi mostreremmo al banco",
        "reading_h": "Da leggere prima di decidere",
    },
    "sq": {
        "desc_key": "description_sq",
        # SQ leads with Lek, as the visible price on these pages does
        "desc_lead": "{lek} L (€{eur}) në Durrës, pagesë në dorëzim kudo në Shqipëri, garanci 1 vit. ",
        "desc_lead_sale": "{lek} L (€{eur}), me {pct}% zbritje, në Durrës, pagesë në dorëzim kudo në Shqipëri, garanci 1 vit. ",
        "desc_lead_por": "Çmimi me kërkesë në Durrës, pagesë në dorëzim kudo në Shqipëri, garanci 1 vit. ",
        "desc_lead_sold": "Mbaroi stoku. Na pyesni në Durrës për një orë të ngjashme, me pagesë në dorëzim kudo në Shqipëri. ",
        "swiss_desc_prefix": "Orë zvicerane {brand}. ",
        "dsc_gender": {"men": "për Burra", "women": "për Gra", "unisex": ""},
        "dsc_type": {"chronograph": "Kronograf", "moonphase": "Orë me Fazat e Hënës",
                     "digital": "Orë Dixhitale", "sport": "Orë Sportive", "dress": "Orë Elegante"},
        "dsc_watch": "Orë",
        "dsc_gender_first": False,
        "back_href": "/sq/shop/",
        "back_label": "Kthehu në dyqan",
        "ref_label": "Ref.",
        "sold_text": SOLD_LABEL["sq"],
        "was_label": "Ishte",
        "cta_label": "Porosit në WhatsApp",
        "ig_label": "Instagram",
        "swiss_label": "Markë Zvicerane",
        "trust": [
            ('<span class="trust-item" style="color:#1a7a3f;font-weight:600">'
             '<i class="fas fa-euro-sign" aria-hidden="true" style="color:#1a7a3f"></i>'
             " Para në dorëzim</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-shield-alt" aria-hidden="true"></i>'
             " Garanci 1 vit</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-star" aria-hidden="true"></i>'
             " E re &amp; origjinale</span>"),
            ('<span class="trust-item">'
             '<i class="fas fa-clock" aria-hidden="true"></i>'
             " Hën–Sht 8:30–13:30 dhe 16:30–20:30</span>"),
        ],
        "title_tail": "Blej Orë në Durrës",
        "title_tail_short": "Durrës",
        "specs_h": "Detaje",
        "spec_brand": "Marka",
        "spec_gender": "Për",
        "gender_val": {"men": "Burra", "women": "Gra", "unisex": "Burra dhe gra"},
        "spec_ref": "Referenca",
        "spec_cond": "Gjendja",
        "spec_price": "Çmimi",
        "spec_avail": "Disponueshmëria",
        "avail_val": "Gjendje në Durrës",
        "buy_h": "Dërgesa, pagesa dhe garancia",
        "buy_items": [
            "Garanci 1-vjeçare për çdo orë që shesim.",
            "Pagesë në dorëzim kudo në Shqipëri, përfshirë Tiranën.",
            "Dërgesa 300 lekë (€3), zakonisht 1 deri në 2 ditë.",
            "Provojeni fillimisht në punishten tonë në Rrugën Aleksander Goga, Durrës.",
        ],
        "related_h": "Çfarë do t’ju tregonim te banaku",
        "reading_h": "Ia vlen ta lexoni para se të vendosni",
    },
}


def title_for(w, lang):
    """[DB-017.b] Product <title>, also og:title and twitter:title. audit-watches check 9
    restates this formula on its own, so change both together. (It once had to match a
    title watch.js rebuilt at runtime; that renderer is gone and nothing rewrites it now.)
    The reference is included only when brand+model is not unique, which is the only
    thing separating watch-1/3/8 (Hislon Classic) and watch-2/5 (Hislon Classic Queen).
    The descriptor follows the name because 37 of 88 model names were bare codes
    ("Navimarine NM279-02") that gave a search for a women's or a sport watch nothing to
    match (2026-10-06)."""
    cfg = LANGS[lang]
    name = f'{w["brand"]} {w["model"]}'.strip()
    ref = w.get("reference", "")
    if ref and DUP_NAMES.get(name, 0) > 1:
        name += f" {ref}"
    price = w.get("price")
    price_part = f" - €{price}" if price else ""
    base = f'{name} {descriptor(w, cfg)}'.strip()
    # Fit the 60-char display budget by shedding the least query-valuable part
    # first, measured 2026-10-23 when 260 of 267 product titles ran over and the
    # cut always landed on the town. Order matters and is deliberate:
    #   1. price  - already carried by the Offer node and shown in the rich
    #               snippet, so the title is the cheapest place to lose it
    #   2. tail   - shortened, never removed
    # The town is NEVER dropped. Over-length costs display only, since Google
    # indexes the whole title, so trading the local term away to win a cosmetic
    # fit would lose real relevance for a shop that lives on local search. 104
    # long model names still exceed 60 and keep their town, which is correct.
    for cand in (f'{base}{price_part} | {cfg["title_tail"]}',
                 f'{base} | {cfg["title_tail"]}'):
        if len(cand) <= TITLE_BUDGET:
            return cand
    return f'{base} | {cfg["title_tail_short"]}'


def replace_watch_content(html: str, new_div: str) -> str:
    """[DB-017.c] Replace <div id="watch-content"...>...</div> with new_div.
    Uses depth-counting so it correctly handles nested divs (idempotent)."""
    m = re.search(r'<div id="watch-content"[^>]*>', html)
    if not m:
        return html
    start = m.start()
    pos = m.end()
    depth = 1
    end = pos
    while depth > 0 and pos < len(html):
        next_open = html.find("<div", pos)
        next_close = html.find("</div>", pos)
        if next_close == -1:
            break
        if next_open != -1 and next_open < next_close:
            depth += 1
            pos = next_open + 4
        else:
            depth -= 1
            end = next_close + 6  # len("</div>") == 6
            pos = next_close + 6
    return html[:start] + new_div + html[end:]


def build_price_html(price, currency, lang="en"):
    """[DB-017.d] SQ leads with Lek, EN/IT with EUR. Mirrored by watch.js."""
    if not price:
        return PRICE_ON_REQUEST[lang]
    return shared_price_html(price, currency, lang)


# [DB-017.e] build_img_html — the hero <picture> with condition badge + sale ribbon
# DOES:   webp source with jpg fallback, eager/high-priority load (it is the LCP),
#         Sold overrides the condition badge, and the discount ribbon logic below.
#         Both words in the page's language (shop_bits.cond_label, SOLD_LABEL): this
#         printed the English "New" and "Sold" on every Italian and Albanian page.
#         A watch with a folder in /w3d/ also turns by hand: w3d.js lays the canvas over the
#         photo once the photo is painted, so the photo stays the LCP and the fallback.
#         The hint is shown by the class w3d.js sets, never without a working canvas.
# line endings folded: the cloud job checks out CRLF and this PC LF, and the two hashes fought over 48 pages
W3D_JS = hashlib.sha1((BASE / "w3d.js").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]
W3D_HINT = {"en": "Drag to turn it", "it": "Trascina per girarlo", "sq": "T&euml;rhiqeni p&euml;r ta rrotulluar"}


def w3d_folder(w):
    """The watch's 3D folder and a version from its bytes, or None."""
    d = BASE / "w3d" / w["id"]
    files = [d / n for n in ("mesh.bin", "photo.webp", "under.webp")]
    if not all(p.exists() for p in files):
        return None
    h = hashlib.sha1()
    for p in files:
        h.update(p.read_bytes())
    return f"/w3d/{w['id']}/", h.hexdigest()[:8]


def build_img_html(w, lang, cfg):
    image = w.get("image", "")
    if not image:
        return ""
    webp = image
    jpg = re.sub(r"\.webp$", ".jpg", image, flags=re.IGNORECASE)
    # what the picture shows, for image search and screen readers: the name, then the
    # same descriptor as the title ("Navimarine NM279-02, women's dress watch")
    alt = f'{w["brand"]} {w["model"]}, {descriptor(w, cfg).lower()}'
    sold = w.get("sold", False)
    badge = SOLD_LABEL[lang] if sold else cond_label(w.get("condition", "New"), lang)
    # The catalogue's discounts were invisible here: the old renderer injected the
    # CSS for a sale ribbon and then never emitted one. Pinned top-RIGHT so it can
    # never sit on top of the condition badge, which is top-left on this page.
    sale = ""
    op, p = w.get("originalPrice"), w.get("price")
    if op and p and op > p:
        sale = f'<span class="sale-badge">-{badge_pct(w)}%</span>'
    pic = (
        f"<picture>"
        f'<source srcset="{webp}" type="image/webp">'
        f'<img src="{jpg}" alt="{alt}" fetchpriority="high" loading="eager">'
        f"</picture>"
    )
    hint = ""
    turn = None if sold else w3d_folder(w)
    if turn:
        pic = f'<div class="pdp-3d" data-w3d="{turn[0]}" data-v="{turn[1]}">{pic}</div>'
        hint = (f'<span class="pdp-turn" aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16" '
                f'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="M3 9.5c2 3.2 5.4 4.8 9 4.8s7-1.6 9-4.8"/><path d="M3.4 14 3 9.5l4.4.5M20.6 14 21 9.5l-4.4.5"/></svg>'
                f'{W3D_HINT[lang]}</span><script src="/w3d.js?v={W3D_JS}" defer></script>')
    return (
        f'<div class="watch-img-wrap{" is-3d" if turn else ""}">{pic}'
        f'<span class="watch-badge-pg">{badge}</span>{sale}{hint}'
        f"</div>"
    )


# The courier time outside Durres in days, (min, max). The owner's figure, 2026-11-23:
# usually 1 to 2 days. It is published as Offer.shippingDetails.deliveryTime.transitTime
# on every product page, and the first RISK point and the "Delivery" buy item say
# the same thing in words, so the three change together.
TRANSIT_DAYS = (1, 2)

# Delivery costs 3 euro anywhere in Albania (owner, 2026-12-07; it was free). Published
# as Offer.shippingDetails.shippingRate, rewritten every run like TRANSIT_DAYS, and said
# in words by the first RISK point, the "Delivery" buy item and shop_bits.DELIVERY_BAR.
SHIPPING_EUR = 3

# The 30-day return is gone (owner, 2026-12-07: "return is 1 year that's the guarantee
# not 30 days"). What remains is the legal right to withdraw from a distance purchase,
# 14 days (law 9902/2008 as amended; law 116/2026 neni 60 from 2027), so the Offer's
# MerchantReturnPolicy says 14, not 30. Rewritten every run.
RETURN_DAYS = 14

# Risk reversal. Every line compresses that language's own shop/delivery.html and must
# never outrun it. Glyphs are the three shop_bits.DELIVERY_BAR already uses, so the site
# speaks one visual language; fa-truck and fa-undo are NOT in the subsetted font.
RISK = {
    "en": {"points": [("fas fa-map-marker-alt", "Delivery anywhere in Albania for &euro;3, usually 1 to 2 days"),
                      ("fas fa-euro-sign", "Pay the courier at the door, in cash"),
                      ("fas fa-arrow-left", "Not for you? Hand it back for only &euro;3")],
           "link": "How ordering works"},
    "it": {"points": [("fas fa-map-marker-alt", "Consegna in tutta l&rsquo;Albania a &euro;3, di solito da 1 a 2 giorni"),
                      ("fas fa-euro-sign", "Pagate il corriere alla porta, in contanti"),
                      ("fas fa-arrow-left", "Non fa per voi? Restituitelo pagando solo &euro;3")],
           "link": "Come funziona l&rsquo;ordine"},
    "sq": {"points": [("fas fa-map-marker-alt", "D&euml;rges&euml; kudo n&euml; Shqip&euml;ri me 300 lek&euml;, zakonisht 1 deri n&euml; 2 dit&euml;"),
                      ("fas fa-euro-sign", "Paguani korrierin te dera, me para n&euml; dor&euml;"),
                      ("fas fa-arrow-left", "Nuk ju p&euml;rshtatet? Kthejani p&euml;r vet&euml;m 300 lek&euml;")],
           "link": "Si funksionon porosia"},
}

# The watchmaker and the aftercare, which is the part no Instagram seller can copy.
# Every claim is already made somewhere in this repo: the bench-checked line restates
# the shop index banner, the battery price and the free bracelet sizing come from
# delivery.html, the strap materials from the strap-replacement service page. Straps
# are leather, steel and rubber; NATO is not stocked and must never be claimed.
MAKER = {
    "en": {"h": "Bought from the watchmaker",
           "p": ("We have run the repair bench in Durr&euml;s since 2009 and repaired more than "
                 "350,000 watches. Every watch here is checked on that bench before it is listed. "
                 "Afterwards you keep the workshop: we size the bracelet free at the counter, fit a "
                 '<a href="/en/services/strap-replacement.html">leather, steel or rubber strap</a>'
                 " when you want a change, and put in a "
                 '<a href="/en/services/battery-replacement.html">new battery for 200 to 600 Lek</a>'
                 " while you wait, whether or not you bought the watch from us.")},
    "it": {"h": "Comprato dall&rsquo;orologiaio",
           "p": ("Gestiamo il banco di riparazione a Durazzo dal 2009 e abbiamo riparato oltre "
                 "350.000 orologi. Ogni orologio qui viene controllato su quel banco prima di essere "
                 "messo in vendita. Dopo, l&rsquo;officina resta vostra: regoliamo il bracciale gratis "
                 "al banco, montiamo un "
                 '<a href="/it/services/sostituzione-cinturino.html">cinturino in pelle, acciaio o gomma</a>'
                 " quando volete cambiare, e mettiamo una "
                 '<a href="/it/services/sostituzione-batteria.html">pila nuova per 200-600 Lek</a>'
                 " mentre aspettate, anche se l&rsquo;orologio non l&rsquo;avete comprato da noi.")},
    "sq": {"h": "Bler&euml; nga mjeshtri i or&euml;ve",
           "p": ("E mbajm&euml; banakun e riparimeve n&euml; Durr&euml;s që nga viti 2009 dhe kemi "
                 "riparuar mbi 350.000 or&euml;. &Ccedil;do or&euml; k&euml;tu kontrollohet n&euml; at&euml; "
                 "banak p&euml;rpara se t&euml; listohet. Pas blerjes, punishtja mbetet e juaja: e "
                 "rregullojm&euml; byzylykun falas te banaku, montojm&euml; nj&euml; "
                 '<a href="/sq/services/nderrimi-rripit.html">rrip l&euml;kure, &ccedil;eliku ose gome</a>'
                 " kur doni ndryshim, dhe vendosim nj&euml; "
                 '<a href="/sq/services/nderrimi-baterise.html">bateri t&euml; re p&euml;r 200 deri n&euml; 600 Lek&euml;</a>'
                 " nd&euml;rsa prisni, edhe nëse or&euml;n nuk e keni bler&euml; te ne.")},
}

# The 5.0 rating is real and verifiable, and it has never once been visible
# on a phone anywhere on this site: shared.css hides .review-badge below 768px in two
# separate rules. A fresh class avoids fighting them with !important.
GRATING = {
    "en": (f"Iglisi Watch on Google, rated 5.0 from {REVIEWS} reviews", "Google 5.0"),
    "it": (f"Iglisi Watch su Google, 5.0 su {REVIEWS} recensioni", "Google 5.0"),
    "sq": (f"Iglisi Watch n&euml; Google, 5.0 nga {REVIEWS} vler&euml;sime", "Google 5.0"),
}
REVIEWS_URL = ("https://search.google.com/local/reviews"
               "?placeid=ChIJU3JyAljB0RMRdoAB2vYR5oo")
CALL_BAR_ARIA = {"en": "Quick call", "it": "Chiamata rapida", "sq": "Telefonat&euml; e shpejt&euml;"}


# WhatsApp is the whole checkout, so the message is the order form. Three changes from
# what these buttons used to send:
#   * intent, not a question. "can you confirm it is still available?" invites a yes and
#     ends the conversation; "I would like to order" starts a sale.
#   * the price, in that language's currency order, so there is nothing to negotiate
#     back and forth about before the shop can act.
#   * the page it came from. That is the attribution: the owner reads the inbox and
#     knows which page earned the message, with no analytics and no consent gate, and
#     the link opens the exact watch with its photo.
# The Albanian used to open "Pershendetje, jam i interesuar per oren" with the
# diacritics stripped out, in the shop's primary market language.
WA = {
    "en": {"order": "Hi, I would like to order the {name}{ref}, {price}. From {url}",
           "ask": "Hi, I have a question about the {name}{ref}, {price}. From {url}",
           "help": "Hi, I am not sure which watch to choose. Budget: . It is for: . From {url}",
           # [DB-003] the sold page keeps capturing demand — same channel,
           # same wording family as stock-live.js's runtime notify link
           "notify": "Hi! The {name}{ref} on {url} is sold out - please let me know when it is back."},
    "it": {"order": "Salve, vorrei ordinare l’orologio {name}{ref}, {price}. Da {url}",
           "ask": "Salve, ho una domanda sull’orologio {name}{ref}, {price}. Da {url}",
           "help": "Salve, non so quale orologio scegliere. Budget: . È per: . Da {url}",
           "notify": "Ciao! L’orologio {name}{ref} su {url} è esaurito - avvisatemi quando torna disponibile."},
    "sq": {"order": "Përshëndetje, dua të porosis orën {name}{ref}, {price}. Nga {url}",
           "ask": "Përshëndetje, kam një pyetje për orën {name}{ref}, {price}. Nga {url}",
           "help": "Përshëndetje, nuk jam i sigurt cilën orë të zgjedh. Buxheti: . Është për: . Nga {url}",
           "notify": "Përshëndetje! Ora {name}{ref} në {url} ka mbaruar - më njoftoni kur të kthehet ju lutem."},
}
NOTIFY_LABEL = {"en": "Tell me when it’s back", "it": "Avvisami quando torna",
                "sq": "Më njofto kur të kthehet"}
REF_WORD = {"en": "Ref.", "it": "Rif.", "sq": "Ref."}
HELP = {
    "en": ("Not sure which one? Tell us the budget and who it is for, and we will send "
           "two or three from what is in the shop.", "Ask on WhatsApp"),
    "it": ("Non sapete quale scegliere? Diteci il budget e per chi &egrave;, e ve ne "
           "mandiamo due o tre tra quelli in negozio.", "Chiedete su WhatsApp"),
    "sq": ("Nuk jeni t&euml; sigurt cil&euml;n t&euml; zgjidhni? Na thoni buxhetin dhe p&euml;r k&euml; "
           "&euml;sht&euml;, dhe ju d&euml;rgojm&euml; dy ose tre nga ato q&euml; kemi n&euml; dyqan.",
           "Pyesni n&euml; WhatsApp"),
}


def wa_url(kind, w, lang):
    """[DB-017.f] Build one WhatsApp deep link. Never emits a placeholder for a missing reference:
    the whole parenthetical is dropped instead."""
    name = f'{w["brand"]} {w["model"]}'.strip()
    ref = f' ({REF_WORD[lang]} {w["reference"]})' if w.get("reference") else ""
    price = ""
    if w.get("price"):
        eur = f'€{w["price"]}'
        l = lek(w["price"], w.get("currency", "EUR"))
        price = (f"{nfmt(l, lang)} L / {eur}" if lang == "sq" else f"{eur} / {nfmt(l, lang)} L") if l else eur
    url = f'watch.al/{lang}/shop/{w["id"]}.html'
    msg = WA[lang][kind].format(name=name, ref=ref, price=price, url=url)
    assert "—" not in msg
    return (f"https://api.whatsapp.com/send?phone={phone(lang)['wa']}&amp;text="
            + urllib.parse.quote(msg))


def rewrite_ambient_wa(html: str, w, lang: str) -> str:
    """[DB-017.g] The floating bubble and the header button opened an empty chat, on the one page
    type where the site knows exactly what the visitor is looking at. They now carry the
    watch, with question intent rather than order intent so the two stay distinguishable
    in the inbox."""
    url = wa_url("ask", w, lang)
    out, n1 = re.subn(r'(<a href=")[^"]*(" class="whatsapp-float")',
                      lambda m: m.group(1) + url + m.group(2), html, count=1)
    out, n2 = re.subn(r'(<a href=")[^"]*(" target="_blank" rel="noopener noreferrer" '
                      r'class="btn-primary wa-hdr")',
                      lambda m: m.group(1) + url + m.group(2), out, count=1)
    assert n1 == 1 and n2 == 1, f"ambient WhatsApp anchors not found ({n1},{n2})"
    out = out.replace('class="whatsapp-float" target="_blank" rel="noopener noreferrer" '
                      'data-fb-contact="1"',
                      'class="whatsapp-float" target="_blank" rel="noopener noreferrer" '
                      'data-fb-contact="pdp-float"')
    out = out.replace('class="btn-primary wa-hdr" data-fb-contact="1"',
                      'class="btn-primary wa-hdr" data-fb-contact="pdp-header"')
    return out


def build_help_html(w, lang):
    """[DB-017.h] delivery.html says in all three languages that "I do not know which one" is the
    most common message the shop gets. Until now the product page had no way to send it."""
    text, label = HELP[lang]
    return (f'<div class="pdp-help"><p>{text}</p>'
            f'<a href="{wa_url("help", w, lang)}" target="_blank" rel="noopener noreferrer" '
            f'data-fb-contact="pdp-help"><i class="fab fa-whatsapp" aria-hidden="true"></i> '
            f'{label}</a></div>')


# [DB-017.i] build_risk_html — the risk-reversal box under the buy button
def build_risk_html(lang):
    r = RISK[lang]
    pts = "".join(f'<span><i class="{i}" aria-hidden="true"></i>{t}</span>'
                  for i, t in r["points"])
    return (f'<div class="pdp-risk">{pts}'
            f'<a href="/{lang}/shop/delivery.html">{r["link"]}'
            f'<i class="fas fa-chevron-right" aria-hidden="true"></i></a></div>')


# [DB-017.j] build_maker_html — the "bought from the watchmaker" aftercare section
def build_maker_html(lang):
    m = MAKER[lang]
    return f'<section class="pdp-maker"><h2>{m["h"]}</h2><p>{m["p"]}</p></section>'


# [DB-017.k] build_rating_html — the Google 5.0 pill linking to the real reviews
def build_rating_html(lang):
    aria, label = GRATING[lang]
    return (f'<a class="pdp-rating" href="{REVIEWS_URL}" target="_blank" '
            f'rel="noopener noreferrer" aria-label="{aria}">'
            f'<span class="stars" aria-hidden="true">&#9733;&#9733;&#9733;&#9733;&#9733;</span>'
            f'<span>{label}</span></a>')


# Product-page styles. Same reasoning as EXTRA_CSS: page-local so shared.css, which is
# referenced by 475 files, never needs a cache-bust for a change to 171 of them.
#
# The mobile block exists to get the price, the buy button and the whole risk-reversal
# box above the fold on a 390x844 phone. The button used to start around y=909, i.e.
# below it, so the page asked people to decide before showing them anything reassuring.
# Note what is NOT here: a shorter image box. The image is object-fit:contain, so a
# shorter box makes the watch smaller, not the page tighter. Halving the padding makes
# the watch about a tenth larger and costs no height at all; the room comes from moving
# the description below the button and dropping the back-link the breadcrumb duplicates.
PDP_CSS = "<style id=\"pdp-css\">" + (
    ".pdp-idrow{display:flex;align-items:baseline;gap:.25rem .7rem;flex-wrap:wrap;margin:0 0 .15rem}"
    ".pdp-idrow .watch-ref-pg{margin:0}"
    ".pdp-swiss{font-size:.65rem;letter-spacing:.08em;text-transform:uppercase;"
    "color:#5b6b93;font-weight:600}"
    ".pdp-pricerow{display:flex;align-items:baseline;justify-content:space-between;"
    "gap:.4rem .9rem;flex-wrap:wrap}"
    ".pdp-pricerow .watch-price-pg{margin:0}"
    ".pdp-rating{display:inline-flex;align-items:center;gap:.35rem;font-size:.74rem;"
    "white-space:nowrap;background:#f4f1ea;border:1px solid #e6e0d4;border-radius:9999px;"
    "padding:.18rem .6rem;color:#5a5a5a;text-decoration:none}"
    ".pdp-rating .stars{color:var(--accent-gold,#b4945c);letter-spacing:.5px}"
    ".pdp-rating:hover{border-color:var(--accent-gold,#b4945c)}"
    ".was-price-pg{font-size:.95rem;color:#6b6b6b;text-decoration:line-through;margin:0}"
    # [DB-027] the sale line under the price, and the digits that count down in it
    ".pdp-sale{display:flex;align-items:center;justify-content:space-between;gap:.35rem .9rem;flex-wrap:wrap;"
    "background:#06153b;color:#fff;border-radius:.6rem;padding:.55rem .85rem;font-size:.86rem;line-height:1.35}"
    ".pdp-sale-clock{font-weight:700;color:#e3c690;font-variant-numeric:tabular-nums;white-space:nowrap;min-height:1.35em}"
    ".stock-oos .pdp-sale{display:none}"
    # left:auto and border-radius:0 undo shared.css's .sale-badge, a pill pinned top-LEFT for
    # the shop cards. Without them left won over right and this ribbon sat across the condition
    # badge, which is top-left here (seen 2026-10-15 on the 30%-off Lorus; watch-3 had it too).
    ".sale-badge{position:absolute;top:1.15rem;right:-2.1rem;left:auto;width:7.5rem;text-align:center;"
    "border-radius:0;"
    "background:var(--btn-start,#06153b);color:var(--accent-gold,#b4945c);font-size:.62rem;"
    "font-weight:700;letter-spacing:.12em;padding:.32rem 0;transform:rotate(45deg);z-index:3;"
    "box-shadow:0 2px 8px rgba(0,0,0,.28)}"
    ".pdp-risk{background:#f7f5f0;border-left:3px solid var(--accent-gold,#b4945c);"
    "border-radius:0 .5rem .5rem 0;padding:.7rem .9rem;display:flex;flex-direction:column;"
    "gap:.4rem;font-size:.82rem;line-height:1.45;color:var(--text-secondary,#4a4a4a)}"
    ".pdp-risk span{display:flex;align-items:flex-start;gap:.5rem}"
    ".pdp-risk i{color:var(--accent-gold-accessible,#7a6240);font-size:.8rem;margin-top:.2em;"
    "flex:none;width:1em;text-align:center}"
    ".pdp-risk a{color:var(--accent-gold-accessible,#7a6240);text-decoration:underline;"
    "text-underline-offset:2px;font-weight:600;display:inline-flex;align-items:center;gap:.35rem}"
    ".pdp-risk a:hover{color:var(--accent-gold,#b4945c)}"
    ".pdp-maker{border-top:1px solid var(--border-light,#eaeaea);padding-top:1rem}"
    ".pdp-maker h2{font-size:1rem;margin:0 0 .4rem;color:var(--btn-start,#06153b)}"
    ".pdp-maker p{font-size:.86rem;line-height:1.6;color:var(--text-secondary,#4a4a4a);margin:0}"
    ".pdp-maker a{color:var(--accent-gold-accessible,#7a6240);text-decoration:underline;"
    "text-underline-offset:2px}"
    ".pdp-secondary{display:flex;align-items:center;gap:.5rem 1.25rem;flex-wrap:wrap;font-size:.82rem}"
    ".pdp-ig{display:inline-flex;align-items:center;gap:.4rem;"
    "color:var(--accent-gold-accessible,#7a6240);text-decoration:underline;text-underline-offset:2px}"
    ".pdp-ig:hover{color:var(--accent-gold,#b4945c)}"
    # shared.css never defined .md-flex, so the header phone icon was invisible at
    # every width on these pages.
    "@media(min-width:769px){.solid-header a.md-flex{display:inline-flex!important;"
    "align-items:center}}"
    "@media(max-width:768px){"
    ".watch-page{padding:.75rem 1rem 4rem;gap:1rem}"
    ".watch-img-wrap img{padding:1rem}"
    ".watch-info{gap:.85rem}"
    ".watch-info>.back-link{display:none}"
    ".watch-cta-main{width:100%;justify-content:center;font-size:1rem;padding:.85rem 1.5rem}"
    # THE BUY BAR (2026-12-02, add_call_bar): price, order and call, fixed at the bottom. Two
    # classes outrank shared.css's .call-bar rules; the body reserves its height; the floating
    # WhatsApp circle would only repeat the bar's button.
    ".call-bar.pdp-buybar{display:flex;align-items:center;gap:.6rem;background:#fff;"
    "color:var(--btn-start,#06153b);border-top:1px solid var(--border-light,#eaeaea);"
    "box-shadow:0 -4px 18px rgba(0,0,0,.1);text-align:left;"
    "padding:.45rem .75rem calc(.45rem + env(safe-area-inset-bottom,0px))}"
    ".pdp-buybar .buybar-price{margin-right:auto;font-weight:700;font-size:1.1rem;white-space:nowrap}"
    ".pdp-buybar .buybar-wa{display:inline-flex;align-items:center;justify-content:center;gap:.45rem;"
    "min-height:44px;padding:0 1.1rem;border-radius:9999px;background:#1a7a3f;color:#fff;"
    "font-weight:700;font-size:.92rem;white-space:nowrap}"
    ".pdp-buybar .buybar-tel{display:inline-flex;align-items:center;justify-content:center;width:44px;"
    "min-height:44px;border-radius:9999px;border:1.5px solid var(--btn-start,#06153b);"
    "color:var(--btn-start,#06153b)}"
    ".whatsapp-float{display:none}"
    "html body{padding-bottom:calc(62px + env(safe-area-inset-bottom,0px))}"
    "}"
    # THE PHONE HEADER (2026-10-15). The page template gives the header WhatsApp button an
    # inline padding:.6rem 1.4rem, which beat the compact .btn-primary.wa-hdr rule beside it,
    # and .header-inner adds a second 1rem of side padding inside the container's own. The
    # logo's IGLISI · WATCH wordmark ran under the button by 77, 47 and 23 px at 360, 390 and
    # 414 px, where every other page clears it. !important is the only way past an inline
    # style; the template's min-width:2.6rem goes too, so the button is the other pages' size.
    # The logo itself is sized by shared.css, which loads after the template's rules.
    "@media(max-width:768px){"
    ".header-inner{padding-left:0;padding-right:0}"
    ".btn-primary.wa-hdr{padding:.5rem .6rem!important;min-width:0}"
    "}"
) + "</style>"


# Only on the pages that have a 3D folder, so the others keep their bytes (and their lastmod).
# The turning watch (w3d.js). The square sits inside the frame, the canvas fills the square.
# multiply drops the photo's white ground onto the soft one, so photo and canvas look the same.
W3D_CSS = (
    ".watch-img-wrap.is-3d{background:radial-gradient(circle at 50% 44%,#fff 42%,#f1f2f5 78%,#e6e8ed 100%)}"
    ".pdp-3d{position:absolute;inset:.75rem}"
    ".watch-img-wrap .pdp-3d img{padding:0;mix-blend-mode:multiply}"
    ".pdp-turn{position:absolute;right:.85rem;bottom:.85rem;z-index:2;display:inline-flex;"
    "align-items:center;gap:.4rem;white-space:nowrap;padding:.3rem .75rem;border-radius:9999px;"
    "background:rgba(255,255,255,.86);border:1px solid #e3e5ea;color:#3c4356;font-size:.78rem;line-height:1.3;"
    "opacity:0;transition:opacity .4s;pointer-events:none}"
    ".pdp-3d.w3d-on~.pdp-turn{opacity:1}"
    ".pdp-3d.w3d-used~.pdp-turn{opacity:0}"
    ".stock-oos .pdp-turn{display:none}"
    ".stock-oos .pdp-3d canvas{filter:grayscale(.75);opacity:.6!important}"
    "@media(max-width:768px){.pdp-3d{inset:.5rem}.pdp-turn{right:.6rem;bottom:.6rem;font-size:.74rem}}"
)


# [DB-017.l] replace_pdp_css — refresh the pdp-css style block, or install it once
def replace_pdp_css(html: str, new: str) -> str:
    if '<style id="pdp-css">' in html:
        out, n = re.subn(r'<style id="pdp-css">.*?</style>', lambda _: new, html,
                         count=1, flags=re.S)
    else:
        out, n = re.subn(r'(?=<div id="watch-crumb")', lambda _: new, html, count=1)
    assert n == 1, "pdp-css anchor not found"
    return out


def add_call_bar(html: str, lang: str, w=None) -> str:
    """[DB-017.m] The sticky phone bar exists on the homepage and the delivery page but never on
    a product page, though shared.css already styles it.

    For a watch on sale it is a BUY BAR (2026-12-02): price, Order on WhatsApp and a call button.
    On a 390 x 664 phone screen (an 844 px phone minus its browser bars) the page's own order button
    started at 710 px, so a buyer saw the photo and no price or button. The bar is rebuilt every
    run, so a price change reaches it. A sold watch, or one without a price, keeps the plain call
    bar. The bar holds no nested <div>, which is what lets the regex below replace it whole."""
    html = re.sub(r'<div class="call-bar[^"]*"[^>]*>.*?</div>', "", html, count=1, flags=re.S)
    tel = phone(lang)["tel"]
    price, cur = (w or {}).get("price"), (w or {}).get("currency", "EUR")
    if w and price and not w.get("sold"):
        l = lek(price, cur)
        shown = f"{nfmt(l, lang)} L" if (lang == "sq" and l) else f"€{price}"
        bar = (f'<div class="call-bar pdp-buybar" role="complementary" aria-label="{CALL_BAR_ARIA[lang]}">'
               f'<span class="buybar-price"{sale_attr(w, lang)}>{shown}</span>'
               f'<a class="buybar-wa" href="{wa_url("order", w, lang)}" target="_blank" '
               f'rel="noopener noreferrer" data-fb-contact="pdp-bar">'
               f'<i class="fab fa-whatsapp" aria-hidden="true"></i> {LANGS[lang]["cta_label"]}</a>'
               f'<a class="buybar-tel" href="tel:{tel}" aria-label="{phone(lang)["text"]}">'
               f'<i class="fas fa-phone-alt" aria-hidden="true"></i></a></div>')
    else:
        bar = (f'<div class="call-bar" role="complementary" aria-label="{CALL_BAR_ARIA[lang]}">'
               f'<a href="tel:{tel}">'
               f'<i class="fas fa-phone-alt" aria-hidden="true"></i> '
               f'{phone(lang)["text"]}</a></div>')
    out, n = re.subn(r'(?=<a href="[^"]*" class="whatsapp-float")', lambda _: bar, html, count=1)
    assert n == 1, "whatsapp-float anchor not found for call bar"
    return out


# Styles for the sections below the product hero. Emitted inline with the block so the
# generator owns them end to end: putting them in shared.css would force a ?v= cache-bust
# on every page of the site.
EXTRA_CSS = (
    "<style>"
    ".watch-extra{max-width:80rem;margin:0 auto;padding:0 1.5rem 4rem;"
    "display:grid;grid-template-columns:1fr 1fr;gap:2.5rem;align-items:start}"
    ".watch-extra h2{font-size:1.35rem;margin:0 0 1rem}"
    ".watch-extra section{background:var(--card-bg,#fff);border:1px solid var(--border-light,#eaeaea);"
    "border-radius:1rem;padding:1.5rem}"
    ".watch-related{grid-column:1/-1}"
    ".watch-reading{grid-column:1/-1}"
    ".read-list{margin:0;padding:0;list-style:none;display:grid;"
    "grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:.85rem}"
    ".read-list li{display:flex;flex-direction:column;gap:.2rem;padding:.7rem .9rem;"
    "border:1px solid var(--border-light,#eaeaea);border-radius:.7rem;line-height:1.35}"
    ".read-list a{color:var(--btn-start,#06153b);font-weight:600;font-size:.9rem;"
    "text-decoration:none}"
    ".read-list a:hover{text-decoration:underline}"
    ".read-role{font-size:.7rem;letter-spacing:.08em;text-transform:uppercase;"
    "color:var(--accent-gold-accessible,#7a6240)}"
    ".spec-list{margin:0}"
    ".spec-row{display:flex;justify-content:space-between;gap:1rem;padding:.55rem 0;"
    "border-bottom:1px solid var(--border-light,#eaeaea)}"
    ".spec-row:last-child{border-bottom:0}"
    ".spec-row dt{color:var(--text-secondary,#4a4a4a);font-size:.88rem}"
    ".spec-row dd{margin:0;font-weight:600;text-align:right;font-size:.88rem}"
    ".buy-list{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:.6rem}"
    ".buy-list li{position:relative;padding-left:1.5rem;font-size:.9rem;"
    "color:var(--text-secondary,#4a4a4a);line-height:1.5}"
    ".buy-list li::before{content:'';position:absolute;left:0;top:.45em;width:.5rem;height:.5rem;"
    "border-radius:50%;background:var(--accent-gold,#b4945c)}"
    ".pdp-help{grid-column:1/-1;display:flex;align-items:center;justify-content:space-between;"
    "gap:1rem;flex-wrap:wrap;background:var(--btn-start,#06153b);border-radius:1rem;"
    "padding:1.1rem 1.5rem}"
    ".pdp-help p{margin:0;color:rgba(255,255,255,.85);font-size:.9rem;line-height:1.5;max-width:52ch}"
    ".pdp-help a{display:inline-flex;align-items:center;gap:.5rem;white-space:nowrap;"
    "background:var(--accent-gold,#b4945c);color:#18110a;font-weight:700;font-size:.85rem;"
    "border-radius:2rem;padding:.6rem 1.3rem;text-decoration:none}"
    ".pdp-help a:hover{background:#c9a86a}"
    "@media(max-width:600px){.pdp-help a{width:100%;justify-content:center}}"
    ".rel-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:1rem}"
    ".rel-card{display:flex;flex-direction:column;gap:.4rem;text-decoration:none;color:inherit;"
    "border:1px solid var(--border-light,#eaeaea);border-radius:.75rem;padding:.75rem;"
    "transition:border-color .2s,transform .2s}"
    ".rel-card:hover{border-color:var(--accent-gold,#b4945c);transform:translateY(-3px)}"
    ".rel-card img{width:100%;height:auto;border-radius:.5rem;background:#f7f5f0}"
    ".rel-role{font-size:.62rem;letter-spacing:.09em;text-transform:uppercase;font-weight:700;"
    "color:var(--accent-gold-accessible,#7a6240)}"
    ".rel-name{font-size:.82rem;font-weight:600;line-height:1.35}"
    ".rel-price{font-size:.82rem;color:var(--text-secondary,#4a4a4a)}"
    "@media(max-width:900px){.watch-extra{grid-template-columns:1fr;gap:1.5rem;padding:0 1rem 3rem}"
    ".rel-grid{grid-template-columns:repeat(2,1fr)}}"
    "</style>"
)


STEP_UP = 1.25    # what "a step up" has to mean to be worth showing
NEAR_BAND = 0.30  # a cross-brand alternative must be within this much of the price,
                  # so a 199 euro Hislon never advertises a 95 euro Navimarine

ROLE = {
    "en": {"same_brand": "Same brand", "same_price": "Same price",
           "step_up": "A step up", "top": "Top of the range"},
    "it": {"same_brand": "Stessa marca", "same_price": "Stesso prezzo",
           "step_up": "Un gradino sopra", "top": "Il top della gamma"},
    "sq": {"same_brand": "E nj&euml;jta mark&euml;", "same_price": "I nj&euml;jti &ccedil;mim",
           "step_up": "Nj&euml; shkall&euml; m&euml; lart", "top": "Maja e gam&euml;s"},
}


def related_for(w, n=4):
    """[DB-017.n] Four watches with four different jobs, read left to right as a price ladder.

    The old rule was "same brand, nearest price", which on a Navimarine page, and 22 of
    the 57 watches are Navimarines, showed four more Navimarines within five euro of
    each other. Nothing on any page ever pointed at the 149 to 199 end of the counter,
    so a shop with a top tier never once offered it.
    """
    others = [x for x in watches if x["id"] != w["id"] and not x.get("sold")]
    p = w.get("price") or 0
    picks, roles = [], []

    def take(cands, role):
        for x in cands:
            if all(x["id"] != y["id"] for y in picks):
                picks.append(x)
                roles.append(role)
                return

    near = lambda x: (abs((x.get("price") or 0) - p), x["id"])
    take(sorted([x for x in others if x["brand"] == w["brand"]], key=near), "same_brand")
    take(sorted([x for x in others if x["brand"] != w["brand"]
                 and abs((x.get("price") or 0) - p) <= NEAR_BAND * p], key=near), "same_price")
    take(sorted([x for x in others if (x.get("price") or 0) >= STEP_UP * p],
                key=lambda x: (x.get("price") or 0, x["id"])), "step_up")
    # Rotate the top-tier pick by a hash of the id, so 50-odd pages do not all send
    # everyone to the same watch, without depending on the order of watches.json.
    ceiling = max((x.get("price") or 0) for x in others)
    top = sorted([x for x in others if (x.get("price") or 0) >= 0.75 * ceiling],
                 key=lambda x: (-(x.get("price") or 0), x["id"]))
    if top:
        i = int(hashlib.md5(w["id"].encode()).hexdigest(), 16) % len(top)
        take([top[(i + k) % len(top)] for k in range(len(top))], "top")
    for x in sorted(others, key=near):  # fall-through, deliberately unlabelled
        if len(picks) >= n:
            break
        if all(x["id"] != y["id"] for y in picks):
            picks.append(x)
            roles.append("")

    out = sorted(zip(picks[:n], roles[:n]), key=lambda t: t[0].get("price") or 0)
    # A label must never lie: drop "top of the range" when the card is not dearer.
    return [(x, "" if r == "top" and (x.get("price") or 0) <= p else r) for x, r in out]


# [DB-017.o] build_specs_html — the Details definition list (empty values dropped)
# NOTES:  `lang` is a parameter since 2026-10-15. It used to be read from the module-level
#         loop variable, correct only because this ran inside that loop; the Condition
#         row needed it too, to stop printing the English "New" on Italian and Albanian pages.
def build_specs_html(w, lang, cfg):
    rows = [(cfg["spec_brand"], w.get("brand", ""))]
    # who it is made for (owner, 2026-09-23). A category, never a size: the fitting ban in
    # CLAUDE.md still stands. Skipped, not asserted, when a watch has not been sorted yet.
    if w.get("gender") in cfg["gender_val"]:
        rows.append((cfg["spec_gender"], cfg["gender_val"][w["gender"]]))
    if w.get("reference"):
        rows.append((cfg["spec_ref"], w["reference"]))
    rows.append((cfg["spec_cond"], cond_label(w.get("condition", ""), lang)))
    price, currency = w.get("price"), w.get("currency", "EUR")
    if price:
        l = lek(price, currency)
        rows.append((cfg["spec_price"], f"€{price}" + (f" · {nfmt(l, lang)} L" if l else "")))
    if not w.get("sold"):
        rows.append((cfg["spec_avail"], cfg["avail_val"]))
    items = "".join(
        f'<div class="spec-row"><dt>{k}</dt><dd>{v}</dd></div>' for k, v in rows if v
    )
    return (f'<section class="watch-specs"><h2>{cfg["specs_h"]}</h2>'
            f'<dl class="spec-list">{items}</dl></section>')


def build_buy_html(cfg):
    """[DB-017.p] Renders delivery/returns/guarantee that until now existed only inside JSON-LD."""
    lis = "".join(f"<li>{t}</li>" for t in cfg["buy_items"])
    return (f'<section class="watch-buyinfo"><h2>{cfg["buy_h"]}</h2>'
            f'<ul class="buy-list">{lis}</ul></section>')


READ_ROLE = {
    "en": {"this": "About this watch", "brand": "About the brand", "guide": "Buying guide"},
    "it": {"this": "Su questo orologio", "brand": "Sul marchio", "guide": "Guida all'acquisto"},
    "sq": {"this": "P&euml;r k&euml;t&euml; or&euml;", "brand": "P&euml;r mark&euml;n",
           "guide": "Udh&euml;zues blerjeje"},
}

_ARTICLES = None


# [DB-017.q] article_index — which articles talk about which watch, read off the corpus
# DOES:   builds {watch id -> [slug]}, {brand -> [slug]}, and the commercial fallback
#         list, plus per-language slug and title for every article.
# WHY:    the reverse funnel did not exist. 69 of 70 product pages linked to zero
#         articles, so every article pushed authority at the shop and nothing came
#         back, and a hesitant buyer on a product page had no route to the writing
#         that would answer them.
# NOTES:  association is DERIVED, not curated: an article is about a watch if it
#         links to that watch. That keeps this correct as articles are written and
#         rewritten, with nothing to maintain by hand. 65 of 68 live watches are
#         named by at least one article and 63 by two or more, so the specific tier
#         almost always fills; the brand and guide tiers cover the rest.
#         The per-language slug comes from the EN article's own hreflang block,
#         which is the only place that mapping is stored anywhere in this repo.
def article_index():
    global _ARTICLES
    if _ARTICLES is not None:
        return _ARTICLES
    blog = BASE / "en" / "blog"
    by_watch, by_brand, meta, commercial = {}, {}, {}, []
    live = {x["id"]: x for x in watches if not x.get("sold")}
    for p in sorted(blog.glob("*.html")):
        if p.name == "index.html":
            continue
        t = p.read_text(encoding="utf-8-sig")
        if "noindex" in t:                       # redirect stubs are not articles
            continue
        slug = p.stem
        body = t[t.find("<main"):t.find("</main>")]
        langs = {"en": (slug, _title_of(t))}
        ok = True
        for lg in ("it", "sq"):
            m = re.search(rf'hreflang="{lg}" href="https://watch\.al/{lg}/blog/([\w-]+)\.html"', t)
            f = BASE / lg / "blog" / f"{m.group(1)}.html" if m else None
            if not f or not f.exists():
                ok = False
                break
            langs[lg] = (m.group(1), _title_of(f.read_text(encoding="utf-8-sig")))
        if not ok:                               # never link a family that is not complete
            continue
        meta[slug] = langs
        seen_brands = {}
        linked = [wid for wid in set(re.findall(r'href="/en/shop/([\w-]+)\.html"', body))
                  if wid in live]
        for wid in linked:
            # carry the article's BREADTH beside the slug. An article that links two
            # watches and includes this one is ABOUT it; one that links four dozen is
            # a round-up that merely mentions it. Without this the tier sorted purely
            # alphabetically, so the day a city guide linking sixteen watches shipped,
            # it took the "about this watch" slot on the Casio pages from the article
            # actually about that Casio, on nothing but the letter b beating c.
            by_watch.setdefault(wid, []).append((len(linked), slug))
            b = live[wid]["brand"]
            seen_brands[b] = seen_brands.get(b, 0) + 1
        # keep the COUNT, not just the fact: an article naming five Hislons is a
        # better brand read than one that mentions a single Hislon in passing, and
        # picking alphabetically sent a men's steel Hislon page at the women's guide.
        # Breadth again, for the same reason: a raw count alone ranks a sixteen-watch
        # city guide naming five Casios above a Casio article naming four.
        for b, n in seen_brands.items():
            by_brand.setdefault(b, []).append((n, len(linked), slug))
        if CATS.get(slug) in ("buying", "gifts"):
            commercial.append(slug)
    _ARTICLES = (by_watch, by_brand, meta, sorted(commercial))
    return _ARTICLES


def _title_of(t):
    m = re.search(r"<title>(.*?)</title>", t, re.S)
    # the suffix is not uniform across the corpus: "| Iglisi Watch", "| Iglisi Watch
    # Albania" and "| Iglisi Watch Shqiperi" all ship, so cut at the pipe
    return re.sub(r"\s*\|\s*Iglisi Watch.*$", "", m.group(1)).strip() if m else ""


# [DB-017.r] reading_for — up to three articles for one watch, three different jobs
# NOTES:  same shape as related_for: specific first, then adjacent, then a pick
#         rotated by a hash of the id so 68 pages do not all send everyone to the
#         same guide. Rotation is on the id, never on list order, so the output is
#         stable across runs and independent of how watches.json happens to be sorted.
def reading_for(w, n=3):
    by_watch, by_brand, meta, commercial = article_index()
    picks, roles = [], []

    def take(cands, role):
        for s in cands:
            if s in meta and s not in picks:
                picks.append(s)
                roles.append(role)
                return

    def rotated(seq):
        if not seq:
            return []
        i = int(hashlib.md5((w["id"] + seq[0]).encode()).hexdigest(), 16) % len(seq)
        return [seq[(i + k) % len(seq)] for k in range(len(seq))]

    # What makes an article ABOUT a watch is that its title says so. Two cheaper
    # signals were tried and both shipped nonsense. Sorting the slugs alphabetically
    # worked only while the article about a watch happened to sort first, and broke
    # the day a city guide starting with "buy-" outranked "casio-a159wa-legend" on a
    # Casio page. Sorting by fewest watches linked was worse: every history piece
    # carries exactly one generated CTA link, so "narrowest" came to mean "has a CTA
    # box", and a Hislon page was handed Cartier Santos as its "about this watch".
    def names_it(slug):
        t = meta[slug]["en"][1].lower()
        brand, model = str(w.get("brand", "")).lower(), str(w.get("model", "")).lower()
        has_brand = bool(brand) and brand in t
        return -(3 if has_brand and model and model in t else 1 if has_brand else 0)

    # (title score, breadth, slug): the title decides, breadth breaks the tie so a
    # focused piece beats a round-up when neither names the watch, slug last so the
    # result is stable across runs.
    take([s for _, _, s in
          sorted((names_it(s), b, s) for b, s in by_watch.get(w["id"], []))], "this")
    # brand tier: title match first, then what SHARE of the article is this brand,
    # then the raw count. Ranking alphabetically pointed a men's steel Hislon page at
    # the women's guide, because that guide mentions one Hislon in passing and sorted
    # first. Raw count alone is wrong the other way: a city guide listing sixteen
    # watches, five of them Casio, outranks a Casio article listing four, which is how
    # two city pages came to be labelled "about the brand" on the Casio pages.
    brand = sorted(by_brand.get(w["brand"], []),
                   key=lambda t: (names_it(t[2]), -t[0], t[2]))
    # Rotate only among articles that actually name the brand, when any do. Without
    # this the pool is polluted by knowledge pieces whose single generated CTA link
    # happens to be this brand, and rotation handed a Casio page "Watch Power Reserve"
    # as its "about the brand" read while the Casio comparison sat one slot below.
    named = [t for t in brand if names_it(t[2]) < 0]
    take(rotated([s for _, _, s in (named or brand)[:5]]), "brand")
    take(rotated(commercial), "guide")
    for s in rotated(commercial):                # fall-through, deliberately unlabelled
        if len(picks) >= n:
            break
        if s not in picks:
            picks.append(s)
            roles.append("")
    return list(zip(picks[:n], roles[:n]))


# [DB-017.s] build_related_html — the four related_for() picks as role-labelled cards
def build_related_html(w, lang, cfg):
    cards = []
    for r, role in related_for(w):
        rv = sale_view(r)
        price = rv.get("price")
        l = lek(price, r.get("currency", "EUR")) if price else 0
        price_html = (f'<span class="rel-price"{sale_attr(rv, lang)}>€{price}'
                      + (f' · {nfmt(l, lang)} L' if l else "") + "</span>") if price else ""
        img = r.get("image", "")
        # <picture>, not a bare <img>. This rewrote .webp to .jpg and shipped the
        # heavier twin on all 207 product pages, four thumbnails each, while the
        # webp sat unused on disk: 3,582 KB of jpg against 1,995 KB of webp for
        # the same images. gen_shop_index.card() has always emitted a picture
        # with a jpg fallback; this path had drifted away from it.
        img_html = (f'<picture><source srcset="{img}" type="image/webp">'
                    f'<img src="{re.sub(r".webp$", ".jpg", img, flags=re.I)}" '
                    f'alt="{r["brand"]} {r["model"]}"'
                    f' loading="lazy" width="300" height="300"></picture>') if img else ""
        role_html = (f'<span class="rel-role">{ROLE[lang][role]}</span>' if role else "")
        cards.append(
            f'<a class="rel-card" href="/{lang}/shop/{r["id"]}.html">{img_html}{role_html}'
            f'<span class="rel-name">{r["brand"]} {r["model"]}</span>{price_html}</a>'
        )
    return (f'<section class="watch-related"><h2>{cfg["related_h"]}</h2>'
            f'<div class="rel-grid">{"".join(cards)}</div></section>')


# [DB-017.t] build_reading_html — the reading_for() picks as role-labelled links
# NOTES:  text links rather than image cards. The related-products strip above it
#         already carries four images; a second image grid would bury the buy CTA
#         under two screens of thumbnails on a phone.
#         Returns "" rather than an empty section when nothing resolves, so a page
#         never ships a heading with no list under it.
def build_reading_html(w, lang, cfg):
    _, _, meta, _ = article_index()
    items = []
    for slug, role in reading_for(w):
        s, title = meta[slug][lang]
        role_html = f'<span class="read-role">{READ_ROLE[lang][role]}</span>' if role else ""
        items.append(f'<li><a href="/{lang}/blog/{s}.html">{title}</a>{role_html}</li>')
    if not items:
        return ""
    return (f'<section class="watch-reading"><h2>{cfg["reading_h"]}</h2>'
            f'<ul class="read-list">{"".join(items)}</ul></section>')


SALE_LINE = {"en": f"Christmas and end-of-year sale: {SALE['pct']}% off until 31 December",
             "it": f"Sconti di Natale e fine anno: -{SALE['pct']}% fino al 31 dicembre",
             "sq": f"Zbritje p&euml;r Krishtlindje dhe fundvit: -{SALE['pct']}% deri m&euml; 31 dhjetor"}


# [DB-017.u] build_watch_div — the whole #watch-content hero
# DOES:   image column + info column (identity row, price+rating row, CTA or the
#         sold/notify state, risk box, description, maker section, open-now + IG,
#         trust row) in the argument order the layout comment below explains.
def build_watch_div(w, lang, cfg):
    brand = w.get("brand", "")
    model = w.get("model", "")
    ref = w.get("reference", "")
    price = w.get("price")
    currency = w.get("currency", "EUR")
    sold = w.get("sold", False)
    desc = w.get(cfg["desc_key"]) or w.get("description_en", "")

    # WhatsApp URL
    wa_href = wa_url("order", w, lang)

    img_html = build_img_html(w, lang, cfg)
    price_html = build_price_html(price, currency, lang)

    # Hislon's Swiss tag rides inline in the identity row rather than taking a line of
    # its own, so it costs no height above the fold.
    swiss_html = ""
    if brand in SWISS_BRANDS:
        swiss_html = f'<span class="pdp-swiss">{cfg["swiss_label"]}</span>'

    if sold:
        # [DB-003] statically-sold pages keep the notify capture. P128: they
        # now carry the EXACT contract stock-live.js toggles — the badge, the
        # real order CTA (CSS-hidden by .stock-oos) and the notify link marked
        # .stock-notify. Before this the sold page held ONLY a notify anchor,
        # so a restock could never un-flip it: the runtime layer removed the
        # class and revealed nothing, leaving one page saying "sold" while the
        # shop index across the site said it was for sale.
        cta_html = (
            f'<p class="stock-oos-badge">{cfg["sold_text"]}</p>'
            f'<div class="watch-cta-wrap">'
            f'<a href="{wa_href}" target="_blank" rel="noopener noreferrer" '
            f'class="watch-cta-main" data-fb-contact="pdp-cta">'
            f'<i class="fab fa-whatsapp" aria-hidden="true"></i> {cfg["cta_label"]}</a>'
            f'<a href="{wa_url("notify", w, lang)}" target="_blank" rel="noopener noreferrer" '
            f'class="watch-cta-main stock-notify" data-fb-contact="pdp-notify">'
            f'<i class="fab fa-whatsapp" aria-hidden="true"></i> {NOTIFY_LABEL[lang]}</a></div>'
        )
        risk_html = build_risk_html(lang)
    else:
        cta_html = (
            f'<div class="watch-cta-wrap">'
            f'<a href="{wa_href}" target="_blank" rel="noopener noreferrer" '
            f'class="watch-cta-main" data-fb-contact="pdp-cta">'
            f'<i class="fab fa-whatsapp" aria-hidden="true"></i> {cfg["cta_label"]}</a>'
            f"</div>"
        )
        risk_html = build_risk_html(lang)

    trust_html = '<div class="trust-row">' + "".join(cfg["trust"]) + "</div>"

    was_html = ""
    op = w.get("originalPrice")
    if op and price and op > price:
        was_html = f'<p class="was-price-pg">{cfg["was_label"]} {was_text(w, lang)}</p>'
    # [DB-027] the sale line: the date in words for everyone, the clock from inapp.js
    sale_html = ""
    if w.get("regularPrice"):
        sale_html = (f'<p class="pdp-sale"><span>{SALE_LINE[lang]}</span>'
                     f'<span class="pdp-sale-clock" data-iws-clock aria-hidden="true"></span></p>')

    # Instagram moves out of the buy row. It was a saturated gradient pill sitting
    # beside the only button that earns money, which made the clearest exit from the
    # page compete with the one action worth taking.
    ig_html = (f'<a class="pdp-ig" href="https://instagram.com/iglisiwatch" target="_blank" '
               f'rel="noopener noreferrer">'
               f'<i class="fab fa-instagram" aria-hidden="true"></i> {cfg["ig_label"]}</a>')

    # Order is the argument: what it is, what it costs, how to get it, why it is safe
    # to, then the detail, then who is selling it.
    info_html = (
        f'<div class="watch-info">'
        f'<a href="{cfg["back_href"]}" class="back-link">'
        f'<i class="fas fa-arrow-left" aria-hidden="true"></i> {cfg["back_label"]}</a>'
        f"<div>"
        f'<p class="pdp-idrow"><span class="watch-brand-pg">{brand}</span>{swiss_html}'
        + (f'<span class="watch-ref-pg">{cfg["ref_label"]} {ref}</span>' if ref else "")
        + f"</p>"
        f'<h1 class="watch-title-pg">{brand} {model}</h1>'
        f"</div>"
        f'<div class="pdp-pricerow"><div>{was_html}'
        f'<p class="watch-price-pg"{sale_attr(w, lang)}>{price_html}</p></div>'
        f"{build_rating_html(lang)}</div>"
        f"{sale_html}"
        f"{cta_html}"
        f"{risk_html}"
        f'<p class="watch-desc-pg">{desc}</p>'
        f"{build_maker_html(lang)}"
        f'<div class="pdp-secondary">' + open_now_html(lang) + ig_html + "</div>"
        f"{trust_html}"
        f"</div>"
    )

    # P128: `stock-oos` is the ONE class the runtime layer toggles. Rendering
    # it here means the static page and stock-live.js speak the same contract
    # in both directions: sold out on arrival, purchasable again the moment
    # the CRM says the shelf has one.
    return (
        f'<div id="watch-content" class="watch-page pre-rendered{" stock-oos" if sold else ""}">'
        f"{img_html}"
        f"{info_html}"
        f"</div>"
    )


def fix_footer_year(html: str) -> str:
    """[DB-017.v] #footerYear was filled by watch.js. shared.js fills [data-year] on every other
    page, so switch to that rather than keep a script alive for one number."""
    out, n = re.subn(r'<span id="footerYear"></span>', '<span data-year></span>', html)
    assert n <= 1
    return out


def strip_runtime_renderer(html: str) -> str:
    """[DB-017.w] Remove watch.js and the 63 KB watches-data.js it existed to feed.

    watch.js re-rendered #watch-content on every load, over static markup that was
    already correct, and every difference it introduced was damage: a NaN Lek price
    (render() ran before `var EUR_TO_LEK` was assigned), the sale price dropped,
    the open-now block deleted, an em dash where a reference was empty, and a
    toLocaleString() with no locale so an Albanian phone printed 6.800 L against
    Python's 6,800 L. Its reason to exist, the legacy shop/watch.html?id= template,
    is now a redirect stub that does not even load it.

    One renderer means the static and runtime versions of a page cannot disagree,
    which is the whole bug class.
    """
    out, n = re.subn(r'\n?<script src="[^"]*watches-data\.js[^"]*" defer></script>'
                     r'|\n?<script src="watch\.js" defer></script>', "", html)
    assert n in (0, 2), f"expected 0 or 2 script tags to strip, removed {n}"
    assert "watch.js" not in out and "watches-data.js" not in out
    return out


def pre_render_twitter(html: str, title: str, desc: str, w) -> str:
    """[DB-017.x] twitter:title/description/image were set only by watch.js, so every product
    link shared to a chat app rendered bare. Emit them next to twitter:card."""
    img = f'https://watch.al{w["image"]}'
    block = (f'<meta name="twitter:card" content="summary_large_image">\n'
             f'  <meta name="twitter:title" id="tw-title" content="{title}">\n'
             f'  <meta name="twitter:description" id="tw-desc" content="{desc}">\n'
             f'  <meta name="twitter:image" id="tw-image" content="{img}">')
    out, n = re.subn(r'<meta name="twitter:card" content="summary_large_image">'
                     r'(?:\n\s*<meta name="twitter:(?:title|description|image)"[^>]*>)*',
                     lambda _: block, html, count=1)
    assert n == 1, f"twitter:card block not found ({n})"
    return out


def rewrite_image_refs(html: str, w) -> str:
    """[DB-017.y] og:image and the Product JSON-LD image were written once by
    make-new-watch-pages.py and owned by nobody afterwards, while twitter:image
    above was regenerated every run. So an image RENAME propagated to the body
    picture and to twitter:image and left og:image and the schema pointing at a
    file that no longer exists: a 404 in every social preview, silently, because
    the page still rendered fine. Found when gen_sitemap refused to build after
    the 2026-08-17 hash rename. These two now regenerate with everything else."""
    img = f'https://watch.al{w["image"]}'
    out, n1 = re.subn(r'(<meta property="og:image" id="og-image" content=")[^"]*(">)',
                      lambda m: m.group(1) + img + m.group(2), html, count=1)
    out, n2 = re.subn(r'("image":")https://watch\.al/images/watches/[^"]*(")',
                      lambda m: m.group(1) + img + m.group(2), out, count=1)
    assert n1 == 1, f"og:image tag not found ({n1})"
    assert n2 == 1, f"product JSON-LD image not found ({n2})"
    return out



def build_biz_ld(lang):
    """[DB-017.z] The 5.0 rating as structured data, on a LocalBusiness node.

    Deliberately NOT aggregateRating inside the Product: these are reviews of a repair
    shop, not of a Navimarine NM181-03, and Google treats a business rating dressed up
    as a product rating as a policy violation. The @id is the one the shop index already
    uses, so this reads as the same business rather than 171 of them.
    """
    return ('<script type="application/ld+json" id="ld-biz">' + json.dumps({
        "@context": "https://schema.org", "@type": ["Store", "LocalBusiness"],
        "@id": "https://watch.al/#business", "name": "Iglisi Watch",
        "url": f"https://watch.al/{lang}/shop/", "telephone": phone(lang)["tel"],
        "email": "iglisi@watch.al", "image": "https://watch.al/og-image.png?v=2",
        "priceRange": "€€",
        "address": {"@type": "PostalAddress", "streetAddress": "Rruga Aleksander Goga",
                    "addressLocality": "Durrës", "postalCode": "2002",
                    "addressCountry": "AL"},
        # No aggregateRating here on purpose. The 5.0 rating is a real Google
        # Business Profile rating, but Google does not permit a business to mark up
        # ratings collected on a third-party platform as its own aggregateRating:
        # ineligible for rich results, manual-action risk. The visible badge linking
        # to the Google reviews page stays, and is honest.
    }, ensure_ascii=False, separators=(",", ":")) + "</script>")


# [DB-017.aa] replace_biz_ld — refresh the ld-biz block, or install it before </head>
def replace_biz_ld(html: str, lang: str) -> str:
    new = build_biz_ld(lang)
    if 'id="ld-biz"' in html:
        out, n = re.subn(r'<script type="application/ld\+json" id="ld-biz">.*?</script>',
                         lambda _: new, html, count=1, flags=re.S)
    else:
        out, n = re.subn(r"(?=</head>)", lambda _: new + "\n", html, count=1)
    assert n == 1, "ld-biz anchor not found"
    return out


def build_crumb_div(w, lang):
    """[DB-017.ab] Visible breadcrumb, placed ABOVE #watch-content as a sibling: watch.js
    replaces watch-content.innerHTML wholesale, so anything inside it is lost."""
    leaf = f'{w["brand"]} {w["model"]}'.strip()
    return (f'<div id="watch-crumb">{CRUMB_CSS}'
            + crumb_html(lang, brand=w.get("brand"), leaf=leaf) + "</div>")


def replace_crumb(html, new_div):
    """[DB-017.ac] Replace #watch-crumb, else insert just before #watch-content."""
    m = re.search(r'<div id="watch-crumb">.*?</nav></div>', html, re.S)
    if m:
        return html[:m.start()] + new_div + html[m.end():]
    i = html.find('<div id="watch-content"')
    return html if i == -1 else html[:i] + new_div + "\n  " + html[i:]


def build_extra_div(w, lang, cfg):
    """[DB-017.ad] Specs / delivery / related products.

    This lives as a SIBLING of #watch-content, never inside it: watch.js replaces
    watch-content.innerHTML wholesale at runtime, so anything nested there is destroyed
    for real users and for Google's rendered view.
    """
    return (
        f'<div id="watch-extra" class="watch-extra">'
        f"{EXTRA_CSS}"
        f"{build_specs_html(sale_view(w), lang, cfg)}"
        f"{build_buy_html(cfg)}"
        f"{build_help_html(w, lang)}"
        f"{build_related_html(w, lang, cfg)}"
        f"{build_reading_html(w, lang, cfg)}"
        f"</div>"
    )


def replace_extra(html: str, new_div: str) -> str:
    """[DB-017.ae] Replace an existing #watch-extra, else insert it right before </main>."""
    m = re.search(r'<div id="watch-extra"[^>]*>', html)
    if m:
        start = m.start()
        pos, depth, end = m.end(), 1, m.end()
        while depth > 0 and pos < len(html):
            nxt_o, nxt_c = html.find("<div", pos), html.find("</div>", pos)
            if nxt_c == -1:
                break
            if nxt_o != -1 and nxt_o < nxt_c:
                depth += 1
                pos = nxt_o + 4
            else:
                depth -= 1
                end = nxt_c + 6
                pos = nxt_c + 6
        return html[:start] + new_div + html[end:]
    i = html.find("</main>")
    if i == -1:
        return html
    return html[:i] + new_div + "\n" + html[i:]


# [DB-017.af] descriptor — who the watch is for and what kind it is, in the page's language
# IN:     a watches.json record and its language's LANGS block
# OUT:    "Women's Dress Watch" / "Orologio Elegante da Donna" / "Orë Elegante për Gra", or
#         the plain "Watch" / "Orologio" / "Orë" when nothing applies
# NOTES:  built only from fields the owner already approved: gender (2026-09-23) and the
#         style tags, whose chronograph tag audit-watches keeps to bench-verified watches, so
#         the noun can never reach a lookalike such as the PL2412-8 or the Bigotti
#         multifunction. Gold-tone is deliberately left out: that tag also covers two-tone
#         watches. When the model name already says the kind ("Silver Chronograph"), the noun
#         falls back to the plain word rather than repeating it.
KIND_ORDER = ("chronograph", "moonphase", "digital", "sport", "dress")
KIND_IN_NAME = {"chronograph": "chronograph", "moonphase": "moon", "digital": "digital",
                "sport": "sport", "dress": "dress"}


def descriptor(w, cfg):
    styles = w.get("styles") or []
    kind = next((k for k in KIND_ORDER if k in styles), None)
    if kind is None or KIND_IN_NAME[kind] in w.get("model", "").lower():
        noun = cfg["dsc_watch"]
    else:
        noun = cfg["dsc_type"][kind]
    who = cfg["dsc_gender"].get(w.get("gender"), "")
    parts = (who, noun) if cfg["dsc_gender_first"] else (noun, who)
    return " ".join(p for p in parts if p)


META_MAX = 158


# [DB-017.ag] meta_desc_for — the meta, og and twitter description: a commercial lead, then the
#             catalogue prose cut to fit
# NOTES:  audit #24. The old string was the prose plus a tail naming the shop and the town:
#         204 to 445 characters, so the tail began near character 256 and every search
#         snippet and chat preview cut it off. The lead now carries price, town, payment and
#         guarantee inside the first 80 or so characters. Whole sentences of the prose are
#         kept while they fit; failing that it is cut at a word and closed with an ellipsis.
#         Never a quote or an ampersand: the caller asserts it.
def meta_desc_for(w, cfg, lang, raw_desc):
    # The prose opens with the model's own name when the catalogue text never says it.
    # Without that, four Italian Philippe Lauren descriptions began with the same words and
    # shared a price, so two pairs of pages got identical snippets once the text was cut.
    name = f'{w["brand"]} {w["model"]}'.strip()
    model = w.get("model", "").strip()
    if w.get("reference") and DUP_NAMES.get(name, 0) > 1:
        model += f' {w["reference"]}'
    named = model.lower() in raw_desc.lower() if model else True
    prose = ((f"{model}: " if not named else "")
             + (cfg["swiss_desc_prefix"].format(brand=w["brand"])
                if w.get("brand") in SWISS_BRANDS else "") + raw_desc).strip()
    if w.get("sold"):
        lead = cfg["desc_lead_sold"]
    elif not w.get("price"):
        lead = cfg["desc_lead_por"]
    else:
        op = w.get("originalPrice")
        on_sale = bool(op and op > w["price"])
        lead = cfg["desc_lead_sale" if on_sale else "desc_lead"].format(
            eur=w["price"], lek=nfmt(lek(w["price"], w.get("currency", "EUR")), lang),
            pct=pct_off(w["price"], op) if on_sale else 0)
    budget = META_MAX - len(lead)
    if len(prose) <= budget:
        return lead + prose
    kept = ""
    for sentence in re.split(r"(?<=[.!?])\s+", prose):
        trial = f"{kept} {sentence}".strip()
        if len(trial) > budget:
            break
        kept = trial
    if len(kept) >= budget // 2:
        return lead + kept
    cut = prose[:budget - 1]
    cut = cut[:cut.rfind(" ")].rstrip(" ,;:-")
    return lead + cut + "…"


updated = []
skipped_missing = []
unchanged = []
stub_relink = []   # P128: un-retired watches whose page is still a redirect stub

# [DB-017] THE MODULE-LEVEL PAGE LOOP — runs on import, see the module docstring.
# DOES:   per watch x language: read the page preserving BOM/CRLF; deleted watches
#         become redirect stubs; live ones get hero + extra + crumb rebuilt, then
#         BreadcrumbList / title / og / description / Product-LD availability /
#         pdp-css / ambient WhatsApp / ld-biz / call bar / footer year / runtime
#         renderer strip / twitter metas — and the file is written only on change.
for w in watches:
    wid = w["id"]
    for lang, cfg in LANGS.items():
        path = BASE / lang / "shop" / f"{wid}.html"
        if not path.exists():
            skipped_missing.append(f"{lang}/shop/{wid}.html")
            continue

        raw = path.read_bytes()
        bom = raw.startswith(b"\xef\xbb\xbf")
        body = raw[3:] if bom else raw
        crlf = body.count(b"\r\n") == body.count(b"\n") and body.count(b"\n") > 0
        html = body.decode("utf-8").replace("\r\n", "\n")

        # P128: soft delete on the site was ONE-WAY. Retiring a watch replaces
        # its page with a 12-line noindex stub; clearing the flag then sent the
        # stub down the patching path, which needs #watch-content, #watch-extra
        # and </main> — none of which a stub has. The run died, so the whole
        # rebuild leg (and every other watch in it) stopped. Now the stub is
        # recognised, skipped loudly, and named with the command that restores
        # it — the Action stays green and the fix is one line away.
        if not w.get("deleted") and 'id="watch-content"' not in html:
            stub_relink.append(f"{lang}/shop/{wid}.html")
            print(f"  SKIP (stub, needs a full page): {lang}/shop/{wid}.html")
            continue

        if w.get("deleted"):
            stub = stub_html(w, lang)
            out = (b"\xef\xbb\xbf" if bom else b"") + (
                stub.replace("\n", "\r\n") if crlf else stub).encode("utf-8")
            if out == raw:
                unchanged.append(f"{lang}/shop/{wid}.html")
                print(f"  SKIP (stub, no change): {lang}/shop/{wid}.html")
            else:
                path.write_bytes(out)
                updated.append(f"{lang}/shop/{wid}.html")
                print(f"  STUB (deleted): {lang}/shop/{wid}.html")
            continue

        # [DB-027] v is the watch as it is sold NOW. The title, the snippet and the choice of
        # related watches stay on the record: a one-week price in a search result outlives the sale.
        v = sale_view(w)
        new_html = replace_watch_content(html, build_watch_div(v, lang, cfg))
        new_html = replace_extra(new_html, build_extra_div(w, lang, cfg))
        new_html = replace_crumb(new_html, build_crumb_div(w, lang))

        # BreadcrumbList must match the visible crumb AND what watch.js rebuilds
        bc = crumb_jsonld(lang, f'https://watch.al/{lang}/shop/{wid}.html',
                          brand=w.get('brand'), leaf=f'{w["brand"]} {w["model"]}'.strip())
        new_html = re.sub(r'(<script type="application/ld\+json" id="ld-breadcrumb">)(.*?)(</script>)',
                          lambda m: m.group(1) + json.dumps(bc, ensure_ascii=False) + m.group(3),
                          new_html, count=1, flags=re.S)

        # <title> + og:title, localized and commercial (title_for; audit-watches check 9
        # restates the formula, so the two change together).
        t = title_for(w, lang)
        new_html = re.sub(r'(<title id="page-title">)[^<]*(</title>)',
                          lambda m: m.group(1) + t + m.group(2), new_html, count=1)
        new_html = re.sub(r'(<meta property="og:title" id="og-title" content=")[^"]*(")',
                          lambda m: m.group(1) + t + m.group(2), new_html, count=1)

        # meta description + og:description (+ twitter:description further down) come from
        # meta_desc_for; the Product JSON-LD keeps the full catalogue prose.
        raw_desc = (w.get(cfg["desc_key"]) or w.get("description_en", "")).strip()
        # The Swiss prefix (inside meta_desc_for) NAMES THE BRAND, and it has to be the
        # watch's own. It was the literal "Swiss watch by Hislon." because Hislon was the
        # only Swiss brand when it was written. The moment Cortébert joined SWISS_BRANDS
        # (2026-08-25) every Cortébert page told crawlers and every social preview that the
        # watch was a Hislon: 9 pages, three languages, wrong brand, and no gate could see it
        # because the sentence was perfectly well-formed.
        meta_desc = meta_desc_for(w, cfg, lang, raw_desc)
        assert '"' not in meta_desc and "&" not in meta_desc, f"{wid}: description needs escaping"
        new_html = re.sub(r'(<meta name="description" id="page-desc" content=")[^"]*(")',
                          lambda m: m.group(1) + meta_desc + m.group(2), new_html, count=1)
        new_html = re.sub(r'(<meta property="og:description" id="og-desc" content=")[^"]*(")',
                          lambda m: m.group(1) + meta_desc + m.group(2), new_html, count=1)

        def _set_ld_desc(m):
            ld = json.loads(m.group(2))
            ld["description"] = raw_desc
            # THE NAME IS REWRITTEN EVERY RUN, which is the price lesson 60 lines down
            # arriving one field earlier. It was written once when the page was created
            # and then owned by nobody, so renaming 36 models on 2026-10-24 left the H1,
            # the title, the card and the WhatsApp text saying one thing while the
            # structured data still published the old SKU: 108 audit findings on pages
            # this generator had just reported as updated. Same formula as the shop
            # index ItemList at gen_shop_index.py:162, from the SWISS_BRANDS already
            # imported at the top of this file, so the two cannot drift.
            ld["name"] = (f'{w["brand"]} {w["model"]}'
                          + (" Swiss Watch" if w["brand"] in SWISS_BRANDS else ""))
            # mpn beside sku. The reference IS a manufacturer part number, so publishing
            # it as both is honest and free, and the shop-index ItemList already does it.
            # Omitted, never empty: eleven watches have no reference, and an empty
            # identifier asserts the product has a part number that is the empty string.
            if w.get("reference"):
                ld["mpn"] = w["reference"]
            else:
                ld.pop("mpn", None)
            # Who the watch is made for, which Google's merchant listings read as
            # audience.suggestedGender. Derived every run like the price, removed when the
            # watch is not sorted yet, and never asserted: the admin panel can publish an
            # unsorted watch and the stock-sync that follows runs this generator.
            sg = {"men": "male", "women": "female", "unisex": "unisex"}.get(w.get("gender"))
            if sg:
                ld["audience"] = {"@type": "PeopleAudience", "suggestedGender": sg}
            else:
                ld.pop("audience", None)
            # THE RETURN POLICY BELONGS TO THE OFFER, and moving it fixes a live bug.
            # It was written once by a page-creation script that is not even in this
            # repository, sat at Product level ever since, and no generator or gate has
            # ever touched it. That mattered because drop_offers() strips the whole offers
            # object for a price-on-request watch, taking shipping, condition, seller and
            # offer URL with it, while this field survived outside. The three unpriced
            # Cortebert pages were therefore publishing a 30-day free-return policy for a
            # product with no offer and no price. Inside the Offer it goes when there is an
            # Offer, and vanishes with it when there is not.
            policy = ld.pop("hasMerchantReturnPolicy", None)
            # [DB-003] availability follows the CRM-driven sold flag — a sold
            # watch must tell crawlers OutOfStock, never evergreen InStock
            # A watch with no price ships a Product with NO Offer at all rather
            # than an Offer quoting 0, which would publish a false price in
            # structured data. schema.org does not require offers, and
            # verify-product-pages skips the price check when price is falsy.
            # Every PRICED watch must still carry one: an Offer that went
            # missing is how a sold watch would keep advertising InStock.
            if not w.get("price"):
                assert "offers" not in ld, f"{wid}: unpriced watch still has an Offer"
                # AN UNPRICED WATCH IS DESCRIBED AS A PAGE, NOT AS A PRODUCT. Google rejects
                # any Product that has none of offers, review or aggregateRating, and the
                # only honest one of those here would be a price we do not have: Search
                # Console listed the three price-on-request Cortebert pages as invalid
                # product snippets (2026-10-06). The reviews are of the shop and may never
                # sit on a product (verify-product-pages check 6). ItemPage is schema.org's
                # "page devoted to a single item"; it keeps name, description and image, so
                # rewrite_image_refs and the sitemap's image entry still find the picture,
                # and sheds the fields that only a Product can carry.
                ld["@type"] = "ItemPage"
                for k in ("brand", "sku", "mpn", "audience"):
                    ld.pop(k, None)
                ld["url"] = f"https://watch.al/{lang}/shop/{wid}.html"
            else:
                ld["@type"] = "Product"
                assert isinstance(ld.get("offers"), dict), f"{wid}: Product LD without offers"
                off = ld["offers"]
                off["availability"] = ("https://schema.org/OutOfStock" if w.get("sold")
                                       else "https://schema.org/InStock")
                # PRICES ARE REWRITTEN EVERY RUN, not just at page creation.
                # They used to be written once by make-new-watch-pages.py and
                # then owned by nobody, so the 97 -> 92.25 rate change left the
                # ALL figure stale in the head JSON-LD of every existing page:
                # 192 audit findings, all of them "ALL price != N", on pages the
                # generator had just reported as updated. Deriving them here
                # means the next rate change heals itself.
                off["price"] = str(v["price"])
                off["priceCurrency"] = w.get("currency", "EUR")
                # Exactly the lesson above, one field later. priceValidUntil was written once by
                # scripts/add-price-valid-until.py and then owned by nobody, so it sat at
                # 2026-12-31 on every product page while gen_shop_index emitted 2027-12-31 for
                # the SAME catalogue, under a comment claiming the two matched. audit-watches
                # flags an expired value, so the suite would have gone red on 2027-01-01, and
                # the owning script could not have fixed it: its idempotency guard skips any
                # page that already carries the field, so a re-run changes nothing and says so
                # cheerfully. Derived here, it cannot expire and cannot drift.
                off["priceValidUntil"] = (SALE["last_day"] if v.get("regularPrice")
                                          else f"{date.today().year + 1}-12-31")
                # THE REGULAR PRICE OF A SALE is derived the same way (2026-10-15): rebuilt from
                # originalPrice on every run, so it is gone the run after a sale ends. Google
                # reads it from a UnitPriceSpecification whose priceType is StrikethroughPrice,
                # the active price carrying no priceType at all (merchant listing docs). It is
                # set aside before the loop below, which would otherwise overwrite it with the
                # sale price for being a EUR spec.
                specs = [s for s in off.get("priceSpecification", []) if not s.get("priceType")]
                for spec in specs:
                    if spec.get("priceCurrency") == "ALL":
                        spec["price"] = str(lek(v["price"], w.get("currency", "EUR")))
                    elif spec.get("priceCurrency") == "EUR":
                        spec["price"] = str(v["price"])
                op = v.get("originalPrice")
                if op and op > v["price"]:
                    specs.append({"@type": "UnitPriceSpecification",
                                  "priceType": "https://schema.org/StrikethroughPrice",
                                  "price": str(op), "priceCurrency": w.get("currency", "EUR")})
                if "priceSpecification" in off or specs:
                    off["priceSpecification"] = specs
                # THE TRANSIT TIME IS REWRITTEN EVERY RUN, the priceValidUntil lesson once more.
                # It came from the page template and was owned by nobody, so when the courier
                # time changed to the owner's figure (2026-11-23) a fix in the copy alone would
                # have left every Product publishing the old one. Set here, a page cloned from
                # an older template carries TRANSIT_DAYS after one run.
                ship = off.get("shippingDetails")
                if isinstance(ship, dict) and isinstance(ship.get("deliveryTime"), dict):
                    ship["deliveryTime"]["transitTime"] = {
                        "@type": "QuantitativeValue", "minValue": TRANSIT_DAYS[0],
                        "maxValue": TRANSIT_DAYS[1], "unitCode": "DAY"}
                if isinstance(ship, dict):
                    ship["shippingRate"] = {"@type": "MonetaryAmount",
                                            "value": str(SHIPPING_EUR), "currency": "EUR"}
                if policy is not None:
                    off["hasMerchantReturnPolicy"] = policy
                # After the first run the policy already lives in the Offer, so the
                # Product-level pop above finds nothing: set the window where it sits now.
                if isinstance(off.get("hasMerchantReturnPolicy"), dict):
                    off["hasMerchantReturnPolicy"]["merchantReturnDays"] = RETURN_DAYS
            return m.group(1) + json.dumps(ld, ensure_ascii=False, separators=(",", ":")) + m.group(3)

        new_html = re.sub(r'(<script type="application/ld\+json" id="ld-json">)(.*?)(</script>)',
                          _set_ld_desc, new_html, count=1, flags=re.S)

        css = PDP_CSS
        if w3d_folder(w) and not w.get("sold"):
            css = css.replace("</style>", W3D_CSS + "</style>")
        new_html = replace_pdp_css(new_html, css)
        # the price meta that pixel.js and every catalogue reader take the price from
        new_html = re.sub(r'(<meta property="product:price:amount" content=")[^"]*(")',
                          lambda m: m.group(1) + str(v["price"]) + m.group(2), new_html, count=1)
        new_html = rewrite_ambient_wa(new_html, v, lang)
        new_html = replace_biz_ld(new_html, lang)
        new_html = add_call_bar(new_html, lang, v)
        new_html = fix_footer_year(new_html)
        new_html = strip_runtime_renderer(new_html)
        new_html = pre_render_twitter(new_html, t, meta_desc, w)
        new_html = rewrite_image_refs(new_html, w)

        out = (b"\xef\xbb\xbf" if bom else b"") + (
            new_html.replace("\n", "\r\n") if crlf else new_html).encode("utf-8")
        assert b"\x0c" not in out
        if out == raw:
            unchanged.append(f"{lang}/shop/{wid}.html")
            print(f"  SKIP (no change): {lang}/shop/{wid}.html")
        else:
            path.write_bytes(out)
            updated.append(f"{lang}/shop/{wid}.html")
            print(f"  OK: {lang}/shop/{wid}.html")

print(f"\nDone. Updated: {len(updated)}  |  Unchanged: {len(unchanged)}  |  Missing: {len(skipped_missing)}")
if skipped_missing:
    print("Missing:", skipped_missing)
if stub_relink:
    print(f"\nNOTE: {len(stub_relink)} page(s) are still redirect stubs for watches that are no longer "
          f"retired. The catalogue lists them again, but their pages bounce to the shop index.")
    print("Rebuild those shells, then rerun this generator:")
    print("    python ../scripts/make-new-watch-pages.py")
    for s in stub_relink:
        print("   -", s)
