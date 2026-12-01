#!/usr/bin/env python3
# [ERR-016] verify-icons.py — an icon class that renders as nothing fails the build.
# DOES:   For every HTML page and every hand-written .js file, finds each Font Awesome class used
#         on an element and fails when it is not declared (in shared.css or the page's own
#         <style>) or when its declared code point is not in the subsetted font file.
# IN:     no args.  --refresh rewrites font-glyphs.json from the webfonts (needs fontTools,
#         which CI does not have, so it runs on a dev machine).  OUT: ICON GATE PASS, or exit 1.
# WHY:    The icon fonts are subsetted (60 glyphs in fact, 64 declared), and a class outside the
#         subset renders as NOTHING: no box, no console error, nothing a text check can see.
#         CLAUDE.md calls it the most repeated bug in the repo's history. On 2026-12-02 it was on
#         330 pages at once: fa-store and fa-money-bill sat beside "Free delivery anywhere in
#         Albania" and "Pay the courier at the door" on every product page, declared in
#         shared.css and missing from the font, so even the old "declared" check passed them.
# NOTES:  CI installs nothing (gates.yml), so the font is read through a committed snapshot,
#         font-glyphs.json: each font file's sha256 and its code points. A changed font file
#         fails here until --refresh is run, so the snapshot cannot drift from the font.
#         A known-bad control runs first: a page using a declared-but-missing glyph and an
#         undeclared one must produce exactly two findings, or the gate itself is broken.
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
sys.path.insert(0, str(HERE))
import corpus  # noqa: E402

SNAP = HERE / "font-glyphs.json"
FONTS = ["webfonts/fa-solid-900.woff2", "webfonts/fa-brands-400.woff2"]
DECL = re.compile(r'\.fa-([a-z0-9-]+)::?before\{content:"\\([0-9a-fA-F]+)"\}')
CLASS_ATTR = re.compile(r'class="([^"]*)"')
JS_CLASS = re.compile(r'''["'](?:fas|fab|far|fa) (fa-[a-z0-9-]+)''')
NOT_ICONS = {"fa-fw", "fa-lg", "fa-xs", "fa-sm", "fa-2x", "fa-3x", "fa-4x", "fa-5x", "fa-spin",
             "fa-pulse", "fa-solid", "fa-brands", "fa-regular", "fa-stack", "fa-stack-1x",
             "fa-stack-2x", "fa-inverse", "fa-ul", "fa-li", "fa-border"}
findings = []


def declarations(css):
    return {name: int(cp, 16) for name, cp in DECL.findall(css)}


def icons_in_html(text):
    out = set()
    for attr in CLASS_ATTR.findall(text):
        out |= {t for t in attr.split() if t.startswith("fa-") and t not in NOT_ICONS}
    return out


def check_page(label, used, decl, glyphs):
    bad = []
    for cls in sorted(used):
        name = cls[3:]
        if name not in decl:
            bad.append(f"{label}: {cls} is not declared, so it renders as nothing")
        elif decl[name] not in glyphs:
            bad.append(f"{label}: {cls} (U+{decl[name]:04X}) is declared but not in the font")
    return bad


def refresh():
    from fontTools.ttLib import TTFont  # dev machine only
    snap = {}
    for rel in FONTS:
        p = BASE / rel
        snap[rel] = {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                     "codepoints": sorted(TTFont(str(p)).getBestCmap().keys())}
    SNAP.write_text(json.dumps(snap, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {SNAP.name}: " + ", ".join(f"{k} {len(v['codepoints'])}" for k, v in snap.items()))


def main():
    if "--refresh" in sys.argv:
        refresh()
        sys.exit(0)
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    glyphs = set()
    for rel in FONTS:
        p = BASE / rel
        if rel not in snap or hashlib.sha256(corpus.raw(p)).hexdigest() != snap[rel]["sha256"]:
            findings.append(f"{rel} changed since font-glyphs.json was written: run "
                            f"python tools/gates/verify-icons.py --refresh on a machine with fontTools")
            continue
        glyphs |= set(snap[rel]["codepoints"])
    shared = declarations(corpus.sig(BASE / "shared.css"))

    # known-bad control: one declared-but-missing glyph, one undeclared, one good
    probe = [n for n, cp in shared.items() if cp not in glyphs][:1] or ["__probe__"]
    control = check_page("control", {"fa-" + probe[0], "fa-zz-undeclared", "fa-phone-alt"},
                         dict(shared, __probe__=0xE000), glyphs)
    if len(control) != 2:
        findings.append(f"control: expected 2 findings from the planted page, got {len(control)}: the gate is broken")

    pages = 0
    for p in corpus.html_files():
        if "node_modules" in p.parts:
            continue
        text = corpus.sig(p)
        used = icons_in_html(text)
        if not used:
            continue
        pages += 1
        local = dict(shared)
        for block in re.findall(r"<style[^>]*>(.*?)</style>", text, re.S):
            local.update(declarations(block))
        findings.extend(check_page(p.relative_to(BASE).as_posix(), used, local, glyphs))
    scripts = 0
    for p in sorted(BASE.rglob("*.js")):
        if "node_modules" in p.parts or p.name.endswith(".min.js"):
            continue
        used = set(JS_CLASS.findall(corpus.sig(p))) - NOT_ICONS
        if used:
            scripts += 1
            findings.extend(check_page(p.relative_to(BASE).as_posix(), used, shared, glyphs))

    print(f"  {len(shared)} declared | {len(glyphs)} glyphs in the fonts | {pages} pages and "
          f"{scripts} scripts use icons | control {'ok' if len(control) == 2 else 'BROKEN'}")
    if findings:
        for f in findings[:40]:
            print("  " + f)
        if len(findings) > 40:
            print(f"  ... and {len(findings) - 40} more")
        print(f"{len(findings)} FINDINGS")
        sys.exit(1)
    print("ICON GATE PASS")
    sys.exit(0)


if __name__ == "__main__":
    main()
