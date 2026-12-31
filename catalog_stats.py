#!/usr/bin/env python3
"""[DB-013] catalog_stats.py — the one home for catalogue-derived numbers + formatting.
DOES:   computes Stats (count, brands, price range, Lek bounds, under-10k count,
        per-brand tallies) from watches.json for internal use, owns the half-up
        Lek conversion, the per-language separator, the {token} vocabulary +
        fill() — which no longer knows any counting token —
        and the owner-reported Google review count.

catalog_stats.py
The single source for every published number derived from watches.json, and the
single per-language number formatter.

Owner rule, 2026-08: "wherever numbers that are supposed to change continuously
need not have fixated numbers". The shop holds considerably more stock than is
published and it moves every month, so a number typed into a page is wrong the
moment it is typed. Everything here is computed at build time and written by a
generator; nothing is typed twice.

Kept here so there is exactly one definition of:
  * the half-up Lek conversion. There were SIX copies of that formula, one of
    them dead code, and they had already begun to disagree about whether a sold
    watch counts.
  * the thousands separator, which is a comma in English and a dot in Italian and
    Albanian. It was a comma everywhere in generated markup and a dot in most
    IT/SQ prose, so the same page printed 8,200 L in a price line and 8.200 L two
    paragraphs down.
  * the token vocabulary and fill()
  * the Google review count

COUNTS ARE NOT PUBLISHED AT ALL any more. {n}, {u10k} and {n:brand} are gone
from TOKEN_RE below: they reported how many watches are LISTED, the shop stocks
considerably more than it lists, so each one understated the shelf on every page
it touched. Stats still computes them because the gates and the generators need
to reason about the catalogue; nothing may print them. {b} and the prices stay.
"""
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent

# Lek per euro, owner-reported. 97 -> 92.25 (2026-08-25).
# THE RATE IS A FLOAT NOW. 92.25 is exactly representable in binary, so
# int(p * 92.25 / 100 + 0.5) and JS Math.round(p * 92.25 / 100) agree on every
# price from 1 to 500 and both match exact half-up Decimal. That was measured,
# not assumed, because the four copies of this number outside this file (three
# shop.js and admin.js) do the arithmetic in JavaScript.
# Changing this reprices roughly 3,000 published figures. The shop, the brand
# pages and every data-stat marker heal on a generator run; article prose does
# not, and verify-stats.py check E is the thing that finds what is left.
LEK_RATE = 92.25

# Google reviews. ONE home. The owner reports this; nothing derives it.
# 107 -> 106 (2026-08-03) -> 104 (2026-08-05) -> 102 (2026-08-20) -> 107 (2026-11-12) -> 108 (2026-12-31,
# the owner's word, read on the profile the same night: 5.0 from 108).
REVIEWS = 108

# Mirrored byte for byte by group() in {en,it,sq}/shop/shop.js. Never
# toLocaleString(): the browser's locale data decides the separator, so an
# Italian phone reflowed the grid from 18,300 L to 18.300 L after hydration and
# the static markup and the rendered page disagreed.
SEP = {"en": ",", "it": ".", "sq": "."}

UNDER = 10000  # the "watches under 10,000 Lek" threshold: a premise, not a catalogue value


def lek(price, currency="EUR"):
    """[DB-013.a] Half-up, to match Math.round in shop.js (Python round() is banker's)."""
    if not price or currency != "EUR":
        return 0
    return int(price * LEK_RATE / 100 + 0.5) * 100


def nfmt(v, lang):
    """[DB-013.b] Thousands separator for the page's language."""
    return f"{v:,}".replace(",", SEP[lang])


def pct_off(price, original):
    """[DB-013.h] The sale percentage a watch's badge prints, half-up like lek().

    One definition for the shop card, the product page and the meta description, mirrored by
    pctOff() in the three shop.js. It was a typed "-10%" on every shop card until 2026-10-15,
    true only for the one discounted watch there was, so a 30%-off Lorus would have shown 10.
    Python's round() is banker's: at an exact half it would part ways with Math.floor(x + 0.5)
    in the browser, and the static card and the repainted one would disagree.
    """
    return int((original - price) * 100 / original + 0.5)


