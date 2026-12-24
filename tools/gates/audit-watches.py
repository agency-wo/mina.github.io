#!/usr/bin/env python3
"""[ERR-007] audit-watches.py — the catalogue's cross-file integrity audit.
DOES:   ten numbered check groups over watches.json <-> watches-data.js <-> the
        three product pages <-> sitemap.xml <-> the image files. 1 id sets match,
        2 field-by-field drift between the two data files, 3 per-watch images +
        hreflang + Product JSON-LD + og:price + exactly 3 sitemap locs, plus the
        homepage ItemList and the price on every homepage card, 4 orphan
        shop pages, 5 orphan images, 6 shop.js parses, 7 sitewide JSON-LD parses,
        8 one watches-data.js ?v= sitewide, 9 the localized <title> formula, 10
        brand landing pages still in sync with stock.
IN:     no args. Invoked from the WORKING ROOT:
        python tools/gates/audit-watches.py
        BASE is ../mina.github.io resolved from __file__, so the git repo is
        always the subject and the caller's directory never is. Read-only: this
        gate opens nothing for writing.
OUT:    one "  FINDING: ..." line per problem as it is found, then either
        "AUDIT CLEAN - 0 findings" or "AUDIT: <n> findings". Exit 1 on findings.
CALLS:  catalog_stats.lek, imported lazily inside lek(); node --check through
        subprocess when node is on PATH, and check 6 silently does nothing when it
        is not.
NOTES:  Check 6 parses shop.js and NOTHING ELSE. watch.js was the second renderer
        and was deleted 2026-08-04, so the one-element tuple is deliberate: a
        renderer coming back has to be typed in here by hand. The check exists at
        all because it/sq watch.js shipped syntactically broken for months and no
        text-based check could see it.
        Check 8 exists because a half-finished ?v= bump made new watches read
        "Watch not found" for cached visitors (2026-07-24).
        Nothing here repairs anything, on purpose: a finding names the generator
        that owns the file, and rerunning that generator stays a human decision.
        The product pages get their own assertions in [ERR-008] and the sitemap
        gets its own in [ERR-009]; the three overlap deliberately so no single
        gate is the only thing between a bug and production.

audit-watches.py
Full integrity audit of the watch catalog: watches.json <-> watches-data.js <->
product pages (en/it/sq) <-> sitemap <-> image files. Prints findings; exits 1
if any. Run from repo parent: python tools/gates/audit-watches.py
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
import corpus  # noqa: E402  - shared read cache, see [PERF-004]
LANGS = ("en", "it", "sq")
# No LEK_RATE here on purpose. lek() below imports catalog_stats, so a constant
# at this level could only ever be a stale second opinion; one sat here reading
# 97 for the whole life of the 92.25 change and was used by nothing.

findings = []


# [ERR-007.a] flag — record one finding and print it the moment it is found
# NOTES:  Prints as it goes instead of buffering, so a run that dies inside a
#         later group still leaves the reader everything it had already proved.
#         findings is what drives the exit code; printing is not enough.
def flag(msg):
    findings.append(msg)
    print("  FINDING:", msg)


# [ERR-007.b] lek — the Lek price, from the module that owns the formula
# NOTES:  Imported inside the call, never copied. The half-up conversion had SIX
#         copies once and they had already begun to disagree about whether a sold
#         watch counts; a gate carrying a seventh could only confirm its own
#         drift.
def lek(price):
    # one definition, in mina.github.io/catalog_stats.py
    sys.path.insert(0, str(BASE))
    from catalog_stats import lek as _l
    return _l(price)


# [ERR-007.c] jsonld_blocks — every non-empty application/ld+json block on a page
# NOTES:  Whitespace-only blocks are skipped deliberately: the shop index ships an
#         empty shop-ld-list block for the runtime to fill, and calling that a
#         parse error would leave check 7 permanently red and therefore ignored.
def jsonld_blocks(html):
    return [b for b in re.findall(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S) if b.strip()]


# [ERR-007.d] main — run the ten groups in source order, then set the exit code
# DOES:   loads both data files first so every later group may assume they exist
#         and parsed; the group numbers in the comments are how these findings get
#         talked about in commits, so do not renumber them.
# NOTES:  Group 3 is the expensive one (3 pages x every watch) and everything
#         after it assumes those pages were readable. Group 9 rebuilds the
#         expected title from watches.json rather than trusting the page, which is
#         what catches a stale price and an un-localized SQ/IT title in the same
#         assertion.
def main():
    sys.path.insert(0, str(BASE))
    from catalog_stats import sale_view
    # --- load both data files ---
    j = {x["id"]: x for x in json.loads(corpus.sig((BASE / "watches.json")))}
    t = corpus.sig((BASE / "watches-data.js"))
    d = {x["id"]: x for x in json.loads(t[t.index("["):t.rindex("]") + 1])}

    print(f"watches.json: {len(j)} | watches-data.js: {len(d)}")

    # --- 1. id sets match ---
    for i in sorted(set(j) - set(d)):
        flag(f"{i}: in watches.json but missing from watches-data.js")
    for i in sorted(set(d) - set(j)):
        flag(f"{i}: in watches-data.js but missing from watches.json")

    # --- 2. field consistency ---
    for i in sorted(set(j) & set(d)):
        for k in ("brand", "model", "reference", "price", "image", "sold", "condition", "currency", "gender"):
            if j[i].get(k) != d[i].get(k):
                flag(f"{i}.{k} drift: json={j[i].get(k)!r} js={d[i].get(k)!r}")

    sitemap = corpus.sig((BASE / "sitemap.xml"))

    # --- 3. per-watch checks ---
    for i, w in sorted(j.items()):
        img_base = w["image"].rsplit("/", 1)[-1]
        stem = img_base.rsplit(".", 1)[0]
        for ext in ("webp", "jpg"):
            if not (BASE / "images" / "watches" / f"{stem}.{ext}").exists():
                flag(f"{i}: image file missing: images/watches/{stem}.{ext}")

        # [DB-006] A retired watch keeps its record but its pages are noindex
        # stubs by design, built by gen_product_pages from shop_bits.stub_html.
        # Every check below assumes a rendered product page, so without this a
        # correctly archived watch reports as broken. Assert the retired
        # contract instead: three stubs present, and gone from the sitemap.
        if w.get("deleted"):
            for lang in LANGS:
                page = BASE / lang / "shop" / f"{i}.html"
                if not page.exists():
                    flag(f"{i}: retired, but {lang}/shop/{i}.html is missing")
                elif "noindex" not in corpus.sig(page):
                    flag(f"{i}: retired, but {lang}/shop/{i}.html is not a stub. "
                         f"Rerun gen_product_pages.py.")
            still = len(re.findall(
                rf"<loc>https://watch\.al/(?:en|it|sq)/shop/{re.escape(i)}\.html</loc>",
                sitemap))
            if still:
                flag(f"{i}: retired but still in the sitemap ({still} blocks). "
                     f"Rerun gen_sitemap.py.")
            continue

        for lang in LANGS:
            page = BASE / lang / "shop" / f"{i}.html"
            if not page.exists():
                flag(f"{i}: page missing: {lang}/shop/{i}.html")
                continue
            html = corpus.sig(page)

            # hreflang completeness + targets (id= attr may sit between hreflang and href)
            hl = dict(re.findall(r'hreflang="(en|it|sq)"[^>]*?href="([^"]+)"', html))
            if sorted(hl) != list(LANGS):
                flag(f"{i} [{lang}]: hreflang set {sorted(hl)} != en/it/sq")
            for hlang, url in hl.items():
                tgt = url.replace("https://watch.al/", "")
                if not (BASE / tgt).exists():
                    flag(f"{i} [{lang}]: hreflang {hlang} target missing: {tgt}")

            # product JSON-LD
            prod = None
            for b in jsonld_blocks(html):
                try:
                    data = json.loads(b)
                except Exception as e:
                    flag(f"{i} [{lang}]: JSON-LD parse error: {str(e)[:60]}")
                    continue
                if isinstance(data, dict) and data.get("@type") in ("Product", "ItemPage"):
                    prod = data
            # A priced watch is a Product; an unpriced one is an ItemPage, because Google
            # rejects a Product with no offer, review or rating (Search Console, 2026-10-06).
            want_type = "Product" if w.get("price") else "ItemPage"
            if prod is None:
                flag(f"{i} [{lang}]: no {want_type} JSON-LD block")
                continue
            if prod.get("@type") != want_type:
                flag(f"{i} [{lang}]: JSON-LD is a {prod.get('@type')}, expected {want_type}")

            expected_name = f'{w["brand"]} {w["model"]}'.strip()
            if not prod.get("name", "").startswith(expected_name):
                flag(f"{i} [{lang}]: JSON-LD name {prod.get('name')!r} != {expected_name!r}")
            ref = w.get("reference", "")
            if want_type == "Product" and ref and prod.get("sku") != ref:
                flag(f"{i} [{lang}]: sku {prod.get('sku')!r} != {ref!r}")
            if (not ref or want_type == "ItemPage") and "sku" in prod:
                flag(f"{i} [{lang}]: sku present but {'reference empty' if not ref else 'not a Product'}")
            off = prod.get("offers", {})
            if not prod.get("image", "").endswith(w["image"].rsplit("/", 1)[-1]):
                flag(f"{i} [{lang}]: JSON-LD image {prod.get('image')!r} != {w['image']!r}")

            # A watch with no price yet publishes NO Offer and NO price meta,
            # rather than an Offer quoting 0. Asserting the priced shape here
            # reported nine findings against the Cortébert rectangular
            # (2026-08-25) for doing exactly the right thing. What must still be
            # true is the negative: nothing anywhere may state a figure.
            if not w.get("price"):
                if off:
                    flag(f"{i} [{lang}]: unpriced watch still carries an Offer")
                if re.search(r'property="product:price:amount"', html):
                    flag(f"{i} [{lang}]: unpriced watch still carries a price meta")
                continue

            s = sale_view(w)   # [DB-027] the watch as it is sold today
            if str(off.get("price")) != str(s["price"]):
                flag(f"{i} [{lang}]: offer price {off.get('price')!r} != {s['price']}")
            alls = [p["price"] for p in off.get("priceSpecification", [])
                    if p.get("priceCurrency") == "ALL"]
            if alls and str(alls[0]) != str(lek(s["price"])):
                flag(f"{i} [{lang}]: ALL price {alls[0]!r} != {lek(s['price'])}")
            # A sale's regular price (2026-10-15): exactly one StrikethroughPrice, equal to
            # originalPrice, while the watch is on sale, and none otherwise. Google shows it
            # struck through beside the price, so a stale one advertises a discount that ended.
            strikes = [p for p in off.get("priceSpecification", [])
                       if str(p.get("priceType", "")).endswith("StrikethroughPrice")]
            op = s.get("originalPrice")
            want_strike = [str(op)] if op and op > s["price"] else []
            if [str(p.get("price")) for p in strikes] != want_strike:
                flag(f"{i} [{lang}]: StrikethroughPrice {[p.get('price') for p in strikes]} "
                     f"!= {want_strike} (originalPrice {op!r})")
            pvu = off.get("priceValidUntil")
            if not pvu:
                flag(f"{i} [{lang}]: Offer missing priceValidUntil")
            elif pvu < __import__("datetime").date.today().isoformat():
                flag(f"{i} [{lang}]: priceValidUntil expired ({pvu}) - refresh scripts/add-price-valid-until.py")

            og = re.search(r'property="product:price:amount" content="([^"]*)"', html)
            if not og:
                flag(f"{i} [{lang}]: missing og product:price:amount meta")
            elif og.group(1) != str(s["price"]):
                flag(f"{i} [{lang}]: og price {og.group(1)!r} != {s['price']}")

        # sitemap coverage
        n_url = len(re.findall(rf"<loc>https://watch\.al/(?:en|it|sq)/shop/{re.escape(i)}\.html</loc>", sitemap))
        if n_url != 3:
            flag(f"{i}: sitemap has {n_url} <url> blocks (expect 3)")

    # Still group 3, extended rather than renumbered: the SHOP INDEX ItemList must obey the
    # same no-false-price rule as the product pages above. It did not. gen_shop_index wrote
    # str(w["price"]) unconditionally, so the unpriced Cortebert published an Offer quoting
    # "0" on all three shop indexes while every product-page check above passed, because
    # nothing here had ever looked at the index. A price of zero is not a missing price, it
    # is a claim that the watch is free.
    for lang in LANGS:
        idx = BASE / lang / "shop" / "index.html"
        if not idx.exists():
            continue
        html_idx = corpus.sig(idx)
        for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
                             html_idx, re.S):
            try:
                node = json.loads(m.group(1))
            except ValueError:
                continue          # group 7 owns unparseable JSON-LD
            for li in (node.get("itemListElement") or []):
                prod = li.get("item", {})
                off = prod.get("offers")
                url = (off or {}).get("url", "") or li.get("url", "")
                wid = url.rsplit("/", 1)[-1][:-5] if url.endswith(".html") else ""
                # And a Product with no Offer is one Google rejects outright: an unpriced
                # watch is listed by url and name only (gen_shop_index.list_entry).
                if isinstance(prod, dict) and prod.get("@type") == "Product" and not off \
                        and not prod.get("review") and not prod.get("aggregateRating"):
                    flag(f"{wid or prod.get('name')} [{lang}]: shop-index ItemList Product "
                         f"with no offers, review or rating")
                if off and wid in j and str(off.get("price")) != str(sale_view(j[wid]).get("price")):
                    flag(f"{wid} [{lang}]: shop-index ItemList Offer {off.get('price')!r} != "
                         f"{sale_view(j[wid]).get('price')}")
                if off and str(off.get("price")) in ("0", "None", ""):
                    flag(f"{wid or prod.get('name')} [{lang}]: shop-index ItemList Offer "
                         f"quotes price {off.get('price')!r}")
                if wid and wid in j and not j[wid].get("price") and off:
                    flag(f"{wid} [{lang}]: unpriced watch carries an Offer in the "
                         f"shop-index ItemList")

    # Still group 3: the HOMEPAGE ItemList (audit #27, 2026-10-06). Each homepage carries six
    # Products with full Offers in hand-written JSON-LD that no generator owns, so the next
    # sale or reprice among them would keep telling crawlers the old price and InStock from
    # the site's strongest pages. Each Offer resolves through its url to its watches.json
    # record and must agree with it, the same comparison as the product pages above.
    for lang in LANGS:
        home = BASE / lang / "index.html"
        if not home.exists():
            continue
        for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
                             corpus.sig(home), re.S):
            try:
                stack = [json.loads(m.group(1))]
            except ValueError:
                continue          # group 7 owns unparseable JSON-LD
            while stack:
                node = stack.pop()
                if isinstance(node, list):
                    stack.extend(node)
                    continue
                if not isinstance(node, dict):
                    continue
                stack.extend(node.values())
                off = node.get("offers")
                if node.get("@type") != "Product" or not isinstance(off, dict):
                    continue
                url = off.get("url", "")
                wid = url.rsplit("/", 1)[-1][:-5] if url.endswith(".html") else ""
                w = j.get(wid)
                if not w or w.get("deleted"):
                    flag(f"{wid or node.get('name')} [{lang}]: homepage Offer for a watch the "
                         f"catalogue no longer lists")
                    continue
                if str(off.get("price")) != str(sale_view(w).get("price")):
                    flag(f"{wid} [{lang}]: homepage Offer price {off.get('price')!r} != "
                         f"{sale_view(w).get('price')}")
                if off.get("priceCurrency") != w.get("currency", "EUR"):
                    flag(f"{wid} [{lang}]: homepage Offer currency {off.get('priceCurrency')!r}")
                want = ("https://schema.org/OutOfStock" if w.get("sold")
                        else "https://schema.org/InStock")
                if off.get("availability") != want:
                    flag(f"{wid} [{lang}]: homepage Offer availability "
                         f"{off.get('availability')!r}, expected {want!r}")

    # Still group 3: the homepage CARDS a visitor reads (2026-10-07). The two hero watches and
    # the six Featured Timepieces print their price as typed text, "€98 · 9,000 L", in pages
    # no generator owns. verify-stats check E proves such a pair is arithmetically true and is
    # SOME catalogue price; this proves it is THAT watch's price. A hero watch must also be
    # priced and unsold, since it is the first product a visitor sees, and never one of the
    # featured six (owner, 2026-10-07: eight different watches on the homepage).
    sys.path.insert(0, str(BASE))
    from catalog_stats import nfmt
    for lang in LANGS:
        home = BASE / lang / "index.html"
        if not home.exists():
            continue
        html = corpus.sig(home)
        cards = [("hero", m.group(0)) for m in
                 re.finditer(r'<a class="hero-watch".*?</a>', html, re.S)]
        cards += [("featured", m.group(0)) for m in
                  re.finditer(r'<article class="watch-card">.*?</article>', html, re.S)]
        seen = {"hero": set(), "featured": set()}
        for kind, block in cards:
            href = re.search(r'href="/' + lang + r'/shop/([a-z0-9-]+)\.html"', block)
            wid = href.group(1) if href else None
            w = j.get(wid)
            if not w or w.get("deleted"):
                flag(f"{lang}/index.html: {kind} card links {wid!r}, which the catalogue "
                     f"does not list")
                continue
            seen[kind].add(wid)
            got = re.search(r'€(\d+)<(?:small|span)[^>]*> &middot; ([\d.,]+) L<', block)
            w = sale_view(w)
            want = f"€{w.get('price')} · {nfmt(lek(w.get('price')), lang)} L"
            if not got:
                flag(f"{lang}/index.html: {kind} card for {wid} has no price line; "
                     f"expected {want!r}")
            elif f"€{got.group(1)} · {got.group(2)} L" != want:
                flag(f"{lang}/index.html: {kind} card for {wid} says "
                     f"'€{got.group(1)} · {got.group(2)} L', catalogue says {want!r}")
            if kind == "hero" and (w.get("sold") or not w.get("price")):
                flag(f"{lang}/index.html: hero card shows {wid}, which is "
                     f"{'sold' if w.get('sold') else 'unpriced'}. Swap in an in-stock "
                     f"watch that is not one of the featured six")
        for wid in sorted(seen["hero"] & seen["featured"]):
            flag(f"{lang}/index.html: {wid} is in the hero AND the featured grid; the hero "
                 f"shows two watches the grid does not")

    # --- 4. orphan shop pages (pages without data) ---
    for lang in LANGS:
        for p in sorted((BASE / lang / "shop").glob("*.html")):
            # index.html, the legacy ?id= query-param template (special-cased in watch.js),
            # and delivery.html, the hand-built ordering/payment/returns page
            # ... and new.html, the generated New Arrivals page
            if p.stem in ("index", "watch", "delivery", "new") or p.stem in j:
                continue
            html = corpus.sig(p)
            if 'http-equiv="refresh"' in html and 'noindex' in html:
                continue  # intentional redirect stub
            flag(f"orphan page without data: {lang}/shop/{p.name}")

    # --- 5. orphan images ---
    refs = set()
    for f in list(corpus.html_files()) + [BASE / "watches.json", BASE / "watches-data.js"]:
        refs.update(re.findall(r"images/watches/([\w.\-]+\.(?:webp|jpg|jpeg))",
                               f.read_text(encoding="utf-8", errors="ignore")))
    # [DB-006] A retired watch keeps both files. watches.json still names the
    # .webp, but the .jpg was only ever referenced by the product page <img>,
    # and a stub has none, so it would read as orphaned and get deleted. The
    # image is exactly what a restore needs, so both extensions of every
    # record's image count as referenced.
    for w in j.values():
        stem = w.get("image", "").rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if stem:
            refs.update({f"{stem}.webp", f"{stem}.jpg"})
    for p in sorted((BASE / "images" / "watches").iterdir()):
        if p.name not in refs:
            flag(f"orphan image: images/watches/{p.name}")

    # --- 6. shop JS files must parse (it/sq watch.js shipped broken for months once) ---
    import shutil
    import subprocess
    if shutil.which("node"):
        for lang in LANGS:
            # watch.js was deleted 2026-08-04: it re-rendered pages that were already
            # correct and every difference it introduced was a bug.
            for name in ("shop.js",):
                f = BASE / lang / "shop" / name
                r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
                if r.returncode != 0:
                    flag(f"{lang}/shop/{name}: SYNTAX ERROR - {r.stderr.splitlines()[-1][:80]}")

    # --- 7. site-wide JSON-LD must parse (blog indexes shipped a broken ItemList array once) ---
    # --- 8. watches-data.js cache-bust version must be identical on every page (a stale/partial
    #        version made new watches show "Watch not found" for cached visitors, 2026-07-24) ---
    dv = {}
    for f in corpus.html_files():
        html = corpus.sig(f)
        for b in jsonld_blocks(html):  # helper skips intentionally-empty blocks (JS-filled shop-ld-list)
            try:
                json.loads(b)
            except Exception as e:
                flag(f"JSON-LD parse error in {f.relative_to(BASE).as_posix()}: {str(e)[:80]}")
        for v in re.findall(r"watches-data\.js\?v=(\d+)", html):
            dv.setdefault(v, f.relative_to(BASE).as_posix())
    if len(dv) > 1:
        flag(f"watches-data.js version mismatch: {', '.join(f'v={v} (e.g. {p})' for v, p in sorted(dv.items()))}")

    # --- 9. product <title> must equal the localized formula built from watches.json
    #        (catches stale prices, un-localized SQ/IT titles, and generator drift) ---
    tails = {"en": "Buy in Durrës, Albania", "it": "Orologi a Durazzo", "sq": "Blej Orë në Durrës"}
    # The short tails and the budget, restated here rather than imported, same as the
    # descriptor vocabulary below and for the same reason: the gate has to be able to
    # disagree with gen_product_pages instead of agreeing with it by construction.
    tails_short = {"en": "Durrës, Albania", "it": "Durazzo", "sq": "Durrës"}
    title_budget = 60
    # The descriptor after the name (2026-10-06): who it is for, then what kind of watch,
    # from the gender and style fields. Written out here rather than imported, so the gate
    # can disagree with gen_product_pages.descriptor instead of agreeing by construction.
    kinds = ("chronograph", "moonphase", "digital", "sport", "dress")
    in_name = {"chronograph": "chronograph", "moonphase": "moon", "digital": "digital",
               "sport": "sport", "dress": "dress"}
    vocab = {
        "en": ({"men": "Men's", "women": "Women's"}, "Watch", True,
               {"chronograph": "Chronograph", "moonphase": "Moonphase Watch",
                "digital": "Digital Watch", "sport": "Sport Watch", "dress": "Dress Watch"}),
        "it": ({"men": "da Uomo", "women": "da Donna"}, "Orologio", False,
               {"chronograph": "Cronografo", "moonphase": "Orologio con Fasi Lunari",
                "digital": "Orologio Digitale", "sport": "Orologio Sportivo",
                "dress": "Orologio Elegante"}),
        "sq": ({"men": "për Burra", "women": "për Gra"}, "Orë", False,
               {"chronograph": "Kronograf", "moonphase": "Orë me Fazat e Hënës",
                "digital": "Orë Dixhitale", "sport": "Orë Sportive", "dress": "Orë Elegante"}),
    }

    def described(w, lang):
        who_map, plain, who_first, nouns = vocab[lang]
        kind = next((k for k in kinds if k in (w.get("styles") or [])), None)
        noun = plain if kind is None or in_name[kind] in w.get("model", "").lower() else nouns[kind]
        who = who_map.get(w.get("gender"), "")
        return " ".join(p for p in ((who, noun) if who_first else (noun, who)) if p)

    names = {}
    for w in j.values():
        n = f'{w["brand"]} {w["model"]}'.strip()
        names[n] = names.get(n, 0) + 1
    for i, w in j.items():
        name = f'{w["brand"]} {w["model"]}'.strip()
        if w.get("reference") and names[name] > 1:
            name += f' {w["reference"]}'
        price = f' - €{w["price"]}' if w.get("price") else ""
        if w.get("deleted"):
            continue          # [DB-006] a stub carries a plain <title>, by design
        for lang in LANGS:
            page = BASE / lang / "shop" / f"{i}.html"
            if not page.exists():
                continue
            html = corpus.sig(page)
            m = re.search(r'<title id="page-title">([^<]*)</title>', html)
            if not m:
                flag(f"{i} [{lang}]: no <title id=\"page-title\">")
                continue
            # Same budget ladder as gen_product_pages.title_for: shed the price
            # first, then shorten the tail. The town is never dropped.
            base = f"{name} {described(w, lang)}".strip()
            for cand in (f"{base}{price} | {tails[lang]}",
                         f"{base} | {tails[lang]}"):
                if len(cand) <= title_budget:
                    want = cand
                    break
            else:
                want = f"{base} | {tails_short[lang]}"
            if m.group(1) != want:
                flag(f"{i} [{lang}]: title {m.group(1)!r} != {want!r}")

    # --- 10. brand landing pages must exist and stay in sync with the catalog ---
    # --- 11. styles: fixed vocabulary, and chronograph strictly the verified list.
    # The published chronograph/lookalike split got it wrong once; the style tag
    # must never re-open that door. Verified ids are owner-confirmed at the bench.
    STYLE_VOCAB = {'chronograph', 'dress', 'sport', 'digital', 'gold-tone', 'moonphase'}
    VERIFIED_CHRONOGRAPHS = {'philippe-lauren-pl2427-5', 'philippe-lauren-pl2427-1',
                             'philippe-lauren-pl2435-2', 'philippe-lauren-pl2435-5',
                             'watch-23', 'daniel-klein-14243', 'watch-4',
                             'cortebert-black-bezel-chronograph', 'pulsar-crystal-chronograph',
                             # Owner-confirmed 2026-09-04: two pushers flanking the crown,
                             # three subdials and a 24-hour counter, pushers working.
                             'lorus-orange-sport-chronograph',
                             # Owner-confirmed 2026-09-07, pushers pressed on both.
                             # daniel-klein-14237 is deliberately ABSENT: it also has two
                             # pushers and three subdials, but they read DAY, 24 and DUAL
                             # TIME, which are displays and not elapsed-time counters. That
                             # watch is exactly what this list exists to keep out.
                             'navimarine-nvm148-d4', 'daniel-klein-14248'}
    styled_chronos = set()
    for w in j.values():
        for s in w.get('styles', []):
            if s not in STYLE_VOCAB:
                flag(f"{w['id']}: unknown style {s!r}")
        if 'chronograph' in w.get('styles', []):
            styled_chronos.add(w['id'])
    if not styled_chronos <= VERIFIED_CHRONOGRAPHS:
        flag(f"chronograph style on unverified watch(es): {sorted(styled_chronos - VERIFIED_CHRONOGRAPHS)}")

    # --- 12. gender: who the watch is made for (owner, 2026-09-23; CLAUDE.md "No fitting advice").
    # A finding here, never an assert in a generator: the admin panel can publish a watch before it
    # is sorted, and the stock-sync that follows runs every generator. An unsorted watch simply shows
    # under both shop filters until this is fixed.
    GENDER_VOCAB = {'men', 'women', 'unisex'}
    for w in j.values():
        if w.get('deleted'):
            continue
        g = w.get('gender')
        if g is None:
            flag(f"{w['id']}: no gender (shows under both Men and Women until sorted)")
        elif g not in GENDER_VOCAB:
            flag(f"{w['id']}: unknown gender {g!r}")
    # The owner's own guides are the classification of record: a watch one of them recommends
    # editorially may never sit on the opposite side. Generated regions are stripped first (the
    # shop-bridge box, the closing cta-actions row, the brand-hub line), because gen_article_cta
    # picks those by role and they are what this check exists to police, not a source of truth.
    guides = {'mens-watches-albania': 'men', 'best-watch-gifts-men-albania': 'men',
              'womens-watches-albania': 'women', 'best-watch-gifts-women-albania': 'women'}
    generated = (r'<div class="info-box" data-shop-bridge.*?</div>',
                 r'<div class="cta-actions".*?</div>', r'<p class="cta-hub".*?</p>')
    for slug, side in guides.items():
        p = BASE / "en" / "blog" / f"{slug}.html"
        if not p.exists():
            continue
        t = corpus.sig(p)
        for rx in generated:
            t = re.sub(rx, " ", t, flags=re.S)
        opposite = 'women' if side == 'men' else 'men'
        for i in sorted(set(re.findall(r'href="/en/shop/([a-z0-9.-]+)\.html"', t))):
            if i in j and j[i].get('gender') == opposite:
                flag(f"{i}: gender {opposite!r} but the {side}'s guide {slug} recommends it")

    # --- 13. sales (owner, 2026-10-15). A sale is an originalPrice above the price. The shop
    # card's badge and was-line, the product page and the Offer's StrikethroughPrice all derive
    # from it. The card badge was a typed "-10%" until then, right only for the one discounted
    # watch there was, so the static cards are held to the data here. shop.js mirrors them, and
    # the headless check is what proves that half: this gate cannot run a browser.
    from catalog_stats import SALE, badge_pct, sale_attr, sale_on, was_text
    for w in j.values():
        op = w.get('originalPrice')
        if op is None or w.get('deleted'):
            continue
        if not isinstance(op, int) or not w.get('price') or op <= w['price']:
            flag(f"{w['id']}: originalPrice {op!r} must be a whole number above the price "
                 f"{w.get('price')!r}")
    for lang in LANGS:
        page = BASE / lang / "shop" / "index.html"
        if not page.exists():
            continue
        for m in re.finditer(r'<article class="watch-card.*?</article>', corpus.sig(page), re.S):
            block = m.group(0)
            href = re.search(r'href="/' + lang + r'/shop/([a-z0-9.-]+)\.html"', block)
            w = j.get(href.group(1)) if href else None
            if not w:
                continue
            w = sale_view(w)
            op, p = w.get('originalPrice'), w.get('price')
            badge = re.search(r'<span class="sale-badge">−(\d+)%</span>', block)
            was = re.search(r'<p class="was-price-line">([^<]*)</p>', block)
            if op and p and op > p:
                if not badge or int(badge.group(1)) != badge_pct(w):
                    flag(f"{lang}/shop/index.html: {w['id']} badge "
                         f"{badge.group(0) if badge else 'missing'}, expected −{badge_pct(w)}%")
                if not was or not was.group(1).endswith(' ' + was_text(w, lang)):
                    flag(f"{lang}/shop/index.html: {w['id']} was-price "
                         f"{was.group(1) if was else 'missing'}, expected {op}")
            elif badge or was:
                flag(f"{lang}/shop/index.html: {w['id']} shows a sale it does not have")

    # --- 15. the year-end sale ([DB-027], 2026-12-24). inapp.js stops it in the browser and shop.js
    # draws the grid from inapp.js, so its four values are held to catalog_stats here. Every price
    # that can go back carries data-iws, on every page that shows one, and no page carries it once
    # the sale is over: that would be a price for a promotion that ended.
    from catalog_stats import LEK_RATE
    js = corpus.sig(BASE / "inapp.js")
    m = re.search(r"var PCT = (\d+), END = '([^']+)', RATE = ([\d.]+);", js)
    if not m or (int(m.group(1)), m.group(2), float(m.group(3))) != (SALE["pct"], SALE["end"], LEK_RATE):
        flag(f"inapp.js: sale constants {m and m.groups()} != {SALE['pct']}, {SALE['end']}, {LEK_RATE}")
    for w in j.values():
        s = sale_view(w)
        if s is not w and (s["price"] * 100 > w["price"] * (100 - SALE["pct"])
                           or lek(s["price"]) * 100 > lek(w["price"]) * (100 - SALE["pct"])):
            flag(f"{w['id']}: {s['price']} euro is less than {SALE['pct']}% off {w['price']}")
    price_tag = re.compile(r'<(?:p|span) class="(?:watch-price|watch-price-pg|hw-price|rel-price)"[^>]*>')
    for f in corpus.html_files():
        t = corpus.sig(f)
        rel = f.relative_to(BASE).as_posix()
        if not sale_on():
            if "data-iws" in t:
                flag(f"{rel}: still carries the prices of a sale that is over")
            continue
        for tag in price_tag.findall(t):
            if "data-iws=" not in tag:
                after = t[t.index(tag) + len(tag):][:40]
                if "€" in after or " L" in after:
                    flag(f"{rel}: a price without its sale data: {after[:30]!r}")
                    break
    if sale_on():
        for lang in LANGS:
            page = corpus.sig(BASE / lang / "shop" / "index.html")
            for w in j.values():
                a = sale_attr(sale_view(w), lang)
                if a and not w.get("deleted") and a not in page:
                    flag(f"{lang}/shop/index.html: {w['id']} does not carry {a.strip()}")

    # --- 14. the card's condition word speaks the page's language (2026-10-15). The static
    # cards printed the English "New" on every Italian and Albanian shop index, New Arrivals and
    # brand page (367 times) while shop.js repainted them as Nuovo or I ri, so the HTML a
    # crawler reads first was in the wrong language. Restated here, not imported from shop_bits,
    # so the gate can disagree with the generator.
    CARD_COND = {"it": {"Nuovo", "Usato"}, "sq": {"I ri", "I përdorur"}}
    for lang, words in CARD_COND.items():
        shop = BASE / lang / "shop"
        for page in [shop / "index.html", shop / "new.html"] + sorted((shop / "brand").glob("*.html")):
            if not page.exists():
                continue
            for m in re.finditer(r'<span class="watch-badge">([^<]*)</span>', corpus.sig(page)):
                if m.group(1) not in words:
                    flag(f"{page.relative_to(BASE).as_posix()}: a card says {m.group(1)!r}, "
                         f"not one of {sorted(words)}")

    # Imported, never re-typed. This was a hand-written copy of shop_bits.BRANDS and it
    # was eight entries long while BRANDS was ten, so the gate that exists to check the
    # brand hubs could not see the Casio or Citizen hubs at all. They were the two that
    # were broken. A checker holding its own copy of the thing it checks is not a
    # checker.
    from shop_bits import BRANDS
    brand_slugs = dict(BRANDS)
    for slug, brand in brand_slugs.items():
        # [DB-006] gen_brand_pages drops retired watches from the hub, so they
        # must not be expected here either.
        expect = [w for w in j.values()
                  if w["brand"] == brand and not w.get("sold") and not w.get("deleted")]
        for lang in LANGS:
            page = BASE / lang / "shop" / "brand" / f"{slug}.html"
            if not page.exists():
                flag(f"brand page missing: {lang}/shop/brand/{slug}.html")
                continue
            html = corpus.sig(page)
            cards = html.count('<article class="watch-card')
            if cards != len(expect):
                flag(f"brand {slug} [{lang}]: {cards} cards != {len(expect)} in stock "
                     f"(rerun gen_brand_pages.py)")
            for w in expect:
                if f'href="/{lang}/shop/{w["id"]}.html"' not in html:
                    flag(f"brand {slug} [{lang}]: missing link to {w['id']}")
            if "shop.js" in html:
                flag(f"brand {slug} [{lang}]: loads shop.js (would wipe the static grid)")

    print(f"\n{'AUDIT CLEAN - 0 findings' if not findings else f'AUDIT: {len(findings)} findings'}")
    sys.exit(1 if findings else 0)


if __name__ == "__main__":
    main()
