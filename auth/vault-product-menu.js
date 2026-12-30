/* Product switcher at the top of every product's sidebar (Vault Football, Vault NBA, Vault Sharp Money).
   A card with the current product sits where the brand used to be; clicking it opens a menu of the products,
   All products and Settings. When the sidebar is collapsed to icons, the card shrinks to its tile and the menu
   opens beside it. Pure DOM + observer, so React re-renders of the sidebar cannot drop it.
   Replaces the three in-sidebar product tabs and the floating product rail (design: Figma "Vault sidebar - product switcher"). */
(function(){
  if (window.__vaultProductMenu) return; window.__vaultProductMenu = 1;
  var m = location.pathname.match(/^(.*?\/)(nba|sharp-money)\//);
  var root = m ? m[1] : '/';
  var here = m ? m[2] : 'football';
  var P = [
    {id:'football',    name:'Vault Football',    sub:'Leagues, drafts and trades', href: root + 'index.html'},
    {id:'nba',         name:'Vault NBA',         sub:'Props, lines and plays',     href: root + 'nba/projections.html'},
    {id:'sharp-money', name:'Vault Sharp Money', sub:'Where the money is going',   href: root + 'sharp-money/index.html'}
  ];
  var ALL = {name:'All products', href: root + 'products.html'};
  var SV = function(d, w){ return '<svg viewBox="0 0 24 24" width="' + (w || 16) + '" height="' + (w || 16) + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + '</svg>'; };
  var IC = {
    football:'<ellipse cx="12" cy="12" rx="10" ry="6" transform="rotate(-35 12 12)"/><path d="M9 12h6M10.5 10v4M13.5 10v4"/>',
    nba:'<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.6 5.6c3 3 3 9.8 0 12.8M18.4 5.6c-3 3-3 9.8 0 12.8"/>',
    'sharp-money':'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/><circle cx="12" cy="12" r="1" fill="currentColor"/>',
    all:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    cog:'<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
    updown:'<path d="m7 15 5 5 5-5M7 9l5-5 5 5"/>',
    check:'<path d="M20 6 9 17l-5-5"/>'
  };
  var CUR = P.filter(function(p){ return p.id === here; })[0] || P[0];
  var SPRING = 'var(--ease-spring,cubic-bezier(.34,1.56,.64,1))', OUT = 'var(--ease-out,cubic-bezier(.22,1,.36,1))';

  var css = document.createElement('style');
  css.textContent =
  /* the switcher replaces the brand in the sidebar head; the collapse button stays beside it */
  '.sb-head>:not(.vps):not(.sb-tog),.sm-head>:not(.vps):not(.sm-tog){display:none!important}' +
  '.vps{flex:1;min-width:0;display:flex}' +
  '.sb-head:has(>.vps),.sm-head:has(>.vps){padding-left:0!important;padding-right:0!important;gap:6px!important}' +
  '.vps-btn{all:unset;box-sizing:border-box;flex:1;min-width:0;display:flex;align-items:center;gap:10px;padding:7px 10px 7px 7px;border-radius:12px;cursor:pointer;color:inherit;' +
    'background:color-mix(in srgb,currentColor 5%,transparent);border:1px solid color-mix(in srgb,currentColor 14%,transparent);box-shadow:0 1px 2px rgba(0,0,0,.06);' +
    'transition:transform var(--dur-release,500ms) ' + SPRING + ',background-color .12s ease,border-color .12s ease}' +
  '.vps-btn:hover{background:color-mix(in srgb,currentColor 9%,transparent)}' +
  '.vps-btn:active{transform:scale(var(--press-card,.975));transition:transform var(--dur-press,80ms) ease-out}' +
  '.vps-btn:focus-visible{outline:2px solid currentColor;outline-offset:2px}' +
  '.vps-tile{flex:none;width:32px;height:32px;border-radius:9px;display:grid;place-items:center;background:currentColor;box-sizing:border-box}' +
  '.vps-tile svg{color:var(--vps-on,#0b0c0e)}' +
  '.vps-tile.vps-logo{background:color-mix(in srgb,var(--fav,currentColor) 16%,var(--vps-on,#16171c));border:1px solid color-mix(in srgb,var(--fav,currentColor) 38%,color-mix(in srgb,currentColor 14%,transparent));box-shadow:inset 0 1px 0 rgba(255,255,255,.08);overflow:hidden}' +
  '.vps-tile.vps-logo img{width:22px;height:22px;object-fit:contain;display:block}' +
  '.vps-txt{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px;text-align:left}' +
  '.vps-txt b{font:600 14px/1.2 Geist,system-ui,-apple-system,"Segoe UI",sans-serif;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}' +
  '.vps-txt small{font:400 11.5px/1.2 Geist,system-ui,sans-serif;opacity:.62;white-space:nowrap}' +
  '.vps-ud{flex:none;display:inline-flex;opacity:.55}' +
  /* collapsed sidebar: the tile alone */
  '.vps.vps-c{flex:none}' +
  '.vps.vps-c .vps-btn{padding:5px;flex:none}' +
  '.vps.vps-c .vps-txt,.vps.vps-c .vps-ud{display:none}' +
  /* the menu lives on <body> so the sidebar\'s overflow cannot clip it */
  '.vps-menu{position:fixed;z-index:9200;box-sizing:border-box;min-width:240px;padding:6px;border-radius:12px;font:400 13px/1.3 Geist,system-ui,-apple-system,"Segoe UI",sans-serif;' +
    'border:1px solid color-mix(in srgb,currentColor 14%,transparent);box-shadow:0 16px 40px -12px rgba(0,0,0,.35),0 2px 6px rgba(0,0,0,.08);' +
    'opacity:0;visibility:hidden;transform:translateY(-4px) scale(.98);transform-origin:top left;transition:opacity .15s ease,transform .2s ' + OUT + ',visibility 0s linear .2s}' +
  '.vps-menu.open{opacity:1;visibility:visible;transform:none;transition:opacity .15s ease,transform .2s ' + OUT + ',visibility 0s}' +
  '.vps-menu .vps-h{padding:6px 10px 4px;font:500 11.5px/1.2 Geist,system-ui,sans-serif;opacity:.55}' +
  '.vps-menu a{display:flex;align-items:center;gap:10px;padding:7px 10px 7px 7px;border-radius:8px;color:inherit;text-decoration:none;cursor:pointer;outline:none}' +
  '.vps-menu a:hover,.vps-menu a:focus-visible{background:color-mix(in srgb,currentColor 8%,transparent)}' +
  '.vps-menu a:focus-visible{box-shadow:inset 0 0 0 1.5px color-mix(in srgb,currentColor 45%,transparent)}' +
  '.vps-menu a[aria-current=true]{background:color-mix(in srgb,currentColor 10%,transparent)}' +
  '.vps-menu .vps-mt{flex:none;width:28px;height:28px;border-radius:8px;display:grid;place-items:center;background:color-mix(in srgb,currentColor 10%,transparent);box-sizing:border-box}' +
  '.vps-menu a[aria-current=true] .vps-mt{background:currentColor}' +
  '.vps-menu a[aria-current=true] .vps-mt svg{color:var(--vps-on,#0b0c0e)}' +
  '.vps-menu .vps-mt.vps-logo,.vps-menu a[aria-current=true] .vps-mt.vps-logo{background:color-mix(in srgb,var(--fav,currentColor) 16%,var(--vps-on,#16171c));border:1px solid color-mix(in srgb,var(--fav,currentColor) 38%,color-mix(in srgb,currentColor 14%,transparent));box-shadow:inset 0 1px 0 rgba(255,255,255,.08);overflow:hidden}' +
  '.vps-menu .vps-mt.vps-logo img{width:20px;height:20px;object-fit:contain;display:block}' +
  '.vps-menu .vps-mx{flex:1;min-width:0;display:flex;flex-direction:column;gap:1px}' +
  '.vps-menu .vps-mx b{font-weight:500;font-size:13.5px}' +
  '.vps-menu .vps-mx small{font-size:11.5px;opacity:.6}' +
  '.vps-menu .vps-ck{flex:none;display:inline-flex}' +
  '.vps-menu .vps-sm{padding-left:10px}' +
  '.vps-menu .vps-sm svg{opacity:.7}' +
  '.vps-menu .vps-sep{height:1px;margin:6px 4px;background:color-mix(in srgb,currentColor 12%,transparent)}' +
  '.vps-menu a.vpt-lock{opacity:.5}' +
  '@media(prefers-reduced-motion:reduce){.vps-btn,.vps-menu,.vps-menu.open{transition:none}}' +
  /* Desktop (901px and up): each product floats its sidebar and header as rounded panels with a 10px margin
     (the space the old product rail used is given back to the page). */
  '.vrl-cap{display:none}' +
  '@media(min-width:901px){' +
  ':root{--vr-w:10px}' +
  'html.vr-on body.sb-on{padding-left:calc(var(--sbw) + var(--vr-w) + 10px)}' +
  'html.vr-on aside.sb{top:10px;bottom:10px;left:var(--vr-w);border-radius:20px;border:1px solid color-mix(in srgb,currentColor 11%,transparent)}' +
  'html.vr-on body.sb-on .rbar{left:calc(var(--sbw) + var(--vr-w) + 10px)!important}' +
  'html.vr-on body.sb-rail .sb-a:hover::after,html.vr-on body.sb-rail .sb-tog:hover::after,html.vr-on body.sb-rail .sb-menu{left:calc(var(--sbw) + var(--vr-w) + 8px)}' +
  'html.vr-on .app,html.vr-on .sm-app{margin-left:var(--vr-w);column-gap:10px}' +
  'html.vr-on .app>.sidebar,html.vr-on .sm-app>.sm-side{top:10px;height:calc(100vh - 20px);height:calc(100dvh - 20px);margin:10px 0;border:1px solid color-mix(in srgb,currentColor 11%,transparent);border-radius:20px}' +
  'html.vr-on .app>.inset>header.bar,html.vr-on .sm-main>header.sm-bar{top:10px;margin:10px 10px 0 0;border:1px solid color-mix(in srgb,currentColor 11%,transparent);border-radius:20px;box-shadow:0 12px 28px -18px rgba(0,0,0,.45)}' +
  '.vrl-cap{display:block;position:fixed;top:0;right:0;height:30px;pointer-events:none}' +
  'html.vr-on body{margin:0}' +
  '}';
  document.head.appendChild(css);

  function headOf(){ return document.querySelector('.sb-head, .sm-head'); }
  function sideOf(h){ return h && (h.closest('aside') || h.parentElement); }
  function opaque(c){ return c && c !== 'transparent' && !/rgba\([^)]*,\s*0\)$/.test(c); }
  function settingsAction(){
    if (typeof window.openSettingsDrawer === 'function') return function(){ window.openSettingsDrawer(); };
    if (window.VaultAppearance && window.VaultAppearance.open) return function(){ window.VaultAppearance.open(); };
    return null;
  }

  // ── the card
  function build(){
    var w = document.createElement('div'); w.className = 'vps';
    w.innerHTML = '<button type="button" class="vps-btn" aria-haspopup="menu" aria-expanded="false" aria-label="' + CUR.name + ': switch product" data-tip="Switch product">' +
      '<span class="vps-tile">' + SV(IC[CUR.id], 18) + '</span>' +
      '<span class="vps-txt"><b>' + CUR.name + '</b><small>Switch product</small></span>' +
      '<span class="vps-ud">' + SV(IC.updown, 14) + '</span></button>';
    w.querySelector('.vps-btn').addEventListener('click', function(e){ e.stopPropagation(); toggle(); });
    w.querySelector('.vps-btn').addEventListener('keydown', function(e){ if (e.key === 'ArrowDown') { e.preventDefault(); open(); } });
    return w;
  }

  // ── the menu
  var menu = null, btnNow = null;
  function buildMenu(){
    var n = document.createElement('div'); n.className = 'vps-menu'; n.setAttribute('role', 'menu'); n.setAttribute('aria-label', 'Products'); n.id = 'vps-menu';
    var h = '<div class="vps-h" aria-hidden="true">Products</div>' + P.map(function(p){
      var on = p.id === here;
      return '<a role="menuitem" tabindex="-1" href="' + p.href + '" data-vpt="' + p.id + '"' + (on ? ' aria-current="true"' : '') + '>' +
        '<span class="vps-mt">' + SV(IC[p.id], 16) + '</span><span class="vps-mx"><b>' + p.name + '</b><small data-sub="' + p.sub + '">' + p.sub + '</small></span>' +
        (on ? '<span class="vps-ck">' + SV(IC.check, 16) + '</span>' : '') + '</a>';
    }).join('') + '<div class="vps-sep" aria-hidden="true"></div>' +
      '<a role="menuitem" tabindex="-1" class="vps-sm" href="' + ALL.href + '">' + SV(IC.all, 16) + '<span>' + ALL.name + '</span></a>';
    if (settingsAction()) h += '<a role="menuitem" tabindex="-1" class="vps-sm vps-set" href="#settings">' + SV(IC.cog, 16) + '<span>Settings</span></a>';
    n.innerHTML = h;
    var set = n.querySelector('.vps-set');
    if (set) set.addEventListener('click', function(e){ e.preventDefault(); close(); var a = settingsAction(); if (a) a(); });
    n.querySelector('a[aria-current]').addEventListener('click', function(e){ e.preventDefault(); close(true); });
    n.addEventListener('keydown', function(e){
      var items = [].slice.call(n.querySelectorAll('a')), i = items.indexOf(document.activeElement);
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); items[(i + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length].focus(); }
      else if (e.key === 'Home' || e.key === 'End') { e.preventDefault(); items[e.key === 'Home' ? 0 : items.length - 1].focus(); }
      else if (e.key === 'Escape') { e.preventDefault(); close(true); }
      else if (e.key === 'Tab') close();
    });
    document.body.appendChild(n);
    markLocked();
    return n;
  }
  function place(){
    if (!menu || !btnNow) return;
    var r = btnNow.getBoundingClientRect(), c = btnNow.closest('.vps').classList.contains('vps-c');
    menu.style.width = c ? '' : Math.max(r.width, 240) + 'px';
    var mh = menu.offsetHeight, x = c ? r.right + 10 : r.left, y = c ? r.top : r.bottom + 6;
    y = Math.max(8, Math.min(y, innerHeight - mh - 8));
    menu.style.left = Math.round(x) + 'px'; menu.style.top = Math.round(y) + 'px';
  }
  function paint(){
    if (!menu) return;
    var side = sideOf(headOf()); if (!side) return;
    var c = getComputedStyle(side), bg = opaque(c.backgroundColor) ? c.backgroundColor : getComputedStyle(document.body).backgroundColor;
    menu.style.color = c.color;
    menu.style.background = opaque(bg) ? bg : '#16171c';
    menu.style.setProperty('--vps-on', menu.style.background);
  }
  function open(){
    btnNow = document.querySelector('.vps-btn'); if (!btnNow) return;
    if (!menu) menu = buildMenu();
    syncTile(headOf(), document.querySelector('.vps'));
    paint(); place();
    void menu.offsetWidth;
    menu.classList.add('open'); btnNow.setAttribute('aria-expanded', 'true'); btnNow.setAttribute('aria-controls', 'vps-menu');
    var first = menu.querySelector('a[aria-current]') || menu.querySelector('a'); if (first) first.focus({preventScroll:true});
  }
  function close(refocus){
    if (!menu || !menu.classList.contains('open')) return;
    menu.classList.remove('open');
    if (btnNow) { btnNow.setAttribute('aria-expanded', 'false'); if (refocus) btnNow.focus(); }
  }
  function toggle(){ if (menu && menu.classList.contains('open')) close(); else open(); }
  document.addEventListener('pointerdown', function(e){ if (menu && menu.classList.contains('open') && !menu.contains(e.target) && !(e.target.closest && e.target.closest('.vps'))) close(); }, true);
  window.addEventListener('resize', function(){ close(); });

  var NFL_COLORS = {
    ARI:'#97233F', ATL:'#A71930', BAL:'#241773', BUF:'#00338D',
    CAR:'#0085CA', CHI:'#C83803', CIN:'#FB4F14', CLE:'#FF3C00',
    DAL:'#041E42', DEN:'#FB4F14', DET:'#0076B6', GB:'#203731',
    HOU:'#03202F', IND:'#002C5F', JAX:'#006778', KC:'#E31837',
    LAC:'#0080C6', LAR:'#003594', LV:'#A5ACAF',  MIA:'#008E97',
    MIN:'#4F2683', NE:'#002244',  NO:'#D3BC8D',  NYG:'#0B2265',
    NYJ:'#125740', PHI:'#004C54', PIT:'#FFB612', SEA:'#69BE28',
    SF:'#AA0000',  TB:'#D50A0A',  TEN:'#4B92DB', WAS:'#5A1414'
  };
  var NFL_ESPN_SLUG = { WAS:'wsh' };
  function footballBrand(){
    var b = window.__vaultFootballBrand;
    if (b && b.logo) return {src: b.logo, alt: b.name || b.team || '', color: b.color || (b.team && NFL_COLORS[b.team]) || ''};
    try {
      var code = (localStorage.getItem('vault-nfl-team') || '').trim().toUpperCase();
      if (code && NFL_COLORS[code]) {
        var slug = (NFL_ESPN_SLUG[code] || code).toLowerCase();
        return {src: 'https://a.espncdn.com/i/teamlogos/nfl/500/' + slug + '.png', alt: code, color: NFL_COLORS[code]};
      }
    } catch (e) {}
    return {src: '', alt: '', color: ''};
  }
  function nbaBrand(h){
    if (here === 'nba') {
      var b = window.__vaultBrand;
      if (b && b.logo) return {src: b.logo, alt: b.name || b.team || '', color: b.color || ''};
      if (h) {
        var img = h.querySelector(':scope > button > img[src]');
        if (img && img.getAttribute('src')) return {src: img.getAttribute('src'), alt: img.alt || '', color: ''};
      }
    }
    try {
      var raw = localStorage.getItem('nba-profile');
      var p = raw ? JSON.parse(raw) : null;
      if (p && p.team && /^[A-Z]{2,4}$/.test(p.team)) return {src: root + 'nba/img/logos/' + p.team + '.png', alt: p.team, color: ''};
    } catch (e) {}
    return {src: '', alt: '', color: ''};
  }
  function paintLogo(el, b, iconId, imgSize, svgSize){
    if (!el) return;
    var cur = el.getAttribute('data-logo') || '';
    var curCol = el.getAttribute('data-logo-color') || '';
    var nextCol = (b && b.src && b.color) ? b.color : '';
    if (b.src === cur && nextCol === curCol) return;
    el.setAttribute('data-logo', b.src);
    el.setAttribute('data-logo-color', nextCol);
    if (nextCol) el.style.setProperty('--fav', nextCol);
    else el.style.removeProperty('--fav');
    if (b.src){
      el.classList.add('vps-logo');
      var im = document.createElement('img');
      im.src = b.src; im.alt = b.alt; im.width = imgSize; im.height = imgSize;
      im.onerror = function(){ el.setAttribute('data-logo', ''); el.setAttribute('data-logo-color', ''); el.style.removeProperty('--fav'); el.classList.remove('vps-logo'); el.innerHTML = SV(IC[iconId], svgSize); };
      el.textContent = ''; el.appendChild(im);
    } else {
      el.classList.remove('vps-logo');
      el.innerHTML = SV(IC[iconId], svgSize);
    }
  }
  function syncTile(h, w){
    var nb = nbaBrand(h);
    var fb = footballBrand();
    if (here === 'nba' && w) paintLogo(w.querySelector('.vps-tile'), nb, CUR.id, 22, 18);
    if (here === 'football' && w) paintLogo(w.querySelector('.vps-tile'), fb, CUR.id, 22, 18);
    if (menu) {
      paintLogo(menu.querySelector('a[data-vpt="nba"] .vps-mt'), nb, 'nba', 20, 16);
      paintLogo(menu.querySelector('a[data-vpt="football"] .vps-mt'), fb, 'football', 20, 16);
    }
  }
  function sync(){
    var h = headOf(), w = document.querySelector('.vps'); if (!h || !w) return;
    var side = sideOf(h), c = getComputedStyle(side);
    w.style.color = c.color;
    var bg = c.backgroundColor;
    w.style.setProperty('--vps-on', opaque(bg) ? bg : '#0b0c0e');
    w.classList.toggle('vps-c', side.getBoundingClientRect().width < 140);
    syncTile(h, w);
    syncCap();
  }
  window.__vaultProductMenuSync = sync;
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
  function decorate(){
    var h = headOf(); if (!h) return;
    document.documentElement.classList.add('vr-on');
    h.removeAttribute('title');
    var w = document.querySelector('.vps');
    if (!w) { w = build(); h.insertBefore(w, h.firstChild); }
    else if (w.parentElement !== h) h.insertBefore(w, h.firstChild);
    sync();
    if (window.ResizeObserver && h.__vpsRo !== 1) { h.__vpsRo = 1; new ResizeObserver(sync).observe(sideOf(h)); }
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
    if (!window.VaultGate || !menu) return;
    [].forEach.call(menu.querySelectorAll('a[data-vpt]'), function(a){
      var gid = GATE_ID[a.getAttribute('data-vpt')]; if (!gid) return;
      var locked = !window.VaultGate.allowed(gid), s = a.querySelector('small');
      a.classList.toggle('vpt-lock', locked);
      if (s) s.textContent = locked ? 'Not on your plan' : s.getAttribute('data-sub');
    });
  }
  ensureEntitlements().then(function(){ return window.VaultEntitlements && window.VaultEntitlements.load(); })
    .then(function(){ markLocked(); var g = GATE_ID[here]; if (window.VaultGate && g) return window.VaultGate.check(g).then(markLocked); })
    .then(null, function(){});
  window.addEventListener('resize', sync);
  window.addEventListener('storage', function(e){ if (!e || e.key === 'vault-nfl-team' || e.key === 'nba-profile') sync(); });
  window.addEventListener('scroll', function(){ paintCap(); }, {passive:true});
  decorate();
  new MutationObserver(function(rs){ for (var i=0;i<rs.length;i++){ var t=rs[i].target; if (!(t.closest && t.closest('.vps, .vps-menu, .vrl-cap'))) { decorate(); return; } } }).observe(document.body, {childList:true, subtree:true, attributes:true, attributeFilter:['class','style']});
  new MutationObserver(function(){ sync(); paint(); }).observe(document.documentElement, {attributes:true, attributeFilter:['class','data-theme','style']});
  document.addEventListener('transitionend', function(e){ if (e.target && e.target.closest && e.target.closest('.sb, .sm-side, aside')) sync(); }, true);
})();
