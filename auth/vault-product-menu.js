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
  '@media(prefers-reduced-motion:reduce){.vpt a{transition:none}}' +
  /* ── Product rail (desktop, 901px and up). A floating strip left of every product's own sidebar; the in-sidebar
     tabs above stay as the phone/tablet switcher. It takes its colours from the product's sidebar, so each product
     keeps its own theme (Football onyx, NBA Graphite or team colour, Sharp graphite). */
  '.vrl,.vrl-cap{display:none}' +
  '@media(min-width:901px){' +
  ':root{--vr-w:80px}' +
  'nav.vrl{position:fixed;z-index:240;left:10px;top:10px;bottom:10px;width:60px;display:flex;flex-direction:column;align-items:center;gap:8px;font:500 12px/1.2 Geist,system-ui,-apple-system,"Segoe UI",sans-serif}' +
  'nav.vrl{color:#16233a;--vrl-bg:#fff}' +
  /* Frost liquid glass: one white glass on every product, navy icons, a bright rim and a soft drop */
  '.vrl-box{display:flex;flex-direction:column;align-items:center;gap:6px;width:100%;padding:10px 0;border-radius:22px;background:linear-gradient(180deg,rgba(255,255,255,.75) 0,rgba(255,255,255,.35) 18%,rgba(255,255,255,.18) 45%,rgba(255,255,255,.22) 85%,rgba(255,255,255,.45) 100%),rgba(220,232,246,.28);-webkit-backdrop-filter:blur(28px) saturate(200%);backdrop-filter:blur(28px) saturate(200%);border:1px solid rgba(255,255,255,.85);box-shadow:inset 0 1px 0 #fff,inset 0 -1px 0 rgba(255,255,255,.5),inset 0 0 0 1px rgba(255,255,255,.25),0 16px 34px -16px rgba(20,50,90,.35),0 2px 6px rgba(20,50,90,.1)}' +
  '.vrl-main{flex:1;min-height:0}' +
  '.vrl-logo{width:40px;height:40px;display:grid;place-items:center}' +
  '.vrl-logo img{width:24px;height:24px;display:block}' +
  '.vrl-sep{width:26px;height:1px;background:color-mix(in srgb,currentColor 12%,transparent);margin:4px 0}' +
  '.vrl a,.vrl button{position:relative;display:grid;place-items:center;width:42px;height:42px;border-radius:13px;border:0;background:none;color:inherit;opacity:.78;cursor:pointer;text-decoration:none;transition:transform 500ms var(--ease-spring,cubic-bezier(.34,1.56,.64,1)),opacity .12s,background-color .12s}' +
  '.vrl a:hover,.vrl button:hover{opacity:1;background:color-mix(in srgb,currentColor 9%,transparent)}' +
  '.vrl a:active,.vrl button:active{transform:scale(.88);transition:transform 80ms ease-out}' +
  '.vrl a:focus-visible,.vrl button:focus-visible{outline:2px solid currentColor;outline-offset:2px}' +
  '.vrl a[aria-current=true]{opacity:1;background:linear-gradient(180deg,#fff,rgba(255,255,255,.7));box-shadow:inset 0 1px 0 #fff,0 6px 14px -8px rgba(20,50,90,.45),0 0 0 1px rgba(20,50,90,.06)}' +
  '.vrl a.vpt-lock{opacity:.32}' +
  '.vrl a.vpt-lock[aria-current=true]{opacity:1}' +
  '.vrl svg{width:20px;height:20px}' +
  '.vrl [data-tip]:hover::after,.vrl [data-tip]:focus-visible::after{content:attr(data-tip);position:absolute;left:calc(100% + 10px);top:50%;transform:translateY(-50%);white-space:nowrap;padding:5px 9px;border-radius:8px;background:var(--vrl-bg,#16171c);border:1px solid color-mix(in srgb,currentColor 16%,transparent);font:500 12px/1.2 Geist,system-ui,sans-serif;color:inherit;pointer-events:none;box-shadow:0 8px 20px -8px rgba(0,0,0,.5)}' +
  '.vrl-lbl{margin-top:auto;writing-mode:vertical-rl;transform:rotate(180deg);font:600 9px/1 "Geist Mono",Menlo,monospace;letter-spacing:.3em;opacity:.38;padding:8px 0 4px}' +
  '.vrl-foot{flex:none}' +
  'html.vr-on nav.vpt.vpt{display:none!important}' +
  /* each product makes room for the rail and floats its sidebar as a rounded panel */
  'html.vr-on body.sb-on{padding-left:calc(var(--sbw) + var(--vr-w) + 10px)}' +
  'html.vr-on aside.sb{top:10px;bottom:10px;left:var(--vr-w);border-radius:20px;border:1px solid color-mix(in srgb,currentColor 11%,transparent)}' +
  'html.vr-on body.sb-on .rbar{left:calc(var(--sbw) + var(--vr-w) + 10px)!important}' +
  'html.vr-on body.sb-rail .sb-a:hover::after,html.vr-on body.sb-rail .sb-tog:hover::after,html.vr-on body.sb-rail .sb-menu{left:calc(var(--sbw) + var(--vr-w) + 8px)}' +
  'html.vr-on .app,html.vr-on .sm-app{margin-left:var(--vr-w);column-gap:10px}' +
  'html.vr-on .app>.sidebar,html.vr-on .sm-app>.sm-side{top:10px;height:calc(100vh - 20px);height:calc(100dvh - 20px);margin:10px 0;border:1px solid color-mix(in srgb,currentColor 11%,transparent);border-radius:20px}' +
  /* open sidebars are 216px beside the rail (was 248px); collapsed widths are untouched */
  'html.vr-on .sm-app:not([data-c="1"]){grid-template-columns:216px minmax(0,1fr)}' +
  'html.vr-on body.sb-on:not(.sb-rail){--sbw:216px}' +
  /* the page header floats as a rounded panel, its top edge in line with the rail and sidebar */
  'html.vr-on .app>.inset>header.bar,html.vr-on .sm-main>header.sm-bar{top:10px;margin:10px 10px 0 0;border:1px solid color-mix(in srgb,currentColor 11%,transparent);border-radius:20px;box-shadow:0 12px 28px -18px rgba(0,0,0,.45)}' +
  /* page-coloured strip under the floating header so scrolled content never shows in the gap above it */
  '.vrl-cap{display:block;position:fixed;top:0;right:0;height:30px;pointer-events:none}' +
  'html.vr-on body{margin:0}' +   /* NBA kept the browser's 8px body margin: its sidebar and header sat 8px below the rail */
  '}' +
  /* NBA keeps its own icon-only sidebar from 821 to 1100px on squarer screens, so only narrow it outside that band */
  '@media(min-width:1101px),(min-width:901px) and (min-aspect-ratio:1751/1000){html.vr-on:not([data-side="1"]) .app{grid-template-columns:216px minmax(0,1fr)}}' +
  '@media(prefers-reduced-motion:reduce){.vrl a,.vrl button{transition:none}}';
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
    syncRail(side);
    syncCap();
  }
  function syncCap(){
    var hd = document.querySelector('.app>.inset>header.bar, .sm-main>header.sm-bar');
    var cap = document.querySelector('.vrl-cap');
    if (!hd) { if (cap) cap.remove(); return; }
    if (!cap) { cap = document.createElement('div'); cap.className = 'vrl-cap'; cap.setAttribute('aria-hidden', 'true'); document.body.appendChild(cap); }
    var z = parseInt(getComputedStyle(hd).zIndex, 10);
    if (isNaN(z)) { hd.style.zIndex = '20'; z = 20; }
    cap.style.zIndex = String(z - 1);
    cap.style.left = (hd.getBoundingClientRect().left - 2) + 'px';
    paintCap(cap);
  }
  // The strip has to show exactly what the page shows there: the body's own colour AND its image (a team tint is a
  // fade from the top), sized and placed as on the body, so it moves with the scroll like the page beside it.
  function paintCap(cap){
    cap = cap || document.querySelector('.vrl-cap'); if (!cap) return;
    var b = document.body, c = getComputedStyle(b), r = b.getBoundingClientRect(), x = r.left - parseFloat(cap.style.left || 0);
    cap.style.backgroundColor = c.backgroundColor;
    cap.style.backgroundImage = c.backgroundImage;
    cap.style.backgroundRepeat = 'no-repeat';
    cap.style.backgroundSize = r.width + 'px ' + r.height + 'px';
    cap.style.backgroundPosition = x + 'px ' + r.top + 'px';
  }
  // ── Product rail
  var LOGO = { dark: root + 'vault-favicon-shield-dark.png', light: root + 'assets/vault-shield-light.png' };
  var GEAR = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>';
  function settingsAction(){
    if (typeof window.openSettingsDrawer === 'function') return function(){ window.openSettingsDrawer(); };
    if (window.VaultAppearance && window.VaultAppearance.open) return function(){ window.VaultAppearance.open(); };
    return null;
  }
  function buildRail(){
    var r = document.createElement('nav'); r.className = 'vrl'; r.setAttribute('aria-label', 'Products');
    var all = P.filter(function(p){ return p.id === 'all'; })[0];
    r.innerHTML = '<div class="vrl-box vrl-main"><span class="vrl-logo"><img alt="Vault" src="' + LOGO.light + '"></span><span class="vrl-sep"></span>' +
      TABS.map(function(p){
        var on = p.id === here;
        return '<a href="' + p.href + '" data-vpt="' + p.id + '" data-tip="' + LABEL[p.id] + '" aria-label="' + p.name + '"' + (on ? ' aria-current="true"' : '') + '>' + IC[p.id] + '</a>';
      }).join('') +
      '<span class="vrl-sep"></span><a href="' + all.href + '" data-tip="All products" aria-label="All products">' + IC.all + '</a>' +
      '<span class="vrl-lbl" aria-hidden="true">PRODUCTS</span></div>' +
      '<div class="vrl-box vrl-foot"><button type="button" class="vrl-set" data-tip="Settings" aria-label="Settings">' + GEAR + '</button></div>';
    r.querySelector('.vrl-set').addEventListener('click', function(){ var a = settingsAction(); if (a) a(); });
    [].forEach.call(r.querySelectorAll('svg'), function(s){ s.removeAttribute('width'); s.removeAttribute('height'); });
    return r;
  }
  function syncRail(side){
    var r = document.querySelector('nav.vrl'); if (!r || !side) return;
    // The rail is one fixed glass colour on every product (white Frost glass, navy icons), so it no longer copies the sidebar.
    var set = r.querySelector('.vrl-foot'); if (set) set.style.display = settingsAction() ? '' : 'none';
  }
  function decorate(){
    var h = headOf(); if (!h) return;
    if (!document.querySelector('nav.vrl')) { document.body.appendChild(buildRail()); document.documentElement.classList.add('vr-on'); markLocked(); }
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
    [].forEach.call(document.querySelectorAll('.vpt a, .vrl a[data-vpt]'), function(a){
      var gid = GATE_ID[a.getAttribute('data-vpt')]; if (!gid) return;
      var locked = !window.VaultGate.allowed(gid);
      a.classList.toggle('vpt-lock', locked);
      if (a.closest('.vrl')) { a.setAttribute('data-tip', locked ? LABEL[a.getAttribute('data-vpt')] + ': not on your plan' : LABEL[a.getAttribute('data-vpt')]); return; }
      a.title = locked ? 'Not on your plan' : (TABS.filter(function(p){ return p.id === a.getAttribute('data-vpt'); })[0] || {}).name;
    });
  }
  ensureEntitlements().then(function(){ return window.VaultEntitlements && window.VaultEntitlements.load(); })
    .then(function(){ markLocked(); var g = GATE_ID[here]; if (window.VaultGate && g) return window.VaultGate.check(g).then(markLocked); })
    .then(null, function(){});
  window.addEventListener('resize', sync);
  window.addEventListener('scroll', function(){ paintCap(); }, {passive:true});
  decorate();
  new MutationObserver(function(rs){ for (var i=0;i<rs.length;i++){ var t=rs[i].target; if (!(t.closest && t.closest('.vpt, .vrl, .vrl-cap'))) { decorate(); return; } } }).observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style']});
  new MutationObserver(sync).observe(document.documentElement, {attributes:true, attributeFilter:['class','data-theme','style']});
  document.addEventListener('transitionend', function(e){ if (e.target && e.target.closest && e.target.closest('.sb, .sm-side, aside')) sync(); }, true);
})();