# [DB-027] THE YEAR-END SALE (the owner, 2026-12-24): 15% off every watch until the end of the year.
# It opened at 10% that morning and the owner made it 15% the same day, off the same regular prices.
# watches.json keeps the REGULAR price. sale_view() is the one place that lowers it, so a watch
# added during the sale is discounted too, the admin panel never shows a sale price as the real
# one, and nothing has to be put back by hand: past `end` sale_view() returns the record as it is.
# inapp.js ([UI-021]) carries the same four values for the browser, where it stops the sale at the
# second it ends; tools/gates/audit-watches.py check 15 holds the two copies together.
# THE END DATE IS A PROMISE. The page counts down to it, so it is never moved: a limited time that
# is not true is on the consumer law's list of banned practices, and it is dishonest anyway.
SALE = {"pct": 15,
        "start": "2026-12-24T00:00:00+01:00",
        "end": "2027-01-01T00:00:00+01:00",
        "last_day": "2026-12-31"}


def sale_on(at=None):
    """[DB-027.a] True between start and end. IW_NOW (an ISO time) stands in for the clock in tests."""
    if at is None:
        at = os.environ.get("IW_NOW")
    at = datetime.fromisoformat(at) if at else datetime.now().astimezone()
    return datetime.fromisoformat(SALE["start"]) <= at < datetime.fromisoformat(SALE["end"])


def sale_price(price):
    """[DB-027.b] The whole euro at which BOTH printed prices are lower by the whole percentage.

    Lek is rounded to hundreds from the euro, so 10% off 60 euro (54) printed 5,000 L against
    5,500 L, which is 9.1%: a claim of 10% that the price an Albanian buyer pays did not keep.
    Integers only, mirrored by salePrice() in inapp.js."""
    keep = 100 - SALE["pct"]
    s = price * keep // 100
    while lek(s) * 100 > lek(price) * keep:
        s -= 1
    return s


def sale_view(w, at=None):
    """[DB-027.c] The record as it is sold now. Outside the sale it is the record itself.

    originalPrice becomes the price struck through. A watch already reduced keeps the price it had
    before its first reduction, which is what the reference price is when a reduction grows."""
    if not w.get("price") or w.get("currency", "EUR") != "EUR" or not sale_on(at):
        return w
    v = dict(w)
    base = w["price"]
    v["regularPrice"] = base
    v["price"] = sale_price(base)
    if not (w.get("originalPrice") or 0) > base:
        v["originalPrice"] = base
    return v


def badge_pct(w):
    """[DB-027.d] The percentage on the ribbon: the sale's own figure, or the whole reduction for a
    watch that was reduced before it. Rounding gives up to 12% on a few watches; they say 10."""
    if w.get("regularPrice") and w["regularPrice"] == w["originalPrice"]:
        return SALE["pct"]
    return pct_off(w["price"], w["originalPrice"])


def sale_attr(w, lang):
    """[DB-027.e] What inapp.js needs to put the regular price back the second the sale ends, on a
    page not rebuilt yet: euro now, euro after, Lek now, Lek after, ribbon after (0 = none)."""
    reg = w.get("regularPrice")
    if not reg:
        return ""
    after = pct_off(reg, w["originalPrice"]) if w["originalPrice"] > reg else 0
    return (f' data-iws="{w["price"]}|{reg}|{nfmt(lek(w["price"]), lang)}|'
            f'{nfmt(lek(reg), lang)}|{after}"')


def was_text(w, lang):
    """[DB-027.f] The struck-through figure, in the currency the page leads with."""
    op = w["originalPrice"]
    return f"{nfmt(lek(op), lang)}\u00a0L" if lang == "sq" and w.get("currency", "EUR") == "EUR" \
        else f"\u20ac{op}"


# [DB-013.c] slugify — brand display name -> the slug used in tokens and URLs
def slugify(brand):
    # Accents are FOLDED, not kept. Every brand was ASCII until Cortébert
    # arrived (2026-08-25), and a bare .lower() gave "cortébert" here while
    # shop_bits.BRAND_SLUGS, the page filename and every {lo:cortebert} token
    # said "cortebert". The two never met, so brand_lo/brand_hi simply had no
    # entry for the brand and the token asserted instead of rendering.
    n = unicodedata.normalize("NFKD", brand)
    n = "".join(c for c in n if not unicodedata.combining(c))
    return n.lower().replace(" ", "-")


# [DB-013.d] Stats — slots-only value bag for the computed catalogue numbers
class Stats:
    __slots__ = ("n", "b", "lo", "hi", "lolek", "hilek", "u10k",
                 "per_brand", "brands_ranked", "brand_lo", "brand_hi")


