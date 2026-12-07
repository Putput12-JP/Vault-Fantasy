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
      }).then(function (r) { _cur = r.data; return _cur; });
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
    // Admin tools: call a Cloud Function by name (e.g. 'setEntitlements').
    call: function (name, data) {
      return fns().then(function (f) { return f.httpsCallable(name)(data || {}); })
        .then(function (r) { return r.data; });
    }
  };
})();
