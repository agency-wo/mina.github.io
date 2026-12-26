// [SEC-004] pixel.js — the cookie bar, and the Meta Pixel that loads only behind it
// DOES:   asks once for the Meta (Facebook) pixel, loads fbevents.js ONLY after Accept,
//         fires PageView + a product ViewContent when product metas exist, buffers
//         [data-fb-contact] clicks made before the pixel loads so the delayed load
//         loses nothing, and lets the visitor change the choice on any page.
// IN:     localStorage choice; product metas; [data-fb-contact] clicks; clicks on any
//         [data-cookie-settings] control
// OUT:    fbq events after consent; the bar; a "Cookie settings" control beside the
//         cookie policy link in the footer of every page
// NOTES:  consent law (124/2024, Art. 8) wants the question in plain words and taking
//         it back as easy as giving it. So the bar names Facebook, and declining later
//         stops the pixel and deletes its two cookies. A "yes" given to the earlier
//         bars is asked again, because they never named Facebook; a "no" still counts.
//         A denial empties the click queue: nothing buffered ever leaves the browser.
//         The legal pages describe this file: change one and change the other.

(function(){
  var KEY = 'iglisi_consent_2', YEAR = 365 * 24 * 3600 * 1000;

  /* ── i18n ──────────────────────────────────────────────────────────────── */
  var path = window.location.pathname;
  var lang = path.indexOf('/it/') > -1 ? 'it' : path.indexOf('/sq/') > -1 ? 'sq' : 'en';
  var copy = {
    en: {
      msg:     'May we use Facebook cookies to measure our ads? You can change this at any time.',
      policy:  'Cookie policy',
      accept:  'Accept',
      decline: 'Decline',
      change:  'Cookie settings'
    },
    it: {
      msg:     'Possiamo usare i cookie di Facebook per misurare gli annunci? Puoi cambiare idea sempre.',
      policy:  'Cookie policy',
      accept:  'Accetta',
      decline: 'Rifiuta',
      change:  'Impostazioni cookie'
    },
    sq: {
      msg:     'A pranoni cookie-t e Facebook-ut për të matur reklamat tona? Mund ta ndryshoni kurdo.',
      policy:  'Politika e cookie-ve',
      accept:  'Prano',
      decline: 'Refuzo',
      change:  'Cilësimet e cookie-ve'
    }
  }[lang];

  var policyUrl = '/' + lang + '/legal/cookies.html';

  /* ── Pixel loader ──────────────────────────────────────────────────────── */
  // [SEC-004.a] loadPixel — the one place the Facebook script enters the page
  // DOES:   injects fbevents.js once (guarded by _fbPixelLoaded), sets LDU data
  //         processing, fires PageView, ViewContent when product context exists,
  //         then flushes every queued Contact event.
  function loadPixel(){
    if(_denied || window._fbPixelLoaded) return;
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

  /* ── The stored choice ─────────────────────────────────────────────────── */
  // [SEC-004.c] readChoice — 'granted', 'denied' or null (ask)
  // DOES:   returns a choice made on this bar in the last 12 months, else a refusal
  //         given to one of the two earlier bars, else null. Unreadable storage = ask.
  function readChoice(){
    try{
      var d = JSON.parse(localStorage.getItem(KEY) || 'null');
      if(d && (d.c === 'granted' || d.c === 'denied') && Date.now() - d.t < YEAR) return d.c;
      if(localStorage.getItem('iglisi_cookie_consent') === 'denied') return 'denied';
      var old = JSON.parse(localStorage.getItem('iglisi_consent') || 'null');
      if(old && old.analytics === false) return 'denied';
    }catch(e){}
    return null;
  }

  // [SEC-004.d] choose — store the decision, act on it, take the bar away
  // DOES:   a grant loads the pixel at once (the visitor just interacted, so TTI has
  //         passed). A denial empties the queue, tells a loaded pixel to stop and
  //         deletes its two cookies from every domain level they can sit on.
  function choose(c){
    try{
      localStorage.setItem(KEY, JSON.stringify({ c: c, t: Date.now() }));
      localStorage.removeItem('iglisi_cookie_consent');
      localStorage.removeItem('iglisi_consent');
    }catch(e){}
    _denied = c === 'denied';
    if(_denied){
      _queue.length = 0;
      if(window.fbq) fbq('consent', 'revoke');
      var host = location.hostname.split('.');
      ['_fbp','_fbc'].forEach(function(n){
        var gone = n + '=; Max-Age=0; path=/';
        document.cookie = gone;
        for(var i = 0; i < host.length - 1; i++) document.cookie = gone + '; domain=.' + host.slice(i).join('.');
      });
    } else {
      if(window._fbPixelLoaded && window.fbq) fbq('consent', 'grant');
      loadPixel();
    }
    hideBar();
  }

  /* ── The bar ───────────────────────────────────────────────────────────── */
  // [SEC-004.e] showBar — build the bar; focusIt when the visitor asked for it
  function showBar(focusIt){
    if(document.getElementById('iglisi-consent')) return;
    var bar = document.createElement('div');
    bar.id = 'iglisi-consent';
    bar.setAttribute('role','region');
    bar.setAttribute('aria-label', copy.change);
    bar.innerHTML =
      '<p style="margin:0 0 .6rem;font-size:.82rem;line-height:1.55;color:rgba(255,255,255,.88)">' +
        copy.msg + ' <a href="' + policyUrl + '" style="color:#b4945c;text-decoration:underline;text-underline-offset:2px">' + copy.policy + '</a>.' +
      '</p>' +
      '<div style="display:flex;gap:.6rem;flex-wrap:wrap">' +
        '<button type="button" id="iglisi-accept" style="flex:1 1 auto;min-width:80px;background:linear-gradient(145deg,#b4945c,#8c6d3f);color:#fff;border:none;padding:.5rem 1.1rem;border-radius:6px;font-size:.82rem;font-weight:700;cursor:pointer">' + copy.accept + '</button>' +
        '<button type="button" id="iglisi-decline" style="flex:1 1 auto;min-width:80px;background:transparent;color:rgba(255,255,255,.6);border:1px solid rgba(255,255,255,.2);padding:.5rem 1.1rem;border-radius:6px;font-size:.82rem;font-weight:700;cursor:pointer">' + copy.decline + '</button>' +
      '</div>';

    Object.assign(bar.style, {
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
    if(!document.getElementById('iglisi-consent-css')){
      var style = document.createElement('style');
      style.id = 'iglisi-consent-css';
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
    }

    document.body.appendChild(bar);
    var yes = document.getElementById('iglisi-accept'), no = document.getElementById('iglisi-decline');
    yes.addEventListener('click', function(){ choose('granted'); });
    no.addEventListener('click',  function(){ choose('denied'); });
    if(focusIt) yes.focus();
  }

  function hideBar(){
    var bar = document.getElementById('iglisi-consent');
    if(!bar) return;
    bar.id = '';
    bar.style.transition = 'transform .3s ease, opacity .3s ease';
    bar.style.transform  = 'translateY(100%)';
    bar.style.opacity    = '0';
    setTimeout(function(){ if(bar.parentNode) bar.parentNode.removeChild(bar); }, 320);
  }

  // [SEC-004.f] addSettings — the way back to the choice, on every page
  // DOES:   puts a "Cookie settings" button beside the footer's cookie policy link, in
  //         that link's own look. Built here so no page can ship without it.
  function addSettings(){
    var a = document.querySelector('footer a[href$="/legal/cookies.html"]');
    if(!a || a.parentNode.querySelector('[data-cookie-settings]')) return;
    var b = document.createElement('button');
    b.type = 'button';
    b.setAttribute('data-cookie-settings', '');
    b.className = a.className;
    b.style.cssText = 'background:none;border:0;padding:0;font:inherit;cursor:pointer;text-decoration:underline;color:inherit';
    b.textContent = copy.change;
    a.insertAdjacentElement('afterend', b);
  }
  document.addEventListener('click', function(e){
    if(e.target.closest && e.target.closest('[data-cookie-settings]')) showBar(true);
  });

  /* ── Start ─────────────────────────────────────────────────────────────── */
  var stored = readChoice();
  _denied = stored === 'denied';
  function start(){ addSettings(); if(!stored) showBar(false); }
  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
  if(stored === 'granted'){
    /* Hard 5-second delay for returning visitors.
       requestIdleCallback fired at ~3-4s on throttled mobile, still inside
       the TBT measurement window. A fixed 5s setTimeout guarantees the
       138KB of Facebook scripts load and run AFTER TTI on any device.
       On real (fast) phones this is imperceptible for conversion tracking.
       New visitors who click Accept (above) still fire immediately. */
    setTimeout(loadPixel, 5000);
  }
})();
