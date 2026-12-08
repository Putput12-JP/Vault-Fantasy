// ═══════════════════════════════════════════════════════════════
// VaultAdmin — hides admin-only UI from everyone but the admin account.
// ═══════════════════════════════════════════════════════════════
// Track record items are admin-only. This script is the one switch for that:
//
//   <button data-admin-only>…</button>   hidden until the admin claim loads
//   VaultAdmin.is()                      boolean (false until loaded)
//   VaultAdmin.ready                     promise -> boolean
//   VaultAdmin.requireAdmin()            full-screen "Admin only" card on a page
//
// HIDDEN, NOT SECURED: the files behind these views are still public URLs
// until the Phase 3b data move. This keeps the UI honest, nothing more.
// Fail-closed: everything marked data-admin-only is hidden by default and
// only appears once the server-granted admin claim is confirmed.
(function () {
  'use strict';

  var st = document.createElement('style');
  st.id = 'vault-admin-css';
  st.textContent = 'html:not([data-vault-admin]) [data-admin-only]{display:none!important}';
  (document.head || document.documentElement).appendChild(st);

  var _admin = false;
  var _signedIn = false;

  function loadScript(src) {
    return new Promise(function (res, rej) {
      var s = document.createElement('script');
      s.src = src; s.onload = res; s.onerror = rej;
      document.head.appendChild(s);
    });
  }

  function deps() {
    var chain = Promise.resolve();
    if (!window.VF_FIREBASE_CONFIG) chain = chain.then(function () { return loadScript('/auth/firebase-config.js'); });
    if (!window.VaultAuth) chain = chain.then(function () { return loadScript('/auth/vault-auth.js'); });
    if (!window.VaultEntitlements) chain = chain.then(function () { return loadScript('/auth/vault-entitlements.js'); });
    return chain;
  }

  var ready = deps().then(function () { return window.VaultEntitlements.load(); }).then(function (ent) {
    _signedIn = !!ent;
    _admin = !!(ent && ent.admin);
    if (_admin) document.documentElement.setAttribute('data-vault-admin', '');
    else document.documentElement.removeAttribute('data-vault-admin');
    try { document.dispatchEvent(new CustomEvent('vault-admin', { detail: { admin: _admin } })); } catch (e) {}
    return _admin;
  }, function () { return false; });

  function requireAdmin() {
    var host = document.createElement('div');
    host.id = 'vault-admin-wall';
    var r = host.attachShadow({ mode: 'open' });
    r.innerHTML = '<style>:host{all:initial}*{box-sizing:border-box}' +
      '.s{position:fixed;inset:0;z-index:2147483600;display:flex;align-items:center;justify-content:center;padding:24px;background:#0b0c0e;color:#f3f4f6;font:400 14px/1.5 Geist,system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}' +
      '.c{max-width:420px;width:100%;padding:28px;border-radius:16px;background:#131418;border:1px solid #22252b}' +
      '.k{font:500 11px/1 "Geist Mono",Menlo,monospace;letter-spacing:.08em;text-transform:uppercase;color:#6e7380;margin-bottom:12px}' +
      'h1{margin:0 0 8px;font-size:22px;line-height:1.2;font-weight:600;letter-spacing:-.01em}p{margin:0 0 20px;color:#a2a7b1}' +
      'a{display:inline-flex;align-items:center;height:38px;padding:0 16px;border-radius:9999px;background:#f3f4f6;color:#0b0c0e;font-weight:600;text-decoration:none}' +
      'a:focus-visible{outline:2px solid #f3f4f6;outline-offset:3px}</style>' +
      '<div class="s" role="dialog" aria-modal="true" aria-labelledby="t"><div class="c"><div class="k">Admin only</div>' +
      '<h1 id="t">This page is not available</h1><p id="m">Checking your access.</p>' +
      '<a id="b" href="/products.html">Choose a product</a></div></div>';
    document.documentElement.appendChild(host);
    document.documentElement.style.overflow = 'hidden';
    ready.then(function (admin) {
      if (admin) { host.remove(); document.documentElement.style.overflow = ''; return; }
      r.getElementById('m').textContent = _signedIn
        ? 'This page is for Vault admins.'
        : 'Sign in with an admin account to view this page.';
      if (!_signedIn) { var b = r.getElementById('b'); b.textContent = 'Sign in'; b.href = '/login.html'; }
    });
  }

  window.VaultAdmin = { is: function () { return _admin; }, ready: ready, requireAdmin: requireAdmin };
})();
