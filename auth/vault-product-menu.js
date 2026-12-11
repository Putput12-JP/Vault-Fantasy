/* Product switcher for the sidebar brand header (Vault NBA, Vault Sharp Money).
   Three always-visible product tabs under the brand (icon buttons when the sidebar is collapsed).
   Pure DOM + observer, so React re-renders of the sidebar cannot drop it. */
(function(){
  if (window.__vaultProductMenu) return; window.__vaultProductMenu = 1;
  var m = location.pathname.match(/^(.*?\/)(nba|sharp-money)\//);
  var root = m ? m[1] : '/';
  var here = m ? m[2] : 'football';
  var P = [
    {id:'football', tile:'FB',  name:'Vault Football',    sub:'Fantasy tools',  href: root + 'index.html'},
    {id:'nba',      tile:'NBA', name:'Vault NBA',         sub:'Props and games',href: root + 'nba/projections.html'},
    {id:'sharp-money', tile:'SM', name:'Vault Sharp Money', sub:'Market signals', href: root + 'sharp-money/index.html'},
    {id:'all',      tile:'+',   name:'All products',      sub:'Product picker', href: root + 'products.html'}
  ];
  var IC = {
    football:'<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><ellipse cx="12" cy="12" rx="10" ry="6" transform="rotate(-35 12 12)"/><path d="M9 12h6M10.5 10v4M13.5 10v4"/></svg>',
    nba:'<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.6 5.6c3 3 3 9.8 0 12.8M18.4 5.6c-3 3-3 9.8 0 12.8"/></svg>',
    'sharp-money':'<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg>'
  };
  IC.all = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>';
  var LABEL = {football:'Football', nba:'NBA', 'sharp-money':'Sharp'};
  // NBA and Sharp Money get an All products row under the tabs; Football has its own in its sidebar.
  var ALL = here !== 'football' ? P.filter(function(p){ return p.id === 'all'; })[0] : null;
  var TABS = P.filter(function(p){ return p.id !== 'all'; });
  var css = document.createElement('style');
  css.textContent =
  'nav.vpt{position:relative;display:grid!important;grid-template-columns:repeat(3,1fr)!important;gap:2px!important;margin:10px 8px 4px;padding:3px;overflow:visible!important;height:auto!important;border-radius:12px;background:color-mix(in srgb,currentColor 9%,transparent);border:1px solid color-mix(in srgb,currentColor 16%,transparent);box-sizing:border-box}' +
  'nav.vpt a{position:relative;display:flex!important;flex-direction:column!important;align-items:center;justify-content:center;gap:3px;padding:8px 0 7px!important;width:auto;height:auto;min-width:0;border-radius:9px;color:inherit;text-decoration:none;opacity:.68;font:600 10.5px/1.1 Geist,system-ui,sans-serif;letter-spacing:0;transition:background .25s,color .25s,opacity .2s,transform .5s cubic-bezier(.34,1.56,.64,1)}' +
  '.vpt a:hover{opacity:1;background:color-mix(in srgb,currentColor 12%,transparent)}' +
  '.vpt a:active{transform:scale(.94);transition:transform 80ms ease-out}' +
  '.vpt a:focus-visible{outline:2px solid currentColor;outline-offset:1px}' +
  '.vpt a[aria-current=true]{opacity:1;background:currentColor;cursor:default}' +
  '.vpt a[aria-current=true] > *{color:var(--vpt-on,#000)}' +
  '.vpt a.vpt-lock{opacity:.4}' +
  'nav.vpt.vpt-c{grid-template-columns:1fr!important;gap:6px!important;margin:8px auto 4px;padding:0;border:0;background:none;width:44px}' +
  'nav.vpt.vpt-c a{width:44px;height:44px;padding:0!important;justify-content:center;border-radius:12px;background:color-mix(in srgb,currentColor 10%,transparent)}' +
  '.vpt.vpt-c a[aria-current=true]{background:currentColor}' +
  '.vpt.vpt-c span{display:none}' +
  'nav.vpt a.vpt-all{grid-column:1/-1;flex-direction:row!important;gap:7px;padding:7px 0!important;font-size:11.5px}' +
  'nav.vpt.vpt-c a.vpt-all{grid-column:auto;background:none}' +
  'nav.vpt.vpt-c a.vpt-all:hover{background:color-mix(in srgb,currentColor 10%,transparent)}' +
  '@media(prefers-reduced-motion:reduce){.vpt a{transition:none}}';
  document.head.appendChild(css);

  function headOf(){ return document.querySelector('.sb-head, .sm-head'); }
  function build(){
    var n = document.createElement('nav'); n.className = 'vpt'; n.setAttribute('aria-label', 'Products');
    n.innerHTML = TABS.map(function(p){
      var on = p.id === here;
      return '<a href="' + p.href + '" data-vpt="' + p.id + '" title="' + p.name + '"' + (on ? ' aria-current="true"' : '') + '>' + IC[p.id] + '<span>' + LABEL[p.id] + '</span></a>';
    }).join('');
    if (ALL) n.innerHTML += '<a class="vpt-all" href="' + ALL.href + '" title="Switch between Football, NBA and Sharp Money">' + IC.all + '<span>' + ALL.name + '</span></a>';
    return n;
  }
  function sync(){
    var h = headOf(), n = document.querySelector('.vpt'); if (!h || !n) return;
    var side = h.closest('aside') || h.parentElement;
    var c = getComputedStyle(side);
    n.style.color = c.color;
    var bg = c.backgroundColor;
    n.style.setProperty('--vpt-on', (!bg || bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent') ? '#0b0c0e' : bg);
    n.classList.toggle('vpt-c', h.getBoundingClientRect().width < 120);
  }
  function decorate(){
    var h = headOf(); if (!h) return;
    h.removeAttribute('title');
    var old = h.querySelector('.vpm-up'); if (old) old.remove();
    var n = document.querySelector('.vpt');
    if (!n) { n = build(); h.insertAdjacentElement('afterend', n); markLocked(); }
    else if (n.previousElementSibling !== h) h.insertAdjacentElement('afterend', n);
    sync();
    if (window.ResizeObserver && h.__vptRo !== 1) { h.__vptRo = 1; new ResizeObserver(sync).observe(h); }
    clearTimeout(decorate.t); decorate.t = setTimeout(sync, 400);
  }

  // ── Plan gate: this page replaced the floating pill, which used to run the check.
  var GATE_ID = { football:'football', nba:'nba', 'sharp-money':'sharp' };
  function loadScript(src){ return new Promise(function(res, rej){ var s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = rej; document.head.appendChild(s); }); }
  function ensureEntitlements(){
    if (window.VaultEntitlements) return window.VaultGate ? Promise.resolve() : loadScript(root + 'auth/vault-gate.js');
    var chain = Promise.resolve();
    if (!window.VF_FIREBASE_CONFIG) chain = chain.then(function(){ return loadScript(root + 'auth/firebase-config.js'); });
    if (!window.VaultAuth) chain = chain.then(function(){ return loadScript(root + 'auth/vault-auth.js'); });
    return chain.then(function(){ return loadScript(root + 'auth/vault-entitlements.js'); })
      .then(function(){ return window.VaultGate || loadScript(root + 'auth/vault-gate.js'); });
  }
  function markLocked(){
    if (!window.VaultGate) return;
    [].forEach.call(document.querySelectorAll('.vpt a'), function(a){
      var gid = GATE_ID[a.getAttribute('data-vpt')]; if (!gid) return;
      var locked = !window.VaultGate.allowed(gid);
      a.classList.toggle('vpt-lock', locked);
      a.title = locked ? 'Not on your plan' : (TABS.filter(function(p){ return p.id === a.getAttribute('data-vpt'); })[0] || {}).name;
    });
  }
  ensureEntitlements().then(function(){ return window.VaultEntitlements && window.VaultEntitlements.load(); })
    .then(function(){ markLocked(); var g = GATE_ID[here]; if (window.VaultGate && g) return window.VaultGate.check(g).then(markLocked); })
    .then(null, function(){});
  window.addEventListener('resize', sync);
  decorate();
  new MutationObserver(function(rs){ for (var i=0;i<rs.length;i++){ var t=rs[i].target; if (!(t.closest && t.closest('.vpt'))) { decorate(); return; } } }).observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style']});
  new MutationObserver(sync).observe(document.documentElement, {attributes:true, attributeFilter:['class','data-theme','style']});
  document.addEventListener('transitionend', function(e){ if (e.target && e.target.closest && e.target.closest('.sb, .sm-side, aside')) sync(); }, true);
})();
