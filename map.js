// [UI-022] map.js — the Google map on the three home pages, loaded on request
// DOES:   swaps the placeholder for the Google Maps frame when [data-map-load] is
//         pressed. Until then the page makes no contact with Google.
// IN:     button[data-map-load="<embed address>"][data-map-title] inside .map-wrapper
// OUT:    one iframe in place of the placeholder, focused so a keyboard user stays put
// NOTES:  the press is the visitor's consent, and the privacy and cookie pages say so.
//         With no script the "Open in Google Maps" link beside the map still works.
(function(){
  var b = document.querySelector('[data-map-load]');
  if(!b) return;
  b.addEventListener('click', function(){
    var f = document.createElement('iframe');
    f.src = b.getAttribute('data-map-load');
    f.title = b.getAttribute('data-map-title') || '';
    f.referrerPolicy = 'no-referrer-when-downgrade';
    f.allowFullscreen = true;
    var w = b.closest('.map-wrapper');
    w.textContent = '';
    w.appendChild(f);
    f.focus();
  });
})();
