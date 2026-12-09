// ═══════════════════════════════════════════════════════════════
// Vault Fantasy: neutralise markup in names that other people control.
// ═══════════════════════════════════════════════════════════════
// Team names, display names and league names come from Sleeper, ESPN and Yahoo.
// A league mate can set their team name to an HTML payload, and many Vault views
// build their markup with template strings, so that payload would run in your
// session (and your session can queue Sleeper actions).
//
// Rather than escape at ~40 separate render sites, we clean the data once on the
// way in. Everything coming from api.sleeper.app (via fetch) and from the ESPN,
// Yahoo and Sleeper Cloud Functions (via the callable wrappers) goes through
// VaultSanitize.clean() before any code sees it.
//
// What is changed, and to what:
//   < >  ->  look-alike angle quotes, so a tag can never form
//   "    ->  curly quote, so an attribute value cannot be closed
//   `    ->  right single quote
//   \    ->  full-width backslash, so it cannot escape a JS string
//   &    ->  full-width ampersand, only when it starts an entity (&#39; &lt;)
//   '    ->  right single quote, ONLY in fields people name themselves (below),
//            because player names such as D'Andre are matched against our own data.
//
// Ordinary names (A&B Dynasty, Jacob's Team) read the same. Idempotent.
//
// Public API (window.VaultSanitize):
//   clean(value)  -> same value, strings neutralised in place (objects and arrays are mutated)
//   str(s)        -> neutralised string, strict (apostrophes too)
// ═══════════════════════════════════════════════════════════════
(function (root) {
  'use strict';

  // Fields a person types for themselves. Strict: apostrophes are replaced too.
  var NAME_KEYS = {
    display_name: 1, username: 1, team_name: 1, name: 1, description: 1, title: 1, nickname: 1,
    displayName: 1, teamName: 1, leagueName: 1, managerName: 1, location: 1, abbrev: 1,
    firstName: 1, lastName: 1, owner: 1, ownerName: 1, motto: 1, about: 1
  };

  var DANGEROUS = /[<>"`\\]|&(?:#|[A-Za-z][A-Za-z0-9]*;)/;
  var DANGEROUS_STRICT = /[<>"`'\\]|&(?:#|[A-Za-z][A-Za-z0-9]*;)/;

  function base(s) {
    return s
      .replace(/</g, '\u2039')
      .replace(/>/g, '\u203A')
      .replace(/"/g, '\u201D')
      .replace(/`/g, '\u2019')
      .replace(/\\/g, '\uFF3C')
      .replace(/&(?=#|[A-Za-z][A-Za-z0-9]*;)/g, '\uFF06');
  }
  function str(s) {
    s = String(s == null ? '' : s);
    return DANGEROUS_STRICT.test(s) ? base(s).replace(/'/g, '\u2019') : s;
  }

  var MAX_DEPTH = 14;
  function walk(v, strict, depth) {
    if (typeof v === 'string') {
      if (strict) return DANGEROUS_STRICT.test(v) ? base(v).replace(/'/g, '\u2019') : v;
      return DANGEROUS.test(v) ? base(v) : v;
    }
    if (!v || typeof v !== 'object' || depth > MAX_DEPTH) return v;
    if (Array.isArray(v)) {
      for (var i = 0; i < v.length; i++) {
        var x = v[i];
        if (typeof x === 'string') v[i] = walk(x, strict, depth + 1);
        else if (x && typeof x === 'object') walk(x, strict, depth + 1);
      }
      return v;
    }
    for (var k in v) {
      if (!Object.prototype.hasOwnProperty.call(v, k)) continue;
      var val = v[k];
      if (typeof val === 'string') v[k] = walk(val, !!NAME_KEYS[k], depth + 1);
      else if (val && typeof val === 'object') walk(val, !!NAME_KEYS[k] && Array.isArray(val), depth + 1);
    }
    return v;
  }
  function clean(v) { return walk(v, false, 0); }

  // ── fetch: clean JSON from the fantasy platforms ───────────────
  var HOSTS = /^(?:api\.sleeper\.app|sleeper\.app|sleeper\.com|[a-z0-9.-]*\.fantasy\.espn\.com|fantasy\.espn\.com|site\.api\.espn\.com)$/i;
  var SKIP_PATH = /\/players(?:\/|$)/i; // the full player table is our own static data and very large

  function urlOf(input) {
    try { return new URL(typeof input === 'string' ? input : (input && input.url) || '', root.location && root.location.href); }
    catch (e) { return null; }
  }

  if (root.fetch && !root.fetch.__vaultSanitized) {
    var _fetch = root.fetch;
    var wrapped = function (input, init) {
      var p = _fetch.apply(this, arguments);
      var u = urlOf(input);
      if (!u || !HOSTS.test(u.hostname) || SKIP_PATH.test(u.pathname)) return p;
      return p.then(function (res) {
        try {
          var j = res.json;
          res.json = function () { return j.call(res).then(clean); };
        } catch (e) { /* frozen response: leave it */ }
        return res;
      });
    };
    wrapped.__vaultSanitized = true;
    root.fetch = wrapped;
  }

  root.VaultSanitize = { clean: clean, str: str };
})(typeof window !== 'undefined' ? window : globalThis);
