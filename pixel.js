// [SEC-004] pixel.js — consent-gated Meta Pixel loader (consent map in the note below)
// DOES:   loads fbevents.js ONLY after analytics consent (its own storage key or
//         cookie.js's), fires PageView + a product ViewContent when product metas
//         exist, and buffers [data-fb-contact] clicks made before the pixel loads
//         so the delayed load loses nothing.
// IN:     localStorage consent keys; product metas; [data-fb-contact] click targets
// OUT:    fbq events after consent; builds its own banner ONLY when cookie.js's
//         #cookie-banner is absent from the page
// NOTES:  a denial empties the click queue — nothing buffered ever leaves the
//         browser; returning granted visitors load the pixel on a fixed 5s delay
//         (perf rationale inline).
/* ── Cookie Consent + Meta Pixel ──────────────────────────────────────────
   Consent is required before the pixel fires.
   Preference is stored in localStorage under 'iglisi_cookie_consent':
     'granted'  → pixel fires, banner never shown again
     'denied'   → pixel suppressed, banner never shown again
     (absent)   → show banner, pixel does NOT fire until user accepts
   ──────────────────────────────────────────────────────────────────────── */

(function(){
  var STORAGE_KEY = 'iglisi_cookie_consent';

  /* ── i18n ──────────────────────────────────────────────────────────────── */
  var path = window.location.pathname;
  var lang = path.indexOf('/it/') > -1 ? 'it' : path.indexOf('/sq/') > -1 ? 'sq' : 'en';
  var copy = {
    en: {
      msg:     'We use cookies to improve your experience and measure how people use our site.',
      policy:  'Cookie policy',
      accept:  'Accept',
      decline: 'Decline'
    },
    it: {
      msg:     'Usiamo i cookie per migliorare la tua esperienza e misurare l\'utilizzo del sito.',
      policy:  'Cookie policy',
      accept:  'Accetta',
      decline: 'Rifiuta'
    },
    sq: {
      msg:     'Përdorim cookie për të përmirësuar eksperiencën tuaj dhe për të matur trafikun e faqes.',
      policy:  'Politika e cookies',
      accept:  'Prano',
      decline: 'Refuzo'
    }
  }[lang];

  var policyUrl = '/' + lang + '/legal/cookies.html';

  /* ── Pixel loader ──────────────────────────────────────────────────────── */
  // [SEC-004.a] loadPixel — the one place the Facebook script enters the page
  // DOES:   injects fbevents.js once (guarded by _fbPixelLoaded), sets LDU data
  //         processing, fires PageView, ViewContent when product context exists,
  //         then flushes every queued Contact event.
  function loadPixel(){
    if(window._fbPixelLoaded) return;
    window._fbPixelLoaded = true;
    !function(f,b,e,v,n,t,s){
      if(f.fbq)return;n=f.fbq=function(){n.callMethod?
      n.callMethod.apply(n,arguments):n.queue.push(arguments)};
      if(!f._fbq)f._fbq=n;n.push=n;n.loaded=!0;n.version='2.0';
      n.queue=[];t=b.createElement(e);t.async=!0;
      t.src=v;s=b.getElementsByTagName(e)[0];
      s.parentNode.insertBefore(t,s)
    }(window,document,'script','https://connect.facebook.net/en_US/fbevents.js');
    fbq('dataProcessingOptions', ['LDU'], 0, 0);
    fbq('init','818615647986085');
    fbq('track','PageView');
    /* ViewContent with a real product id is what a catalogue and any retargeting
       need. A bare Contact can never drive either. */
    if(_ctx) fbq('track','ViewContent', _ctx);
    for(var i=0;i<_queue.length;i++) fbq('track', _queue[i][0], _queue[i][1]);
    _queue.length = 0;
  }

  /* Product context, read from metas that every product page already carries. */
  var _ctx = null, _queue = [], _denied = false;
  (function(){
    var m = document.querySelector('meta[property="product:price:amount"]');
    if(!m) return;
    var s = (location.pathname.match(/\/shop\/([^\/]+)\.html$/) || [])[1];
    if(!s || s === 'index' || s === 'delivery' || s === 'watch') return;
    var v = parseFloat(m.getAttribute('content'));
    if(!(v > 0)) return;
    var c = document.querySelector('meta[property="product:price:currency"]');
    var h = document.querySelector('h1.watch-title-pg');
    _ctx = { content_ids:[s], content_type:'product',
             content_name: h ? h.textContent.trim() : s,
             value: v, currency: (c && c.getAttribute('content')) || 'EUR' };
  })();

  // [SEC-004.b] fire — track now, or queue until the pixel exists
  // DOES:   drops the event entirely under an explicit denial; otherwise sends it
  //         live or parks it in the in-memory queue that loadPixel() flushes.
  function fire(name, params){
    if(_denied) return;
    if(window._fbPixelLoaded && window.fbq) fbq('track', name, params);
    else _queue.push([name, params]);
  }

  /* Registered at parse time, not inside loadPixel(). Returning visitors load the
     pixel on a 5 second timer, so every click in the first five seconds used to be
     lost, and the buy button is above the fold. Nothing leaves the browser before
     consent: the queue is an in-memory array, discarded on unload, and loadPixel()
     only ever runs on a granted consent. */
  document.addEventListener('click', function(e){
    var el = e.target.closest && e.target.closest('[data-fb-contact]');
    if(!el) return;
    var src = el.getAttribute('data-fb-contact');
    var p = {}; for(var k in _ctx) p[k] = _ctx[k];
    p.source = (src && src !== '1') ? src : 'other';
    fire('Contact', p);
  });

  /* ── Check stored preference ───────────────────────────────────────────── */
  var stored = localStorage.getItem(STORAGE_KEY);
  if(stored === 'granted'){
    /* Hard 5-second delay for returning visitors.
       requestIdleCallback fired at ~3-4s on throttled mobile, still inside
       the TBT measurement window. A fixed 5s setTimeout guarantees the
       138KB of Facebook scripts load and run AFTER TTI on any device.
       On real (fast) phones this is imperceptible for conversion tracking.
       New visitors who click Accept (below) still fire immediately. */
    setTimeout(loadPixel, 5000);
    return;
  }
  if(stored === 'denied'){ _denied = true; _queue.length = 0; return; }

  /* Also honour consent recorded by cookie.js (key: 'iglisi_consent') */
  var ck; try{ ck = JSON.parse(localStorage.getItem('iglisi_consent')); }catch(e){}
  if(ck && ck.analytics === true){ setTimeout(loadPixel, 5000); return; }
  if(ck && ck.analytics === false){ _denied = true; _queue.length = 0; return; }

  /* If cookie.js is managing consent on this page (#cookie-banner present),
     skip building our own banner — wait for cookie.js to fire the event. */
  if(document.getElementById('cookie-banner')){
    document.addEventListener('iglisi:consent', function(e){
      if(e.detail && e.detail.analytics === true) loadPixel();
    }, { once: true });
    return;
  }

  /* ── Build banner ──────────────────────────────────────────────────────── */
  var banner = document.createElement('div');
  banner.id = 'iglisi-consent';
  banner.setAttribute('role','dialog');
  banner.setAttribute('aria-label','Cookie consent');
  banner.innerHTML =
    '<p style="margin:0 0 .6rem;font-size:.82rem;line-height:1.55;color:rgba(255,255,255,.88)">' +
      copy.msg + ' <a href="' + policyUrl + '" style="color:#b4945c;text-underline-offset:2px">' + copy.policy + '</a>.' +
    '</p>' +
    '<div style="display:flex;gap:.6rem;flex-wrap:wrap">' +
      '<button id="iglisi-accept" style="flex:1 1 auto;min-width:80px;background:linear-gradient(145deg,#b4945c,#8c6d3f);color:#fff;border:none;padding:.5rem 1.1rem;border-radius:6px;font-size:.82rem;font-weight:700;cursor:pointer">' + copy.accept + '</button>' +
      '<button id="iglisi-decline" style="flex:1 1 auto;min-width:80px;background:transparent;color:rgba(255,255,255,.6);border:1px solid rgba(255,255,255,.2);padding:.5rem 1.1rem;border-radius:6px;font-size:.82rem;cursor:pointer">' + copy.decline + '</button>' +
    '</div>';

  Object.assign(banner.style, {
    position:       'fixed',
    bottom:         '0',
    left:           '0',
    right:          '0',
    background:     '#06153b',
    borderTop:      '1px solid rgba(180,148,92,.3)',
    padding:        '.9rem 1.2rem',
    zIndex:         '99998',
    boxShadow:      '0 -4px 20px rgba(0,0,0,.35)',
    maxWidth:       '100%',
    boxSizing:      'border-box'
  });

  /* Offset the call bar on mobile (call bar sits at bottom on small screens) */
  var style = document.createElement('style');
  style.textContent =
    /* Phones (2026-12-02): one compact row, 118 -> about 60 px of a 664 px first screen; Accept and
       Decline the same size and both readable; over the call bar while it is open. */
    '@media(max-width:768px){#iglisi-consent{display:flex;align-items:center;gap:.6rem;'+
      'padding:.5rem .75rem calc(.5rem + env(safe-area-inset-bottom,0px))!important}' +
    '#iglisi-consent p{flex:1 1 auto;margin:0!important;font-size:.72rem!important;line-height:1.35!important}' +
    '#iglisi-consent>div{flex:none;gap:.4rem!important;flex-wrap:nowrap!important}' +
    '#iglisi-consent button{flex:none!important;min-width:4.4rem!important;min-height:40px;'+
      'padding:.4rem .6rem!important;font-size:.78rem!important;font-weight:700!important}}' +
    '#iglisi-decline{color:rgba(255,255,255,.9)!important;border-color:rgba(255,255,255,.5)!important}' +
    '#iglisi-accept:hover{opacity:.88}' +
    '#iglisi-decline:hover{color:rgba(255,255,255,.85);border-color:rgba(255,255,255,.45)}';
  document.head.appendChild(style);

  // [SEC-004.c] dismiss — record the banner decision and act on it
  // DOES:   persists granted/denied, empties the queue on denial, slides the banner
  //         away, and on a grant loads the pixel immediately (no 5s delay: the
  //         visitor just interacted, TTI has passed).
  function dismiss(choice){
    localStorage.setItem(STORAGE_KEY, choice);
    if(choice === 'denied'){ _denied = true; _queue.length = 0; }
    banner.style.transition = 'transform .3s ease, opacity .3s ease';
    banner.style.transform  = 'translateY(100%)';
    banner.style.opacity    = '0';
    setTimeout(function(){ if(banner.parentNode) banner.parentNode.removeChild(banner); }, 320);
    if(choice === 'granted') loadPixel();
  }

  document.addEventListener('DOMContentLoaded', function(){
    document.body.appendChild(banner);
    document.getElementById('iglisi-accept').addEventListener('click',  function(){ dismiss('granted'); });
    document.getElementById('iglisi-decline').addEventListener('click', function(){ dismiss('denied'); });
  });

  /* If DOM already ready (script loaded late) */
  if(document.readyState !== 'loading'){
    document.body.appendChild(banner);
    document.getElementById('iglisi-accept').addEventListener('click',  function(){ dismiss('granted'); });
    document.getElementById('iglisi-decline').addEventListener('click', function(){ dismiss('denied'); });
  }

})();
