/* Vault consent: one shared choice for analytics.
   Stored in localStorage 'vault-consent' as 'granted' or 'denied'. No value = not asked yet.
   Analytics must not start until the value is 'granted'.
   API: VaultConsent.get() -> 'granted' | 'denied' | null
        VaultConsent.set('granted'|'denied')
        VaultConsent.open()            re-opens the banner (footer / Settings link)
        VaultConsent.whenGranted(fn)   runs fn now if granted, or later if the user accepts */
(function () {
  var KEY = 'vault-consent';
  var subs = [];
  function get() { try { var v = localStorage.getItem(KEY); return v === 'granted' || v === 'denied' ? v : null; } catch (e) { return null; } }
  function set(v) {
    try { localStorage.setItem(KEY, v); } catch (e) {}
    if (v === 'denied') { window['ga-disable-G-E2XHWWQDEQ'] = true; window.vfTrack = function () {}; }
    if (v === 'granted') { window['ga-disable-G-E2XHWWQDEQ'] = false; var s = subs.splice(0); s.forEach(function (f) { try { f(); } catch (e) {} }); }
    close();
  }
  function whenGranted(fn) { if (get() === 'granted') { try { fn(); } catch (e) {} } else subs.push(fn); }

  var CSS = '#vc-bar{position:fixed;left:12px;right:12px;bottom:12px;z-index:2147483000;max-width:560px;margin:0 auto;' +
    'background:#101826;color:#e8edf5;border:1px solid #2a3850;border-radius:14px;padding:14px 16px;' +
    'font:13px/1.5 Archivo,system-ui,sans-serif;box-shadow:0 12px 40px rgba(0,0,0,.45);' +
    'transform:translateY(0);transition:transform var(--dur-release,.5s) var(--ease-spring,cubic-bezier(.34,1.56,.64,1)),opacity .15s ease}' +
    '#vc-bar[hidden]{display:none}#vc-bar p{margin:0 0 10px;color:#c5cfdd}#vc-bar a{color:#fff;text-decoration:underline}' +
    '#vc-bar .vc-row{display:flex;gap:8px;justify-content:flex-end}' +
    '#vc-bar button{font:600 13px Archivo,system-ui,sans-serif;padding:9px 16px;border-radius:10px;border:1px solid #3a4a66;' +
    'background:#1a2538;color:#fff;cursor:pointer;min-height:40px;transition:transform var(--dur-release,.5s) var(--ease-spring,cubic-bezier(.34,1.56,.64,1))}' +
    '#vc-bar button:active{transform:scale(.94);transition:transform 80ms ease-out}' +
    '@media (prefers-reduced-motion:reduce){#vc-bar,#vc-bar button{transition:none}}';

  if (get() === 'denied') window['ga-disable-G-E2XHWWQDEQ'] = true;
  var bar;
  function build() {
    if (bar) return bar;
    var st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    bar = document.createElement('div');
    bar.id = 'vc-bar'; bar.hidden = true;
    bar.setAttribute('role', 'dialog'); bar.setAttribute('aria-label', 'Analytics choice');
    bar.innerHTML = '<p>Vault can use Google Analytics to count visits and see which features get used. ' +
      'It is off unless you say yes. <a href="/privacy.html#analytics">Details</a></p>' +
      '<div class="vc-row"><button type="button" data-vc="denied">No thanks</button>' +
      '<button type="button" data-vc="granted">Allow analytics</button></div>';
    bar.addEventListener('click', function (e) {
      var b = e.target.closest && e.target.closest('button[data-vc]');
      if (b) set(b.getAttribute('data-vc'));
    });
    document.body.appendChild(bar);
    return bar;
  }
  function open() { build().hidden = false; var b = bar.querySelector('button'); if (b) try { b.focus({ preventScroll: true }); } catch (e) {} }
  function close() { if (bar) bar.hidden = true; }

  window.VaultConsent = { get: get, set: set, open: open, close: close, whenGranted: whenGranted };

  function init() { if (get() === null) open(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
