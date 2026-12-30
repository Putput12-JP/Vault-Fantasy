/* Football left sidebar. Builds the sidebar, then wires it to the app's own showPage(), league select and header buttons. */
(function(){
 document.documentElement.classList.add('sb-pre');
 function boot(){
  if(document.getElementById('sb')) return;
  document.body.insertAdjacentHTML('afterbegin', '\n<aside class="sidebar sb" id="sb" aria-label="Pages">\n <div class="sb-top">\n  <div class="sb-head">\n   <button type="button" class="sb-prod" id="sb-prod">\n    <span class="sb-tile sb-tile-logo"><img src="/vault-favicon-shield-dark.png" alt="" width="36" height="36"></span>\n    <span class="sb-brandtxt">Vault Football</span>\n       </button>\n   <button type="button" class="sb-tog" id="sb-tog" aria-label="Collapse the sidebar" data-tip="Collapse"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m11 17-5-5 5-5M18 17l-5-5 5-5"/></svg></button>\n  </div>\n </div>\n <nav aria-label="Pages"><div class="sb-sec"><div class="sb-secl"><span>League</span></div><div class="sb-sel"><select id="sb-lsel" aria-label="League"></select></div></div><div class="sb-sec"><div class="sb-secl"><span>My team</span></div><button type="button" class="sb-a" data-page="overview" data-tip="My Team" title="Roster, matchup and the race"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg></span><span class="sb-l">My Team</span></button><button type="button" class="sb-a" data-page="portfolio" data-tip="Portfolio" title="Portfolio"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg></span><span class="sb-l">Portfolio</span></button><button type="button" class="sb-a" data-page="teams" data-tip="League" title="League"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 4h10v4.5a5 5 0 0 1-10 0V4z"/><path d="M12 13.5V17M8 20h8"/></svg></span><span class="sb-l">League</span></button></div><div class="sb-sec"><div class="sb-secl"><span>Draft</span></div><button type="button" class="sb-a" data-page="draft" data-tip="Draft Vault" title="Draft Vault"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 3v18"/></svg></span><span class="sb-l">Draft Vault</span></button><button type="button" class="sb-a" data-page="myrankings" data-tip="My Rankings" title="My Rankings"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg></span><span class="sb-l">My Rankings</span></button></div><div class="sb-sec"><div class="sb-secl"><span>Research</span></div><button type="button" class="sb-a" data-page="research" data-tip="Research" title="Research"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3-3"/></svg></span><span class="sb-l">Research</span></button><button type="button" class="sb-a" data-page="trade" data-tip="Trade Calc" title="Trade Calc"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 7h13l-3-3M17 17H4l3 3"/></svg></span><span class="sb-l">Trade Calc</span></button></div><div class="sb-sec"><div class="sb-secl"><span>Betting</span></div><button type="button" class="sb-a" data-page="betting" data-view="games" data-tip="Game Markets" title="Game Markets"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/></svg></span><span class="sb-l">Game Markets</span></button><button type="button" class="sb-a" data-page="betting" data-view="props" data-tip="Player Props" title="Player Props"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg></span><span class="sb-l">Player Props</span></button><button type="button" class="sb-a" data-admin-only data-page="betting" data-view="grades" data-tip="Prop Outlook" title="Prop Outlook"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 16V8M8.5 11.5 12 8l3.5 3.5"/></svg></span><span class="sb-l">Prop Outlook</span></button><button type="button" class="sb-a" data-admin-only data-page="betting" data-view="record" data-tip="Public Record" title="Public Record"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/></svg></span><span class="sb-l">Public Record</span></button><button type="button" class="sb-a" data-page="betting" data-view="calc" data-tip="Calculators" title="Calculators"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h.01M12 12h.01M16 12h.01M8 16h.01M12 16h.01M16 16h.01"/></svg></span><span class="sb-l">Calculators</span></button></div><div class="sb-sec"><div class="sb-secl"><span>Tools</span></div><button type="button" class="sb-a" id="sb-search" data-tip="Search players"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3-3"/></svg></span><span class="sb-l">Search players</span></button><button type="button" class="sb-a" id="sb-star" data-tip="Starred players"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/></svg></span><span class="sb-l">Starred players</span></button><button type="button" class="sb-a" id="sb-sync" data-tip="Resync"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16M3 12a9 9 0 0 1 15.5-6.2L21 8M3 21v-5h5M21 3v5h-5"/></svg></span><span class="sb-l">Resync</span></button><button type="button" class="sb-a" id="sb-theme" data-tip="Theme"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/></svg></span><span class="sb-l">Theme</span></button></div><div class="sb-sec"><div class="sb-secl"><span>You</span></div><button type="button" class="sb-a" id="sb-set" data-tip="Settings"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg></span><span class="sb-l">Settings</span></button><button type="button" class="sb-a" id="sb-me" data-tip="Profile"><span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg></span><span class="sb-l">Profile</span></button></div></nav>\n</aside>\n<div class="sb-scrim" id="sb-scrim"></div>\n<button type="button" class="sb-burger" id="sb-burger" aria-label="Menu"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>\n');
  

(function(){
 var B=document.body; B.classList.add('sb-on');
 var $=function(s,r){return (r||document).querySelector(s)}, $$=function(s,r){return [].slice.call((r||document).querySelectorAll(s))};
 if(!$('#sb')) return;
 function close(){B.classList.remove('sb-open')}
 var curView='games';
 window.addEventListener('vault-bet-view',function(e){
  if(e && e.detail){ curView=e.detail; setActive(); }
 });
 function setActive(){
  var on=$('.desktop-nav button.on'); var pg=$('.page.on'); var id=on?on.id.replace('nb-',''):(pg&&pg.id?pg.id.replace('page-',''):'overview');
  $$('.sb-a[data-page]').forEach(function(b){
   var p=b.getAttribute('data-page'), v=b.getAttribute('data-view');
   b.classList.toggle('on', p===id && (!v || v===curView));
  });
  if(typeof syncSubs==='function') syncSubs();
  if(typeof syncGroups==='function') syncGroups();
 }
 /* Sub-pages. The old top nav held these in dropdowns; the sidebar had only the top level. Each one reuses the
    dropdown item the app already builds (still in the DOM, nav hidden), so every view handler stays the same. */
 var IC={
  chart:'<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  swap:'<path d="M7 7h13l-3-3M17 17H4l3 3"/>',
  list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  log:'<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h4"/>',
  gauge:'<path d="M12 14l4-4"/><path d="M3.3 17a9 9 0 1 1 17.4 0"/>',
  user:'<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  bolt:'<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>',
  target:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/>',
  box:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
  flask:'<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/>',
  globe:'<path d="M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18M3 12h18"/><circle cx="12" cy="12" r="9"/>',
  grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'
 };
 /* after: parent data-page. page: its own showPage id. par/src: parent page plus the dropdown item that switches the view. */
 var SUBS=[
  {after:'overview',id:'matchup',label:'Matchup',ic:'grid',par:'overview',src:'.lc-mt-item[data-dynview="matchup"]',hideUnlessSrc:1},
  {after:'overview',id:'compare',label:'Lineup Compare',ic:'swap',page:'compare'},
  {after:'portfolio',id:'lineup',label:'Lineup Command',ic:'bolt',par:'portfolio',src:'.lc-mt-item[data-pfview="lineup"]'},
  {after:'portfolio',id:'trades',label:'Trade Center',ic:'swap',par:'portfolio',src:'.lc-mt-item[data-pfview="trades"]'},
  {after:'portfolio',id:'waivers',label:'Waiver Command',ic:'target',par:'portfolio',src:'.lc-mt-item[data-pfview="waivers"]'},
  {after:'portfolio',id:'taxi',label:'Taxi Manager',ic:'box',par:'portfolio',src:'.lc-mt-item[data-pfview="taxi"]'},
  {after:'draft',id:'mock',label:'Mock Draft',ic:'bolt',par:'draft',src:'#dv-dd-menu .lc-mt-item[data-go="mock-draft"]'},
  {after:'draft',id:'adp',label:'ADP Explorer',ic:'chart',par:'draft',src:'#dv-dd-menu .lc-mt-item[data-go="adp-explorer"]'},
  {after:'draft',id:'strategy',label:'Redraft Strategy',ic:'flask',par:'draft',src:'#dv-dd-menu .lc-mt-item[data-go="redraft-strategy"]'},
  {after:'draft',id:'seasonsim',label:'Season Sim',ic:'globe',page:'seasonsim'},
  {after:'research',id:'advstats',label:'Advanced Stats',ic:'list',page:'advstats'},
  {after:'research',id:'statcompare',label:'Player Comparison',ic:'swap',page:'statcompare'},
  {after:'research',id:'gamelogs',label:'Game Logs',ic:'log',page:'gamelogs'},
  {after:'research',id:'blueprints',label:'Offense Blueprints',ic:'gauge',page:'blueprints'},
  {after:'research',id:'playerprofile',label:'Player Profile',ic:'user',page:'playerprofile'}
 ];
 var lastAfter={};
 SUBS.forEach(function(d){
  var anchor=lastAfter[d.after]||$('.sb-a[data-page="'+d.after+'"]'); if(!anchor) return;
  var b=document.createElement('button'); b.type='button'; b.className='sb-a sb-sub'; b.setAttribute('data-sub',d.id); b.setAttribute('data-tip',d.label); b.title=d.label;
  b.innerHTML='<span class="sb-ic"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'+IC[d.ic]+'</svg></span><span class="sb-l">'+d.label+'</span>';
  anchor.insertAdjacentElement('afterend',b); lastAfter[d.after]=b; d.el=b;
  b.addEventListener('click',function(){
   if(d.page){ if(typeof showPage==='function') showPage(d.page); }
   else if(d.par==='portfolio' && typeof showPage==='function' && typeof pfSetView==='function'){
    showPage('portfolio');
    pfSetView(d.id);
   }
   else {
    var tries=0; (function go(){var t=document.querySelector(d.src); if(t){t.click()} else if(tries++<20) setTimeout(go,150); else if(typeof showPage==='function') showPage(d.par)})();
   }
   setActive(); if(innerWidth<=900) close();
  });
 });
 /* Page groups open and shut like dropdowns (design: Figma "Vault sidebar - product switcher"). The group holding
    the current page opens when you arrive on it; otherwise each group remembers the last choice (localStorage).
    League (the picker) and You stay as they are. In the collapsed icon rail every page shows (CSS ignores .shut). */
 var GKEY='vault-fb-sb-groups', gOpen={}; try{gOpen=JSON.parse(localStorage.getItem(GKEY))||{}}catch(e){}
 var SVG=function(d){return '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>'};
 var GIC={'My team':'<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  'Draft':'<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 3v18"/>',
  'Research':'<circle cx="11" cy="11" r="7"/><path d="m20 20-3-3"/>',
  'Betting':'<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  'Tools':'<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>'};
 $$('.sb-sec').forEach(function(sec){
  var l=$('.sb-secl',sec), name=l&&l.textContent.trim(); if(!name||!GIC[name]) return;
  var kids=$$('.sb-a',sec); if(!kids.length) return;
  var id='sbk-'+name.toLowerCase().replace(/\W+/g,'');
  var b=document.createElement('button'); b.type='button'; b.className='sb-secl sb-grp'; b.setAttribute('aria-controls',id); b.setAttribute('aria-expanded','true');
  b.innerHTML='<span class="sb-gt">'+SVG(GIC[name])+'</span><span class="sb-gl">'+name+'</span><span class="sb-gc">'+SVG('<path d="m6 9 6 6 6-6"/>')+'</span>';
  l.parentNode.replaceChild(b,l);
  var w=document.createElement('div'); w.className='sb-kids'; w.id=id; var k=document.createElement('div'); k.className='sb-kin'; w.appendChild(k);
  kids.forEach(function(a){k.appendChild(a)}); sec.appendChild(w); sec.classList.add('sb-grpsec'); sec.__grp=name;
  b.addEventListener('click',function(){ var open=sec.classList.contains('shut'); gOpen[name]=open; try{localStorage.setItem(GKEY,JSON.stringify(gOpen))}catch(e){} setOpen(sec,open); });
 });
 function setOpen(sec,open){ sec.classList.toggle('shut',!open); var b=$('.sb-grp',sec); if(b) b.setAttribute('aria-expanded',String(open)); }
 function syncGroups(){
  var act=null; $$('.sb-grpsec').forEach(function(sec){ if($('.sb-a.on',sec)) act=sec.__grp; });
  if(act&&act!==syncGroups.last) gOpen[act]=true;
  syncGroups.last=act;
  $$('.sb-grpsec').forEach(function(sec){ var v=gOpen[sec.__grp]; setOpen(sec, v===undefined ? sec.__grp===act : v); });
 }
 function subOn(d){
  if(d.page){ var pg=document.getElementById('page-'+d.page); return !!(pg&&pg.classList.contains('on')); }
  var par=document.getElementById('page-'+d.par), src=document.querySelector(d.src);
  if(d.id==='matchup') return !!(par&&par.classList.contains('on')&&window._rdvForceMatchup);
  if(d.par==='portfolio') return !!(par&&par.classList.contains('on')&&window._pfView===d.id);
  return !!(par&&par.classList.contains('on')&&src&&src.classList.contains('active'));
 }
 window._sbSetActive=setActive;
 function syncSubs(){
  var parentsOn={};
  SUBS.forEach(function(d){
   if(!d.el) return;
   if(d.hideUnlessSrc){
    var s=document.querySelector(d.src);
    var show=(d.id==='matchup' && typeof window._ovCanMatchup==='function')
      ? !!window._ovCanMatchup()
      : !!(s&&s.style.display!=='none');
    if(s && d.id==='matchup') s.style.display=show?'':'none';
    d.el.style.display=show?'':'none';
   }
   var on=subOn(d); d.el.classList.toggle('on',on); if(on) parentsOn[d.after]=1;
  });
  if(Object.keys(parentsOn).length) $$('.sb-a[data-page]').forEach(function(p){p.classList.remove('on')});
 }
 if(typeof window.showPage==='function'){ var _sp=window.showPage; window.showPage=function(){var r=_sp.apply(this,arguments); setTimeout(setActive,0); setTimeout(setActive,400); return r}; }
 $$('.sb-a[data-page]').forEach(function(b){
  b.addEventListener('click',function(){
   var p=b.getAttribute('data-page'), v=b.getAttribute('data-view');
   if(p==='overview'){
    try{ localStorage.setItem('vault-ov-dynview','dynasty'); }catch(e){}
    window._rdvForceMatchup=false;
   }
   if(typeof showPage==='function') showPage(p);
   if(p==='draft' && typeof window.dvShowBoard==='function') window.dvShowBoard();
   if(v){ curView=v; var tries=0; (function go(){var t=document.querySelector('.lc-mt-item[data-view="'+v+'"]'); if(t){t.click()} else if(tries++<20) setTimeout(go,150)})(); }
   setActive(); if(innerWidth<=900) close();
  });
 });
 $('#sb-tog').addEventListener('click',function(){B.classList.toggle('sb-rail'); this.setAttribute('data-tip',B.classList.contains('sb-rail')?'Expand':'Collapse')});
 $('#sb-burger').addEventListener('click',function(){B.classList.add('sb-open')});
 $('#sb-scrim').addEventListener('click',close);
 function me(){try{openConnect()}catch(e){} close()}
 $('#sb-me').addEventListener('click',me);
 $('#sb-set').addEventListener('click',function(){try{openSettingsDrawer()}catch(e){try{openConnect()}catch(_){}} close()});
 [['#sb-search','.gn-search'],['#sb-star','#watch-header-btn'],['#sb-sync','#resync-btn'],['#sb-theme','#theme-toggle']].forEach(function(m){
  $(m[0]).addEventListener('click',function(){var t=$(m[1]); if(t) t.click(); if(innerWidth<=900&&m[0]!=='#sb-theme') close()});
 });
 var navEl=$('#header-nav'); if(navEl) new MutationObserver(setActive).observe(navEl,{subtree:true,attributes:true,attributeFilter:['class']});
 var src=$('#header-league-select'), dst=$('#sb-lsel');
 function mirror(){ if(!src) return; dst.innerHTML=src.innerHTML; dst.value=src.value; setActive(); }
 if(src){ mirror(); new MutationObserver(mirror).observe(src,{childList:true,subtree:true}); src.addEventListener('change',mirror);
  dst.addEventListener('change',function(){
   src.value=dst.value;
   if(typeof src.onchange==='function' || src.getAttribute('onchange')){
    src.dispatchEvent(new Event('change',{bubbles:true}));
   } else {
    try{switchGlobalLeague(dst.value)}catch(e){}
   }
  }); }
 function nm(){var n=$('#user-display-name'); if(n&&n.textContent.trim()){ $('#sb-me .sb-l').textContent=n.textContent.trim() }}
 nm(); var un=$('#user-display-name'); if(un) new MutationObserver(nm).observe(un,{childList:true,characterData:true,subtree:true});
 var sl=$('#slbl'); function sy(){ var t=sl?sl.textContent.trim():''; $('#sb-sync .sb-l').textContent='Resync'+(t?' · '+t.toLowerCase():''); }
 sy(); if(sl) new MutationObserver(sy).observe(sl,{childList:true,characterData:true,subtree:true});
 setActive();
})();


 }
 if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',boot); else boot();
})();
