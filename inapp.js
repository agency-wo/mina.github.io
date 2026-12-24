// [UI-019] inapp.js — flags embedded in-app browsers on <html> before first paint
// DOES:   reads navigator.userAgent once and adds classes to <html>:
//           in-app          any embedded WebView (Instagram, WhatsApp, Facebook,
//                           Messenger, TikTok, Telegram... on iOS or Android)
//           in-app-overlay  hosts known to float a translucent bar OVER the top
//                           of the page instead of above it: Meta and TikTok
//           in-app-ios / in-app-android
//         shared.css keys on them to push the header clear of the host bar and
//         to unstick it, so the logo, call and WhatsApp buttons stop hiding
//         under the host's chrome. Nothing else reads these classes.
//         Also adds shop-filtered on a {lang}/shop/ page opened with a ?brand= or
//         ?gender= filter, for the same before-first-paint reason; that page's CSS
//         and shop.js own it (the second block below).
// IN:     navigator.userAgent, location. No DOM beyond document.documentElement.
// OUT:    class names on <html>; classify() exported for tools/test_inapp.js.
// NOTES:  Loaded SYNCHRONOUSLY in <head> right after the viewport meta, on
//         purpose: a deferred script would add the class after first paint and
//         the header would visibly jump. Same origin, so the CSP's script-src
//         'self' allows it on every page including the nonced homepages.
//         UA sniffing is the only signal a page gets about its host. The iOS
//         rule is the standard one: a WKWebView UA carries AppleWebKit and
//         Mobile/ but no "Safari/" token, which Safari, Chrome (CriOS),
//         Firefox (FxiOS) and Edge (EdgiOS) all carry. A spoofed UA costs the
//         visitor a slightly taller header, nothing worse.
//         No nudge bar here, ever: the owner declined one (2026-08-20).
(function(){
  function classify(ua){
    ua = ua || '';
    var overlay = /Instagram|FBAN|FBAV|FB_IAB|Messenger|musical_ly|BytedanceWebview|TikTok/i.test(ua);
    var ios = /iPhone|iPad|iPod/i.test(ua);
    var android = /Android/i.test(ua);
    var iosWebView = ios && /AppleWebKit/i.test(ua) && !/Safari\//i.test(ua) && !/CriOS|FxiOS|EdgiOS|OPiOS/i.test(ua);
    var androidWebView = android && (/; wv\)/i.test(ua) || /Version\/\d+\.\d+.*Chrome\//i.test(ua));
    var cls = [];
    if(overlay || iosWebView || androidWebView){
      cls.push('in-app');
      if(overlay) cls.push('in-app-overlay');
      if(ios) cls.push('in-app-ios');
      if(android) cls.push('in-app-android');
    }
    return cls;
  }
  if(typeof document !== 'undefined' && document.documentElement && typeof navigator !== 'undefined'){
    var c = classify(navigator.userAgent);
    for(var i = 0; i < c.length; i++) document.documentElement.classList.add(c[i]);
  }
  // A shop page opened already filtered (a shared ?brand= or ?gender= link, or Back from a
  // watch opened from the results) is marked here, before first paint, so that page's own CSS
  // keeps New Arrivals and the "Browse by brand" links out of the way from the first frame.
  // Decided later, in the deferred shop.js, the page painted New Arrivals at the restored
  // scroll position and then yanked it away: a layout shift of 0.76 on desktop (measured
  // 2026-09-30). shop.js owns the class once the catalogue has loaded (syncArrivals).
  if(typeof location !== 'undefined' && typeof document !== 'undefined' && document.documentElement){
    var path = location.pathname;
    var shop = path === '/en/shop/' || path === '/it/shop/' || path === '/sq/shop/' ||
               path === '/en/shop/index.html' || path === '/it/shop/index.html' || path === '/sq/shop/index.html';
    if(shop && /[?&](brand=[^&]|gender=(men|women)(&|$))/i.test(location.search))
      document.documentElement.classList.add('shop-filtered');
  }
  if(typeof module !== 'undefined' && module.exports) module.exports = classify;
})();