# [DB-013.e] load — watches.json -> Stats, over LIVE watches only
# DOES:   excludes sold and deleted entries from every number (module docstring
#         explains why {n} is a stock claim); asserts the catalogue is non-empty.
def load(path=None):
    W = json.loads((path or BASE / "watches.json").read_text(encoding="utf-8-sig"))
    # [DB-006] deleted (retired) entries never reach a published number;
    # sold ones are excluded from "live" counts exactly as before
    live = [w for w in W if not w.get("sold") and not w.get("deleted")]
    assert live, "catalogue is empty"
    prices = [w["price"] for w in live if w.get("price")]
    s = Stats()
    s.n = len(live)
    s.lo, s.hi = min(prices), max(prices)
    s.lolek, s.hilek = lek(s.lo), lek(s.hi)
    s.u10k = sum(1 for w in live if w.get("price") and lek(w["price"]) < UNDER)
    s.per_brand = {}
    # Per-brand price bounds, so "Hislon runs 149 to 199 euro" can stop being
    # typed by hand in ~220 places. Same live-only rule as every other number:
    # a sold or deleted watch must not set a brand's floor or ceiling.
    s.brand_lo, s.brand_hi = {}, {}
    for w in live:
        slug = slugify(w["brand"])
        s.per_brand[slug] = s.per_brand.get(slug, 0) + 1
        p = w.get("price")
        if p:
            s.brand_lo[slug] = min(s.brand_lo.get(slug, p), p)
            s.brand_hi[slug] = max(s.brand_hi.get(slug, p), p)
    s.b = len(s.per_brand)
    s.brands_ranked = [b for b, _ in sorted(s.per_brand.items(),
                                            key=lambda kv: (-kv[1], kv[0]))]
    return s


# COUNTING TOKENS ARE RETIRED: {n}, {u10k} and the {n:brand} family are NOT in
# this vocabulary, so fill() raises "unfilled token" on any of them and a count
# left in copy fails the build instead of shipping. They published how many
# watches are LISTED, and the shop holds considerably more stock than it
# publishes, so every one of them understated the shelf. The owner raised it
# more than once. {b} stays, the brand count is accurate; prices stay, they are
# true and they sell. Do not add them back — rewrite the sentence instead.
#
# The per-brand family is lo:/hi:/lolek:/hilek: + a brand slug. Everything after
# the colon is validated against the live catalogue, so a brand that sells out
# raises instead of rendering a stale bound.
TOKEN_RE = re.compile(
    r"\{(b|lo|hi|lolek|hilek|(?:lo|hi|lolek|hilek):[a-z0-9-]+)\}")


# [DB-013.f] brand_value — one per-brand token's value, shared by fill() and
# gen_stats.render() so the generator and the gate cannot disagree about it.
# IN:     key like "lo:hislon"; s — a loaded Stats; lang — for the separator
# OUT:    the rendered string, euro sign included for lo:/hi: exactly as the
#         sitewide {lo}/{hi} do, so a marker still wraps a whole token.
# NOTES:  raises on an unknown brand rather than rendering something plausible.
def brand_value(key, s, lang):
    kind, slug = key.split(":", 1)
    table = {"n": s.per_brand, "lo": s.brand_lo, "hi": s.brand_hi,
             "lolek": s.brand_lo, "hilek": s.brand_hi}[kind]
    assert slug in table, f"unknown brand in token {{{key}}}"
    v = table[slug]
    if kind == "n":
        return str(v)
    if kind in ("lolek", "hilek"):
        return nfmt(lek(v), lang)
    return f"\u20ac{v}"


def fill(text, lang, s=None, brand_items=None):
    """[DB-013.g] Replace every {token}. Raises on an unknown token rather than shipping it.

    brand_items scopes {n}/{lo}/{hi} to one brand, which is what the brand pages
    need; without it the tokens are sitewide.
    """
    s = s or load()
    if brand_items is not None:
        prices = [w["price"] for w in brand_items if w.get("price")]
        local = {"n": len(brand_items), "lo": min(prices), "hi": max(prices),
                 "lolek": nfmt(lek(min(prices)), lang),
                 "hilek": nfmt(lek(max(prices)), lang)}
    else:
        local = {}

    def sub(m):
        k = m.group(1)
        if ":" in k:
            return brand_value(k, s, lang)
        if k in local:
            return str(local[k])
        if k in ("lolek", "hilek"):
            return nfmt(getattr(s, k), lang)
        return str(getattr(s, k))

    out, n = TOKEN_RE.subn(sub, text)
    leftover = re.findall(r"\{[a-z][a-z0-9:_-]*\}", out)
    assert not leftover, f"unfilled token(s) {leftover} in {text[:70]!r}"
    return out
