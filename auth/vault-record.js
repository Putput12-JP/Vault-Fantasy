// VaultRecord.get(name) -> Promise<data>
// Reads a private track-record dataset through the admin-only getRecord function.
// Rejects for anyone who is not the admin; callers decide what to show then.
(function () {
  'use strict';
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
  window.VaultRecord = {
    get: function (name) {
      return deps().then(function () { return window.VaultEntitlements.load(); }).then(function (ent) {
        if (!ent || !ent.realAdmin && !ent.admin) throw new Error('admin only');
        return window.VaultEntitlements.call('getRecord', { name: name });
      }).then(function (r) { return r.data; });
    }
  };
})();