// [UI-021] IWSale — the year-end sale in the browser: the clock, and the end of it
// DOES:   the pages are built with the sale prices already in them ([DB-027] in catalog_stats.py).
//         This block counts down on them: a bar at the top of every page, the clock on a watch's own
//         page, and "7d 14h left" under every reduced price, drawn by CSS from one variable so the
//         static card and shop.js's card stay the same bytes. At the end it takes all of it away
//         and puts the regular prices back on any page still showing the old ones, from the
//         data-iws attribute: euro now|euro after|Lek now|Lek after|ribbon after.
// IN:     the device clock. The end is a fixed instant, midnight in Durrës.
// OUT:    window.IWSale {on, view, pct, attr} for shop.js, class iws on <html>, one <style>, one bar.
// NOTES:  PCT, END, RATE and LAST_DAY mirror catalog_stats.SALE and LEK_RATE; audit-watches check 15
//         fails if they part. The end is never moved: the page promises it.
//         The room for the bar is reserved before first paint, so nothing jumps when it is built.
//         Built with createElement only (Trusted Types).
(function(){
  if(typeof window === 'undefined' || typeof document === 'undefined') return;
  var PCT = 15, END = '2027-01-01T00:00:00+01:00', RATE = 92.25;
  var end = Date.parse(END), root = document.documentElement;
  var lang = /^\/(en|it|sq)\//.test(location.pathname) ? RegExp.$1 : (root.getAttribute('lang') || 'en').slice(0, 2);
  var T = {
    en: { offer: PCT + '% off every watch', name: 'Christmas and end-of-year sale', ends: 'Ends in', go: 'See the watches',
          say: 'Christmas and end-of-year sale: ' + PCT + '% off every watch until 31 December. See the watches', u: ['d', 'h', 'm', 's'], left: '{d}d {h}h left', last: '{h}h {m}m left' },
    it: { offer: '-' + PCT + '% su tutti gli orologi', name: 'Sconti di Natale e fine anno', ends: 'Finisce tra', go: 'Vedi gli orologi',
          say: 'Sconti di Natale e fine anno: -' + PCT + '% su tutti gli orologi fino al 31 dicembre. Vedi gli orologi', u: ['g', 'h', 'm', 's'], left: 'Ancora {d}g {h}h', last: 'Ancora {h}h {m}m' },
    sq: { offer: PCT + '% zbritje për çdo orë', name: 'Për Krishtlindje dhe fundvit', ends: 'Mbaron pas', go: 'Shiko orët',
          say: 'Zbritje për Krishtlindje dhe fundvit: ' + PCT + '% zbritje për çdo orë deri më 31 dhjetor. Shiko orët', u: ['ditë', 'orë', 'min', 'sek'], left: 'Edhe {d} ditë {h} orë', last: 'Edhe {h} orë {m} min' }
  }[lang];
  if(!T) return;

  function on(){ return Date.now() < end; }
  // Lek and the sale price: catalog_stats.lek and sale_price, integer for integer
  function lek(p){ return Math.floor(p * RATE / 100 + 0.5) * 100; }
  function salePrice(p){
    var keep = 100 - PCT, s = Math.floor(p * keep / 100);
    while(lek(s) * 100 > lek(p) * keep) s--;
    return s;
  }
  function view(w){
    if(!w.price || (w.currency || 'EUR') !== 'EUR' || !on()) return w;
    var v = {}, k;
    for(k in w) if(Object.prototype.hasOwnProperty.call(w, k)) v[k] = w[k];
    v.regularPrice = w.price;
    v.price = salePrice(w.price);
    if(!(w.originalPrice > w.price)) v.originalPrice = w.price;
    return v;
  }
  function pctOff(p, op){ return Math.floor((op - p) * 100 / op + 0.5); }
  function pct(w){ return w.regularPrice && w.regularPrice === w.originalPrice ? PCT : pctOff(w.price, w.originalPrice); }
  // the same attribute catalog_stats.sale_attr writes; sep is the page's thousands separator
  function attr(w, sep){
    if(!w.regularPrice) return '';
    var g = function(n){ return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, sep); };
    return ' data-iws="' + [w.price, w.regularPrice, g(lek(w.price)), g(lek(w.regularPrice)),
      w.originalPrice > w.regularPrice ? pctOff(w.regularPrice, w.originalPrice) : 0].join('|') + '"';
  }
  window.IWSale = { on: on, view: view, pct: pct, attr: attr, lek: lek };

  // The end: every price on the page goes back to the regular one.
  function restore(){
    root.classList.remove('iws');
    var bar = document.getElementById('iwsBar');
    if(bar) bar.parentNode.removeChild(bar);
    document.querySelectorAll('.pdp-sale').forEach(function(n){ n.parentNode.removeChild(n); });
    document.querySelectorAll('[data-iws]').forEach(function(el){
      var d = el.getAttribute('data-iws').split('|');
      el.removeAttribute('data-iws');
      var walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), n;
      while((n = walk.nextNode())) n.nodeValue = n.nodeValue.replace('\u20ac' + d[0], '\u20ac' + d[1]).replace(d[2], d[3]);
      if(el.classList.contains('watch-price-pg')){
        // the order message on the product page quotes the price
        document.querySelectorAll('a[href*="api.whatsapp.com"]').forEach(function(a){
          var h = a.getAttribute('href');
          var r = h.replace('%E2%82%AC' + d[0], '%E2%82%AC' + d[1])
                   .replace(encodeURIComponent(d[2]) + '%20L', encodeURIComponent(d[3]) + '%20L');
          if(r !== h) a.setAttribute('href', r);
        });
      }
      var box = el.closest('.watch-card,.hero-watch,.rel-card,.call-bar') || el.closest('#watch-content');
      if(!box) return;
      box.querySelectorAll('.sale-badge').forEach(function(b){
        if(d[4] === '0') b.parentNode.removeChild(b);
        else b.textContent = b.textContent.replace(/\d+/, d[4]);
      });
      if(d[4] === '0') box.querySelectorAll('.was-price-line,.was-price-pg,.hw-was').forEach(function(s){ s.parentNode.removeChild(s); });
    });
  }

  function ready(fn){
    if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fn); else fn();
  }
  if(!on()){ ready(restore); return; }

  root.classList.add('iws');
  var css = document.createElement('style');
  css.textContent =
    'html.iws{--iws-top:0px;--iws-h:44px}' +
    'html.iws body{padding-top:calc(var(--iws-h) + var(--iws-top))}' +
    // Meta's and TikTok's browsers float a bar over the top of the page: this bar is now the first
    // thing under it, so it takes the 44px shared.css gave the header.
    'html.iws.in-app-overlay{--iws-top:44px}' +
    'html.iws.in-app .site-header-wrap{padding-top:0}' +
    // one band above the header, not two: the brown notice comes back when the sale is over
    'html.iws .urgent-banner{display:none}' +
    '#iwsBar{position:absolute;top:0;left:0;right:0;z-index:40;height:calc(var(--iws-h) + var(--iws-top));padding:var(--iws-top) 1rem 0;box-sizing:border-box;' +
      'display:flex;align-items:center;justify-content:center;gap:1.1rem;background:#a3121c;color:#fff;text-decoration:none;' +
      'font:500 .92rem/1.2 Inter,system-ui,sans-serif;white-space:nowrap;overflow:hidden}' +
    '#iwsBar b{font-weight:700}' +
    '#iwsBar .iws-txt{display:flex;align-items:baseline;gap:.7rem}' +
    '#iwsBar .iws-clock{display:flex;align-items:center;gap:.5rem;font-variant-numeric:tabular-nums}' +
    '#iwsBar .iws-u{display:inline-flex;align-items:baseline;gap:.12rem;background:#fff;color:#a3121c;border-radius:.35rem;padding:.24rem .45rem;font-weight:700}' +
    '#iwsBar .iws-u i{font-style:normal;font-weight:600;font-size:.74em;color:#5a1a1f}' +
    '#iwsBar .iws-units{display:flex;gap:.25rem}' +
    '#iwsBar .iws-go{text-decoration:underline;text-underline-offset:.2em}' +
    '#iwsBar:focus-visible{outline:3px solid #fff;outline-offset:-5px}' +
    '@media(max-width:1023px){#iwsBar .iws-go{display:none}}' +
    '@media(max-width:767px){html.iws{--iws-h:56px}' +
      '#iwsBar{justify-content:space-between;gap:.6rem;font-size:.86rem;padding-left:.85rem;padding-right:.85rem}' +
      '#iwsBar .iws-txt{flex-direction:column;gap:.1rem;min-width:0}' +
      '#iwsBar .iws-txt b{font-size:.98rem}#iwsBar .iws-txt span{font-size:.75rem;white-space:normal}' +
      '#iwsBar .iws-ends{display:none}#iwsBar .iws-units{gap:.18rem}' +
      '#iwsBar .iws-u{flex-direction:column;align-items:center;gap:0;min-width:1.95rem;box-sizing:border-box;padding:.2rem .2rem .16rem;line-height:1.1}' +
      '#iwsBar .iws-u i{font-size:.62rem}}' +
    '@media(max-width:374px){#iwsBar{padding-left:.7rem;padding-right:.7rem}#iwsBar .iws-txt b{font-size:.88rem}#iwsBar .iws-u:last-child{display:none}}' +
    '.was-price-line::after{content:var(--iws-left,"");display:inline-block;width:100%;text-decoration:none;color:#a3121c;font-weight:600;margin-top:.1rem}' +
    '.sold-card .was-price-line::after{content:none}' +
    // RED IS CHRISTMAS ONLY (the owner, 2026-12-24). It is written here and nowhere else, so it goes
    // with the sale. A watch that was already reduced before it (data-iws does not end in |0) keeps
    // the shop's navy ribbon, like any other discount.
    'html.iws .pdp-sale{background:#a3121c}html.iws .pdp-sale-clock{color:#fff}' +
    'html.iws .watch-card:not(.sold-card):has(.watch-price[data-iws$="|0"]) .sale-badge,' +
    'html.iws #watch-content:not(.stock-oos):has(.watch-price-pg[data-iws$="|0"]) .sale-badge{background:#b3121d;color:#fff}' +
    '@media print{html.iws body{padding-top:0}#iwsBar{display:none}}';
  (document.head || root).appendChild(css);

  var clocks = [], units = [], timer = 0;
  function two(n){ return (n < 10 ? '0' : '') + n; }
  function tick(){
    var s = Math.floor((end - Date.now()) / 1000);
    if(s <= 0){ clearInterval(timer); restore(); return; }
    var d = Math.floor(s / 86400), h = Math.floor(s / 3600) % 24, m = Math.floor(s / 60) % 60;
    var v = [d, two(h), two(m), two(s % 60)], i;
    var line = (d ? T.left : T.last).replace('{d}', d).replace('{h}', h).replace('{m}', m);
    if(tick.line !== line){ tick.line = line; root.style.setProperty('--iws-left', '"' + line + '"'); }
    for(i = 0; i < units.length; i++) units[i].textContent = v[i];
    for(i = 0; i < clocks.length; i++) clocks[i].textContent = T.ends + ' ' + v[0] + (lang === 'sq' ? ' ' : '') + T.u[0] + ' ' + v.slice(1).join(':');
  }
  tick();

  function el(tag, cls, text){
    var n = document.createElement(tag);
    if(cls) n.className = cls;
    if(text) n.textContent = text;
    return n;
  }
  ready(function(){
    if(!on()) return;
    // a phone whose date is weeks wrong would count nonsense: the offer stays, the clock does not show
    var sane = end - Date.now() < 9 * 864e5;
    var bar = el('a'), txt = el('span', 'iws-txt'), clock = el('span', 'iws-clock'), row = el('span', 'iws-units');
    bar.id = 'iwsBar';
    bar.href = '/' + lang + '/shop/';
    bar.setAttribute('aria-label', T.say);
    txt.appendChild(el('b', '', T.offer));
    txt.appendChild(el('span', '', T.name));
    clock.appendChild(el('span', 'iws-ends', T.ends));
    T.u.forEach(function(u){
      var box = el('span', 'iws-u'), num = el('span');
      box.appendChild(num);
      box.appendChild(el('i', '', u));
      row.appendChild(box);
      units.push(num);
    });
    clock.appendChild(row);
    bar.appendChild(txt);
    if(sane) bar.appendChild(clock); else root.style.removeProperty('--iws-left');
    bar.appendChild(el('span', 'iws-go', T.go));
    document.body.insertBefore(bar, document.body.firstChild);
    if(!sane){ clearInterval(timer); return; }
    clocks = Array.prototype.slice.call(document.querySelectorAll('[data-iws-clock]'));
    tick();
  });
  timer = setInterval(tick, 1000);
  // a page brought back from the browser's memory after midnight
  window.addEventListener('pageshow', function(){ tick(); });
})();
