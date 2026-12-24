/* Sharp Money: the Record view is admin only (see auth/vault-admin.js).
   The page is a minified bundle with several Record tabs, so instead of patching each one this marks any
   nav/tab control whose label is exactly "Record" or "Track record" with data-admin-only; vault-admin.js hides
   those until the admin claim loads. A MutationObserver (microtask, no paint needed) catches tabs the app
   renders later. Hidden, not secured: the data behind the view is still a public file until Phase 3b. */
(function () {
  'use strict';
  var SEL = 'button,a,[role="tab"],[role="radio"],[role="option"],[role="menuitem"],[data-sv2-open-record]';
  var LABEL = /^(track |play )?record$/i;
  var queued = false;
  function mark() {
    queued = false;
    var els = document.querySelectorAll(SEL);
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (el.hasAttribute('data-admin-only')) continue;
      if (el.hasAttribute('data-sv2-open-record') || LABEL.test((el.textContent || '').trim())) el.setAttribute('data-admin-only', '');
    }
  }
  function queue() { if (!queued) { queued = true; Promise.resolve().then(mark); } }
  new MutationObserver(queue).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  queue();
})();
