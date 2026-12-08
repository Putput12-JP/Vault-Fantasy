// ═══════════════════════════════════════════════════════════════
// VaultEntitlements — client view of who can use what.
// ═══════════════════════════════════════════════════════════════
// UI hint only. The real gate is the server (Cloud Functions + Firestore
// rules); never trust this object to protect data.
//
//   await VaultEntitlements.load()   -> { tier, admin, products[], trackRecord }
//   VaultEntitlements.can('nba')     -> boolean (after load; false before)
//   VaultEntitlements.get()          -> last loaded value or null
//
// Requires auth/firebase-config.js and auth/vault-auth.js on the page.
// For the owner account, load() first calls claimAdmin() once and refreshes
// the ID token so the admin claim shows up.
(function () {
  'use strict';

  var SDK = 'https://www.gstatic.com/firebasejs/10.14.1/firebase-functions-compat.js';
  var REGION = 'us-central1';
  var PRODUCTS = ['football', 'nba', 'sharp'];
  var _cur = null;
  var _p = null;

  function waitFor(test, ms) {
    return new Promise(function (res, rej) {
      var t0 = Date.now();
      (function tick() {
        if (test()) return res();
        if (Date.now() - t0 > ms) return rej(new Error('timeout'));
        setTimeout(tick, 50);
      })();
    });
  }

  function fns() {
    if (!(window.firebase && window.firebase.functions)) {
      var s = document.createElement('script');
      s.src = SDK;
      document.head.appendChild(s);
    }
    return waitFor(function () { return !!(window.firebase && window.firebase.functions); }, 10000)
      .then(function () { return window.firebase.app().functions(REGION); });
  }

  // ── "View as": the owner previews what a Free or All-products account sees.
  // UI only and only for the verified admin. It never touches the server, so the
  // real admin claim and every callable still run as the owner. Off on admin.html
  // so the owner can always get back.
  var VIEWAS_KEY = 'vf-view-as';
  var VIEWAS = { free: ['football', 'nba'], all: ['football', 'nba', 'sharp'] };
  function viewAs() {
    try {
      var q = /[?&]viewas=(free|all|off)\b/.exec(location.search);
      if (q) { if (q[1] === 'off') localStorage.removeItem(VIEWAS_KEY); else localStorage.setItem(VIEWAS_KEY, q[1]); }
      var v = localStorage.getItem(VIEWAS_KEY);
      return VIEWAS[v] ? v : null;
    } catch (e) { return null; }
  }
  function applyViewAs(ent) {
    if (!ent || !ent.admin || /\/admin\.html$/.test(location.pathname)) return ent;
    var v = viewAs();
    if (!v) return ent;
    showViewAsBanner(v);
    return { tier: v, admin: false, products: VIEWAS[v].slice(), trackRecord: false, viewAs: v, realAdmin: true };
  }
  function showViewAsBanner(v) {
    if (document.getElementById('vault-viewas')) return;
    var go = function () {
      if (document.getElementById('vault-viewas')) return;
      var h = document.createElement('div'); h.id = 'vault-viewas';
      var r = h.attachShadow({ mode: 'open' });
      r.innerHTML = '<style>:host{all:initial}.b{position:fixed;z-index:2147483500;right:12px;bottom:12px;display:flex;align-items:center;gap:10px;padding:8px 8px 8px 14px;border-radius:9999px;background:#f3f4f6;color:#0b0c0e;font:600 12px/1 Geist,system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.4)}button{all:unset;cursor:pointer;padding:7px 12px;border-radius:9999px;background:#0b0c0e;color:#f3f4f6;font:600 12px/1 Geist,system-ui,sans-serif}button:focus-visible{outline:2px solid #0b0c0e;outline-offset:2px}</style>' +
        '<div class="b" role="status"><span>Viewing as ' + (v === 'all' ? 'All products' : 'Free') + ' account</span><button type="button">Exit</button></div>';
      r.querySelector('button').addEventListener('click', function () { try { localStorage.removeItem(VIEWAS_KEY); } catch (e) {} location.reload(); });
      document.body.appendChild(h);
    };
    if (document.body) go(); else document.addEventListener('DOMContentLoaded', go);
  }

  function load(force) {
    if (_p && !force) return _p;
    _p = window.VaultAuth.ready().then(function (auth) {
      return new Promise(function (res) {
        var off = auth.onAuthStateChanged(function (u) { off(); res(u); });
      });
    }).then(function (user) {
      if (!user) { _cur = null; return null; }
      return fns().then(function (f) {
        // Owner account: ask the server for the admin claim, then refresh the token.
        var prep = user.getIdTokenResult().then(function (t) {
          if (t.claims.admin === true) return;
          return f.httpsCallable('claimAdmin')({}).then(function () {
            return user.getIdToken(true);
          }, function () { /* not the owner: expected for everyone else */ });
        });
        return prep.then(function () { return f.httpsCallable('getEntitlements')({}); });
      }).then(function (r) { _cur = applyViewAs(r.data); return _cur; });
    }).catch(function (e) {
      console.warn('[VaultEntitlements]', e && e.message);
      _p = null;
      return null;
    });
    return _p;
  }

  window.VaultEntitlements = {
    PRODUCTS: PRODUCTS,
    load: load,
    get: function () { return _cur; },
    can: function (product) {
      return !!(_cur && _cur.products && _cur.products.indexOf(product) !== -1);
    },
    isAdmin: function () { return !!(_cur && _cur.admin); },
    viewAs: function () { return _cur && _cur.viewAs ? _cur.viewAs : null; },
    // Admin tools: call a Cloud Function by name (e.g. 'setEntitlements').
    call: function (name, data) {
      return fns().then(function (f) { return f.httpsCallable(name)(data || {}); })
        .then(function (r) { return r.data; });
    }
  };
})();
