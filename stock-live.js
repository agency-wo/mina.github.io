// [UI-001] stock-live.js — CRM-driven availability for watch.al (P125 W2).
// DOES:   Fetches https://api.watch.al/public/stock (CRM truth, 60s cache) and
//         flips sold state live. Product pages: #ld-json sku → "Sold out" badge +
//         the WhatsApp CTA swapped for a localized "tell me when it's back"
//         link. Brand pages: #brandGrid cards flipped by their "Ref." line.
//         Linked refs are governed in BOTH directions (restock un-flips with
//         no manual step); unlinked refs and failed fetches leave the static
//         page standing.
// IN:     Page DOM; <html lang> selects the strings (en / sq / it).
// OUT:    Class toggles (.stock-oos on #watch-content, .sold-card on cards) +
//         one injected <style>. No storage, no other requests; JSON-LD is
//         untouched (the rebuild leg owns what crawlers see).
// CALLS:  GET api.watch.al/public/stock (CSP connect-src — see [SEC-002]).
// NOTES:  Fail-closed: no data → no change; availability is never invented.
//         Trusted-Types-safe (no innerHTML anywhere). The shop index is NOT
//         handled here — shop.js merges live stock into its own data before
//         rendering ([UI-002]). Contract: part-tracker repo, docs/CRM_SYNC.md.
(function(){
  var STRINGS = {
    en: { sold: 'Sold out', notify: 'Tell me when it’s back', avail: 'Availability', availSold: 'Sold out',
          msg: 'Hi! The {W} (Ref. {R}) on watch.al is sold out - please let me know when it is back.' },
    sq: { sold: 'Mbaroi stoku', notify: 'Më njofto kur të kthehet', avail: 'Disponueshmëria', availSold: 'Mbaroi stoku',
          msg: 'Përshëndetje! {W} (Ref. {R}) në watch.al ka mbaruar - më njoftoni kur të kthehet ju lutem.' },
    it: { sold: 'Esaurito', notify: 'Avvisami quando torna', avail: 'Disponibilità', availSold: 'Esaurito',
          msg: 'Ciao! Il {W} (Rif. {R}) su watch.al è esaurito - avvisatemi quando torna disponibile.' }
  };
  var lang = (document.documentElement.getAttribute('lang') || 'en').slice(0, 2);
  var L = STRINGS[lang] || STRINGS.en;
  // [CFG-010] the number is a language question: en/it reach the owner, sq reaches
  // his father, who speaks only Albanian. Mirrors mina.github.io/contact.py.
  var PHONE = { en: '355675716090', it: '355675716090', sq: '355676360510' };
  var WA = PHONE[lang] || PHONE.en;

  var product = document.getElementById('ld-json') && document.getElementById('watch-content');
  var brandGrid = document.getElementById('brandGrid');
  if (!product && !brandGrid) return;
  if (document.getElementById('shopGrid')) return;   // shop.js owns the index grid

  var st = document.createElement('style');
  st.textContent =
    '.stock-oos-badge{display:none}' +
    // width:fit-content — the badge lands in .watch-info's flex column, where
    // inline-block blockifies and default stretch would draw a full-width bar
    '.stock-oos .stock-oos-badge{display:inline-block;width:fit-content;background:#faf6ec;border:1px solid #d9d0bf;color:#06153b;font-weight:700;font-size:.9rem;padding:.4rem 1.05rem;border-radius:9999px;margin:0}' +
    // The photo carries the same navy band as the shop cards. It is drawn from the
    // one class, so it comes and goes with the stock; the condition badge steps
    // aside, or a live flip would leave "New" on a watch that is sold out.
    '.stock-oos .watch-img-wrap img{padding:1.25rem 1.25rem 4.6rem;filter:grayscale(.75);opacity:.6}' +
    '.stock-oos .watch-badge-pg{display:none}' +
    '.stock-oos .watch-img-wrap::after{content:"' + L.sold + '";position:absolute;left:0;right:0;bottom:0;padding:.8rem .5rem .85rem;background:#06153b;border-top:2px solid #b4945c;color:#fff;text-align:center;font-family:"Cormorant Garamond",serif;font-size:1.5rem;line-height:1.2;font-weight:700;letter-spacing:.14em;text-transform:uppercase}' +
    '.stock-oos .watch-price-pg{opacity:.6}' +
    '.stock-oos .watch-cta-main:not(.stock-notify){display:none!important}' +
    '.stock-notify{display:none}' +
    // the one thing a visitor can still do here: navy like Enquire, not a grey that reads as disabled
    '.stock-oos .stock-notify{display:inline-flex!important;background:#06153b}' +
    '.stock-oos .stock-notify:hover{background:#12265c}' +
    // the card's own sold look is in the shop pages' CSS, shared by all three grids
    '.sold-card .watch-cta{display:none!important}';
  document.head.appendChild(st);

  // "Ref. X" / "Rif. X" → the normalized key the CRM publishes
  function norm(s){ return String(s || '').replace(/^\s*(Ref\.|Rif\.)\s*/i, '').trim().toUpperCase(); }

  fetch('https://api.watch.al/public/stock')
    .then(function(r){ if (!r.ok) throw new Error('http ' + r.status); return r.json(); })
    .then(function(d){
      if (!d || !d.stock) return;
      if (product) applyProduct(d.stock);
      if (brandGrid) applyCards(d.stock, brandGrid);
    })
    .catch(function(){ /* fail-closed: the static page (kept true by the rebuild leg) stands */ });

  // [UI-001.a] product page: badge before the CTA row, notify link inside it,
  // everything driven by ONE class so the rebuild leg can pre-render the same
  // state statically and this layer can un-flip it when stock returns.
  function applyProduct(stock){
    var ld = null;
    try { ld = JSON.parse(document.getElementById('ld-json').textContent); } catch (e) { return; }
    var sku = norm(ld && ld.sku);
    if (!sku || !Object.prototype.hasOwnProperty.call(stock, sku)) return;   // unlinked: static stands
    var root = document.getElementById('watch-content');
    var wrap = root && root.querySelector('.watch-cta-wrap');
    if (!root || !wrap) return;
    if (!root.querySelector('.stock-oos-badge')) {
      var b = document.createElement('p');
      b.className = 'stock-oos-badge';
      b.textContent = L.sold;
      wrap.parentNode.insertBefore(b, wrap);
    }
    if (!wrap.querySelector('.stock-notify')) {
      // every catalog name already starts with the brand — prepend only when
      // it doesn't, or the message reads "Hislon Hislon Classic"
      var brandNm = ld.brand && ld.brand.name ? String(ld.brand.name) : '';
      var baseNm = String(ld.name || '');
      var name = ((brandNm && baseNm.toLowerCase().indexOf(brandNm.toLowerCase()) !== 0 ? brandNm + ' ' : '') + baseNm).trim() || 'watch';
      var a = document.createElement('a');
      a.className = 'watch-cta-main stock-notify';
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.href = 'https://api.whatsapp.com/send?phone=' + WA + '&text=' +
        encodeURIComponent(L.msg.replace('{W}', name).replace('{R}', sku));
      var i = document.createElement('i');
      i.className = 'fab fa-whatsapp';
      i.setAttribute('aria-hidden', 'true');
      a.appendChild(i);
      a.appendChild(document.createTextNode(' ' + L.notify));
      wrap.appendChild(a);
    }
    var soldOut = stock[sku] === 0;
    root.classList.toggle('stock-oos', soldOut);
    // [UI-001.c] the visible "Availability" spec row lives in #watch-extra, a
    // SIBLING of the flipped subtree — left alone it would keep saying
    // "In stock in Durrës" under a Sold badge. Original text is stashed so a
    // restock restores it verbatim.
    var dts = document.querySelectorAll('#watch-extra dt');
    for (var k = 0; k < dts.length; k++) {
      if (dts[k].textContent.trim() !== L.avail) continue;
      var dd = dts[k].nextElementSibling;
      if (!dd) break;
      if (soldOut) {
        if (!dd.getAttribute('data-stock-orig')) dd.setAttribute('data-stock-orig', dd.textContent);
        dd.textContent = L.availSold;
      } else if (dd.getAttribute('data-stock-orig')) {
        dd.textContent = dd.getAttribute('data-stock-orig');
        dd.removeAttribute('data-stock-orig');
      }
      break;
    }
  }

  // [UI-001.b] brand grids: flip static cards. A card whose static state was
  // pre-rendered sold (no CTA in the DOM) just loses the overlay on restock —
  // the buy path is one click deeper, on the product page, which flips fully.
  function applyCards(stock, grid){
    var cards = grid.querySelectorAll('.watch-card');
    for (var k = 0; k < cards.length; k++) {
      var card = cards[k];
      var refEl = card.querySelector('.watch-ref');
      var ref = norm(refEl && refEl.textContent);
      if (!ref || !Object.prototype.hasOwnProperty.call(stock, ref)) continue;   // unlinked: static stands
      var soldOut = stock[ref] === 0;
      card.classList.toggle('sold-card', soldOut);
      var img = card.querySelector('.watch-card-img');
      var ov = img && img.querySelector('.sold-overlay');
      if (soldOut && img && !ov) {
        var o = document.createElement('div');
        o.className = 'sold-overlay';
        o.textContent = L.sold;
        img.appendChild(o);
      } else if (!soldOut && ov) {
        ov.parentNode.removeChild(ov);
      }
      // the pill stands where the hidden Enquire button was, as on the shop index
      var cta = card.querySelector('.watch-cta');
      var pill = card.querySelector('.sold-pill');
      if (soldOut && cta && !pill) {
        var s = document.createElement('span');
        s.className = 'sold-pill';
        s.textContent = L.sold;
        cta.parentNode.insertBefore(s, cta);
      } else if (!soldOut && pill) {
        pill.parentNode.removeChild(pill);
      }
    }
  }
})();
