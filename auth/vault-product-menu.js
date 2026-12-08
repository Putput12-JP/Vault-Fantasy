/* Product switcher for the sidebar brand header (Vault NBA, Vault Sharp Money).
   Same menu as the Football sidebar: click the brand to jump between products.
   Pure DOM + capture listener, so React re-renders of the sidebar cannot drop it. */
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
  var CK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5L20 7"/></svg>';
  var UD = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m7 15 5 5 5-5M7 9l5-5 5 5"/></svg>';
  var css = document.createElement('style');
  css.textContent =
  '.vpm-up{display:inline-grid;place-items:center;flex:none;opacity:.7}' +
  '.vpm-head{cursor:pointer;border-radius:8px}' +
  '.sm-head .vpm-up{display:none}' +
  '#vpm{position:fixed;z-index:2147482000;width:236px;padding:4px;border-radius:10px;box-shadow:0 16px 40px rgba(0,0,0,.4);font-family:Geist,system-ui,-apple-system,"Segoe UI",sans-serif}' +
  '#vpm[hidden]{display:none}' +
  '#vpm .vpm-h{padding:6px 10px 4px;font:400 10px/1.45 "Geist Mono",ui-monospace,monospace;letter-spacing:.1em;text-transform:uppercase;opacity:.6}' +
  '#vpm a{display:flex;align-items:center;gap:12px;padding:7px 8px;border-radius:8px;color:inherit;text-decoration:none;opacity:.8}' +
  '#vpm a:hover,#vpm a.on{opacity:1;background:rgba(127,127,127,.14)}' +
  '#vpm .vpm-t{width:30px;height:30px;border-radius:7px;border:1px solid rgba(127,127,127,.3);display:grid;place-items:center;font:700 9px Geist,sans-serif;flex:none}' +
  '#vpm .vpm-x{display:flex;flex-direction:column;line-height:1.3;flex:1;min-width:0}' +
  '#vpm .vpm-x b{font:600 13px Geist,sans-serif}' +
  '#vpm .vpm-x small{font:400 11px Geist,sans-serif;opacity:.6}' +
  '#vpm .vpm-c{display:grid;place-items:center}';
  document.head.appendChild(css);

  var menu = document.createElement('div'); menu.id = 'vpm'; menu.hidden = true; menu.setAttribute('role','menu');
  menu.innerHTML = '<div class="vpm-h">Switch product</div>' + P.map(function(p){
    return '<a role="menuitem" href="' + p.href + '"' + (p.id === here ? ' class="on"' : '') + '><span class="vpm-t">' + p.tile +
      '</span><span class="vpm-x"><b>' + p.name + '</b><small>' + p.sub + '</small></span>' +
      (p.id === here ? '<span class="vpm-c">' + CK + '</span>' : '') + '</a>';
  }).join('');
  document.body.appendChild(menu);

  function headOf(el){ return el && el.closest && el.closest('.sb-head, .sm-head'); }
  function skin(head){
    var side = head.closest('aside') || head, c = getComputedStyle(side);
    menu.style.background = c.backgroundColor; menu.style.color = c.color;
    menu.style.border = '1px solid ' + (getComputedStyle(head.querySelector('.sb-tog,.sm-tog') || head).color.replace('rgb(','rgba(').replace(')',', .35)'));
  }
  function open(head){
    skin(head);
    var r = head.getBoundingClientRect(), collapsed = r.width < 120;
    menu.style.left = (collapsed ? r.right + 8 : r.left + 4) + 'px';
    menu.style.top = (collapsed ? r.top : r.bottom + 6) + 'px';
    menu.hidden = false;
  }
  function close(){ menu.hidden = true; }

  document.addEventListener('click', function(e){
    var head = headOf(e.target);
    if (head && !e.target.closest('.sb-tog, .sm-tog')) {
      e.preventDefault(); e.stopPropagation();
      if (menu.hidden) open(head); else close();
      return;
    }
    if (!menu.contains(e.target)) close();
  }, true);
  document.addEventListener('keydown', function(e){ if (e.key === 'Escape') close(); });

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
    P.forEach(function(p, i){
      var gid = GATE_ID[p.id]; if (!gid) return;
      var a = menu.querySelectorAll('a')[i]; if (!a) return;
      var locked = !window.VaultGate.allowed(gid);
      a.style.opacity = locked ? '.45' : '';
      var sm = a.querySelector('small'); if (sm && locked) sm.textContent = 'Not on your plan';
    });
  }
  ensureEntitlements().then(function(){ return window.VaultEntitlements && window.VaultEntitlements.load(); })
    .then(function(){ markLocked(); var g = GATE_ID[here]; if (window.VaultGate && g) return window.VaultGate.check(g).then(markLocked); })
    .then(null, function(){});
  window.addEventListener('resize', close);

  function decorate(){
    var h = document.querySelector('.sb-head, .sm-head'); if (!h) return;
    h.classList.add('vpm-head'); h.setAttribute('title', 'Switch product');
    if (!h.querySelector('.vpm-up')) {
      var s = document.createElement('span'); s.className = 'vpm-up'; s.innerHTML = UD;
      var tog = h.querySelector('.sb-tog, .sm-tog'); h.insertBefore(s, tog || null);
    }
  }
  decorate();
  new MutationObserver(decorate).observe(document.body, {childList:true, subtree:true});
})();
