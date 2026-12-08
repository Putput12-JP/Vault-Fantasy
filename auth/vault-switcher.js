// ═══════════════════════════════════════════════════════════════
// VaultSwitcher — one product switcher for every Vault product.
// ═══════════════════════════════════════════════════════════════
// Drop-in: <script src="/auth/vault-switcher.js"></script> on any product page.
// Renders a small "Vault" pill that opens a menu of products. It lives in a
// Shadow DOM so no page's CSS cascade can restyle it, and it carries the NBA
// "Graphite" tokens so it looks the same everywhere. Interim placement: a
// floating pill; the design phase folds it into each product's native nav.
//
// Locked state is a UI hint from VaultEntitlements (server is the real gate).
// If entitlements are unknown (not signed in, guest, functions not deployed)
// every product shows as open, so nothing breaks before enforcement lands.
//
//   VaultSwitcher.PRODUCTS   -> [{ id, name, blurb, href }]
//   VaultSwitcher.current()  -> product id for this URL, or null
(function () {
  'use strict';

  var PRODUCTS = [
    { id: 'football', name: 'Fantasy Football', blurb: 'Draft, rankings, trades, lineups', href: '/' },
    { id: 'nba', name: 'Vault NBA', blurb: 'Projections, props, game picks', href: '/nba/projections.html' },
    { id: 'sharp', name: 'Sharp Money', blurb: 'Where the sharp money is moving', href: '/sharp-money/' }
  ];

  function current() {
    var p = location.pathname;
    if (p.indexOf('/nba/') === 0) return 'nba';
    if (p.indexOf('/sharp-money/') === 0) return 'sharp';
    if (p === '/' || p === '/index.html') return 'football';
    return null;
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  var CSS = [
    ':host{all:initial}',
    '*{box-sizing:border-box}',
    '.wrap{position:fixed;z-index:2147483000;left:12px;bottom:12px;font:500 13px/1.3 Geist,system-ui,-apple-system,"Segoe UI",sans-serif;color:#f3f4f6;-webkit-font-smoothing:antialiased}',
    '@media (max-width:900px){.wrap{left:10px;bottom:calc(76px + env(safe-area-inset-bottom,0px))}}',
    '.pill{display:flex;align-items:center;gap:8px;height:34px;padding:0 12px 0 10px;border-radius:9999px;background:#131418;border:1px solid #343841;color:#f3f4f6;cursor:pointer;font:inherit;box-shadow:0 6px 20px rgba(0,0,0,.35);transition:transform 500ms cubic-bezier(.34,1.56,.64,1),border-color .12s}',
    '.pill:hover{border-color:#6e7380}',
    '.pill:active{transform:scale(.94);transition:transform 80ms ease-out}',
    '.pill:focus-visible,.item:focus-visible{outline:2px solid #f3f4f6;outline-offset:2px}',
    '.dot{width:8px;height:8px;border-radius:50%;background:#f3f4f6}',
    '.chev{opacity:.6;font-size:10px}',
    '.menu{position:absolute;left:0;bottom:42px;width:280px;padding:6px;border-radius:16px;background:#131418;border:1px solid #343841;box-shadow:0 16px 40px rgba(0,0,0,.5);display:none}',
    '.wrap.open .menu{display:block}',
    '.hd{padding:8px 10px 6px;font:500 11px/1 "Geist Mono",Menlo,monospace;letter-spacing:.08em;text-transform:uppercase;color:#6e7380}',
    '.item{display:flex;align-items:center;gap:10px;width:100%;padding:10px;border-radius:10px;border:0;background:transparent;color:inherit;font:inherit;text-align:left;text-decoration:none;cursor:pointer}',
    '.item:hover{background:#191b20}',
    '.item[aria-current="true"]{background:#22252b}',
    '.item .t{display:block;font-weight:600}',
    '.item .b{display:block;color:#a2a7b1;font-weight:400;font-size:12px;margin-top:2px}',
    '.item .tag{margin-left:auto;font:500 10px/1 "Geist Mono",Menlo,monospace;letter-spacing:.06em;color:#a2a7b1;border:1px solid #343841;border-radius:9999px;padding:4px 7px}',
    '.item.locked{cursor:default;opacity:.55}',
    '.item.locked:hover{background:transparent}',
    '.sep{height:1px;background:#22252b;margin:6px 4px}',
    '@media (prefers-reduced-motion:reduce){.pill{transition:none}}'
  ].join('');

  function mount() {
    if (document.getElementById('vault-switcher-host')) return;
    if (location.pathname.indexOf('/products') === 0) return; // the picker is the switcher
    var host = document.createElement('div');
    host.id = 'vault-switcher-host';
    var root = host.attachShadow({ mode: 'open' });
    var cur = current();
    var curP = PRODUCTS.filter(function (p) { return p.id === cur; })[0];

    root.innerHTML = '<style>' + CSS + '</style>' +
      '<div class="wrap"><button class="pill" aria-haspopup="menu" aria-expanded="false" aria-label="Switch Vault product">' +
      '<span class="dot"></span><span class="lbl">' + esc(curP ? curP.name : 'Vault') + '</span><span class="chev">▾</span></button>' +
      '<div class="menu" role="menu" aria-label="Vault products"></div></div>';

    var wrap = root.querySelector('.wrap');
    var pill = root.querySelector('.pill');
    var menu = root.querySelector('.menu');

    function render() {
      var ent = window.VaultEntitlements && window.VaultEntitlements.get();
      var html = '<div class="hd">Vault products</div>';
      PRODUCTS.forEach(function (p) {
        var locked = window.VaultGate ? !window.VaultGate.allowed(p.id)
          : !!(ent && ent.products && ent.products.indexOf(p.id) === -1);
        var here = p.id === cur;
        var inner = '<span><span class="t">' + esc(p.name) + '</span><span class="b">' + esc(p.blurb) + '</span></span>' +
          (locked ? '<span class="tag">LOCKED</span>' : here ? '<span class="tag">HERE</span>' : '');
        html += locked
          ? '<div class="item locked" role="menuitem" aria-disabled="true">' + inner + '</div>'
          : '<a class="item" role="menuitem" href="' + p.href + '"' + (here ? ' aria-current="true"' : '') + '>' + inner + '</a>';
      });
      html += '<div class="sep"></div><a class="item" role="menuitem" href="/products.html"><span><span class="t">All products</span></span></a>';
      menu.innerHTML = html;
    }

    function setOpen(o) {
      wrap.classList.toggle('open', o);
      pill.setAttribute('aria-expanded', o ? 'true' : 'false');
      if (o) render();
    }
    pill.addEventListener('click', function (e) { e.stopPropagation(); setOpen(!wrap.classList.contains('open')); });
    document.addEventListener('click', function () { setOpen(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setOpen(false); });

    document.body.appendChild(host);
    render();
    ensureEntitlements().then(function () {
      return window.VaultEntitlements && window.VaultEntitlements.load();
    }).then(function () {
      render();
      if (window.VaultGate && cur) return window.VaultGate.check(cur).then(render);
    }).then(null, function () {});
  }

  // Product pages other than football do not load the auth scripts, so pull
  // them in on demand (config, auth, entitlements) and skip any already there.
  function loadScript(src) {
    return new Promise(function (res, rej) {
      var s = document.createElement('script');
      s.src = src; s.onload = res; s.onerror = rej;
      document.head.appendChild(s);
    });
  }
  function ensureEntitlements() {
    if (window.VaultEntitlements) return window.VaultGate ? Promise.resolve() : loadScript('/auth/vault-gate.js');
    var chain = Promise.resolve();
    if (!window.VF_FIREBASE_CONFIG) chain = chain.then(function () { return loadScript('/auth/firebase-config.js'); });
    if (!window.VaultAuth) chain = chain.then(function () { return loadScript('/auth/vault-auth.js'); });
    return chain.then(function () { return loadScript('/auth/vault-entitlements.js'); })
      .then(function () { return window.VaultGate || loadScript('/auth/vault-gate.js'); });
  }

  window.VaultSwitcher = { PRODUCTS: PRODUCTS, current: current, mount: mount };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount);
  else mount();
})();
