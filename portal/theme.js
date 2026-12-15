// Added by portal_proxy.py to the phone's own Device Portal pages, next to theme.css.
(function () {
  'use strict';
  if (window.__relayTheme) return;
  window.__relayTheme = true;

  // "Apps manager" in the workspace list goes to the relay's own page at /, like it does there.
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href="#Apps manager"], a[href="#Apps%20manager"]');
    if (!a) return;
    e.preventDefault();
    e.stopPropagation();
    location.href = '/';
  }, true);

  // The page sizes its body from the header's height when it loads and on resize; the theme makes the
  // header shorter, so ask it to measure again once the theme is applied.
  window.addEventListener('load', function () {
    window.dispatchEvent(new Event('resize'));
  });
})();
