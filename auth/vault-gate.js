// ═══════════════════════════════════════════════════════════════
// VaultGate — decides whether this visitor may use a product, and shows a
// locked screen when not.
// ═══════════════════════════════════════════════════════════════
// UI gate only. Product pages and their data are static files, so anyone who
// knows a URL can still fetch them; real protection for sensitive data is the
// Phase 3 server path. This keeps honest users on the plan they have.
//
// OFF by default (ENFORCE=false) so merging changes nothing for anyone. To try
// it before launch: localStorage.setItem('vf-enforce','1') on a test browser.
//
//   VaultGate.decide(product, ent, ctx) -> 'allow' | 'locked' | 'login'   (pure)
//   VaultGate.allowed(product)          -> boolean, for picker/switcher tiles
//   VaultGate.check(product)            -> applies the decision on a product page
(function () {
  'use strict';

  // ON as of 2026-12-07 by owner decision: Football and NBA are open to every
  // account (free tier), Sharp Money is admin only. Rollback = set to false.
  var ENFORCE = true;

  // Mirrors FREE_PRODUCTS in functions/src/lib/entitlements.ts (the server is the source of truth).
  var FREE = ['football', 'nba'];

  function enforcing() {
    var on = ENFORCE;
    try { if (localStorage.getItem('vf-enforce') === '1') on = true; } catch (e) {}
    return on;
  }

  /**
   * ent: the Effective object from getEntitlements, or null when unknown.
   * ctx: { guest:boolean, cachedSession:boolean }
   *  - known entitlements decide directly;
   *  - a guest is a free account (football only);
   *  - a signed-in user whose lookup failed is let through (a network or
   *    deploy problem must not lock paying users out);
   *  - no session at all goes to login.
   */
  function decide(product, ent, ctx) {
    ctx = ctx || {};
    if (ent && ent.products) return ent.products.indexOf(product) !== -1 ? 'allow' : 'locked';
    if (ctx.guest) return FREE.indexOf(product) !== -1 ? 'allow' : 'locked';
    // A failed lookup never locks someone out of a free product, but it does
    // not open Sharp Money either.
    if (ctx.cachedSession) return FREE.indexOf(product) !== -1 ? 'allow' : 'locked';
    return 'login';
  }

  function context() {
    var guest = false, cached = false;
    try {
      guest = localStorage.getItem('vf-guest') === '1';
      cached = !!localStorage.getItem('vf-auth-uid');
    } catch (e) {}
    return { guest: guest, cachedSession: cached };
  }

  function current() { return window.VaultEntitlements ? window.VaultEntitlements.get() : null; }

  /** For tiles: with enforcement off everything reads as open (matches Phase 1). */
  function allowed(product) {
    var ent = current();
    if (!enforcing()) return !(ent && ent.products && ent.products.indexOf(product) === -1);
    return decide(product, ent, context()) !== 'locked';
  }

  var NAMES = { football: 'Fantasy Football', nba: 'Vault NBA', sharp: 'Sharp Money' };

  function lockScreen(product) {
    if (document.getElementById('vault-gate-host')) return;
    var host = document.createElement('div');
    host.id = 'vault-gate-host';
    var r = host.attachShadow({ mode: 'open' });
    r.innerHTML = '<style>' +
      ':host{all:initial}*{box-sizing:border-box}' +
      '.s{position:fixed;inset:0;z-index:2147483600;display:flex;align-items:center;justify-content:center;padding:24px;background:#0b0c0e;color:#f3f4f6;font:400 14px/1.5 Geist,system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}' +
      '.c{max-width:420px;width:100%;padding:28px;border-radius:16px;background:#131418;border:1px solid #22252b}' +
      '.k{font:500 11px/1 "Geist Mono",Menlo,monospace;letter-spacing:.08em;text-transform:uppercase;color:#6e7380;margin-bottom:12px}' +
      'h1{margin:0 0 8px;font-size:22px;line-height:1.2;font-weight:600;letter-spacing:-.01em}' +
      'p{margin:0 0 20px;color:#a2a7b1}' +
      'a{display:inline-flex;align-items:center;height:38px;padding:0 16px;border-radius:9999px;background:#f3f4f6;color:#0b0c0e;font-weight:600;text-decoration:none}' +
      'a:focus-visible{outline:2px solid #f3f4f6;outline-offset:3px}' +
      '</style><div class="s" role="dialog" aria-modal="true" aria-labelledby="t"><div class="c">' +
      '<div class="k">Not on your plan</div><h1 id="t">' + (NAMES[product] || 'This product') + ' is locked</h1>' +
      '<p>Your account does not include this product yet. You can switch to one you have.</p>' +
      '<a href="/products.html">Choose a product</a></div></div>';
    document.body.appendChild(host);
    document.documentElement.style.overflow = 'hidden';
  }

  function check(product) {
    if (!enforcing()) return Promise.resolve('allow');
    var ready = window.VaultEntitlements ? window.VaultEntitlements.load() : Promise.resolve(null);
    return ready.then(function (ent) {
      var d = decide(product, ent, context());
      if (d === 'locked') lockScreen(product);
      else if (d === 'login') location.replace('/login.html');
      return d;
    });
  }

  window.VaultGate = { decide: decide, allowed: allowed, check: check, enforcing: enforcing };
})();
