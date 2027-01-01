// Props Table, Outlier layout (render_app.py inlines this at /*PROPS_BOARD_JS*/).
// One row per prop AND side, colored hit-rate tiles, opponent rank by position, Vault's projection, fair and edge,
// and a Filters sheet whose venue switches re-pick the best price. A row opens in place (the prop page's summary
// strip and a hit-rate chart); Open full page goes to the prop's own page
// (#propboard/<player>/<stat>/<o|u>): game-log chart against the line and Vault's projection, the Vault model card,
// every price, and a bet tracker that saves through pvMkBet into My Bets. Every number comes from the page's own
// pricing (priceRow, scOf, logsOf, hitRate): nothing here prices a prop.
window.PBX = (() => {
  const LS = 'nba-pbx-f';
  try{ localStorage.removeItem('nba-pbx-classic'); }catch(e){}   // the classic table is gone; forget a saved choice of it
  const FDEF = {ven: {book: 1, kalshi: 1, poly: 1, pickem: 1}, gate: 'any', minEdge: null, minGap: null, minL10: null, oppFav: false, oMin: '', oMax: '', healthy: false, starters: false, moved: 'any', watch: false, sig: 'any', agree: null, lvl: null, grade: null, maxEdge: null, paceL10: null, astAll: null, mktMin: null, mktMax: null, s0Min: null, startMax: null, mpgMax: null};
  const load = () => { try{ const f = JSON.parse(localStorage.getItem(LS)); return f ? {...FDEF, ...f, ven: {...FDEF.ven, ...(f.ven || {})}} : JSON.parse(JSON.stringify(FDEF)); }catch(e){ return JSON.parse(JSON.stringify(FDEF)); } };
  const S = {stat: 'all', side: 'all', game: 'all', q: '', sort: 'edge', dir: -1, limit: 60, fOpen: false, f: load(), open: null, mPreset: null};
  const save = () => { try{ localStorage.setItem(LS, JSON.stringify(S.f)); }catch(e){} };
  // a watch remembers the side it was starred on (over or under); one saved before that remembers both
  const watched = (r, side) => { const w = pvW[pvKey(r)]; return !!w && (!w.side || w.side === side); };

  const VEN = [['book', 'Sportsbooks'], ['kalshi', 'Kalshi'], ['poly', 'Polymarket'], ['pickem', "Pick'em"]];
  const BK = {DraftKings: ['DK', '#53d337', '#0a1f05'], FanDuel: ['FD', '#1493ff', '#fff'], BetMGM: ['MGM', '#b39256', '#fff'], bet365: ['365', '#127a4b', '#fff'], BetRivers: ['BR', '#1b3d6d', '#fff'],
    Fanatics: ['FN', '#e11d2b', '#fff'], Caesars: ['CZR', '#0f3b33', '#e8c770'], Pinnacle: ['PIN', '#f26b21', '#fff'], Kalshi: ['K', '#00b386', '#fff'], Polymarket: ['PM', '#2e5bff', '#fff'],
    PrizePicks: ['PP', '#7b3fe4', '#fff'], prizepicks: ['PP', '#7b3fe4', '#fff'], Underdog: ['UD', '#f7c600', '#1a1500'], underdog: ['UD', '#f7c600', '#1a1500'], Sleeper: ['SL', '#1f2a44', '#7cf0ff'], sleeper: ['SL', '#1f2a44', '#7cf0ff']};
  const bkChip = n => { const b = BK[n] || [String(n || '?').slice(0, 2).toUpperCase(), '#555', '#fff']; return `<span class="pbx-bk" style="background:${b[1]};color:${b[2]}" title="${esc(PKN[n] || n)}">${b[0]}</span>`; };
  // logo files live in nba/img/books/<slug>.svg; a book is listed in BK_LOGO once its file exists, otherwise it keeps the text badge above
  const BK_LOGO = {ext: 'svg', have: []}, bkSlug = n => String(n || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const bkLogo = n => BK_LOGO.have.includes(bkSlug(n)) ? `<img class="pbx-bkl" src="img/books/${bkSlug(n)}.${BK_LOGO.ext}" alt="${esc(PKN[n] || n)}" title="${esc(PKN[n] || n)}" height="22" loading="lazy">` : bkChip(n);
  const pToAm = p => p >= .5 ? -Math.round(100 * p / (1 - p)) : Math.round(100 * (1 - p) / p);
  const fmtAm = a => (a > 0 ? '+' : '') + a;
  const amNum = x => { if (x == null || x === '') return null; const n = +String(x).replace('−', '-'); return isFinite(n) && n !== 0 ? n : null; };
  const sgn = (x, d = 1) => { if (x == null) return '-'; const v = +x.toFixed(d); return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(d); };
  const pc0 = x => x == null ? '-' : Math.round(x * 100) + '%';
  const ord = n => n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');
  const isOver = s => /^(over|yes)$/i.test(s);
  const famOf = c => c.venue === 'kalshi' ? 'kalshi' : c.venue === 'pickem' ? 'pickem' : c.bk === 'Polymarket' ? 'poly' : 'book';
  const WIN = [['L5', 'L5'], ['L10', 'L10'], ['L20', 'L20'], ['H2H', 'H2H'], ['S0', ''], ['S1', '']];
  const szn = y => `${String(y - 1).slice(2)}-${String(y).slice(2)}`;

  // opponent rank by position group: this season's per-game total allowed to guards / forwards / centers, 1st = fewest
  let RK = null;
  function ranks(){
    if (RK || !GL) return RK;
    const SEA = GL.current_season, agg = {}, games = {};
    for (const [pid, rows] of Object.entries(GL.players)){
      const grp = PIDX[pid] && PIDX[pid].p && (PIDX[pid].p.grp || PIDX[pid].p.pos); if (!grp) continue;
      for (const r of rows){ if (r[1] !== SEA || r[4]) continue; const t = GL.teams[r[2]]; (games[t] = games[t] || new Set()).add(r[0]);
        for (const s of ['pts', 'reb', 'ast', '3pm', 'stl', 'blk', 'tov', 'pra', 'pr', 'pa', 'ra', 'sb']){ const k = `${t}|${grp}|${s}`; agg[k] = (agg[k] || 0) + gval(r, s); } }
    }
    RK = {};
    const teams = Object.keys(games).filter(t => D.teams[t]);
    for (const grp of ['G', 'F', 'C']) for (const s of ['pts', 'reb', 'ast', '3pm', 'stl', 'blk', 'tov', 'pra', 'pr', 'pa', 'ra', 'sb']){
      teams.map(t => [t, (agg[`${t}|${grp}|${s}`] || 0) / games[t].size]).sort((a, b) => a[1] - b[1]).forEach(([t, v], i) => { RK[`${t}|${grp}|${s}`] = [i + 1, v, games[t].size]; });
    }
    return RK;
  }
  // the opponent's L10 pace rank (team_ranks.json, 30 = fastest) must sit in the top N for the side: the fast end for an over, the slow end for an under.
  // Exact mirror of preset_fail in scripts/build_prop_grades.py (prk >= 31 - N for an over, prk <= N for an under); a missing rank fails.
  const paceAligned = (opp, side, n) => { const T = opp && trGet(), z = T && T.teams[opp] && T.teams[opp].L10 && T.teams[opp].L10.pace, rk = z ? z[0] : null; return rk != null && (side === 'o' ? rk >= 31 - n : rk <= n); };
  const astAligned = (opp, side, n) => { const T = opp && trGet(), z = T && T.teams[opp] && T.teams[opp].all && T.teams[opp].all.ast, rk = z ? z[0] : null; return rk != null && (side === 'o' ? rk >= 31 - n : rk <= n); };
  const oppGood = (rk, side) => !rk ? 0 : side === 'o' ? (rk >= 21 ? 1 : rk <= 10 ? -1 : 0) : (rk <= 10 ? 1 : rk >= 21 ? -1 : 0);

  // rows: one per prop and side, rebuilt when the board changes
  let cacheKey = null, ROWS = [];
  const num = v => typeof v === 'number' && !Number.isFinite(v) ? null : v ?? null;      // NaN and Infinity count as missing
  // A prop with no Vault projection has no fair, so priceRow makes no candidates for it. Its real prices at the line still list, with no edge and no gate.
  function priceOnly(r, side){
    if (r.mu != null) return [];
    const mk = (venue, bk, line, o, u, t) => ({venue, bk, side: side === 'o' ? 'Over' : 'Under', line, price: (side === 'o' ? o : u) ?? null, edge: null, fair: null, g: 'no-go', t});
    return [...(r.books || []).map(b => mk('book', b.bk, b.line, b.o, b.u, null)), ...(r.pk || []).map(k => mk('pickem', k.app, k.line, k.o, k.u, k.t))].filter(c => c.line === r.line);
  }
  // best first: by edge, and prices with no edge after them, cheapest first
  const worth = c => num(c.edge) ?? -10 - (amP(c.price) ?? 1);
  // lockedOnly: just the games frozen at the lock (B.locks), tipped or not, uncached: the Track Record's night list reads tonight's locked props from it
  function build(B, lockedOnly){
    const key = `${B.t}|${(B.props || []).length}|${priceVer}`; if (!lockedOnly && key === cacheKey) return ROWS;
    const out = [], cache = {}, games = B.games || [], now = Date.now() / 1000, rk = ranks();
    if (!lockedOnly){ cacheKey = key; ROWS = out; }
    for (const e of B.props || []){
      if (!PR.variance[e.s]) continue;
      const g = games.find(x => String(x.id) === String(e.g));
      if (lockedOnly ? !(g && B.locks && B.locks[String(g.id)]) : (g && g.tip <= now)) continue;     // a tipped game's pre-tip prices are not bettable
      let r; try{ r = priceRow(e, cache); }catch(err){ continue; }
      if (r.line == null) continue;
      r.game = g;
      const sc = scOf(r), grp = PIDX[e.p] && PIDX[e.p].p && (PIDX[e.p].p.grp || PIDX[e.p].p.pos);
      const opp = g ? (r.team === g.home ? g.away : g.home) : null, orank = rk && opp && grp ? rk[`${opp}|${grp}|${e.s}`] : null;
      for (const side of ['o', 'u']){
        const fams = {};
        for (const c of r.all || []){ if (c.line !== r.line || num(c.edge) == null || isOver(c.side) !== (side === 'o')) continue; const f = famOf(c); if (!fams[f] || c.edge > fams[f].edge) fams[f] = c; }
        const po = priceOnly(r, side);
        for (const c of po){ const f = famOf(c); if (!fams[f] || worth(c) > worth(fams[f])) fams[f] = c; }
        out.push({r, po, sc, side, fams, rec: r.rec ? r.rec[side] || null : null, g, opp, grp, orank, fair: r.fair == null ? null : side === 'o' ? r.fair : 1 - r.fair,
          diff: r.mu == null ? null : side === 'o' ? r.mu - r.line : r.line - r.mu, h: null});
      }
    }
    return out;
  }
  function hits(x){
    if (x.h) return x.h;
    const r = x.r, line = r.line, all = (r._logs || (r._logs = logsOf(r))).all, side = x.side;
    const rate = gl => { const h = hitRate(gl, r.e.s, line); if (!h.n) return null; const n = side === 'o' ? h.over : gl.filter(g => gval(g, r.e.s) < line).length; return {n: h.n, h: n, pct: n / h.n}; };
    return x.h = {L5: rate(windowGames(r, 'L5').gl), L10: rate(windowGames(r, 'L10').gl), L20: rate(windowGames(r, 'L20').gl), H2H: rate(windowGames(r, 'H2H').gl),
      S0: rate(all.filter(g => g[1] === GL.current_season)), S1: rate(all.filter(g => g[1] === GL.current_season - 1))};
  }
  // Market chance on this side, and what the player's own earlier games say: exact mirror of prior_use in scripts/build_prop_grades.py.
  // Season numbers need 5 games this season, the start share needs 10 games; anything short is null, and a null fails its filter.
  const sideMkt = x => x.r.mkt == null ? null : x.side === 'o' ? x.r.mkt : 1 - x.r.mkt;
  function useOf(x){
    if (x._use) return x._use;
    const r = x.r, gl = (r._logs || (r._logs = logsOf(r))).all.filter(z => !z[4]), cur = gl.filter(z => z[1] === GL.current_season), o = {hit: null, mpg: null, st10: null};
    if (cur.length >= 5){
      o.mpg = cur.reduce((a, z) => a + z[5], 0) / cur.length;
      if (r.line != null) o.hit = cur.filter(z => x.side === 'o' ? gval(z, r.e.s) > r.line : gval(z, r.e.s) < r.line).length / cur.length;
    }
    const st = gl.slice(0, 10).map(z => z[START_I]).filter(v => v != null);
    if (st.length === 10) o.st10 = st.reduce((a, v) => a + v, 0) / 10;
    return x._use = o;
  }
  const atLeast = (v, pct) => v != null && v * 100 >= pct - 1e-7, atMost = (v, pct) => v != null && v * 100 <= pct + 1e-7;
  function pick(x){                                   // the best price on this side among the venues the filter allows
    const v = S.f.ven, c = Object.entries(x.fams).filter(([f]) => v[f] && f !== 'pickem').map(([, c]) => c).sort((a, b) => worth(b) - worth(a));
    x.best = c[0] || null; x.pk = v.pickem ? x.fams.pickem || null : null; x.nb = c.length;
    x.edge = x.best ? num(x.best.edge) : null; x.gate = x.best ? x.best.g : null;
  }
  const priceTxt = c => !c ? null : c.venue === 'kalshi' ? fmtAm(pToAm(c.price)) : c.price == null ? 'flat' : String(c.price);
  const amOf = c => !c ? null : c.venue === 'kalshi' ? pToAm(c.price) : amNum(c.price);

  function fActive(){
    const f = S.f, o = [];
    if (VEN.some(([k]) => !f.ven[k])) o.push(['ven', 'Venues: ' + VEN.filter(([k]) => f.ven[k]).map(x => x[1]).join(', ')]);
    if (f.gate !== 'any') o.push(['gate', f.gate === 'go' ? 'Passing gates' : 'Go or watch']);
    if (f.minEdge != null) o.push(['minEdge', f.minEdge === 0 ? 'Positive edge' : `Edge ${f.minEdge}%+`]);
    if (f.maxEdge != null) o.push(['maxEdge', `Edge under ${f.maxEdge}%`]);
    if (f.minGap != null) o.push(['minGap', `Projection ${f.minGap}+ past line`]);
    if (f.minL10 != null) o.push(['minL10', `L10 ${f.minL10}%+`]);
    if (f.oppFav) o.push(['oppFav', 'Soft matchup']);
    if (f.oMin !== '' || f.oMax !== '') o.push(['odds', `Odds ${f.oMin || 'any'} to ${f.oMax || 'any'}`]);
    if (f.healthy) o.push(['healthy', 'No injury tag']);
    if (f.starters) o.push(['starters', 'Starters only']);
    if (f.watch) o.push(['watch', 'Watching only']);
    if (f.sig !== 'any') o.push(['sig', {strong: 'Signals: Strong', lean: 'Signals: Lean or Strong', notag: 'Signals: not Against'}[f.sig] || 'Signals']);
    if (f.grade != null) o.push(['grade', f.grade >= 7 ? 'Grade A+' : `Grade ${grName(f.grade)} or better`]);
    if (f.agree != null) o.push(['agree', f.agree === 5 ? 'All 5 checks agree' : `${f.agree}+ of 5 checks agree`]);
    if (f.lvl != null) o.push(['lvl', f.lvl === -1 ? 'Props Sim L1 only' : f.lvl === 4 ? 'Props Sim L4' : `Props Sim L${f.lvl}+`]);
    if (f.paceL10 != null) o.push(['paceL10', `Opponent L10 pace top ${f.paceL10}`]);
    if (f.astAll != null) o.push(['astAll', `Opponent assists allowed top ${f.astAll}`]);
    if (f.mktMin != null) o.push(['mktMin', `Market chance ${f.mktMin}%+`]);
    if (f.mktMax != null) o.push(['mktMax', `Market chance ${f.mktMax}% or less`]);
    if (f.s0Min != null) o.push(['s0Min', `Season hit rate ${f.s0Min}%+`]);
    if (f.startMax != null) o.push(['startMax', `Started ${f.startMax / 10} or fewer of last 10`]);
    if (f.mpgMax != null) o.push(['mpgMax', `${f.mpgMax} minutes a game or less`]);
    if (f.moved !== 'any') o.push(['moved', f.moved === 'with' ? 'Line moved toward side' : 'Line moved against side']);
    return o;
  }
  function fClear(k){ const f = S.f; if (k === 'ven') f.ven = {...FDEF.ven}; else if (k === 'odds'){ f.oMin = ''; f.oMax = ''; } else f[k] = FDEF[k]; save(); }

  const SORTS = {
    prop: x => x.r.name, line: x => x.r.line, odds: x => x.edge, proj: x => x.diff, fair: x => x.fair, edge: x => x.edge,
    sig: x => { const g = rowSig(x); return g && (x.side === 'o' ? 'O' : 'U') === g.ms ? g.kf - g.ka / 10 : null; },
    grade: x => { const g = rowGrade(x); return g && g.over === (x.side === 'o') ? Math.abs(g.t) + (g.t ? 0 : -.5) : null; },
    lv: x => { const g = rowSig(x); return g && (x.side === 'o' ? 'O' : 'U') === g.ms ? g.lv : null; },
    min: x => { const m = minInfo(x); return m ? Math.abs(m.d) : null; },
    opp: x => x.orank ? (x.side === 'o' ? x.orank[0] : 31 - x.orank[0]) : null,
    L5: x => (hits(x).L5 || {}).pct, L10: x => (hits(x).L10 || {}).pct, L20: x => (hits(x).L20 || {}).pct, H2H: x => (hits(x).H2H || {}).pct, S0: x => (hits(x).S0 || {}).pct, S1: x => (hits(x).S1 || {}).pct,
  };
  // the prop's signal verdict for the list (the line move is context and not counted, so no line history is needed here)
  const rowSig = x => x.r._sig !== undefined ? x.r._sig : (x.r._sig = sigOf(x, (x.r._logs || (x.r._logs = logsOf(x.r))).all.filter(z => !z[4]), null));
  function filtered(rows){
    const q = S.q.trim().toLowerCase(), f = S.f, oMin = amNum(f.oMin), oMax = amNum(f.oMax), preOn = !!S.mPreset;
    rows.forEach(pick);
    const out = rows.filter(x => {
      const r = x.r;
      if (!((S.stat === 'all' || r.e.s === S.stat) && (S.side === 'all' || x.side === S.side) && (S.game === 'all' || String(r.e.g) === S.game) && (!q || r.name.toLowerCase().includes(q)))) return false;
      if (!x.best && !x.pk) return false;
      if (preOn){
        if (r.leanHold) return false;
        if ((r._logs || (r._logs = logsOf(r))).all.filter(z => !z[4]).length < 8) return false;
        if (!r.rec && !(r.pk && r.pk.length)) return false;
      }
      if (f.gate === 'go' && x.gate !== 'go') return false;
      if (f.gate === 'gw' && x.gate !== 'go' && x.gate !== 'watch') return false;
      const ed = preOn ? (x.rec && (x.side === 'o' ? r.pm > .5 : r.pm <= .5) ? x.rec.edge : null) : x.edge;
      if (f.minEdge != null && !(ed != null && ed > 0 && ed * 100 >= f.minEdge - 1e-9)) return false;
      if (f.maxEdge != null && !(ed != null && ed * 100 < f.maxEdge - 1e-9)) return false;
      if (f.minGap != null && !(x.diff != null && x.diff >= f.minGap)) return false;
      if (f.minL10 != null){ const h = hits(x).L10; if (!h || h.pct * 100 < f.minL10) return false; }
      if (f.paceL10 != null && !paceAligned(x.opp, x.side, f.paceL10)) return false;
      if (f.astAll != null && !astAligned(x.opp, x.side, f.astAll)) return false;
      if (f.mktMin != null && !atLeast(sideMkt(x), f.mktMin)) return false;
      if (f.mktMax != null && !atMost(sideMkt(x), f.mktMax)) return false;
      if (f.s0Min != null && !atLeast(useOf(x).hit, f.s0Min)) return false;
      if (f.startMax != null && !atMost(useOf(x).st10, f.startMax)) return false;
      if (f.mpgMax != null){ const m = useOf(x).mpg; if (m == null || m > f.mpgMax + 1e-9) return false; }
      if (f.oppFav && !(x.orank && oppGood(x.orank[0], x.side) > 0)) return false;
      if (oMin != null || oMax != null){ const a = preOn ? (x.rec && (x.side === 'o' ? r.pm > .5 : r.pm <= .5) ? amNum(x.rec.price) : null) : amOf(x.best); if (a == null) return false; if (oMin != null && amP(a) > amP(oMin) + 1e-9) return false; if (oMax != null && amP(a) < amP(oMax) - 1e-9) return false; }
      if (f.healthy && r.inj && !/^available$/i.test(r.inj)) return false;
      if (f.starters && r.lu !== 's') return false;
      if (f.watch && !watched(r, x.side)) return false;
      if (f.sig !== 'any' || f.agree != null || f.lvl != null){               // signals describe the model's side: the other side of the prop never passes
        const S2 = rowSig(x); if (!S2 || (x.side === 'o' ? 'O' : 'U') !== S2.ms) return false;
        if (f.sig === 'strong' && S2.tier !== 'strong') return false;
        if (f.sig === 'lean' && S2.tier !== 'strong' && S2.tier !== 'lean') return false;
        if (f.sig === 'notag' && S2.tier === 'against') return false;
        if (f.agree != null && S2.kf < f.agree) return false;
        if (f.lvl === -1 ? S2.lv !== 1 : f.lvl != null && S2.lv < f.lvl) return false;     // -1 is the Sim L1-only gate (build_prop_grades.py p_lv == -1)
      }
      if (f.grade != null){ const G2 = rowGrade(x); if (!G2 || G2.over !== (x.side === 'o') || Math.abs(G2.t) < f.grade) return false; }      // the grade sits on the side its points favour
      if (f.moved !== 'any'){ const d = x.sc.dm; if (!d) return false; if ((f.moved === 'with') !== (x.side === 'o' ? d < 0 : d > 0)) return false; }   // a falling line makes the over easier
      return true;
    });
    const g = SORTS[S.sort] || SORTS.edge, dir = S.sort === 'prop' ? 1 : S.dir;
    out.sort((a, b) => { const p = num(g(a)), q2 = num(g(b)); if (p == null || q2 == null) return (p == null) - (q2 == null); return (typeof p === 'string' ? p.localeCompare(q2) : p - q2) * dir; });
    return out;
  }

  // ── cells ──
  const hcls = h => !h ? 'na' : h.pct >= .7 ? 'h3' : h.pct >= .6 ? 'h2' : h.pct > .5 ? 'h1' : h.pct === .5 ? '' : h.pct > .4 ? 'l1' : h.pct > .3 ? 'l2' : 'l3';
  const face = x => `<span class="pbx-face"><span class="hs"><b>${esc(initials(x.r.name))}</b><img src="${phSrc(x.r.e.p)}" alt="" loading="lazy" onerror="this.remove()"></span>${PH && PH.logos && PH.logos[x.r.team] ? `<span class="lo"><img src="${PH.logos[x.r.team]}" alt=""></span>` : ''}</span>`;
  const injTag = r => { const i = r.inj && !/^available$/i.test(r.inj) ? r.inj : r.lu === 'X' ? 'Inactive' : ''; if (!i) return ''; return `<span class="pbx-tag ${/out|inactive/i.test(i) ? 'out' : ''}" title="${esc(i)}">${/^question/i.test(i) ? 'Q' : /^probable/i.test(i) ? 'P' : /^doubt/i.test(i) ? 'D' : esc(i)}</span>`; };
  // Minutes: the game model's projected minutes beside the player's average over his last 10 games played (both stored; no threshold, just the gap).
  // The minutes autopsy (docs/minutes-autopsy-and-implied-results.md) found rotation changes cause 31% of 8-minute misses on 5% of games, so a big gap is the thing to look at.
  const minInfo = x => { const r = x.r; if (x._mi !== undefined) return x._mi; let o = null;
    if (r.min != null && r.min > 0){ const gl = windowGames(r, 'L10').gl.filter(g => !g[4] && g[5] > 0); if (gl.length >= 3){ const avg = gl.reduce((a, g) => a + g[5], 0) / gl.length; o = {pm: r.min, avg, n: gl.length, d: r.min - avg}; } }
    return x._mi = o; };

  function filterPanel(){
    const f = S.f, o = (k, v, l, on) => `<button type="button" class="pbx-fopt${on ? ' on' : ''}" data-f="${k}" data-v="${v}" aria-pressed="${!!on}">${l}</button>`;
    return `
      <section class="fs"><h3>Venues you can bet</h3><div>${VEN.map(([k, l]) => o('ven', k, l, f.ven[k])).join('')}</div></section>
      <section class="fs"><h3>Gates</h3><div>${o('gate', 'any', 'Any', f.gate === 'any')}${o('gate', 'gw', 'Go or watch', f.gate === 'gw')}${o('gate', 'go', 'Go only', f.gate === 'go')}</div></section>
      <section class="fs"><h3>Edge after fees</h3><div>${o('minEdge', 'null', 'Any', f.minEdge == null)}${[0, 1, 2, 3, 5].map(v => o('minEdge', v, v ? v + '%+' : 'Above 0', f.minEdge === v)).join('')}</div></section>
      <section class="fs"><h3>Edge cap</h3><div>${o('maxEdge', 'null', 'None', f.maxEdge == null)}${[3, 5, 10].map(v => o('maxEdge', v, 'Under ' + v + '%', f.maxEdge === v)).join('')}</div></section>
      <section class="fs"><h3>Vault projection past line</h3><div>${o('minGap', 'null', 'Any', f.minGap == null)}${[.5, 1, 2, 3].map(v => o('minGap', v, '+' + v, f.minGap === v)).join('')}</div></section>
      <section class="fs"><h3>L10 hit rate</h3><div>${o('minL10', 'null', 'Any', f.minL10 == null)}${[50, 60, 70, 80].map(v => o('minL10', v, v + '%+', f.minL10 === v)).join('')}</div></section>
      <section class="fs"><h3>Best odds (American)</h3><div class="rng"><input data-fodds="oMin" placeholder="-200" value="${esc(f.oMin)}" aria-label="Shortest price">to<input data-fodds="oMax" placeholder="+200" value="${esc(f.oMax)}" aria-label="Longest price"></div></section>
      <section class="fs"><h3>Line move since open</h3><div>${o('moved', 'any', 'Any', f.moved === 'any')}${o('moved', 'with', 'Toward side', f.moved === 'with')}${o('moved', 'against', 'Against side', f.moved === 'against')}</div></section>
      <section class="fs"><h3>Prop signals (model's side)</h3><div>${o('sig', 'any', 'Any', f.sig === 'any')}${o('sig', 'strong', 'Strong', f.sig === 'strong')}${o('sig', 'lean', 'Lean or Strong', f.sig === 'lean')}${o('sig', 'notag', 'Not Against', f.sig === 'notag')}</div></section>
      <section class="fs"><h3>Prop grade (v3)</h3><div>${o('grade', 'null', 'Any', f.grade == null)}${[4, 5, 6].map(v => o('grade', v, grName(v) + ' or better', f.grade === v)).join('')}${o('grade', 7, 'A+', f.grade === 7)}</div></section>
      <section class="fs"><h3>Checks agreeing (of 5)</h3><div>${o('agree', 'null', 'Any', f.agree == null)}${[1, 2, 3, 4].map(v => o('agree', v, v + '+', f.agree === v)).join('')}${o('agree', 5, 'All 5', f.agree === 5)}</div></section>
      <section class="fs"><h3>Props Sim level (model's side)</h3><div>${o('lvl', 'null', 'Any', f.lvl == null)}${o('lvl', -1, 'L1 only', f.lvl === -1)}${[2, 3].map(v => o('lvl', v, `L${v}+`, f.lvl === v)).join('')}${o('lvl', 4, 'L4', f.lvl === 4)}</div></section>
      <section class="fs"><h3>Opponent rankings: L10 pace (top N for the side)</h3><div>${o('paceL10', 'null', 'Any', f.paceL10 == null)}${[5, 8, 10, 12].map(v => o('paceL10', v, 'Top ' + v, f.paceL10 === v)).join('')}</div></section>
      <section class="fs"><h3>Opponent rankings: assists allowed (top N for the side)</h3><div>${o('astAll', 'null', 'Any', f.astAll == null)}${[5, 6, 8, 10].map(v => o('astAll', v, 'Top ' + v, f.astAll === v)).join('')}</div></section>
      <section class="fs"><h3>Market chance, at least</h3><div>${o('mktMin', 'null', 'Any', f.mktMin == null)}${[50, 55, 60, 62, 65].map(v => o('mktMin', v, v + '%+', f.mktMin === v)).join('')}</div></section>
      <section class="fs"><h3>Market chance, at most</h3><div>${o('mktMax', 'null', 'Any', f.mktMax == null)}${[60, 65, 68, 75].map(v => o('mktMax', v, v + '%', f.mktMax === v)).join('')}</div></section>
      <section class="fs"><h3>Season hit rate</h3><div>${o('s0Min', 'null', 'Any', f.s0Min == null)}${[50, 60, 70, 80].map(v => o('s0Min', v, v + '%+', f.s0Min === v)).join('')}</div></section>
      <section class="fs"><h3>Starts in his last 10</h3><div>${o('startMax', 'null', 'Any', f.startMax == null)}${[0, 30, 50].map(v => o('startMax', v, v ? `${v / 10} or fewer` : 'None', f.startMax === v)).join('')}</div></section>
      <section class="fs"><h3>Minutes a game</h3><div>${o('mpgMax', 'null', 'Any', f.mpgMax == null)}${[18, 24, 30].map(v => o('mpgMax', v, `${v} or less`, f.mpgMax === v)).join('')}</div></section>
      <section class="fs"><h3>Player and matchup</h3><div>${o('oppFav', 1, 'Soft matchup', f.oppFav)}${o('healthy', 1, 'No injury tag', f.healthy)}${o('starters', 1, 'Starters only', f.starters)}${o('watch', 1, '★ Watching only', f.watch)}</div></section>`;
  }

  // ── prop detail page (#propboard/<player id>/<stat>/<o|u>) ──
  const DS = {win: 'L10', med: false, rtab: 'matchup', T: null, bar: null, n: 15, fo: false, rw: 'all', rf: {}, rng: {}, sp: {}, sim: 'role', ft: 'sug'};
  const MIN_I = 5, START_I = 21;                     // START_I: 1 when he started (game-log column 21; rows built before it existed have none)
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'], monOf = z => new Date(z[0] * 864e5).getUTCMonth();
  const routeOf = () => { const m = /^#propboard\/(\d+)\/([a-z0-9]+)\/([ou])$/i.exec(location.hash); return m ? {pid: +m[1], s: m[2].toLowerCase(), side: m[3].toLowerCase()} : null; };
  const goProp = (pid, s, side) => { location.hash = `#propboard/${pid}/${s}/${side}`; };
  const avg = a => a.length ? a.reduce((x, y) => x + y, 0) / a.length : null;
  const med = a => { if (!a.length) return null; const b = a.slice().sort((x, y) => x - y), m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; };
  const f1 = v => v == null ? '-' : fmt(v);
  function winGl(all, w, opp){
    const SEA = GL.current_season;
    if (w === 'ALL') return all;
    if (w === 'N') return all.slice(0, DS.n);
    return w === 'L5' ? all.slice(0, 5) : w === 'L10' ? all.slice(0, 10) : w === 'L20' ? all.slice(0, 20) : w === 'H2H' ? all.filter(g => GL.teams[g[2]] === opp)
      : w === 'S0' ? all.filter(g => g[1] === SEA) : all.filter(g => g[1] === SEA - 1);
  }
  // ── opponent rankings (data/team_ranks.json, build_team_ranks.py) and the game-stat ranges of the data-dive Filters panel ──
  // Rank 30 is always the friendliest side for an over (fastest pace, the most allowed, the worst defense). Ranks are as of today, not as of each game.
  let TRK;                                            // undefined = not asked yet, 'loading', null = unavailable, else the file
  function trEmbedded(){                              // embedded copy (render_app.py TRANKS0): no fetch lag. Read lazily, never at load, so declaration order cannot throw
    try { return typeof TRANKS0 !== 'undefined' && TRANKS0 && TRANKS0.teams ? TRANKS0 : null; } catch (e) { return null; }
  }
  function trGet(){
    if (TRK !== undefined) return TRK === 'loading' ? null : TRK;
    const emb = trEmbedded();
    if (emb) { TRK = emb; return TRK; }
    TRK = 'loading';
    const raw = `https://raw.githubusercontent.com/${typeof H0 !== 'undefined' && H0 && H0.repo ? H0.repo : 'Putput12-JP/Vault-Fantasy'}/main/nba/data/team_ranks.json`;
    fetch('data/team_ranks.json', {cache: 'no-store'}).then(r => r.ok ? r.json() : Promise.reject()).catch(() => fetch(raw, {cache: 'no-store'}).then(r => r.ok ? r.json() : null).catch(() => null))
      .then(j => { TRK = j && j.teams ? j : null; if (routeOf()) rerender(); });
    return null;
  }
  // closing prop lines of every player (data/similar_closes.json, build_similar_closes.py): the only per-game lines stored for players other than the one on screen
  let SCL;
  function sclGet(){
    if (SCL !== undefined) return SCL === 'loading' ? null : SCL;
    SCL = 'loading';
    const raw = `https://raw.githubusercontent.com/${typeof H0 !== 'undefined' && H0 && H0.repo ? H0.repo : 'Putput12-JP/Vault-Fantasy'}/main/nba/data/similar_closes.json`;
    fetch('data/similar_closes.json', {cache: 'no-store'}).then(r => r.ok ? r.json() : Promise.reject()).catch(() => fetch(raw, {cache: 'no-store'}).then(r => r.ok ? r.json() : null).catch(() => null))
      .then(j => { SCL = j && j.p ? j : null; if (routeOf()) rerender(); });
    return null;
  }
  // [key, label, game-log column] for the ranges on what the player did in the game (known only after the game)
  const RNG = [['min', 'Minutes', 5], ['fga', 'FGA', 14], ['tpa', '3PA', 17], ['fta', 'FTA', 16]];   // columns of the game-log row (GI.min / fga / tpa / fta)
  // the opponent's rank on one chip: the team files for the measured ones, the position table for Position (this stat, this player's position group)
  const rankOf = (t, m, grp, s) => {
    if (m === 'pos'){ const rk = ranks(), z = rk && grp ? rk[`${t}|${grp}|${s}`] : null; return z ? z[0] : null; }
    const T = TRK && TRK !== 'loading' && TRK.teams[t], z = T && (T[DS.rw] || T.all)[m]; return z ? z[0] : null;
  };
  const rkCls = n => n == null ? '' : n >= 21 ? 'pos' : n <= 10 ? 'neg' : '';
  // Made-vs-attempted stats get a ghost outline for the attempts (same unit, so it shares the axis).
  const GHOST = {'3pm': 'tpa', fgm: 'fga', ftm: 'fta'};
  // Short names for the numbers printed inside stacked segments.
  const SEG = {pts: 'P', reb: 'R', ast: 'A', stl: 'S', blk: 'B', oreb: 'Off', dreb: 'Def'};
  // Bars split into parts: the combo markets, and rebounds into offensive / defensive when the log has both.
  const partsOf = (g, s) => COMBO[s] || (s === 'reb' && g[GI.oreb] != null && g[GI.dreb] != null && g[GI.oreb] + g[GI.dreb] === g[GI.reb] ? ['dreb', 'oreb'] : [s]);
  const mdShort = day => { const d = new Date(day * 864e5); return `${d.getUTCMonth() + 1}/${d.getUTCDate()}`; };
  function chart(gl, s, line, mu, side){
    gl = gl.slice(0, 30).reverse();
    if (!gl.length) return '<p class="empty" style="padding:24px">No games in this window.</p>';
    // phones: draw at the screen's own width so 10px text stays 10px (a fixed 440 viewBox shrank it to about 7px)
    const narrow = innerWidth < 760, W = narrow ? Math.max(300, Math.min(440, innerWidth - 56)) : 860, H = (innerWidth < 760 ? 230 : 260) + (COMBO[s] ? 40 : 0), padL = 42, padB = 40, padT = 18, n = gl.length, gk = GHOST[s];
    const padR = mu != null ? (narrow ? 46 : 84) : 8;   // the Vault tag gets its own margin, like the line tag on the left, so no bar or number sits under it
    const vals = gl.map(g => gval(g, s)), ghost = gl.map(g => gk ? g[GI[gk]] : null);
    const max = Math.max(...vals, ...ghost.filter(v => v != null), line, mu || 0) * 1.15 || 1, y = v => padT + (H - padT - padB) * (1 - v / max);
    const bw = Math.min(56, (W - padL - padR) / n * .72), step = (W - padL - padR) / n;
    const full = step >= 46, every = full ? 1 : Math.ceil(30 / step);
    let o = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${SLABEL[s]} by game against the line of ${line}">`;
    // the line and Vault projection run over the bars but never through a number: each number punches a small gap in them (mask holes, sized from the text)
    let holes = '';
    const hole = (x0, base, w, up = 11, h = 15) => { holes += `<rect x="${(x0).toFixed(1)}" y="${(base - up).toFixed(1)}" width="${w.toFixed(1)}" height="${h}" rx="4" fill="#000"/>`; };
    for (let i = 0; i <= 4; i++){ const v = max / 1.15 * i / 4; o += `<line class="gl${i ? '' : ' z'}" x1="${padL}" x2="${W}" y1="${y(v)}" y2="${y(v)}"/>` + (Math.abs(y(v) - y(line)) > 12 ? `<text class="ax" x="${padL - 8}" y="${y(v) + 3}" text-anchor="end">${+v.toFixed(1)}</text>` : ''); }
    gl.forEach((g, i) => {
      const v = vals[i], x = padL + step * i + (step - bw) / 2, cx = x + bw / 2, cls = !side ? (v > line ? 'o' : 'u') : v === line ? 'p' : (side === 'o' ? v > line : v < line) ? 'o' : 'u', opp = GL.teams[g[2]], parts = partsOf(g, s), gv = ghost[i];
      const att = s === 'pts' ? `${g[GI.fgm]}/${g[GI.fga]} FG, ${g[GI['3pm']]}/${g[GI.tpa]} 3PT, ${g[GI.ftm]}/${g[GI.fta]} FT` : gk ? `${v}/${gv} ${SLABEL[gk]}` : parts.length > 1 ? parts.map(k => `${g[GI[k]]} ${SLABEL[k]}`).join(', ') : '';
      o += `<g><title>${gdate(g[0])} ${g[3] ? 'vs' : '@'} ${opp}: ${v} ${SLABEL[s]} in ${g[MIN_I]} min${att ? ` (${att})` : ''}${side ? ` · ${cls === 'o' ? 'hit' : cls === 'p' ? 'push' : 'missed'} ${side === 'o' ? 'over' : 'under'} ${line}, ${v - line > 0 ? '+' : ''}${+(v - line).toFixed(1)} vs line` : ''}</title><rect class="hit" x="${padL + step * i}" y="${padT}" width="${step}" height="${H - padT}"/>`;
      // attempts ghost sits behind the made bar; its number goes on top when there were misses
      if (gv != null && gv > 0) o += `<rect class="gh" x="${x}" y="${y(gv)}" width="${bw}" height="${Math.max(0, y(0) - y(gv))}" rx="7"/>`;
      if (parts.length > 1){
        let acc = 0;
        const tot = parts.reduce((t, k) => t + (g[GI[k]] || 0), 0);   // one rounded outline clips the whole stack, so only its outer corners curve
        o += `<clipPath id="pbxc${i}"><rect x="${x}" y="${y(tot)}" width="${bw}" height="${Math.max(2, y(0) - y(tot))}" rx="6"/></clipPath>`;
        parts.forEach((k, j) => {
          const pv = g[GI[k]]; if (!pv) return;
          const top = y(acc + pv), h = Math.max(0, y(acc) - top);
          o += `<rect class="b ${cls}${j}" clip-path="url(#pbxc${i})" x="${x}" y="${top}" width="${bw}" height="${h}"/>`;
          const tag = `${pv}${bw >= 34 ? `<tspan class="sk"> ${SEG[k]}</tspan>` : ''}`;
          const tl = `${pv}${bw >= 34 ? ' ' + SEG[k] : ''}`.length;
          if (h >= 12 && bw >= 18){ o += `<text class="sg${j > 1 ? ' lt' : ''}" x="${cx}" y="${top + h / 2 + 3.5}" text-anchor="middle">${tag}</text>`; hole(cx - (tl * 6.2 + 8) / 2, top + h / 2 + 3.5, tl * 6.2 + 8); }
          else if (step - bw >= 16){ o += `<text class="so" x="${x + bw + 3}" y="${top + h / 2 + 3.5}">${tag}</text>`; hole(x + bw + 1, top + h / 2 + 3.5, tl * 5.6 + 6); }   // too short to hold its number: print it beside the bar
          acc += pv;
        });
      }
      else { const ins = gv != null && gv > 0 && bw >= 22 ? 4 : 0; o += `<rect class="b ${cls}0" x="${x + ins}" y="${y(v)}" width="${bw - ins * 2}" height="${Math.max(2, y(0) - y(v))}" rx="${ins ? 6 : 4}"/>`; }
      // points: the shots behind them, printed inside the base of the bar
      if (s === 'pts' && g[GI.fga] != null && y(0) - y(v) >= 30 && bw >= 30) hole(cx - 20, y(0) - 5, 40, 22, 26), o += `<text class="sg" x="${cx}" y="${y(0) - 16}" text-anchor="middle">${g[GI.fgm]}/${g[GI.fga]}</text><text class="sg sk" x="${cx}" y="${y(0) - 6}" text-anchor="middle">FG</text>`;
      // keep the made number clear of the ghost label: inside the bar when it is tall enough, else merged into one "made/att" label
      const near = gv != null && gv > v && y(v) - y(gv) < 14, inside = near && y(0) - y(v) >= 16;
      if (gv != null && gv > v){ const gl2 = `${near && !inside ? v + '/' : ''}${gv}${full ? ' att' : ''}`.length; hole(cx - (gl2 * (step < 22 ? 4.4 : 5.4) + 8) / 2, y(gv) - 5, gl2 * (step < 22 ? 4.4 : 5.4) + 8, 11, 14); }
      if (gv != null && gv > v) o += `<text class="gt${step < 22 ? ' sm' : ''}" x="${cx}" y="${y(gv) - 5}" text-anchor="middle">${near && !inside ? `<tspan class="gm">${v}</tspan>/` : ''}${gv}${full ? ' att' : ''}</text>`;
      if (!near || inside){ const lw = `${v}`.length * 7 + 8, lbase = inside ? y(v) + 12 : y(v) - 5; hole(cx - lw / 2, lbase, lw, 12, 16); o += `<text class="lb${inside ? ' in' : ''}" x="${cx}" y="${lbase}" text-anchor="middle">${v}</text>`; }
      // date and opponent: full when there is room, else short (4/1, @WSH) and on every k-th bar counting back from the newest
      if ((n - 1 - i) % every === 0) o += full
        ? `<text class="ax" x="${cx}" y="${H - padB + 15}" text-anchor="middle">${gdate(g[0])}</text><text class="ax" x="${cx}" y="${H - padB + 28}" text-anchor="middle">${g[3] ? 'vs' : '@'} ${opp}</text>`
        : `<text class="ax sm" x="${cx}" y="${H - padB + 15}" text-anchor="middle">${mdShort(g[0])}</text><text class="ax sm" x="${cx}" y="${H - padB + 28}" text-anchor="middle">${g[3] ? '' : '@'}${opp}</text>`;
      o += '</g>';
    });
    o += `<defs><mask id="pbxm" maskUnits="userSpaceOnUse" x="0" y="0" width="${W}" height="${H}"><rect width="${W}" height="${H}" fill="#fff"/>${holes}</mask></defs>`;
    o += `<line class="ln" mask="url(#pbxm)" x1="${padL}" x2="${W}" y1="${y(line)}" y2="${y(line)}"/><rect class="tg" x="0" y="${y(line) - 10}" width="38" height="20" rx="8"/><text class="tt" x="19" y="${y(line) + 4}" text-anchor="middle">${line}</text>`;
    if (mu != null) o += `<line class="vl" mask="url(#pbxm)" x1="${padL}" x2="${W}" y1="${y(mu)}" y2="${y(mu)}"/><rect class="vtg" x="${W - (narrow ? 42 : 78)}" y="${y(mu) - 10}" width="${narrow ? 40 : 76}" height="20" rx="8"/><text class="vtt" x="${W - (narrow ? 22 : 39)}" y="${y(mu) + 4}" text-anchor="middle">${narrow ? '' : 'Vault '}${fmt(mu)}</text>`;
    return o + '</svg>';
  }
  // chart key: what the ghost, the segments and the inside numbers mean for this stat
  function chartKey(s){
    const gk = GHOST[s], parts = COMBO[s] || (s === 'reb' ? ['dreb', 'oreb'] : null);
    let k = '';
    if (gk) k += `<span><i class="gh"></i>${SLABEL[gk]} (attempts)</span>`;
    if (s === 'pts') k += '<span>Inside bar: FG made/attempted</span>';
    if (parts) k += parts.map((p, j) => `<span><i class="sq o${j}"></i>${SLABEL[p]} (${SEG[p]})</span>`).join('');
    if (s === 'reb' || s === 'ast') k += `<span class="na">Potential ${s === 'reb' ? 'rebounds' : 'assists'}: no source yet</span>`;
    return k;
  }
  // tracker: every candidate on this side (any line) plus "Other book" at the main line
  function trkOpts(x){
    const r = x.r, sideW = x.side === 'o' ? 'Over' : 'Under', kSide = x.side === 'o' ? 'YES' : 'NO';
    const c = [...(r.all || []), ...(x.po || [])].filter(c => c.side === sideW || c.side === kSide).sort((a, b) => (b.line === r.line) - (a.line === r.line) || worth(b) - worth(a));
    c.push({venue: 'book', bk: 'Other book', side: sideW, line: r.line, price: '-110', fair: x.fair, edge: null, g: null, other: true});
    return c;
  }
  const isFlat = c => c.venue === 'pickem' && c.price == null;
  const optLbl = c => `${PKN[c.bk] || c.bk} · ${c.venue === 'kalshi' ? `${c.line + .5}+` : c.line}${c.other ? '' : ` · ${isFlat(c) ? 'flat' : c.venue === 'kalshi' ? Math.round(c.price * 100) + '¢' : c.price}`}`;
  const priceStr = (c, unit) => isFlat(c) ? 'flat' : c.venue === 'kalshi' ? (unit === 'am' ? fmtAm(pToAm(c.price)) : String(Math.round(c.price * 100))) : unit === 'am' ? String(c.price) : String(Math.round(amP(c.price) * 1000) / 10);
  function trkInit(x){
    const key = `${x.r.e.p}|${x.r.e.s}|${x.side}`; if (DS.T && DS.T.key === key) return;
    const opts = trkOpts(x); let i = x.best ? opts.indexOf(x.best) : 0; if (i < 0) i = 0;
    const c = opts[i], unit = c.venue === 'kalshi' ? 'pct' : 'am';
    DS.T = {key, i, unit, price: priceStr(c, unit), stake: null};
  }
  function trkCalc(x){
    const T = DS.T, c = trkOpts(x)[T.i], raw = String(T.price).trim();
    let p = null;
    if (isFlat(c)) p = 'flat';
    else if (T.unit === 'pct' || /%|¢/.test(raw)){ const n = parseFloat(raw.replace(/[^0-9.]/g, '')); if (n > 0 && n < 100) p = n / 100; }
    else { const n = amNum(raw.replace(/\s/g, '')); if (n != null && Math.abs(n) >= 100) p = amP(n); }
    if (p == null) return {c, err: T.unit === 'am' ? 'Enter American odds, like -110 or +125.' : 'Enter a chance, like 55.'};
    const cost = p === 'flat' ? PK_BE : c.venue === 'kalshi' ? p + kFee(p) : p, fair = c.fair, edge = fair == null ? null : fair - cost;
    const call = edge == null ? null : x.r.hold ? 'pass' : edge >= EDGE_MIN ? (c.g === 'go' ? 'bet' : 'lean') : 'pass';
    const stake = T.stake != null ? T.stake : call === 'bet' ? Math.max(1, Math.round(pvStakeFor(fair, cost, c))) : 10;
    const inStr = p === 'flat' ? 'flat' : T.unit === 'pct' ? raw.replace(/[^0-9.]/g, '') + '%' : raw;
    return {c, cost, fair, edge, call, stake, inStr, flat: p === 'flat'};
  }
  function trkReadout(x){
    const k = trkCalc(x); if (k.err) return `<p class="muted">${k.err}</p>`;
    const win = k.stake > 0 ? k.stake * (1 - k.cost) / k.cost : null;
    return `<div class="pbx-tro">
      <div><small>Break-even</small><b>${(k.cost * 100).toFixed(1)}%</b><i>${k.flat ? 'flat flex' : fmtAm(pToAm(k.cost))}${k.c.venue === 'kalshi' ? ' with fee' : ''}</i></div>
      <div><small>Vault fair here</small><b class="v">${k.fair == null ? '-' : pc(k.fair)}</b></div>
      <div><small>Edge</small><b class="${k.edge > 0 ? 'pos' : k.edge != null ? 'neg' : ''}">${k.edge == null ? '-' : sgn(k.edge * 100) + '%'}</b></div>
      <div><small>$${k.stake} wins</small><b>${win == null ? '-' : '$' + win.toFixed(2)}</b></div>
      <div><small>Call at your price</small><b>${k.call ? `<span class="pbx-call ${k.call}">${k.call.toUpperCase()}</span>` : '-'}</b></div></div>`;
  }
  function tracker(x){
    trkInit(x); const T = DS.T, r = x.r, opts = trkOpts(x), k = trkCalc(x), mine = pvBets.filter(b => b.k === pvKey(r));
    return `<section class="pbx-card2" id="pbx-trk"><header><h3>Track a bet</h3><small>Saved to My Bets with Vault's fair chance, settled after the game with its closing-line value</small></header>
      <div class="pbx-trk">
        <div class="row">
          <label>Side<span class="seg"><button type="button" data-tside="o" aria-pressed="${x.side === 'o'}">Over</button><button type="button" data-tside="u" aria-pressed="${x.side === 'u'}">Under</button></span></label>
          <label>Where<select id="pbx-tven">${opts.map((c, i) => `<option value="${i}"${i === T.i ? ' selected' : ''}>${esc(optLbl(c))}</option>`).join('')}</select></label>
          <label>Price you got<span class="pr"><input id="pbx-tprice" inputmode="decimal" value="${esc(T.price)}" ${isFlat(opts[T.i]) ? 'readonly' : ''}><span class="seg"><button type="button" data-tunit="am" aria-pressed="${T.unit === 'am'}">-110</button><button type="button" data-tunit="pct" aria-pressed="${T.unit === 'pct'}">55%</button></span></span></label>
          <label>Stake $<input id="pbx-tstake" type="number" min="1" step="1" value="${k.stake || 10}"></label>
        </div>
        <div id="pbx-tro">${trkReadout(x)}</div>
        <div class="act"><span class="muted">American odds as the book showed them (-110, +125) or the chance they imply (55%). Kalshi is in cents and its fee is added for you. Suggested stake follows your Kelly settings on Edges.</span><button type="button" class="btn primary" data-tsave="1">Save to My Bets</button></div>
      </div>
      ${mine.length ? `<div class="pbx-mine">${mine.map(b => `<div><span><b>${esc(b.side)} ${b.venue === 'kalshi' ? (b.line + .5) + '+' : b.line}</b> ${esc(PKN[b.bk] || b.bk)} ${esc(b.price)}</span><span>$${b.stake}</span><span class="${b.edge > 0 ? 'pos' : 'neg'}">${sgn(b.edge * 100)}%</span><span class="pbx-call ${b.call}">${b.call.toUpperCase()}</span><span class="muted">${b.res ? esc(String(b.res.r || b.res)) : 'Open'}</span></div>`).join('')}<a class="linkbtn" href="#mybets" data-go="mybets">All my bets</a></div>` : ''}
    </section>`;
  }
  // ── research cards: teammates, alt lines, opportunity, situations, same-game combos, line history ──
  const HIST = {};                                    // 'YYYY-MM-DD' -> {p: {...}} | 'loading' | null (prop_hist.py on nba-data)
  const IDX = {fga: 14, ftm: 15, fta: 16, tpa: 17};
  function histFor(g, pid, s){
    if (!g || !g.day || typeof H0 === 'undefined' || !H0 || !H0.repo) return {state: 'none'};
    const d0 = g.day, d1 = new Date(Date.parse(d0 + 'T12:00Z') - 864e5).toISOString().slice(0, 10), days = [d1, d0];
    let wait = false;
    for (const d of days) if (!(d in HIST)){
      HIST[d] = 'loading'; wait = true;
      fetch(`${window.PBX_HIST_BASE || `https://raw.githubusercontent.com/${H0.repo}/${H0.branch}/`}snapshots/${d}/prophist.json`, {cache: 'no-store'})
        .then(r => r.ok ? r.json() : null).catch(() => null).then(j => { HIST[d] = j; if (routeOf() || S.open) rerender(); });
    } else if (HIST[d] === 'loading') wait = true;
    if (wait) return {state: 'loading'};
    const ser = days.flatMap(d => (HIST[d] && HIST[d].p && HIST[d].p[`${pid}|${s}`]) || []).filter(z => z[0] <= Date.now() / 1000);
    return ser.length ? {state: 'ok', ser} : {state: 'none'};
  }
  function lineChart(ser){
    const W = 300, H = 130, padL = 34, padB = 18, padT = 22, now = Date.now() / 1000;
    const t0 = ser[0][0], t1 = Math.max(Math.min(now, ser[ser.length - 1][0] + 6 * 3600), ser[ser.length - 1][0] + 1);
    const ls = ser.map(z => z[1]), lo = Math.min(...ls) - .5, hi = Math.max(...ls) + .5;
    const x = t => padL + (W - padL - 8) * ((t - t0) / (t1 - t0)), y = v => padT + (H - padT - padB) * (1 - (v - lo) / (hi - lo));
    let d = `M${x(ser[0][0])},${y(ser[0][1])}`; ser.forEach((z, i) => { if (i) d += ` H${x(z[0])} V${y(z[1])}`; }); d += ` H${x(t1)}`;
    const ticks = [...new Set(ls)].sort((a, b) => a - b);
    const lab = ser.length <= 8 ? ser : ser.filter((z, i) => i === 0 || i === ser.length - 1 || z[1] !== ser[i - 1][1]);
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="DraftKings line over time">${ticks.map(v => `<line class="gl" x1="${padL}" x2="${W}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${padL - 5}" y="${y(v) + 3}" text-anchor="end">${v}</text>`).join('')}
      <path class="st" d="${d}"/>${ser.map(z => `<circle class="pt" cx="${x(z[0])}" cy="${y(z[1])}" r="2.6"/>`).join('')}${lab.map(z => `<text class="px" x="${x(z[0])}" y="${y(z[1]) - 6}" text-anchor="middle">${esc(z[2] || '')}</text>`).join('')}
      <text class="ax" x="${padL}" y="${H - 3}">${clock(t0)}</text><text class="ax" x="${W - 4}" y="${H - 3}" text-anchor="end">${clock(t1)} ${TZL}</text></svg>`;
  }
  function lastSeasonMpg(id){                         // minutes per game over his most recent season in the game log (0 when none)
    const g = (GL.players[id] || []).filter(z => !z[4]); if (!g.length) return 0;
    const gg = g.filter(z => z[1] === g[g.length - 1][1]);
    return gg.reduce((t, z) => t + (+z[5] || 0), 0) / gg.length;
  }
  function mates(r, B){
    const st = statusFromBoard(B);
    // a long-term injury has no projected minutes, so a player with none reads his game-log minutes (Haliburton: out for weeks, back tonight, still a teammate to split by)
    const team = Object.entries(PIDX).filter(([id, v]) => v.t === r.team && +id !== +r.e.p).map(([id, v]) => {
      return {id: +id, name: v.p.name, mpg: v.p.min0 || v.p.last_mpg || lastSeasonMpg(+id), st: st[+id] || null};   // the Out tag comes from tonight's board only: the roster file's injury can be stale on a return day
    });
    const out = id => /out|doubt|inactive/i.test((team.find(m => m.id === id) || {}).st || '');
    return team.sort((a, b) => ((out(b.id) && b.mpg >= 15) - (out(a.id) && a.mpg >= 15)) || b.mpg - a.mpg).filter((m, i) => i < 10 || out(m.id));
  }
  function mateSplit(all, mid, onTeam){              // his games with and without teammate mid: same day + same opponent = same team game
    const T = (GL.players[mid] || []).filter(z => !z[4]), td = new Map(T.map(z => [z[0], z[2]]));
    const w = all.filter(g => td.get(g[0]) === g[2]);
    const span = {}; w.forEach(g => { const b = span[g[1]] = span[g[1]] || [g[0], g[0]]; b[0] = Math.min(b[0], g[0]); b[1] = Math.max(b[1], g[0]); });
    const wo = all.filter(g => { const b = span[g[1]]; if (!b || td.has(g[0])) return false; return g[0] >= b[0] && (g[0] <= b[1] || (g[1] === GL.current_season && onTeam)); });
    return {w, wo};
  }
  function hitsFrom(all, s, line, side, opp){
    const ok = g => side === 'o' ? gval(g, s) > line : gval(g, s) < line;
    const rate = gl => gl.length ? {n: gl.length, h: gl.filter(ok).length, pct: gl.filter(ok).length / gl.length} : null;
    return Object.fromEntries(WIN.map(([k]) => [k, rate(winGl(all, k, opp))]));
  }
  // ── game filters: result and the pre-game line (data/game_ctx.json, build_game_ctx.py), home/away and rest (the game log) ──
  let CTX;                                            // undefined = not asked yet, 'loading', null = unavailable, else {g: {team: {day: [pts, opp, spread]}}}
  function ctxGet(){
    if (CTX !== undefined) return CTX === 'loading' ? null : CTX;
    CTX = 'loading';
    const raw = `https://raw.githubusercontent.com/${typeof H0 !== 'undefined' && H0 && H0.repo ? H0.repo : 'Putput12-JP/Vault-Fantasy'}/main/nba/data/game_ctx.json`;
    fetch('data/game_ctx.json', {cache: 'no-store'}).then(r => r.ok ? r.json() : Promise.reject()).catch(() => fetch(raw, {cache: 'no-store'}).then(r => r.ok ? r.json() : null).catch(() => null))
      .then(j => { CTX = j && j.g ? j : null; if (routeOf()) rerender(); });
    return null;
  }
  // one game from his team's side: {pts, opp, m (margin), sp (his team's spread, negative = favoured, null when no line is stored)}
  function ctxOf(g){
    const c = CTX && CTX !== 'loading' && CTX.g[GL.teams[g[2]]], z = c && c[g[0]];
    return z ? {pts: z[1], opp: z[0], m: z[1] - z[0], sp: z[2] == null ? null : -z[2]} : null;
  }
  // [key, group, label, test(game, ctx, rest days), uses game_ctx]; `tonight` marks the ones that describe tonight's game
  const GF = [
    ['won', 'Result (known after the game)', 'Team won', (g, c) => c && c.m > 0, 1], ['lost', 'Result (known after the game)', 'Team lost', (g, c) => c && c.m < 0, 1],
    ['blow', 'Result (known after the game)', 'Blowout (won or lost by 15+)', (g, c) => c && Math.abs(c.m) >= 15, 1], ['close', 'Result (known after the game)', 'Close finish (within 5)', (g, c) => c && Math.abs(c.m) <= 5, 1],
    ['fav', 'Pre-game line', 'Favored', (g, c) => c && c.sp != null && c.sp < 0, 1], ['dog', 'Pre-game line', 'Underdog', (g, c) => c && c.sp != null && c.sp > 0, 1],
    ['fav7', 'Pre-game line', 'Favored by 7+', (g, c) => c && c.sp != null && c.sp <= -7, 1], ['dog7', 'Pre-game line', 'Underdog by 7+', (g, c) => c && c.sp != null && c.sp >= 7, 1],
    ['tight', 'Pre-game line', 'Spread within 4.5', (g, c) => c && c.sp != null && Math.abs(c.sp) <= 4.5, 1],
    ['home', 'Venue', 'Home', g => g[3] === 1, 0], ['away', 'Venue', 'Away', g => g[3] === 0, 0],
    ['b2b', 'Rest', 'Back-to-back', (g, c, rd) => rd === 0, 0], ['r1', 'Rest', '1 day rest', (g, c, rd) => rd === 1, 0], ['r2', 'Rest', '2+ days rest', (g, c, rd) => rd != null && rd >= 2, 0]
  ];
  function gfTonight(k, sp, home, rest){
    return {fav: sp != null && sp < 0, dog: sp != null && sp > 0, fav7: sp != null && sp <= -7, dog7: sp != null && sp >= 7, tight: sp != null && Math.abs(sp) <= 4.5,
      home: home === true, away: home === false, b2b: rest === 0, r1: rest === 1, r2: rest != null && rest >= 2}[k] || false;
  }
  const pcell = v => v == null ? '<span class="muted">-</span>' : `<span class="pbx-hc ${hcls({pct: v})}">${Math.round(v * 100)}%</span>`;
  function ladder(r, side, all){
    const lines = new Set([r.line]); r.kal.forEach(k => lines.add(k.line)); r.books.forEach(b => lines.add(b.line));
    for (const d of [-2, -1, 1, 2]) if (r.line + d > 0) lines.add(r.line + d);
    const sW = side === 'o' ? 'Over' : 'Under', kS = side === 'o' ? 'YES' : 'NO';
    return [...lines].sort((a, b) => a - b).map(L => {
      const ok = g => side === 'o' ? gval(g, r.e.s) > L : gval(g, r.e.s) < L, rate = a => a.length ? a.filter(ok).length / a.length : null;
      const c = (r.all || []).filter(c => c.line === L && (c.side === sW || c.side === kS) && c.venue !== 'pickem' && c.edge != null).sort((a, b) => b.edge - a.edge)[0] || null;
      return {L, l10: rate(all.slice(0, 10)), l20: rate(all.slice(0, 20)), s0: rate(all.filter(g => g[1] === GL.current_season)), both: rate(all), c};
    });
  }
  function spark(vals, n5){
    const W = 160, H = 44, n = vals.length; if (!n) return ''; const mx = Math.max(...vals, 1), bw = W / n;
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${vals.map((v, i) => `<rect class="${i >= n - n5 ? 'r5' : ''}" x="${i * bw + 1}" y="${H - v / mx * (H - 2)}" width="${Math.max(1, bw - 2)}" height="${v / mx * (H - 2)}" rx="1.5"/>`).join('')}</svg>`;
  }
  // ── prop signals: fixed checks, each with this season's record (data/prop_signals.json, build_prop_signals.py) ──
  // The definitions below must match build_prop_signals.py exactly: that file rebuilt the records these checks are shown with.
  const PSIG = /*PSIG*/null;
  const SIG_FWD = '2027-01-01';                       // forward test: 5 counted checks (incl. granular impact) on M6 frozen Jan 1 2027; nights from here on are out of sample
  const SIG_LEVEL = [0.0345, 0.0683, 0.1223], SIG_OPP = {pts: 'fga', pra: 'fga', pr: 'fga', pa: 'fga', fgm: 'fga', '3pm': 'tpa'};
  const SIG_RANKED = ['pts', 'reb', 'ast', '3pm', 'stl', 'blk', 'tov', 'pra', 'pr', 'pa', 'ra', 'sb'];
  const SIG_COUNTED = ['market', 'matchup', 'minutes', 'form', 'impact'];
  const SIG_NAME = {model: 'Vault model', market: 'Market, no vig', matchup: 'Matchup', minutes: 'Minutes', opp: 'Shot volume', form: 'Form, last 10', impact: 'Granular impact', move: 'Line move'};
  const GI_SIG_CUTS = {pts: 0.0329, reb: 0.0521, ast: 0.0306, '3pm': 0.0382, stl: 0.0573, blk: 0.0757, tov: 0.0620,
    pra: 0.0328, pr: 0.0361, pa: 0.0270, ra: 0.0351, sb: 0.0565};
  function giSigCut(s){ const g = typeof GTERMS !== 'undefined' && GTERMS && GTERMS.sig_cuts; return g && g[s] != null ? g[s] : GI_SIG_CUTS[s]; }
  function giGradeCut(s){ const g = typeof GTERMS !== 'undefined' && GTERMS && GTERMS.grade_cuts; if (g && g[s]) return g[s]; const c = giSigCut(s); return c == null ? null : [c, +(c * 2).toFixed(4)]; }
  function giForRow(x){
    if (x._gi !== undefined) return x._gi;
    if (typeof GTERMS === 'undefined' || !GTERMS || !GTERMS.enabled) return x._gi = null;      // the off switch: no projection term, no check, no grade point
    if (typeof GIMP === 'undefined' || !GIMP || typeof oppEnvFor !== 'function' || typeof granularIdx !== 'function' || !x.opp) return x._gi = null;
    const env = oppEnvFor(x.opp, null);
    if (!env) return x._gi = null;
    const pl = typeof PIDX !== 'undefined' && PIDX && PIDX[x.r.e.p] && PIDX[x.r.e.p].p;
    const idx = granularIdx(GIMP, typeof DD !== 'undefined' ? DD : null, x.r.e.p, x.r.e.s, env, pl && pl.rate);
    return x._gi = {env, idx};
  }
  const TIER = {strong: ['Strong', 'Model level 3-4, three or more checks agree, none against'], lean: ['Lean', 'Two or more checks agree, more for than against'],
    split: ['Split', 'Checks are mixed, or nothing beyond the model'], against: ['Against', 'More checks disagree with the model than agree']};
  const sigLevel = p => 1 + SIG_LEVEL.filter(c => Math.abs(p - .5) >= c).length;
  function sigTier(lv, kf, ka){ return ka > kf ? 'against' : lv >= 3 && kf >= 3 && ka === 0 ? 'strong' : kf >= 2 && kf > ka ? 'lean' : 'split'; }
  // {name: {side: 'O'|'U'|null, why}} for tonight's prop, from what the page already holds
  function sigOf(x, all0, hist){
    // each check: side 'O' | 'U' | null, v = the short reading for its tile, why = the full sentence (tooltip)
    const r = x.r, s = r.e.s, L = r.line, out = {};
    if (!Number.isFinite(r.pm)) return null;          // no model price: no signals
    const ps = r.pm > .5 ? r.pm : 1 - r.pm;
    out.model = {side: r.pm > .5 ? 'O' : 'U', v: `${pc(ps)} · Level ${sigLevel(r.pm)}`, why: `${pc(ps)} on the ${r.pm > .5 ? 'over' : 'under'}, level ${sigLevel(r.pm)}`};
    if (r.mkt == null) out.market = {side: null, v: 'No price', why: 'No no-vig market price'};
    else { const mp = r.mkt > .5 ? r.mkt : 1 - r.mkt, sd = Math.abs(r.mkt - .5) < .02 ? null : r.mkt > .5 ? 'O' : 'U';
      out.market = {side: sd, v: sd ? pc(mp) : 'Even', why: sd ? `${pc(mp)} on the ${sd === 'O' ? 'over' : 'under'}` : `${pc(r.mkt)} over, within 2 points of even`}; }
    const rk = ranks(), z = rk && x.grp && SIG_RANKED.includes(s) ? rk[`${x.opp}|${x.grp}|${s}`] : null, gw = x.grp === 'G' ? 'guards' : x.grp === 'C' ? 'centers' : 'forwards';
    out.matchup = !z || z[2] < 5 ? {side: null, v: 'Not ranked', why: 'Not ranked for this stat yet'}
      : {side: z[0] >= 21 ? 'O' : z[0] <= 10 ? 'U' : null, v: `${x.opp} ${ordinal(z[0])}`, why: `${x.opp} ${ordinal(z[0])} vs ${gw} (${fmt(z[1])} a game). 1st allows the fewest.`};
    const l5 = all0.slice(0, 5);
    if (r.min != null && l5.length === 5){ const a = l5.reduce((t, g) => t + g[MIN_I], 0) / 5, d = r.min - a;
      out.minutes = {side: d >= 2 ? 'O' : d <= -2 ? 'U' : null, v: `${d >= 0 ? '+' : ''}${fmt(d)} min`, why: `Projected ${fmt(r.min)} vs ${fmt(a)} over his last 5`}; }
    else out.minutes = {side: null, v: 'Too few games', why: 'Needs 5 recent games'};
    const os = SIG_OPP[s];
    if (!os) out.opp = {side: null, v: 'Not scored', why: s === 'reb' || s === 'ast' || s === 'ra' ? `No potential ${s === 'ast' ? 'assists' : s === 'reb' ? 'rebounds' : 'rebounds or assists'} source yet` : 'Not scored for this stat'};
    else if (all0.length < 20) out.opp = {side: null, v: 'Too few games', why: 'Needs 20 games'};
    else { const a = all0.slice(0, 5).reduce((t, g) => t + g[GI[os]], 0) / 5, b = all0.slice(5, 20).reduce((t, g) => t + g[GI[os]], 0) / 15, pct = b > 0 ? (a / b - 1) * 100 : null;
      out.opp = pct == null ? {side: null, v: 'No attempts', why: 'No attempts to compare'}
        : {side: a >= b * 1.1 ? 'O' : a <= b * .9 ? 'U' : null, v: `${SLABEL[os]} ${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%`, why: `${SLABEL[os]} ${fmt(a)} a game over his last 5 vs ${fmt(b)} the 15 before (context only)`}; }
    const l10 = all0.slice(0, 10);
    if (l10.length === 10){ const h = l10.filter(g => gval(g, s) > L).length; out.form = {side: h >= 7 ? 'O' : h <= 3 ? 'U' : null, v: `${h} of 10 over`, why: `Over ${L} in ${h} of his last 10`}; }
    else out.form = {side: null, v: 'Too few games', why: 'Needs 10 games'};
    const giObj = giForRow(x), gCut = giSigCut(s);
    if (!giObj || giObj.idx == null || gCut == null) out.impact = {side: null, v: 'No data', why: 'Not enough active opponent play-by-play data'};
    else {
      const gSide = giObj.idx >= gCut ? 'O' : giObj.idx <= -gCut ? 'U' : null, pct = giObj.idx * 100, D = giObj.env.def;
      const bits = [`Rim FG ${sgn(D.rim_fg, 1)}%`, `Rim Frq ${sgn(D.rim_freq, 1)}%`, `Def ORB ${sgn(D.orb, 1)}%`, `Forced TOV ${sgn(D.tov, 1)}%`, `AB-3 ${sgn(D.ab3_freq, 1)}%`];
      out.impact = {side: gSide, v: `${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%`, why: `Active ${x.opp} 5-man matchup index ${pct >= 0 ? '+' : ''}${pct.toFixed(1)}% (${bits.join(', ')})`};
    }
    const ser = hist && hist.state === 'ok' ? hist.ser : null, f0 = ser ? ser[0][1] : null;
    out.move = f0 == null ? {side: null, v: 'No history', why: 'No DraftKings history for this prop'} : f0 === L ? {side: null, v: `Flat at ${L}`, why: `DraftKings line unchanged at ${L}`}
      : {side: L > f0 ? 'O' : 'U', v: `${f0} → ${L}`, why: `DraftKings line moved from ${f0} to ${L}`};
    const ms = out.model.side, kf = SIG_COUNTED.filter(k => out[k].side === ms).length, ka = SIG_COUNTED.filter(k => out[k].side && out[k].side !== ms).length;
    return {c: out, ms, kf, ka, lv: sigLevel(r.pm), tier: sigTier(sigLevel(r.pm), kf, ka)};
  }
  // ── prop grade (Symmetric Grade v3): matchup + projection + minutes + form L10 + context + granular impact, A+ to D (data/prop_grades.json, build_prop_grades.py) ──
  // The points and cuts below must match build_prop_grades.py exactly.
  const GR_FWD = '2027-01-01';                        // forward test: Symmetric Grade v3 (incl. granular impact) frozen Jan 1 2027; nights from here on are out of sample
  const grName = t => { t = Math.abs(t); return t >= 7 ? 'A+' : t === 6 ? 'A' : t === 5 ? 'A-' : t === 4 ? 'B+' : t === 3 ? 'B' : t === 2 ? 'C' : 'D'; };
  const grCls = n => ({'A+': 'ap', 'A': 'a', 'A-': 'am', 'B+': 'bp', 'B': 'b', 'C': 'c', 'D': 'd'})[n];
  let GRK = 0, GST = null, GOUT = {};                 // render counter, board status by player (reset each render)
  function gradeOf(x){
    const r = x.r; if (!Number.isFinite(r.pm)) return null;
    const s = r.e.s, all0 = (r._logs || (r._logs = logsOf(r))).all.filter(z => !z[4]);
    if (all0.length < 8) return null;
    const rk = ranks(), z = rk && x.grp && SIG_RANKED.includes(s) ? rk[`${x.opp}|${x.grp}|${s}`] : null;
    const m = !z || z[2] < 5 ? 0 : z[0] >= 26 ? 2 : z[0] >= 21 ? 1 : z[0] <= 5 ? -2 : z[0] <= 10 ? -1 : 0;
    const lv = sigLevel(r.pm), pr = [0, 1, 1, 2, 3][lv] * (r.pm > .5 ? 1 : -1), l5 = all0.slice(0, 5);
    let d = null, mi = 0; if (r.min != null && l5.length === 5){ d = r.min - l5.reduce((t, g) => t + g[MIN_I], 0) / 5; mi = d >= 5 ? 2 : d >= 2 ? 1 : d <= -5 ? -2 : d <= -2 ? -1 : 0; }
    const l10 = all0.slice(0, 10);
    let f10 = null, fm = 0;
    if (l10.length === 10){ f10 = l10.filter(g => gval(g, s) > r.line).length; fm = f10 >= 7 ? 1 : f10 <= 3 ? -1 : 0; }
    const B0 = PS && PS.board, five = B0 && B0.starters && B0.starters[r.team];
    let sf = 0, sr = null;
    if (five && five.length){
      const stVals = all0.slice(0, 20).map(g => g[START_I]).filter(v => v != null);
      if (stVals.length >= 5){
        sr = stVals.reduce((a, b) => a + b, 0) / stVals.length;
        const started = five.some(id => +id === +r.e.p);
        if (started && sr < .35) sf = 1;
        else if (!started && sr > .65) sf = -1;
      }
    }
    const teamSp = x.g && x.g.spread != null ? (r.team === x.g.home ? x.g.spread : -x.g.spread) : null;
    const fv = teamSp != null && teamSp >= -8.5 && teamSp <= -4.5 ? -1 : 0;
    const giObj = giForRow(x), gIdx = giObj ? giObj.idx : null, gCut = giSigCut(s);
    const gi = gIdx == null || gCut == null ? 0 : gIdx >= gCut ? 1 : gIdx <= -gCut ? -1 : 0;
    const cx = sf + fv, t = m + pr + mi + fm + cx + gi;
    return {t, g: t ? grName(t) : 'D', over: t ? t > 0 : r.pm > .5, m, pr, mi, fm, cx, gi, gIdx, sf, fv, lv, z, d, f10, teamSp};
  }
  const rowGrade = x => x.r._gr && x.r._gr.k === GRK ? x.r._gr.v : (x.r._gr = {k: GRK, v: gradeOf(x)}).v;
  // the grade's hover text on the list: its parts, and how that letter has done
  const gradeTip = (x, g) => { const sw = g.over ? 'Over' : 'Under';
    const sg = v => (v > 0 ? '+' : '') + v, gw = x.grp === 'G' ? 'guards' : x.grp === 'C' ? 'centers' : 'forwards', rc = PSIG && PSIG.grade && PSIG.grade.grade && PSIG.grade.grade[g.g];
    const ctxBits = [];
    if (g.sf > 0) ctxBits.push('newly starting');
    else if (g.sf < 0) ctxBits.push('newly benched');
    if (g.fv < 0) ctxBits.push(`fav ${g.teamSp}`);
    const why = [`Matchup ${sg(g.m)}${g.z && g.z[2] >= 5 ? ` (${x.opp} ${ordinal(g.z[0])} vs ${gw})` : ' (not ranked)'}`, `Projection ${sg(g.pr)} (level ${g.lv})`, `Minutes ${sg(g.mi)}${g.d == null ? '' : ` (${g.d >= 0 ? '+' : ''}${fmt(g.d)} vs last 5)`}`,
      `Form ${sg(g.fm)}${g.f10 != null ? ` (${g.f10}/10 over)` : ''}`, `Context ${sg(g.cx)}${ctxBits.length ? ` (${ctxBits.join(', ')})` : ''}`,
      `Impact ${sg(g.gi || 0)}${g.gIdx != null ? ` (${g.gIdx >= 0 ? '+' : ''}${(g.gIdx * 100).toFixed(1)}%)` : ''}`].join(' · ');
    const lmG = (PSIG && PSIG.grade && PSIG.grade.lock_min) || 15, fbG = (PSIG && PSIG.grade && PSIG.grade.lock_fallback_min) || 10;
    const rec = rc && rc[0] ? ` This season, locked ${lmG}–${fbG} min before tip: ${rc[1]}-${rc[0] - rc[1]}, ${Math.round(rc[1] / rc[0] * 1000) / 10}% vs ${Math.round(rc[2] / rc[0] * 1000) / 10}% the market expected (${rc[0]} non-held props, in-sample).` : '';
    return `Grade ${g.g} for the ${sw}: ${sg(g.t * (g.over ? 1 : -1))} points. ${why}.${rec} Forward test from ${GR_FWD.slice(5).replace('-', '/')}.`; };
  // records by how many counted checks agree with the model (any number against), from the per-bucket table
  // PSIG.stat_agree / stat_tier are split by market, the model's side (o | u) and the Sim level (1-4); mk '' = every market, sd '' = both sides, lv '' = every level
  // gr = a grade (A+ to D): the same tables from PSIG.grade.cube_*, which only hold props whose graded side is also the model's side
  const SIG_SIDES = ['o', 'u'];
  const cubeOk = () => !!(PSIG && PSIG.grade && PSIG.grade.cube_agree && PSIG.grade.sig_fwd === SIG_FWD);
  function selRecs(tbl, mk, sd, gr, lv){ const root = gr ? tbl && tbl[gr] : tbl; if (!root) return gr ? [] : null; const out = []; (mk ? [mk] : Object.keys(root)).forEach(m => (sd ? [sd] : SIG_SIDES).forEach(z => { const n = root[m] && root[m][z]; if (n) (lv ? [lv] : Object.keys(n)).forEach(l => { if (n[l]) out.push(n[l]); }); })); return out; }
  function agreeSel(mk, sd, gr, ok, lv){ if (!mk && !sd && !gr && !lv){ const src = PSIG && PSIG.agree; return src ? sumRec(Object.entries(src).filter(([b]) => ok(+b.split('|')[0])).map(([, rc]) => rc)) : null; }
    const L = selRecs(gr ? PSIG.grade.cube_agree : PSIG && PSIG.stat_agree, mk, sd, gr, lv); return L ? sumRec(L.flatMap(t => Object.entries(t).filter(([b]) => ok(+b.split('|')[0])).map(([, rc]) => rc))) : null; }
  function agreeRec(k, mk, sd, gr, lv){ return agreeSel(mk, sd, gr, n => n === k, lv); }
  function agreeMin(k, mk, sd, gr, lv){ return agreeSel(mk, sd, gr, n => n >= k, lv); }
  // record text: rec = [n, wins, market-expected wins, se, priced n, units]
  const recHit = rc => rc && rc[0] ? `${rc[1]}-${rc[0] - rc[1]} <i>${Math.round(rc[1] / rc[0] * 1000) / 10}%</i>` : '-';
  const recDiff = rc => { if (!rc || !rc[0]) return null; const d = (rc[1] - rc[2]) / rc[0] * 100; return d; };
  const recRoi = rc => rc && rc[4] ? rc[5] / rc[4] * 100 : null;
  const sgnPt = v => v == null ? '-' : `${v >= 0 ? '+' : ''}${v.toFixed(1)}`;
  function sumRec(list){ const o = [0, 0, 0, null, 0, 0]; list.forEach(rc => { if (!rc) return; o[0] += rc[0]; o[1] += rc[1]; o[2] += rc[2]; o[4] += rc[4]; o[5] += rc[5]; }); return o; }
  function tierRec(tier, fwd, mk, sd, gr, lv){ const w = fwd ? 'fw' : 'rb';
    if (!mk && !sd && !gr && !lv) return PSIG && PSIG.tier_days ? sumRec(Object.entries(PSIG.tier_days).filter(([d]) => fwd ? d >= SIG_FWD : d < SIG_FWD).map(([, t]) => t[tier])) : null;
    const L = selRecs(gr ? PSIG.grade.cube_tier : PSIG && PSIG.stat_tier, mk, sd, gr, lv); return L ? sumRec(L.map(t => t[w] && t[w][tier])) : null; }
  // Resting orders (exchange-depth shadow test, nba/docs/exchange-depth-prereg.md): Novig's offers within 3c of each side's best bid at the rung nearest the
  // line. A market fact: neutral colours, no ranking, never a call, and not one of the four signal checks. Same logic as the old pvNovig strip and Steam Chaser.
  function restCard(x){
    const r = x.r, N = PS.live && PS.live.novig && PS.live.novig.props && PS.live.novig.props[`${r.e.p}|${r.e.s}`]; if (!N || !N.lad) return '';
    const ref = r.line != null ? r.line : null;
    const rung = N.lad.filter(z => Array.isArray(z.dp)).sort((a, b) => Math.abs(a.k - (ref ?? a.k)) - Math.abs(b.k - (ref ?? a.k)))[0]; if (!rung) return '';
    const i = String((rung.o || [])[0]).toLowerCase().startsWith('over') ? 0 : 1, ov = rung.dp[i] || 0, un = rung.dp[1 - i] || 0, tot = ov + un; if (tot < 100) return '';
    const usd = v => v >= 1000 ? '$' + (v / 1000).toFixed(v >= 1e4 ? 0 : 1) + 'k' : '$' + Math.round(v), big = ov >= 500 && ov >= 2 * un ? 'o' : un >= 500 && un >= 2 * ov ? 'n' : '';
    return `<section class="pbx-card2 pbx-rest"><header><h3>Resting orders</h3><small>Novig · untested</small></header>
      <div class="pbx-rest-b"><div class="pbx-rest-bar" role="img" aria-label="Over ${usd(ov)} against Under ${usd(un)}"><u class="o" style="width:${(ov / tot * 100).toFixed(1)}%"></u><u class="n" style="width:${(un / tot * 100).toFixed(1)}%"></u></div>
        <p class="pbx-rest-v">${big === 'o' ? `Over <b>${usd(ov)}</b>` : `Over ${usd(ov)}`} · ${big === 'n' ? `Under <b>${usd(un)}</b>` : `Under ${usd(un)}`} <span class="muted">at ${rung.k}</span></p>
        <p class="note">Offers within 3¢ of each side's best bid on Novig, not trades. Untested as a signal: the test is registered and reads on or after Dec 7.</p></div></section>`;
  }
  function sigCard(x, all0, hist, side){
    const S = sigOf(x, all0, hist);
    const head = `<header><h3>Prop signals</h3>${S ? `<small>Model side: ${S.ms === 'O' ? 'Over' : 'Under'}</small>` : ''}</header>`;
    if (!S) return `<section class="pbx-card2 pbx-sig">${head}<p class="note">No model price on this prop, so there is nothing to check.</p></section>`;
    if (!PSIG) return `<section class="pbx-card2 pbx-sig">${head}<p class="note">Signal records are not in this build.</p></section>`;
    const sw = S.ms === 'O' ? 'over' : 'under', mine = (side === 'o' ? 'O' : 'U') === S.ms, T = TIER[S.tier], tr = PSIG.tier[S.tier];
    const hit = rc => rc && rc[0] ? `${(rc[1] / rc[0] * 100).toFixed(1)}%` : '-', roiT = rc => { const v = recRoi(rc); return v == null ? '-' : `${sgnPt(v)}%`; }, cls = v => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
    // meter: one segment per counted check (5), agreeing first
    const nC = SIG_COUNTED.length;
    const seg = SIG_COUNTED.map(k => S.c[k].side == null ? 'n' : S.c[k].side === S.ms ? 'a' : 'd').sort((a, b) => 'adn'.indexOf(a) - 'adn'.indexOf(b));
    const ladder = [1, 2, 3, 4, 5].map(k => { const rc = agreeRec(k), roi = recRoi(rc);
      return `<div class="${S.kf === k ? 'on' : ''}" title="${rc && rc[0] ? `${rc[1]}-${rc[0] - rc[1]}, market ${hit([rc[0], rc[2]])}, ROI on ${rc[4]} priced` : ''}"><small>${k} agree</small><b>${hit(rc)}</b><i class="${cls(roi)}">${roiT(rc)}</i><em>${rc ? rc[0].toLocaleString() : 0}</em></div>`; }).join('');
    const tile = k => { const c = S.c[k], rc = c.side && PSIG.sig[k] ? PSIG.sig[k][c.side === 'O' ? 'o' : 'u'] : null, lv = k === 'model' ? PSIG.level[String(S.lv)] : null, d = recDiff(lv || rc);
      const isCtx = k === 'move' || k === 'opp';
      const st = k === 'model' ? 'm' : isCtx ? 'ctx' : !c.side ? 'n' : c.side === S.ms ? 'a' : 'd';
      return `<div class="pbx-stile ${st}" title="${esc(c.why)}"><div class="t"><small>${SIG_NAME[k]}</small>${c.side ? `<span>${c.side === 'O' ? 'Over' : 'Under'}</span>` : ''}</div><b>${esc(c.v)}</b>${d != null ? `<i class="${cls(d)}">${sgnPt(d)} pts vs market${isCtx ? ' · ctx' : ''}</i>` : `<i>${isCtx ? 'Context only' : 'No call'}</i>`}</div>`; };
    return `<section class="pbx-card2 pbx-sig">${head}
      <div class="pbx-sv ${S.tier}">
        <div class="h"><b>${T[0]}</b><span>${sw}${mine ? '' : ` · you are viewing the ${side === 'o' ? 'over' : 'under'}`}</span></div>
        <div class="pbx-mtr" aria-label="${S.kf} of ${nC} checks agree, ${S.ka} against">${seg.map(z => `<i class="${z}"></i>`).join('')}<span>${S.kf} of ${nC} agree${S.ka ? ` · ${S.ka} against` : ''}</span></div>
        <p class="hl">Props like this hit <b>${hit(tr)}</b> <span>(market ${tr && tr[0] ? hit([tr[0], tr[2]]) : '-'})</span> · ROI <b class="${cls(recRoi(tr))}">${roiT(tr)}</b></p>
      </div>
      <div class="pbx-lad">${ladder}</div>
      <div class="pbx-sg">${['model', 'market', 'minutes', 'form', 'matchup', 'impact', 'opp', 'move'].map(tile).join('')}</div>
      <p class="note">This season, ${PSIG.n.toLocaleString()} non-held props${PSIG.through ? ` through ${PSIG.through.slice(5).replace('-', '/')}` : ''}. 5 counted checks (market, matchup, minutes, form, granular impact); shot volume and line move are context only. "vs market" is how much more often that side won than the no-vig price expected. ROI is after the book's cut. Forward test from ${SIG_FWD.slice(5).replace('-', '/')}. <a href="#track" data-go="track">Full record</a></p>
    </section>`;
  }
  // Latest settled night: "Yesterday" when it is yesterday in Central, else its date (never mislabel an older night)
  const lastNightLbl = d => { const y = new Intl.DateTimeFormat('en-CA', {timeZone: 'America/Chicago'}).format(new Date(Date.now() - 864e5)); return d === y ? 'Yesterday' : `Last night ${d ? d.slice(5).replace('-', '/') : '-'}`; };
  const nightCell = rc => { if (!rc || !rc[0]) return '<td class="num muted">-</td>'; const d = recDiff(rc);
    return `<td class="num"><span class="${d > 0 ? 'pos' : d < 0 ? 'neg' : ''}">${Math.round(rc[1] / rc[0] * 1000) / 10}%</span> <small>${rc[1]}-${rc[0] - rc[1]}</small></td>`; };
  const gfAttr = gf => gf ? ` class="gf" tabindex="0" role="button" data-gf="${esc(JSON.stringify(gf))}"` : '';
  const recRow = (lbl, rc, gf, last) => { const d = recDiff(rc), roi = recRoi(rc); return `<tr${gfAttr(gf)}><td class="l">${lbl}</td><td class="num">${rc && rc[0] ? rc[0].toLocaleString() : 0}</td><td class="num">${recHit(rc)}</td><td class="num">${rc && rc[0] ? Math.round(rc[2] / rc[0] * 1000) / 10 + '%' : '-'}</td><td class="num"><span class="${d > 0 ? 'pos' : d < 0 ? 'neg' : ''}">${sgnPt(d)}</span></td><td class="num"><span class="${roi > 0 ? 'pos' : roi < 0 ? 'neg' : ''}">${roi == null ? '-' : sgnPt(roi) + '%'}</span>${rc && rc[4] ? ` <small>${rc[4].toLocaleString()}</small>` : ''}</td>${last !== undefined ? nightCell(last) : ''}</tr>`; };
  const REC_TH = '<thead><tr><th class="l"></th><th>Props</th><th>Won-lost</th><th>Market</th><th>vs market</th><th>ROI · priced</th></tr></thead>';
  // Track Record card for the A+ to D grades (data/prop_grades.json): forward, rebuilt, both sides, by Signals agreement, by stat, and the two halves
  function gradeCard(el, stat){
    if (!el) return;
    const G = PSIG && PSIG.grade; if (!G || !G.grade){ el.innerHTML = '<p class="hint">Grade records are not in this build.</p>'; return; }
    const GS = ['A+', 'A', 'A-', 'B+', 'B', 'C', 'D'], GD = {'A+': '7+ points', 'A': '6 points', 'A-': '5 points', 'B+': '4 points', 'B': '3 points', 'C': '2 points', 'D': '0 or 1 point'};
    const fwd = g => sumRec(Object.entries(G.grade_days || {}).filter(([d]) => d >= GR_FWD).map(([, o]) => o[g])), has = GS.some(g => fwd(g)[0]);
    const wl = rc => rc && rc[0] ? `${rc[1]}-${rc[0] - rc[1]}` : '-';
    const lastD = G.through, lastLbl = lastNightLbl(lastD), lastG = g => ((G.grade_days || {})[lastD] || {})[g] || null;
    const REC_TH_L = REC_TH.replace('</tr></thead>', `<th title="Settled props on ${lastD ? lastD.slice(5).replace('-', '/') : '-'} with this grade">${lastLbl}</th></tr></thead>`);
    const cell = (rc, gf) => { if (!rc || !rc[0]) return '<td class="num muted">-</td>'; const roi = recRoi(rc);
      return `<td${gfAttr(gf).replace('class="gf"', 'class="num gf"') || ' class="num"'}>${wl(rc)}<small> ${Math.round(rc[1] / rc[0] * 100)}%${roi == null ? '' : ` · <span class="${roi > 0 ? 'pos' : 'neg'}">${sgnPt(roi)}%</span>`}</small></td>`; };
    const a = G.grade.A, ap = G.grade['A+'], lmG = G.lock_min || 15, fbG = G.lock_fallback_min || 10;
    if (stat) stat.textContent = `A+: ${wl(ap)}${recRoi(ap) != null ? `, ROI ${sgnPt(recRoi(ap))}%` : ''} · A: ${wl(a)}${recRoi(a) != null ? `, ROI ${sgnPt(recRoi(a))}%` : ''} (locked ${lmG}–${fbG} min before tip)`;
    const grid = (cols, rowsK, get, head, spec) => `<div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l">${head}</th>${cols.map(c => `<th>${c[1]}</th>`).join('')}</tr></thead><tbody>${rowsK.map(g => `<tr><td class="l">${g[1]}</td>${cols.map(c => cell(get(g[0], c[0]), spec && spec(g[0], c[0]))).join('')}</tr>`).join('')}</tbody></table></div>`;
    const gl = GS.map(g => [g, g]);
    const stats = [...new Set(Object.keys(G.stat || {}).map(k => k.split('|')[1]))].sort((x, y) => sumRec(GS.map(g => G.stat[`${g}|${y}`])).at(0) - sumRec(GS.map(g => G.stat[`${g}|${x}`])).at(0));
    const a3 = Object.entries(G.a3 || {}).sort((x, y) => y[1][0] - x[1][0]), a3t = sumRec(a3.map(z => z[1]));
    const rLbl = G.restated && G.restated.mode === 'gp2_m6' ? 'M6 minutes (80% GP2_soft50 + 20% v3)' : 'capped minutes';
    el.innerHTML = `<p class="hint tplain">Every prop with 8+ games of history gets one grade (Symmetric Grade v3) from six signed parts for Over (+) or Under (−): matchup (opponent rank vs position, ±2), projection (M6 Props Sim level, ±1..3), minutes (M6 vs last 5, ±1..2), form (L10 hit rate ≥70% / ≤30%, ±1), context (confirmed starter flip ±1; mid-favorite spread −4.5 to −8.5 → −1) and granular impact (active 5-man opponent defense and offense matchup, ±1). The grade is the size of the total, on the side the points favour. Every prop locks ${lmG} minutes before tip once both starting fives confirm (${fbG} minutes at the latest), and the records count non-held props as the board showed them then: the line, the stored sportsbook price and the grade. The graded side is scored against the no-vig market's chance, and ROI is at that stored price when the graded side is also the model's side. Season ${G.first.slice(5).replace('-', '/')} to ${G.through.slice(5).replace('-', '/')} (${G.n.toLocaleString()} props). The grade rules were chosen on this season, so these are in-sample. Forward test from ${GR_FWD.slice(5).replace('-', '/')}.</p>
      <h3 class="sim-h">Forward, from ${GR_FWD.slice(5).replace('-', '/')} (the real test)</h3>
      ${has ? `<div class="tablewrap"><table class="ht tsim">${REC_TH_L}<tbody>${GS.map(g => recRow(`${g}<small>${GD[g]}</small>`, fwd(g), {g, fwd: 1}, lastG(g))).join('')}</tbody></table></div>` : '<p class="hint">No settled props since the freeze yet. The first night lands after tonight\'s games settle.</p>'}
      <h3 class="sim-h">By grade, locked ${lmG}–${fbG} min before tip (in-sample)</h3>
      <div class="tablewrap"><table class="ht tsim">${REC_TH_L}<tbody>${GS.map(g => recRow(`${g}<small>${GD[g]}</small>`, G.grade[g], {g}, lastG(g))).join('')}</tbody></table></div>
      <h3 class="sim-h">By side the grade points to</h3>
      ${grid([['o', 'Over'], ['u', 'Under']], gl, (g, s) => G.side[`${g}|${s}`], 'Grade', (g, s) => ({g, side: s}))}
      <h3 class="sim-h">By how many Signals checks agree with the model (of 5)</h3>
      ${grid([0, 1, 2, 3, 4, 5].map(k => [k, `${k} agree`]), gl, (g, k) => G.agree[`${g}|${k}`], 'Grade', (g, k) => ({g, k}))}
      <h3 class="sim-h">A+ and A with exactly 3 agreeing, by stat</h3>
      <div class="tablewrap"><table class="ht tsim">${REC_TH}<tbody>${a3.map(([s, rc]) => recRow(esc(SLABEL[s] || s), rc, {gs: ['A+', 'A'], k: 3, stat: s})).join('')}${recRow('<b>All</b>', a3t, {gs: ['A+', 'A'], k: 3})}</tbody></table></div>
      <h3 class="sim-h">By stat, top three grades</h3>
      ${grid(['A+', 'A', 'A-'].map(g => [g, g]), stats.map(s => [s, esc(SLABEL[s] || s)]), (s, g) => G.stat[`${g}|${s}`], 'Stat', (s, g) => ({g, stat: s}))}
      ${G.rebuilt && G.rebuilt.grade ? `<h3 class="sim-h">Reference: rebuilt with today's minutes model</h3>
      <p class="hint">The last look before tip, re-priced on the current minutes model. The board never showed these, so they are not the record.</p>
      <div class="tablewrap"><table class="ht tsim">${REC_TH}<tbody>${GS.map(g => recRow(`${g}<small>${GD[g]}</small>`, G.rebuilt.grade[g])).join('')}</tbody></table></div>` : ''}
      <h3 class="sim-h">First half and second half of the season</h3>
      ${grid([['h1', `Before ${G.half ? G.half.slice(5).replace('-', '/') : 'mid'}`], ['h2', `From ${G.half ? G.half.slice(5).replace('-', '/') : 'mid'}`]], gl, (g, h) => G[h] && G[h][g], 'Grade', (g, h) => ({g, half: h}))}
      <p class="hint">Each cell is won-lost, then hit rate, then ROI. vs market: the side's win rate minus the no-vig market's average chance for it, in points. ROI: 1 unit at the best stored price; the count beside it is how many props had a stored price. Pushes are left out. A+ and A are small samples, and the cells split by stat or agreement are smaller still, so one or two results move a row a long way. ${lastLbl}: hit rate and won-lost for each grade on the latest settled night (${lastD ? lastD.slice(5).replace('-', '/') : '-'}); a dash means no props. Tap any record cell or row to list its plays at the bottom.</p>
      <h3 class="sim-h gpl-top">Plays, open and past</h3>
      <div class="gpl"></div>`;
    gplDraw(el);
  }
  // Track Record card for the #propboard quick-filter presets (per-market only since 12/14), in-sample + forward.
  // Each preset's forward test starts on its own date: preset_fwd_by in the build (scripts/build_prop_grades.py); MPRESET_FWD is the fallback.
  const MPRESET_FWD = '2026-12-13';
  function presetCard(el, stat){
    if (!el) return;
    const G = PSIG && PSIG.grade, PR = G && G.presets;
    if (!PR){ el.innerHTML = '<p class="hint">Preset records are not in this build.</p>'; return; }
    if (!el._pr){
      el._pr = 1;
      const open = t => {
        const r = t.closest('[data-open-preset]'); if (!r) return false;
        const p = ALL_PRESETS[r.dataset.openPreset]; if (!p) return false;
        PKEYS.forEach(k => { S.f[k] = p.f[k]; });
        S.stat = r.dataset.openStat || 'all';
        S.side = p.side || 'all';
        S.mPreset = p.mkt ? p.id : null;
        S.sort = 'edge'; S.dir = -1; S.limit = 60; save();
        if (typeof goView === 'function') goView('propboard');
        return true;
      };
      el.addEventListener('click', e => {
        const w = e.target.closest('[data-prwin]');
        if (w){ PR_WIN = w.dataset.prwin; presetCard(el, stat); return; }
        const go = e.target.closest('[data-ppl]');
        if (go){ PPL.preset = go.dataset.ppl; PPL.day = G.through; PPL.autoDay = false; PPL.view = 'all'; pplDraw(el); el.querySelector('.ppl-top').scrollIntoView({block: 'start'}); return; }
        const b = e.target.closest('[data-pplday],[data-pplpre],[data-pplview]');
        if (b){ if (b.dataset.pplday != null){ PPL.day = b.dataset.pplday; PPL.autoDay = false; } else if (b.dataset.pplpre != null) PPL.preset = b.dataset.pplpre; else PPL.view = b.dataset.pplview; pplDraw(el); return; }
        open(e.target);
      });
      el.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-open-preset]')){ e.preventDefault(); open(e.target); } });
    }
    const fmtD = d => d ? d.slice(5).replace('-', '/') : '-';
    const fwdOf = id => fmtD((G.preset_fwd_by || {})[id] || G.mpreset_fwd || MPRESET_FWD);
    const wl = rc => rc && rc[0] ? `${rc[1]}-${rc[0] - rc[1]}` : '-';
    const pct = rc => rc && rc[0] ? `${Math.round(rc[1] / rc[0] * 1000) / 10}%` : '-';
    const tn = v => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
    const mktEntries = Object.entries(MPRESETS).flatMap(([st, list]) => list.map(p => ({st, p})));
    const newP = Object.values(NPRESETS).flat();
    const allIds = [...mktEntries.map(x => x.p.id), '_mkt65'];
    const hasFwd = allIds.some(id => PR[id] && PR[id].fw && PR[id].fw[0]);
    const fwdFirst = allIds.map(id => (G.preset_fwd_by || {})[id] || G.mpreset_fwd || MPRESET_FWD).sort()[0];
    const m65R = PR._mkt65 && (hasFwd && PR._mkt65.fw[0] ? PR._mkt65.fw : PR._mkt65.all);
    if (stat){
      const tag = rc => rc === (PR._mkt65 || {}).fw ? `forward from ${fwdOf('_mkt65')}` : 'in-sample';
      stat.textContent = m65R && m65R[0] ? `All ${mktEntries.length} presets: ${wl(m65R)} (${pct(m65R)}${recRoi(m65R) != null ? `, ${sgnPt(recRoi(m65R))}% ROI` : ''}, ${tag(m65R)})`
        : '65%+ quick-filter presets, in-sample and forward';
      const nw = newP.map(p => (PR[p.id] || {}).fw).filter(rc => rc && rc[0]);   // the untested ones keep their own tally: both start at 0-0
      stat.textContent += ` · ${newP.length} new, untested: ${newP.map(p => { const rc = (PR[p.id] || {}).fw; return `${p.lbl} ${rc && rc[0] ? wl(rc) : '0-0'}`; }).join(', ')}${nw.length ? '' : `, from ${fwdOf(newP[0].id)}`}`;
    }
    const lm = (PSIG && PSIG.grade && PSIG.grade.lock_min) || 15, fb = (PSIG && PSIG.grade && PSIG.grade.lock_fallback_min) || 10, lastLbl = lastNightLbl(G.through);
    const mktName = k => MKT_NAME[k] || SLABEL[k] || k.toUpperCase();
    const ruleTxt = p => p.tip.replace(/\s*\([^)]*\)\s*$/, '');
    // the window every tile, bar and the ladder read: forward (the real test), the whole season (in-sample), either half, or the latest settled night
    const WINS = [['fw', 'Forward'], ['all', 'Season'], ['h1', `To ${fmtD(G.half)}`], ['h2', `From ${fmtD(G.half)}`], ['last', lastLbl]];
    if (!WINS.some(([k]) => k === PR_WIN)) PR_WIN = hasFwd ? 'fw' : 'all';
    const W = PR_WIN, wName = Object.fromEntries(WINS)[W], inS = W !== 'fw';
    const wM = W === 'fw' ? 'Forward, from each preset\'s own start' : wName;
    const recOf = id => (PR[id] || {})[W];
    const seg = (attr, cur, items) => `<div class="sg-seg" role="group">${items.map(([k, l]) => `<button type="button" data-${attr}="${k}" class="${k === cur ? 'on' : ''}" aria-pressed="${k === cur}">${esc(l)}</button>`).join('')}</div>`;
    const line = rc => { if (!rc || !rc[0]) return '<span class="muted">No props</span>'; const d = recDiff(rc), roi = recRoi(rc);
      return `<b>${rc[1]}-${rc[0] - rc[1]}</b> <i>${pct1(rc[1], rc[0])}%</i> · <span class="${tn(d)}">${sgnPt(d)} vs mkt</span> · <span class="${tn(roi)}">${roi == null ? '-' : sgnPt(roi) + '% ROI'}</span> <small>n ${rc[0].toLocaleString()}</small>`; };
    const open = (id, st) => `data-open-preset="${esc(id)}" data-open-stat="${esc(st || 'all')}" tabindex="0" role="button" title="Open this preset on the Props board"`;
    const listBtn = id => `<button type="button" class="linkbtn pr-list" data-ppl="${esc(id)}" title="List these props night by night">List props</button>`;
    // ladder: each preset as a bar (its win rate) with a tick at the market's chance, then the deduplicated total
    const X = v => Math.max(0, Math.min(100, (v - 35) / 50 * 100));
    const bar = (lbl, rc, id, st, rule) => { const d = recDiff(rc), roi = recRoi(rc), has = rc && rc[0], hit = has ? rc[1] / rc[0] * 100 : null, mkt = has ? rc[2] / rc[0] * 100 : null;
      return `<div class="sg-lr${id ? ' pr-go' : ' pr-tot'}"${id ? ' ' + open(id, st) : ''}><span class="sg-lk"${rule ? ` title="${esc(rule)}"` : ''}>${lbl}</span><span class="sg-trk">${has ? `<i class="sg-fill ${tn(d)}" style="width:${X(hit).toFixed(1)}%"></i><i class="sg-mk" style="left:${X(mkt).toFixed(1)}%" title="Market chance ${mkt.toFixed(1)}%"></i>` : ''}</span>
        <span class="sg-lv">${has ? `<b>${hit.toFixed(1)}%</b> <small>${wl(rc)} · n ${rc[0].toLocaleString()}</small>` : id && (ALL_PRESETS[id] || {}).isNew && W === 'fw' ? '<b>0-0</b> <small>no games yet</small>' : '-'}</span><span class="sg-ld ${tn(d)}">${has ? sgnPt(d) : '-'}</span><span class="sg-lroi ${tn(roi)}">${roi == null ? '-' : sgnPt(roi) + '%'}</span></div>`; };
    const since = id => W === 'fw' ? ` <small>from ${fwdOf(id)}</small>` : '';
    const lad = mktEntries.map(({st, p}) => bar(`<b>${esc(mktName(st))}</b> ${esc(p.lbl.replace(/^★\s*/, ''))}${since(p.id)}`, recOf(p.id), p.id, st, ruleTxt(p))).join('')
      + (PR._mkt65 ? bar(`<b>All ${mktEntries.length} presets</b> <small>each prop once</small>${since('_mkt65')}`, recOf('_mkt65'), null, null) : '');
    // holds up? the same presets across both halves and forward, as heat cells (shade = vs market)
    const heat = rc => { if (!rc || !rc[0]) return '<td class="num">-</td><td class="num">-</td><td class="num">-</td>'; const d = recDiff(rc), roi = recRoi(rc), a = Math.min(.34, Math.abs(d) / 14 * .34);
      return `<td class="num">${rc[0].toLocaleString()}</td><td class="num sg-hc" style="background:${d >= 0 ? `rgba(95,207,140,${a})` : `rgba(236,127,127,${a})`}"><b>${pct1(rc[1], rc[0])}%</b> <small class="${tn(d)}">${sgnPt(d)}</small></td><td class="num ${tn(roi)}">${roi == null ? '-' : sgnPt(roi) + '%'}</td>`; };
    const fwdNote = id => fwdOf(id) !== fmtD(fwdFirst) ? ` <small>forward from ${fwdOf(id)}</small>` : '';
    const hRows = [...mktEntries.map(({st, p}) => [`${esc(mktName(st))} · ${esc(p.lbl.replace(/^★\s*/, ''))}${fwdNote(p.id)}`, p.id]), ...(PR._mkt65 ? [[`All ${mktEntries.length} presets, each prop once${fwdNote('_mkt65')}`, '_mkt65']] : []),
      ...newP.map(p => [`New: ${esc(presetLbl(p))}${fwdNote(p.id)}`, p.id])];
    const hTh = (a, b, c) => `<thead><tr><th class="l"></th><th colspan="3">${a}</th><th colspan="3">${b}</th><th colspan="3">${c}</th></tr><tr><th class="l"></th>${'<th>Props</th><th>Hit · vs mkt</th><th>ROI</th>'.repeat(3)}</tr></thead>`;
    const RB = G.rebuilt && G.rebuilt.presets;
    el.innerHTML = `<div class="sg-bar"><div class="sg-f"><i>Record</i>${seg('prwin', W, WINS)}</div></div>
      <p class="hint tplain sg-note">Showing <b>${esc(wName)}</b>${inS ? ' (in-sample: the presets were chosen on this season)' : ' (nights after each preset was frozen; each row shows its own start. Grades and Signals gained the opponent impact check on Jan 1, so earlier nights are rebuilt with it, using only what was known that night)'}. Each preset is the exact quick-filter button on the <a href="#propboard" data-go="propboard">Props</a> board. Every prop locks ${lm} minutes before tip once both starting fives confirm (${fb} minutes at the latest) and counts as the board showed it then: line, stored sportsbook price and grade. Season ${fmtD(G.first)} to ${fmtD(G.through)}. Tap a preset to open it on the board.</p>
      <h3 class="sim-h">65%+ presets <small class="sg-hs">${esc(wM)} · each clears 65%+ with positive ROI in both halves · bar is the win rate, the tick is the market's chance</small></h3>
      <div class="sg-lad pr-lad"><div class="sg-lh"><span></span><span></span><span>Won-lost</span><span>vs mkt</span><span>ROI</span></div>${lad}</div>
      <h3 class="sim-h">New presets, untested <small class="sg-hs">${esc(wM)} · own records, not in the total above</small></h3>
      <div class="sg-lad pr-lad"><div class="sg-lh"><span></span><span></span><span>Won-lost</span><span>vs mkt</span><span>ROI</span></div>${newP.map(p => bar(`${esc(presetLbl(p))}${since(p.id)}`, recOf(p.id), p.id, p.st, ruleTxt(p))).join('')}</div>
      <p class="hint">Added on 12/22 and picked after seeing season results. Only props from ${fwdOf(newP[0].id)} on are a fair test, so each starts at 0-0. They are not in Plays and no bot bets them.</p>
      <h3 class="sim-h">Does it hold up? <small class="sg-hs">both halves of the season, then forward</small></h3>
      <div class="tablewrap"><table class="ht tsim">${hTh(`To ${fmtD(G.half)}`, `From ${fmtD(G.half)}`, `Forward <small>from ${fmtD(fwdFirst)} unless noted</small>`)}<tbody>${hRows.map(([l, id]) => { const d = PR[id] || {}; return `<tr><td class="l">${l}</td>${heat(d.h1)}${heat(d.h2)}${heat(d.fw)}</tr>`; }).join('')}</tbody></table></div>
      <p class="hint">vs market: the preset's win rate minus the no-vig market's average chance, in points. ROI: 1 unit at the best stored sportsbook price; Props counts every prop, and rows whose side flipped have no stored price. Edge and odds are read at the stored sportsbook price, as the board shows them, so a prop with no stored price never meets an edge or odds filter. Soft matchup is the board's filter: the opponent ranks 21st or worse at stopping this stat for an Over, 10th or better for an Under. Line moved toward side requires the locked line to sit at a better number than its first look (lower for an Over, higher for an Under). ${esc(lastLbl)} is the latest settled night (${fmtD(G.through)}). Held props, players with fewer than 8 games, and pushes are left out. Retired on 12/16 after falling below 65% or vig break-even: AST Under A -250 to -115, R+A Under A- Lean Sim L4, and 3PM Under B+ Sim L4.</p>
      ${RB ? `<h3 class="sim-h">Reference: rebuilt with today's minutes model <small class="sg-hs">not the record</small></h3>
      <p class="hint">The last look before tip, re-priced on the current minutes model. This was the headline before 12/13. The board never showed these.</p>
      <div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l"></th><th>Props</th><th>Hit · vs mkt</th><th>ROI</th></tr></thead><tbody>${hRows.map(([l, id]) => `<tr><td class="l">${l}</td>${heat((RB[id] || {}).all)}</tr>`).join('')}</tbody></table></div>` : ''}
      <h3 class="sim-h ppl-top">Props by night: counted and left out</h3>
      <div class="ppl"></div>`;
    pplDraw(el);
  }
  // Presets card: every prop that met a preset at the first look or at the lock on one night, and why any was left out of the record
  // (data/preset_plays.json from build_prop_grades.py, fetched the first time the list draws).
  const PPL = {day: null, preset: 'all', view: 'all', data: null, tried: false};
  let PR_WIN = null;                                  // the presets card's Record window: fw | all | h1 | h2 | last
  // Tonight's locked props, before the nightly build settles them into data/preset_plays.json. snapshot.py publishes board_lock.py's locked games
  // (each game's props, players, outs, starters, src_ok and the game itself, as the board showed them at the lock) as locks.json beside board.json on
  // nba-live, kept until the next morning's settle. They are re-priced here on a board made of just those games and run through each preset using the
  // exact stored-price, 8-game and hold gates the nightly build settles.
  const ctDay = t => new Date(t * 1000).toLocaleDateString('en-CA', {timeZone: 'America/Chicago'});
  const PPLK = {data: null, at: 0};
  function pplLocksLoad(el){
    if (Date.now() - PPLK.at < 60 * 1000) return; PPLK.at = Date.now();
    const repo = (typeof PB !== 'undefined' && PB && PB.repo) || 'Putput12-JP/Vault-Fantasy', br = (typeof PB !== 'undefined' && PB && PB.branch) || 'nba-live';
    fetch(`https://raw.githubusercontent.com/${repo}/${br}/locks.json?r=${Date.now()}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : Promise.reject(r.status))
      .then(d => { const sig = JSON.stringify(Object.keys(d || {}).sort()) + Object.values(d || {}).map(v => v && v.t).join(','); if (sig !== PPLK.sig){ PPLK.sig = sig; PPLK.data = d; PPLK.B = null; pplDraw(el); } })
      .catch(() => { if (PPLK.data == null) PPLK.data = false; });
  }
  function pplLockBoard(){
    if (PPLK.B !== undefined && PPLK.B !== null) return PPLK.B;
    const L = PPLK.data, live = PS && PS.live || (typeof PB !== 'undefined' && PB && PB.live) || {};
    const G = Object.entries(L || {}).filter(([, v]) => v && v.game && v.game.tip && (v.props || []).length);
    if (!G.length) return (PPLK.B = false);
    const lm = live.lock_min || (PSIG && PSIG.grade && PSIG.grade.lock_min) || 15, B = {...live, t: Math.max(...G.map(([, v]) => v.t || 0)), games: [], props: [], players: {...(live.players || {})}, starters: {...(live.starters || {})}, outs: [], locks: {}};
    G.forEach(([gid, v]) => { B.games.push(v.game); B.props.push(...v.props); Object.assign(B.players, v.players || {}); Object.assign(B.starters, v.starters || {}); B.outs.push(...(v.outs || []));
      B.locks[gid] = {t: v.t, at: v.at || (v.game.tip - lm * 60), late: !!v.late, src_ok: v.src_ok || live.src_ok}; });
    return (PPLK.B = B);
  }
  function pplTonight(cols){
    const B = pplLockBoard();
    if (!B || !ranks()) return null;
    const keep = {board: PS.board, stat: S.stat, side: S.side, game: S.game, q: S.q, f: S.f, mPreset: S.mPreset}, hits_ = [];
    try{
      PS.board = B; GRK++; GST = statusFromBoard(B); GOUT = {};
      const rows = build(B, true);
      if (!rows.length) return null;
      S.game = 'all'; S.q = '';
      const defs = Object.values(ALL_PRESETS).map(p => [p, p.st]);
      for (const [p, st] of defs){
        S.f = {...JSON.parse(JSON.stringify(FDEF)), ...p.f}; S.stat = st; S.side = p.side || 'all'; S.mPreset = p.id;
        filtered(rows.slice()).forEach(x => hits_.push([p.id, x, rowGrade(x)]));
      }
    } catch(err){ return null; }
    finally { PS.board = keep.board; S.stat = keep.stat; S.side = keep.side; S.game = keep.game; S.q = keep.q; S.f = keep.f; S.mPreset = keep.mPreset; GRK++; }
    const out = {rows: [], games: {}};
    hits_.forEach(([pid_, x, gr]) => {
      const g = x.g, day = ctDay(g.tip), on = gr && gr.over === (x.side === 'o'), rc = x.rec, a = rc ? amNum(rc.price) : null;
      (out.games[day] = out.games[day] || {})[String(g.id)] = `${g.away} @ ${g.home}`;
      const v = {day, preset: pid_, game: String(g.id), pid: x.r.e.p, player: x.r.name, team: x.r.team, stat: x.r.e.s, line: x.r.line, side: x.side,
        counted: 1, why: null, grade_first: null, edge_first: null, grade_lock: on ? gr.g : null, edge_lock: rc && rc.edge != null ? Math.round(rc.edge * 1000) / 10 : null,
        odds_lock: a == null ? null : Math.round(a), res: null, units: null, line_first: x.r.e && x.r.e.fl != null ? x.r.e.fl : null, line_lock: x.r.line, pend: 1};
      out.rows.push(cols.map(c => v[c] === undefined ? null : v[c]));
    });
    return out;
  }
  function pplDraw(el){
    const box = el.querySelector('.ppl'); if (!box) return;
    if (!PPL.tried){ PPL.tried = true;
      fetch('data/preset_plays.json').then(r => r.ok ? r.json() : Promise.reject(r.status)).then(d => { PPL.data = d; pplDraw(el); }).catch(() => { PPL.data = false; pplDraw(el); }); }
    pplLocksLoad(el);
    let D = PPL.data;
    if (D === null){ box.innerHTML = '<p class="hint">Loading props.</p>'; return; }
    if (D === false) D = {lock_min: (PSIG && PSIG.grade && PSIG.grade.lock_min) || 15, lock_fallback_min: (PSIG && PSIG.grade && PSIG.grade.lock_fallback_min) || 10, cols: ['day', 'preset', 'game', 'pid', 'player', 'team', 'stat', 'line', 'side', 'counted', 'why',
      'grade_first', 'edge_first', 'grade_lock', 'edge_lock', 'odds_lock', 'res', 'units', 'line_first', 'line_lock'], games: {}, rows: []};
    const settled = new Set(D.rows.map(r => r[D.cols.indexOf('day')]));
    const cols = D.cols.includes('pend') ? D.cols : [...D.cols, 'pend'];
    if (PPLK.T == null || PPLK.Tsig !== PPLK.sig + '|' + cols.length){ PPLK.Tsig = PPLK.sig + '|' + cols.length; PPLK.T = pplTonight(cols); }   // re-priced only when locks.json changes
    const T = PPLK.T;
    const liveDays = new Set();
    if (T){ const add = T.rows.filter(r => !settled.has(r[0]));          // a night the nightly build already settled keeps its stored rows
      add.forEach(r => liveDays.add(r[0]));
      D = {...D, cols, rows: [...add, ...D.rows], games: {...T.games, ...D.games}}; }
    if (!D.rows.length){ box.innerHTML = '<p class="hint">The night list is not in this build yet.</p>'; return; }
    const ix = {}; D.cols.forEach((c, i) => { ix[c] = i; });
    const nights = [...new Set(D.rows.map(r => r[ix.day]))].sort().reverse();
    const G = PSIG && PSIG.grade || {};
    if (PPL.day && liveDays.has(PPL.day) === false && PPL.autoDay && liveDays.size) PPL.day = null;     // tonight's first lock lands: move to it unless a night was picked
    if (!PPL.day || !nights.includes(PPL.day)){ PPL.day = liveDays.size ? [...liveDays].sort().pop() : nights.includes(G.through) ? G.through : nights[0]; PPL.autoDay = true; }
    const live = liveDays.has(PPL.day);
    const mktName = k => MKT_NAME[k] || SLABEL[k] || k.toUpperCase();
    const pres = [['all', 'Any preset'], ...Object.values(ALL_PRESETS).map(p => [p.id, presetLbl(p)])];
    const pName = Object.fromEntries(pres);
    const seg = (attr, cur, items) => `<div class="sg-seg" role="group">${items.map(([k, l]) => `<button type="button" data-${attr}="${esc(k)}" class="${k === cur ? 'on' : ''}" aria-pressed="${k === cur}">${esc(l)}</button>`).join('')}</div>`;
    // one entry per prop and side; with "Any preset" a prop lists every preset it met
    const by = new Map();
    D.rows.forEach(r => {
      if (r[ix.day] !== PPL.day || (PPL.preset !== 'all' && r[ix.preset] !== PPL.preset)) return;
      const k = `${r[ix.game]}|${r[ix.pid]}|${r[ix.stat]}|${r[ix.side]}`;
      const z = by.get(k) || {r, ids: [], cnt: [], why: []};
      z.ids.push(r[ix.preset]); if (r[ix.counted]) z.cnt.push(r[ix.preset]); else z.why.push(r[ix.why]);
      by.set(k, z);
    });
    let list = [...by.values()].map(z => ({...z, counted: z.cnt.length > 0}));
    const nC = list.filter(z => z.counted), nL = list.filter(z => !z.counted);
    const rec = a => { const w = a.filter(z => z.r[ix.res] === 'W').length, l = a.filter(z => z.r[ix.res] === 'L').length; return w + l ? `${w}-${l}` : 'no results'; };
    if (PPL.view === 'in') list = nC; else if (PPL.view === 'out') list = nL;
    list.sort((a, b) => (b.counted - a.counted) || String(a.r[ix.game]).localeCompare(String(b.r[ix.game])) || String(a.r[ix.player]).localeCompare(String(b.r[ix.player])));
    const mt = g => (D.games[PPL.day] || {})[g] || '';
    const gE = (g, e) => g || e != null ? `${g ? `<b>${g}</b>` : '<span class="muted" title="The grade pointed to the other side">other side</span>'}${e != null ? ` <small class="${e > 0 ? 'pos' : 'neg'}">${sgnPt(e)}%</small>` : ''}` : '<span class="muted">-</span>';
    const res = v => v === 'W' ? '<span class="pos">Won</span>' : v === 'L' ? '<span class="neg">Lost</span>' : v === 'P' ? 'Push' : '<span class="muted">-</span>';
    const rowsH = list.map(z => { const r = z.r;
      const st = r[ix.pend] ? `<span class="pos">Locked</span><small>${PPL.preset === 'all' ? z.cnt.map(i => esc(pName[i] || i)).join(', ') + ' · ' : ''}counted when the night settles</small>`
        : z.counted ? `<span class="pos">Counted</span>${PPL.preset === 'all' ? `<small>${z.cnt.map(i => esc(pName[i] || i)).join(', ')}</small>` : ''}`
        : `<span class="muted">Left out</span><small>${esc([...new Set(z.why)].join('; '))}</small>`;
      return `<tr><td class="l">${esc(r[ix.player])}<small>${esc(r[ix.team])}${mt(r[ix.game]) ? ' · ' + esc(mt(r[ix.game])) : ''}</small></td>
        <td>${r[ix.side] === 'o' ? 'Over' : 'Under'} ${r[ix.line]} ${esc(SLABEL[r[ix.stat]] || r[ix.stat])}${ix.line_first != null && r[ix.line_first] != null && r[ix.line_first] !== r[ix.line] ? `<small>first look: ${r[ix.side] === 'o' ? 'Over' : 'Under'} ${r[ix.line_first]}</small>` : ''}${PPL.preset === 'all' && !z.counted ? `<small>${z.ids.map(i => esc(pName[i] || i)).join(', ')}</small>` : ''}</td>
        <td class="num">${gE(r[ix.grade_first], r[ix.edge_first])}</td><td class="num">${gE(r[ix.grade_lock ?? ix.grade_tip], r[ix.edge_lock ?? ix.edge_tip])}${r[ix.odds_lock ?? ix.odds_tip] != null ? `<small>${r[ix.odds_lock ?? ix.odds_tip] > 0 ? '+' : ''}${r[ix.odds_lock ?? ix.odds_tip]}</small>` : ''}</td>
        <td class="l">${st}</td><td class="num">${r[ix.pend] ? '<span class="muted">Pending</span>' : res(r[ix.res])}${z.counted && r[ix.units] != null ? `<small>${sgnPt(r[ix.units])}u</small>` : ''}</td></tr>`; }).join('');
    const fD = d => d.slice(5).replace('-', '/');
    const lmD = D.lock_min || 15, fbD = D.lock_fallback_min || 10;
    box.innerHTML = `<div class="sg-bar"><div class="sg-f"><i>Night</i>${seg('pplday', PPL.day, nights.slice(0, 10).map(d => [d, liveDays.has(d) ? `${fD(d)} · Locked` : fD(d)]))}</div>
        <div class="sg-f"><i>Show</i>${seg('pplview', PPL.view, [['all', 'All'], ['in', 'Counted'], ['out', 'Left out']])}</div></div>
      <div class="sg-bar"><div class="sg-f"><i>Preset</i>${seg('pplpre', PPL.preset, pres)}</div></div>
      <p class="gpl-f"><b>${esc(pName[PPL.preset] || PPL.preset)} on ${fD(PPL.day)}</b>: ${live ? `${nC.length} locked so far tonight. Results and any left out show once the night settles.` : `${nC.length} counted (${rec(nC)}), ${nL.length} left out${nL.length ? ` (would have gone ${rec(nL)})` : ''}.`}</p>
      ${list.length ? `<div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l">Player</th><th>Play</th><th>First look</th><th>At lock</th><th class="l">In the record?</th><th>Result</th></tr></thead><tbody>${rowsH}</tbody></table></div>`
        : live ? `<p class="hint">No locked prop meets this preset yet tonight. More games lock ${lmD}–${fbD} minutes before each tip.</p>` : '<p class="hint">No props met this preset at either look on this night.</p>'}
      ${live ? `<p class="hint">Tonight's props come from the Props board as each game froze at its lock, checked against the stored sportsbook price, 8-game history minimum and injury holds.</p>` : ''}
      <p class="hint">A prop locks ${lmD} minutes before tip once both starting fives confirm (${fbD} minutes at the latest), and the record counts it as the board showed it then: the line, the stored sportsbook price and the grade. A prop that met the preset at the first look of the day but not at the lock is listed with the check it missed; if the line moved, the first-look line is shown under the play. Left-out results are shown for reference and are not in any record. Grade and edge are for this side; edge is measured at the stored sportsbook price.</p>`;
  }
  // Plays behind a record: open ones from the live board (graded the same way as the Props column), past ones from data/prop_grade_plays.json
  // (every settled play, fetched the first time the card draws). GPL.f is the cell tapped: {g | gs, side, k, stat, half, fwd}, anything unset is not filtered.
  const GPL = {f: {g: 'A+'}, n: 25, data: null, tried: false};
  const gplName = id => { const X = PIDX[id]; return X && X.p ? esc(X.p.name) : '#' + id; };
  const gplGrades = f => f.gs || (f.g ? [f.g] : ['A+', 'A', 'A-']);
  const gplLabel = f => [gplGrades(f).join(' + '), f.side && (f.side === 'o' ? 'Over' : 'Under'), f.k != null && `${f.k} agree`, f.stat && (SLABEL[f.stat] || f.stat),
    f.half && ((PSIG && PSIG.grade && PSIG.grade.half ? PSIG.grade.half.slice(5).replace('-', '/') : 'mid') + (f.half === 'h1' ? ' and before' : ' and after')), f.fwd && `forward from ${GR_FWD.slice(5).replace('-', '/')}`].filter(Boolean).join(' · ');
  function gplHas(f, z, half){        // z: {g, side, stat, k, day} for a play, past or open
    return gplGrades(f).includes(z.g) && (!f.side || f.side === z.side) && (f.k == null || f.k === z.k) && (!f.stat || f.stat === z.stat)
      && (!f.half || (z.day == null ? false : f.half === 'h1' ? z.day < half : z.day >= half)) && (!f.fwd || z.day == null || z.day >= GR_FWD);
  }
  function gplOpen(f){
    const B = PS && PS.live || (typeof PB !== 'undefined' && PB && PB.live); if (!B || !(B.props || []).length || !ranks()) return [];
    const keep = PS.board; PS.board = B;                // pricing a row reads the board the Props tab is showing; borrow this one while the Track Record draws
    let rows; try{ GRK++; GST = statusFromBoard(B); GOUT = {}; rows = build(B).map(x => ({x, g: rowGrade(x)})); } catch(err){ return []; } finally { PS.board = keep; }
    rows = rows.filter(z => !z.x.r.leanHold && z.g && z.g.over === (z.x.side === 'o') && gplGrades(f).includes(z.g.g));
    if (f.half) return [];                              // an open play belongs to neither half yet
    if (f.k != null) rows = rows.filter(z => { const all0 = (z.x.r._logs || (z.x.r._logs = logsOf(z.x.r))).all.filter(q => !q[4]), S = sigOf(z.x, all0, null);
      return S && S.ms === (z.g.over ? 'O' : 'U') && S.kf === f.k; });
    return rows.filter(z => (!f.side || f.side === z.x.side) && (!f.stat || f.stat === z.x.r.e.s))
      .sort((a, b) => (a.x.g ? a.x.g.tip : 0) - (b.x.g ? b.x.g.tip : 0) || a.x.r.e.p - b.x.r.e.p);
  }
  function gplLoad(el){
    if (GPL.tried) return; GPL.tried = true;
    fetch('data/prop_grade_plays.json').then(r => r.ok ? r.json() : Promise.reject(r.status)).then(d => { GPL.data = d; gplDraw(el); }).catch(() => { GPL.data = false; gplDraw(el); });
  }
  function gplDraw(el){
    const box = el.querySelector('.gpl'); if (!box) return;
    if (!el._gpl){ el._gpl = 1;
      const pick = t => { const c = t.closest('[data-gf]'); if (!c) return false; try{ GPL.f = JSON.parse(c.dataset.gf); } catch(err){ return false; } GPL.n = 25; gplDraw(el);
        el.querySelector('.gpl-top').scrollIntoView({block: 'start'}); return true; };
      el.addEventListener('click', e => { if (pick(e.target)) return; const m = e.target.closest('[data-gplmore]'); if (m){ GPL.n += 50; gplDraw(el); } });
      el.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-gf]')){ e.preventDefault(); pick(e.target); } }); }
    gplLoad(el);
    const f = GPL.f, half = PSIG && PSIG.grade && PSIG.grade.half, D = GPL.data;
    el.querySelectorAll('[data-gf].gf-on').forEach(c => c.classList.remove('gf-on'));
    el.querySelectorAll('[data-gf]').forEach(c => { if (c.dataset.gf === JSON.stringify(f)) c.classList.add('gf-on'); });
    const past = D ? D.plays.filter(z => gplHas(f, {g: z[7], side: z[4], stat: z[2], k: z[8], day: z[0]}, half)) : [], open = gplOpen(f);
    const w = past.filter(z => z[5]).length, uu = past.filter(z => z[6] != null), un = uu.reduce((t, z) => t + z[6], 0);
    const openRows = open.map(({x, g}) => `<tr><td class="l">${gplName(x.r.e.p)}<small>${x.r.team || ''}${x.opp ? ' vs ' + x.opp : ''}</small></td><td>${esc(SLABEL[x.r.e.s] || x.r.e.s)}</td><td><b>${g.g}</b> ${x.side === 'o' ? 'Over' : 'Under'} ${x.r.line}</td><td class="num">${x.g ? clock(x.g.tip) + ' ' + TZL : '-'}</td></tr>`).join('');
    const pastRows = past.slice(0, GPL.n).map(z => `<tr><td class="l">${gplName(z[1])}<small>${z[0].slice(5).replace('-', '/')}</small></td><td>${esc(SLABEL[z[2]] || z[2])}</td><td><b>${z[7]}</b> ${z[4] === 'o' ? 'Over' : 'Under'} ${z[3]}</td><td class="num"><span class="${z[5] ? 'pos' : 'neg'}">${z[5] ? 'Won' : 'Lost'}</span>${z[6] == null ? '' : `<small> ${sgnPt(z[6])}u</small>`}</td></tr>`).join('');
    box.innerHTML = `<p class="gpl-f"><b>${esc(gplLabel(f))}</b>${JSON.stringify(f) !== JSON.stringify({gs: ['A+', 'A', 'A-']}) ? ` <button type="button" class="linkbtn" data-gf='${esc(JSON.stringify({gs: ['A+', 'A', 'A-']}))}'>All top grades</button>` : ''}</p>
      <h4 class="gpl-h">Open now <small>${open.length}</small></h4>
      ${open.length ? `<div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l">Player</th><th>Stat</th><th>Play</th><th>Tip</th></tr></thead><tbody>${openRows}</tbody></table></div>`
        : '<p class="hint">No open plays for this cell. They appear when the board has props that have not tipped yet.</p>'}
      <h4 class="gpl-h">Past <small>${past.length ? `${w}-${past.length - w} · ${Math.round(w / past.length * 100)}%${uu.length ? ` · ${sgnPt(un)}u` : ''}` : ''}</small></h4>
      ${D === null ? '<p class="hint">Loading plays.</p>' : D === false ? '<p class="hint">The play list is not in this build.</p>'
        : past.length ? `<div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l">Player · date</th><th>Stat</th><th>Play</th><th>Result</th></tr></thead><tbody>${pastRows}</tbody></table></div>
        ${past.length > GPL.n ? `<p class="hint"><button type="button" class="linkbtn" data-gplmore="1">Show 50 more</button> (${GPL.n} of ${past.length})</p>` : ''}` : '<p class="hint">No settled plays for this cell.</p>'}
      <p class="hint">Past plays are the season's, in-sample: the graded side at the lock (${(PSIG && PSIG.grade && PSIG.grade.lock_min) || 15}–${(PSIG && PSIG.grade && PSIG.grade.lock_fallback_min) || 10} min before tip), non-held props with 8+ games of history. Units are at the best stored sportsbook price, for plays where the graded side is also the model's side.</p>`;
  }
  // Track Record card: each tier rebuilt (before the freeze) and forward, plus every check's record by side
  let SIG_MK = '', SIG_SD = '', SIG_GR = '', SIG_LV = '';                      // Track Record signals filters: market ('' = all) and the model's side ('' = both, 'o', 'u')
  const pct1 = (a, b) => b ? Math.round(a / b * 1000) / 10 : null;
  const tone = v => v > 0 ? 'pos' : v < 0 ? 'neg' : '';
  function trackCard(el, stat){
    if (!el) return;
    if (!PSIG){ el.innerHTML = '<p class="hint">Signal records are not in this build.</p>'; return; }
    if (!el._mk){ el._mk = 1; el.addEventListener('click', e => { const b = e.target.closest('[data-sigmk],[data-sigsd],[data-siggr],[data-siglv]'); if (!b) return;
      if (b.dataset.sigmk != null) SIG_MK = b.dataset.sigmk; else if (b.dataset.sigsd != null) SIG_SD = b.dataset.sigsd; else if (b.dataset.siglv != null) SIG_LV = b.dataset.siglv; else SIG_GR = b.dataset.siggr; trackCard(el, stat); }); }
    const th = REC_TH, tiers = ['strong', 'lean', 'split', 'against'], fwd = SIG_FWD.slice(5).replace('-', '/'), fmtD = d => d.slice(5).replace('-', '/');
    const mk = PSIG.stat_agree && PSIG.stat_agree[SIG_MK] ? SIG_MK : '', sd = SIG_SD === 'o' || SIG_SD === 'u' ? SIG_SD : '';
    const GRL = cubeOk() ? ['A+', 'A', 'A-', 'B+', 'B', 'C', 'D'].filter(g => PSIG.grade.cube_agree[g]) : [], gr = GRL.includes(SIG_GR) ? SIG_GR : '', lv = PSIG.stat_agree && ['1', '2', '3', '4'].includes(SIG_LV) ? SIG_LV : '';
    const split = !!PSIG.stat_agree, mkL = mk ? SLABEL[mk] || mk : 'All markets', sdL = sd === 'o' ? 'Overs' : sd === 'u' ? 'Unders' : 'Overs and Unders', scope = `${gr ? 'Grade ' + gr + ' · ' : ''}${lv ? 'Sim level ' + lv + ' · ' : ''}${mkL} · ${sdL}`;
    const mks = split ? Object.keys(PSIG.stat_agree).sort((a, b) => agreeMin(0, b)[0] - agreeMin(0, a)[0]) : [];
    const fw = tiers.map(t => tierRec(t, true, mk, sd, gr, lv)), rb = tiers.map(t => tierRec(t, false, mk, sd, gr, lv)), any = fw.some(rc => rc && rc[0]);
    const st = tierRec('strong', true);
    if (stat) stat.textContent = st && st[0] ? `Strong, forward: ${st[1]}-${st[0] - st[1]}${recRoi(st) != null ? `, ROI ${sgnPt(recRoi(st))}%` : ''}` : 'Strong, rebuilt: ' + (() => { const b = tierRec('strong', false); return b && b[0] ? `${b[1]}-${b[0] - b[1]}, ROI ${sgnPt(recRoi(b))}% (in-sample)` : 'no props'; })();
    // a record as a compact stat line: won-lost, hit %, vs market, ROI
    const line = rc => { if (!rc || !rc[0]) return '<span class="muted">No props</span>'; const d = recDiff(rc), roi = recRoi(rc);
      return `<b>${rc[1]}-${rc[0] - rc[1]}</b> <i>${pct1(rc[1], rc[0])}%</i> · <span class="${tone(d)}">${sgnPt(d)} vs mkt</span> · <span class="${tone(roi)}">${roi == null ? '-' : sgnPt(roi) + '% ROI'}</span> <small>n ${rc[0].toLocaleString()}</small>`; };
    const tile = (t, i) => { const rc = fw[i], r2 = rb[i], d = recDiff(rc), roi = recRoi(rc), hit = rc && rc[0] ? pct1(rc[1], rc[0]) : null, mkt = rc && rc[0] ? pct1(rc[2], rc[0]) : null;
      return `<div class="sg-tile sg-${t}" title="${esc(TIER[t][1])}"><div class="sg-tn">${TIER[t][0]}<small>${esc(TIER[t][1])}</small></div>
        ${rc && rc[0] ? `<div class="sg-big ${tone(d)}">${hit}<small>%</small></div><div class="sg-sub"><b>${rc[1]}-${rc[0] - rc[1]}</b> forward · mkt ${mkt}%</div>
        <div class="sg-pair"><span><i>vs mkt</i><b class="${tone(d)}">${sgnPt(d)}</b></span><span><i>ROI</i><b class="${tone(roi)}">${roi == null ? '-' : sgnPt(roi) + '%'}</b></span><span><i>Props</i><b>${rc[0].toLocaleString()}</b></span></div>`
        : `<div class="sg-big muted">-</div><div class="sg-sub">No settled props since ${fwd}</div>`}
        <div class="sg-rb"><i>Rebuilt, in-sample</i> ${line(r2)}</div></div>`; };
    const lad = [0, 1, 2, 3, 4, 5].map(k => { const rc = agreeRec(k, mk, sd, gr, lv), d = recDiff(rc), roi = recRoi(rc), has = rc && rc[0], hit = has ? rc[1] / rc[0] * 100 : null, mkt = has ? rc[2] / rc[0] * 100 : null,
      X = v => Math.max(0, Math.min(100, (v - 35) / 40 * 100));
      return `<div class="sg-lr"><span class="sg-lk">${k} of 5 agree</span><span class="sg-trk">${has ? `<i class="sg-fill ${tone(d)}" style="width:${X(hit).toFixed(1)}%"></i><i class="sg-mk" style="left:${X(mkt).toFixed(1)}%" title="Market chance ${mkt.toFixed(1)}%"></i>` : ''}</span>
        <span class="sg-lv">${has ? `<b>${hit.toFixed(1)}%</b> <small>${rc[1]}-${rc[0] - rc[1]} · n ${rc[0].toLocaleString()}</small>` : '-'}</span><span class="sg-ld ${tone(d)}">${has ? sgnPt(d) : '-'}</span><span class="sg-lroi ${tone(roi)}">${roi == null ? '-' : sgnPt(roi) + '%'}</span></div>`; }).join('');
    const heat = (rc) => { if (!rc || !rc[0]) return '<td class="num">-</td><td class="num">-</td><td class="num">-</td>'; const d = recDiff(rc), roi = recRoi(rc), a = Math.min(.34, Math.abs(d) / 14 * .34);
      return `<td class="num">${rc[0].toLocaleString()}</td><td class="num sg-hc" style="background:${d >= 0 ? `rgba(95,207,140,${a})` : `rgba(236,127,127,${a})`}"><b>${pct1(rc[1], rc[0])}%</b> <small class="${tone(d)}">${sgnPt(d)}</small></td><td class="num ${tone(roi)}">${roi == null ? '-' : sgnPt(roi) + '%'}</td>`; };
    const seg = (attr, cur, items) => `<div class="sg-seg" role="group">${items.map(([k, l]) => `<button type="button" data-${attr}="${k}" class="${k === cur ? 'on' : ''}" aria-pressed="${k === cur}">${esc(l)}</button>`).join('')}</div>`;
    const ov = ['o', 'u'].map(z => [z === 'o' ? 'Over' : 'Under', agreeMin(0, mk, z, gr, lv), agreeMin(3, mk, z, gr, lv)]);
    const rLbl = PSIG.restated && PSIG.restated.mode === 'gp2_m6' ? 'M6 minutes (80% GP2_soft50 + 20% v3)' : 'capped minutes';
    const lmS = (PSIG && PSIG.lock_min) || 15, fbS = (PSIG && PSIG.lock_fallback_min) || 10;
    el.innerHTML = `<div class="sg-bar">${GRL.length ? `<div class="sg-f"><i>Grade</i>${seg('siggr', gr, [['', 'All']].concat(GRL.map(g => [g, g])))}</div>` : ''}${split ? `<div class="sg-f"><i>Market</i>${seg('sigmk', mk, [['', 'All']].concat(mks.map(k => [k, SLABEL[k] || k])))}</div>
        <div class="sg-f"><i>Model side</i>${seg('sigsd', sd, [['', 'Both'], ['o', 'Over'], ['u', 'Under']])}</div>
        <div class="sg-f"><i>Sim level</i>${seg('siglv', lv, [['', 'All'], ['1', 'L1'], ['2', 'L2'], ['3', 'L3'], ['4', 'L4']])}</div>` : ''}</div>
      <p class="hint tplain sg-note">Showing <b>${esc(scope)}</b>. Every prop gets 5 fixed counted checks (market, matchup, minutes, form, granular impact; shot volume and line move are context only). The verdict counts how many back the model's side. Records use non-held props on the model's side at the lock (${lmS} min before tip once both starting fives confirm, ${fbS} min at the latest), against the no-vig market's chance and at the stored sportsbook price then. Season ${fmtD(PSIG.first)} to ${fmtD(PSIG.through)}. Forward test from ${fwd}.</p>
      <h3 class="sim-h">Verdict tiers <small class="sg-hs">forward from ${fwd} (the real test), with the in-sample rebuild beneath</small></h3>
      <div class="sg-tiles">${tiers.map(tile).join('')}</div>
      ${any ? '' : `<p class="hint">No settled props since the freeze for this cut yet. The first night lands after tonight's games settle.</p>`}
      <h3 class="sim-h">How many checks agree <small class="sg-hs">whole season · bar is the win rate, the tick is the market's chance</small></h3>
      <div class="sg-lad"><div class="sg-lh"><span></span><span></span><span>Won-lost</span><span>vs mkt</span><span>ROI</span></div>${lad}</div>
      ${split ? `<h3 class="sim-h">Over vs Under <small class="sg-hs">${esc(mkL)}, whole season</small></h3>
      <div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l"></th><th colspan="3">All props</th><th colspan="3">3 or more agree</th></tr><tr><th class="l"></th><th>Props</th><th>Hit · vs mkt</th><th>ROI</th><th>Props</th><th>Hit · vs mkt</th><th>ROI</th></tr></thead><tbody>${ov.map(([l, a, b]) => `<tr><td class="l">${l}</td>${heat(a)}${heat(b)}</tr>`).join('')}</tbody></table></div>
      <h3 class="sim-h">By market <small class="sg-hs">${esc(sdL)}, whole season</small></h3>
      <div class="tablewrap"><table class="ht tsim"><thead><tr><th class="l"></th><th colspan="3">All props</th><th colspan="3">3 or more agree</th></tr><tr><th class="l"></th><th>Props</th><th>Hit · vs mkt</th><th>ROI</th><th>Props</th><th>Hit · vs mkt</th><th>ROI</th></tr></thead><tbody>${mks.map(k => `<tr class="${k === mk ? 'sg-cur' : ''}"><td class="l">${esc(SLABEL[k] || k)}</td>${heat(agreeMin(0, k, sd, gr, lv))}${heat(agreeMin(3, k, sd, gr, lv))}</tr>`).join('')}</tbody></table></div>` : ''}
      <h3 class="sim-h">Each check, by the side it points to <small class="sg-hs">whole season, all markets</small></h3>
      <div class="tablewrap"><table class="ht tsim">${th}<tbody>${['model', ...SIG_COUNTED, 'opp', 'move'].flatMap(k => PSIG.sig[k] ? [['o', 'Over'], ['u', 'Under']].map(([z, l]) => recRow(`${SIG_NAME[k]} · ${l}${k === 'move' || k === 'opp' ? ' <small>context only</small>' : ''}`, PSIG.sig[k][z])) : []).join('')}</tbody></table></div>
      <h3 class="sim-h">Model level (Props Sim confidence) <small class="sg-hs">whole season, all markets</small></h3>
      <div class="tablewrap"><table class="ht tsim">${th}<tbody>${Object.entries(PSIG.level).map(([k, rc]) => recRow('Level ' + k, rc)).join('')}</tbody></table></div>
      <p class="hint">vs market: the side's win rate minus the no-vig market's average chance for it, in points. ROI: 1 unit at the best stored price on the model's side; the count beside it is how many props had a stored price. Pushes are left out. Checks share props, so their records are not independent. Grade, market, side and Sim level filters apply to the tiers, the agree ladder and the two tables under it (a grade counts only props whose graded side is also the model's side, so it covers fewer props than All); the check and level tables are whole-season totals.</p>`;
  }

  // ── summary strip: five tiles across the top of the prop page (grade, projection, signals, hit rate, matchup) ──
  // Every value is read from what the page already computes (rowGrade, r.mu, sigOf, hits, ranks): the strip prices nothing.
  // Colour is for or against the side being viewed. A tile with a section below scrolls to it.
  function sumStrip(x, all0, hist){
    const r = x.r, s = r.e.s, side = x.side, sw = side === 'o' ? 'Over' : 'Under', ow = side === 'o' ? 'Under' : 'Over', mine = side === 'o' ? 'O' : 'U', sgv = side === 'o' ? 1 : -1;
    const sg = v => (v > 0 ? '+' : '') + v, tile = (k, lbl, aside, body, cls, title) => `<${k ? `button type="button" data-sum="${k}"` : 'div'} class="pbx-smt${cls ? ' ' + cls : ''}"${title ? ` title="${esc(title)}"` : ''}><small><span>${lbl}</span>${aside || ''}</small>${body}</${k ? 'button' : 'div'}>`;
    const out = [];
    // grade: the letter and which side its points favour, with its six parts read for the viewed side
    const gr = rowGrade(x);
    if (!gr) out.push(tile('', 'Grade', '<em class="ut">Untested</em>', '<div class="big muted">-</div><p>No model price</p>'));
    else { const onMine = gr.over === (side === 'o'), parts = [['Matchup', gr.m], ['Projection', gr.pr], ['Minutes', gr.mi], ['Form', gr.fm], ['Context', gr.cx], ['Impact', gr.gi || 0]];
      const why = parts.map(([l, v]) => `${l} ${sg(v)}`).join(' · ');
      out.push(tile('', 'Grade', '<em class="ut">Untested</em>', `<div class="big"><span class="pbx-gr ${onMine ? grCls(gr.g) : 'off'}"><b>${gr.g}</b></span><span class="gs">${onMine ? `on the <b>${sw}</b>` : `points favour<br><b class="neg">the ${ow}</b>`}</span></div>
        <div class="pts" aria-hidden="true">${parts.map(([, v]) => `<i class="${v * sgv > 0 ? 'a' : v * sgv < 0 ? 'd' : ''}"></i>`).join('')}</div>`, '',
        `Grade ${gr.g} for the ${gr.over ? 'over' : 'under'}. Points for the over: ${why}. Untested going forward: frozen ${GR_FWD.slice(5).replace('-', '/')}.`)); }
    // Vault projection against the line
    if (num(r.mu) == null) out.push(tile('', 'Vault projection', '', '<div class="big muted">-</div><p>No projection yet</p>'));
    else { const d = r.mu - r.line, top = Math.max(r.line, r.mu) * 1.3 || 1, at = v => (v / top * 100).toFixed(1) + '%';
      out.push(tile('vault', 'Vault projection', '', `<div class="big"><b class="v">${fmt(r.mu)}</b><span class="${d * sgv > 0 ? 'pos' : d * sgv < 0 ? 'neg' : ''}">${sgn(d)} vs ${r.line}</span></div>
        <div class="pbar" aria-hidden="true"><i class="fl" style="left:${at(Math.min(r.line, r.mu))};width:${(Math.abs(d) / top * 100).toFixed(1)}%"></i><i class="ln" style="left:${at(r.line)}"></i><i class="mu" style="left:${at(r.mu)}"></i></div>`)); }
    // Signals: the tier, and how many checks agree with the model's side
    const S0 = sigOf(x, all0, hist);
    if (!S0) out.push(tile('sig', 'Signals', '', '<div class="big muted">-</div><p>No model price</p>'));
    else { const onMine = S0.ms === mine, rest = Math.max(0, SIG_COUNTED.length - S0.kf - S0.ka);
      out.push(tile('sig', 'Signals', `<em>Model: ${S0.ms === 'O' ? 'Over' : 'Under'}</em>`, `<div class="big"><b class="${onMine && (S0.tier === 'strong' || S0.tier === 'lean') ? 'pos' : !onMine || S0.tier === 'against' ? 'neg' : ''}">${TIER[S0.tier][0]}</b><span>${S0.kf} for${S0.ka ? ` · ${S0.ka} against` : ''}</span></div>
        <div class="mtr" aria-hidden="true">${'<i class="a"></i>'.repeat(S0.kf)}${'<i class="d"></i>'.repeat(S0.ka)}${'<i></i>'.repeat(rest)}</div>`, onMine ? '' : 'warn',
        `${TIER[S0.tier][0]}: ${TIER[S0.tier][1]}. ${S0.kf} of ${SIG_COUNTED.length} checks agree with the model's ${S0.ms === 'O' ? 'over' : 'under'}${onMine ? '' : `, not the ${sw.toLowerCase()} you are viewing`}.`)); }
    // hit rate over the last 10, one square per game, oldest first
    const L = hits(x).L10, g10 = all0.slice(0, 10).reverse();
    out.push(tile('chart', 'Hit rate', `<em>${sw.toLowerCase()} ${r.line}</em>`, L ? `<div class="big"><b class="${L.pct > .5 ? 'pos' : L.pct < .5 ? 'neg' : ''}">${Math.round(L.pct * 100)}%</b><span>L10 · ${L.h} of ${L.n}</span></div>
      <div class="dots" aria-hidden="true">${g10.map(z => { const v = gval(z, s); return `<i class="${v === r.line ? '' : (side === 'o' ? v > r.line : v < r.line) ? 'a' : 'd'}"></i>`; }).join('')}</div>` : '<div class="big muted">-</div><p>No games logged yet</p>'));
    // matchup: tonight's opponent's rank against his position on this stat (1st allows the fewest)
    const rk = ranks(), z = rk && x.opp && x.grp ? rk[`${x.opp}|${x.grp}|${s}`] : null, gw = x.grp === 'G' ? 'guards' : x.grp === 'C' ? 'centers' : 'forwards';
    if (!z) out.push(tile('matchup', 'Matchup', '', '<div class="big muted">-</div><p>No position rank yet</p>'));
    else { const gd = oppGood(z[0], side);
      out.push(tile('matchup', 'Matchup', `<em>${esc(x.opp)} vs ${gw}</em>`, `<div class="big"><b class="${gd > 0 ? 'pos' : gd < 0 ? 'neg' : ''}">${ord(z[0])}</b><span>${fmt(z[1])} a game</span></div>
        <p>Allows the ${z[0] <= 15 ? ord(z[0]) + ' fewest' : (z[0] === 30 ? 'most' : ord(31 - z[0]) + ' most')} ${esc(SLABEL[s])}</p>`)); }
    return `<div class="pbx-sum" role="group" aria-label="Prop summary">${out.join('')}</div>`;
  }
  // lift the strip into the empty space beside the page's view tabs, on a wide screen only (measured, so a changed header cannot cover the tabs)

  // Lock status on the prop page: Hybrid T-15 -> T-10 (locks 15m before tip when both starting fives are confirmed, else once both confirm up to a 10m floor)
  function lockBar(B, g){
    if (!g || !g.tip) return '';
    const lm = B.lock_min || 15, fb = B.lock_fallback_min || 10, at = g.tip - lm * 60, floorAt = g.tip - fb * 60, lk = B.locks && B.locks[String(g.id)], now = Date.now() / 1000;
    const ic = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="7" rx="1.5" fill="currentColor"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
    if (lk) return `<div class="pbx-lockbar on" role="status">${ic}<span><b>Locked at ${clock(lk.at)} ${TZL}</b> · the line, price and grade are final. This is exactly what the Track Record counts.${lk.late ? ' Frozen at the first look after the lock (the recorder restarted near it).' : ''}</span></div>`;
    if (now >= floorAt) return `<div class="pbx-lockbar wait" role="status">${ic}<span><b>Locking</b> · it passed the ${clock(floorAt)} ${TZL} (${fb}-min) lock floor and freezes with the next board update. The record counts it as it stood at ${clock(floorAt)}.</span></div>`;
    if (now >= at) return `<div class="pbx-lockbar wait" role="status">${ic}<span><b>Waiting on starting lineups</b> · past ${clock(at)} ${TZL} (${lm} min before tip); locks as soon as both teams' starting fives confirm, or at ${clock(floorAt)} ${TZL} (${fb} min before tip) at the latest.</span></div>`;
    const m = Math.round((at - now) / 60), rel = m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
    return `<div class="pbx-lockbar" role="status"><span class="pbx-lockdot"></span><span><b>Open · locks at ${clock(at)} ${TZL}</b> (in ${rel}, ${lm} min before tip once both starting fives confirm, ${fb} min at the latest). Until then the line, price and grade can change.</span></div>`;
  }
  function detail(B, rt){
    const root = $('pbx-root'), all = build(B);
    all.forEach(pick);
    const x = all.find(z => z.r.e.p === rt.pid && z.r.e.s === rt.s && z.side === rt.side) || all.find(z => z.r.e.p === rt.pid && z.r.e.s === rt.s);
    if (!x){ root.innerHTML = `<button type="button" class="pbx-back" data-back="1">← Props</button><section class="pbx-card2"><p class="empty" style="padding:24px">This prop is not on the board now. The game may have tipped, or the line was pulled.</p></section>`; return; }
    const r = x.r, side = x.side, g = x.g, s = r.e.s, X = PIDX[r.e.p], all0 = (r._logs || (r._logs = logsOf(r))).all.filter(z => !z[4]);
    const ms = mates(r, B); if (DS.mate && !ms.some(m => m.id === DS.mate.id)) DS.mate = null;
    const restD = new Map(all0.map((z, i) => { const n = all0[i + 1]; return [z, n && n[1] === z[1] ? z[0] - n[0] - 1 : null]; }));
    const cx = ctxGet(), gfDef = DS.gf && GF.find(f => f[0] === DS.gf), gfOk = f => z => !!f[3](z, ctxOf(z), restD.get(z));
    const logs0 = DS.mate ? mateSplit(all0, DS.mate.id, true)[DS.mate.mode] : all0;
    const trk = trGet(), grpP = X && X.p && (X.p.grp || X.p.pos), tmOf = z => GL.teams[z[2]];
    // the Filters panel: games where the opponent's rank sits in a range, and games where he played within a range of minutes or shots
    const rfIn = (z, k, c) => { const n = rankOf(tmOf(z), k, grpP, s); return n != null && n >= c[0] && n <= c[1]; };
    const rfOk = z => Object.entries(DS.rf).every(([k, c]) => k === 'pos' || trk ? rfIn(z, k, c) : true);
    const rngOk = z => RNG.every(([k, , i]) => { const c = DS.rng[k]; if (!c) return true; const v = z[i]; return v != null && (c[0] == null || v >= c[0]) && (c[1] == null || v <= c[1]); });
    const logs1 = gfDef ? logs0.filter(gfOk(gfDef)) : logs0, spOk = z => (!DS.sp.role || (z[START_I] != null && (DS.sp.role === 'start' ? z[START_I] === 1 : z[START_I] === 0))) && (DS.sp.mo == null || monOf(z) === DS.sp.mo),
      logs = logs1.filter(z => rfOk(z) && rngOk(z) && spOk(z)), h = hitsFrom(logs, s, r.line, side, x.opp);
    const mrows = ms.map(m => { const sp = mateSplit(all0, m.id, true), ok = g2 => side === 'o' ? gval(g2, s) > r.line : gval(g2, s) < r.line, rt2 = a => a.length ? a.filter(ok).length / a.length : null;
      return {m, nw: sp.w.length, nwo: sp.wo.length, aw: avg(sp.w.map(z => gval(z, s))), awo: avg(sp.wo.map(z => gval(z, s))), hw: rt2(sp.w), hwo: rt2(sp.wo), mw: avg(sp.w.map(z => z[MIN_I])), mwo: avg(sp.wo.map(z => z[MIN_I]))}; })
      .filter(z => z.nwo > 0 || /out|doubt|inactive/i.test(z.m.st || ''));
    const lad = ladder(r, side, all0), g15 = all0.slice(0, 15).reverse();
    const tday = g ? Math.floor(Date.parse(g.day + 'T00:00Z') / 864e5) : null, restT = tday != null && all0[0] ? tday - all0[0][0] - 1 : null, homeT = g ? r.team === g.home : null;
    const spT = g && g.spread != null ? (r.team === g.home ? g.spread : -g.spread) : null;
    const gfN = GF.map(f => ({f, n: f[4] && !cx ? null : logs0.filter(gfOk(f)).length, now: gfTonight(f[0], spT, homeT, restT)}));
    const okS = g2 => side === 'o' ? gval(g2, s) > r.line : gval(g2, s) < r.line, restOf = i => { const n = all0[i + 1]; return n && n[1] === all0[i][1] ? all0[i][0] - n[0] - 1 : null; };
    const sit = (lbl, f, now) => { const a = all0.filter(f); return {lbl, n: a.length, min: avg(a.map(z => z[MIN_I])), avg: avg(a.map(z => gval(z, s))), hit: a.length ? a.filter(okS).length / a.length : null, now}; };
    const sits = [sit('Home', z => z[3] === 1, homeT === true), sit('Away', z => z[3] === 0, homeT === false),
      sit('Back-to-back (0 days rest)', z => restOf(all0.indexOf(z)) === 0, restT === 0), sit('1 day rest', z => restOf(all0.indexOf(z)) === 1, restT === 1), sit('2+ days rest', z => restOf(all0.indexOf(z)) >= 2, restT != null && restT >= 2)]
      .concat(cx ? GF.filter(f => f[4]).map(f => sit(f[2], gfOk(f), gfTonight(f[0], spT, homeT, restT))) : []);
    const hist = histFor(g, r.e.p, s);
    pf.rows = [r];                                    // Watch in the header goes through the shared handler, which looks rows up here
    const stats = STATS.map(z => z[0]).filter(k => all.some(z => z.r.e.p === r.e.p && z.r.e.s === k));
    const wg = winGl(logs, DS.win, x.opp), sv = i => { const a = wg.map(z => z[i]); return DS.med ? med(a) : avg(a); };
    const fgp = (() => { const m = wg.reduce((a, z) => a + z[GI.fgm], 0), A = wg.reduce((a, z) => a + z[GI.fga], 0); return A ? m / A : null; })();
    const wl = Object.fromEntries(WIN.concat([['ALL', 'Max'], ['N', `L${DS.n}`]]));
    const hw = DS.win === 'ALL' || DS.win === 'N' ? (a => a.length ? {n: a.length, h: a.filter(okS).length, pct: a.filter(okS).length / a.length} : null)(winGl(logs, DS.win, x.opp)) : h[DS.win];
    const rkMeta = (trk ? trk.metrics.map(m => [m.k, m.l, m.h]) : []).concat(grpP ? [['pos', `Position (${SLABEL[s]})`, 'Allowed to his position group this season. 30th = most']] : []), rkName = Object.fromEntries(rkMeta.map(m => [m[0], m[1]]));
    const nAct = Object.keys(DS.rf).length + Object.keys(DS.rng).length + (DS.sp.role ? 1 : 0) + (DS.sp.mo != null ? 1 : 0);
    const actChips = Object.entries(DS.rf).map(([k, c]) => `<span class="pbx-mf">${esc(rkName[k] || k)} #${c[0]} to #${c[1]}<button type="button" data-rclear="${k}" aria-label="Clear filter">×</button></span>`).join('')
      + Object.entries(DS.rng).map(([k, c]) => `<span class="pbx-mf">${RNG.find(z => z[0] === k)[1]} ${c[0] == null ? '' : c[0]}${c[1] == null ? '+' : c[0] == null ? ' up to ' + c[1] : ' to ' + c[1]}<button type="button" data-rngclear="${k}" aria-label="Clear filter">×</button></span>`).join('')
      + (DS.sp.role ? `<span class="pbx-mf">${DS.sp.role === 'start' ? 'Starting' : 'Off the bench'}<button type="button" data-spclear="role" aria-label="Clear filter">×</button></span>` : '')
      + (DS.sp.mo != null ? `<span class="pbx-mf">${MON[DS.sp.mo]}<button type="button" data-spclear="mo" aria-label="Clear filter">×</button></span>` : '')
      + (nAct && wg.length < 8 ? `<span class="pbx-lo">small sample: ${wg.length} game${wg.length === 1 ? '' : 's'}</span>` : '');
    const hasStart = all0.some(z => z[START_I] != null), months = [...new Set(all0.map(monOf))].sort((a, b) => (a + 3) % 12 - (b + 3) % 12);   // season order: Oct first
    // Similar players against tonight's opponent this season, each game against the closing line the recorder stored. "By role": same position group, minutes within 5 and
    // a season average of this stat within 25%. "By position": the whole position group. A game with no stored closing line is not shown.
    const scl = sclGet(); let sim = null;
    try{ if (scl && x.opp && grpP){
      const SEA = GL.current_season, cur0 = all0.filter(z => z[1] === SEA), myA = avg(cur0.map(z => gval(z, s))), myM = avg(cur0.map(z => z[MIN_I])), rows = [];
      for (const [pid, plog] of Object.entries(GL.players)){
        if (+pid === r.e.p) continue;
        const info = PIDX[pid], gp = info && info.p && (info.p.grp || info.p.pos), q = scl.p[`${pid}|${s}`]; if (!gp || gp !== grpP || !q) continue;
        const cur = plog.filter(z => z[1] === SEA && !z[4]);
        if (DS.sim === 'role'){ const a = avg(cur.map(z => gval(z, s))), m = avg(cur.map(z => z[MIN_I])); if (a == null || m == null || myA == null || myM == null || Math.abs(m - myM) > 5 || Math.abs(a - myA) > Math.max(1, .25 * myA)) continue; }
        for (const z of cur){ if (GL.teams[z[2]] !== x.opp) continue; const c = q.find(k => k[2] === x.opp && Math.abs(k[0] - z[0]) <= 1); if (c) rows.push({day: z[0], team: info.t, pid, name: info.p.name, line: c[1], res: gval(z, s)}); }
      }
      rows.sort((a, b) => b.day - a.day);
      const dp = rows.filter(z => z.line > 0), fav = d => d != null && (side === 'o' ? d > 0 : d < 0), dec = rows.filter(z => z.res !== z.line), hit = dec.filter(z => side === 'o' ? z.res > z.line : z.res < z.line).length;
      sim = {rows, ad: avg(rows.map(z => z.res - z.line)), ap: avg(dp.map(z => (z.res - z.line) / z.line)), hit, n: dec.length, fav};
    }
    }catch(err){ sim = null; console.error('similar players', err); }
    const simHtml = `<section class="pbx-card2"><header><h3>Similar players vs ${esc(x.opp || 'tonight\'s opponent')}</h3><small>${esc(SLABEL[s])} against the closing line, this season${scl ? `, lines recorded since ${mdShort(Math.floor(Date.parse(scl.first + 'T00:00Z') / 864e5))}` : ''}</small></header>
        <div class="pbx-wins"><span class="seg"><button type="button" data-sim="role" aria-pressed="${DS.sim === 'role'}" title="Same position, minutes within 5, ${esc(SLABEL[s])} average within 25%">By role</button><button type="button" data-sim="pos" aria-pressed="${DS.sim === 'pos'}">By position</button></span></div>
        ${!scl ? '<p class="note">Loading closing lines…</p>' : !sim ? '<p class="note">No opponent for this prop yet.</p>' : !sim.rows.length ? `<p class="note">No similar player has a recorded closing line against ${esc(x.opp)} this season yet.</p>` : `
        <div class="pbx-sim3"><div><small>Avg diff</small><b class="${sim.ad == null ? '' : sim.fav(sim.ad) ? 'pos' : 'neg'}">${sim.ad == null ? '-' : sgn(sim.ad, 2)}</b></div><div><small>Avg diff %</small><b class="${sim.ap == null ? '' : sim.fav(sim.ap) ? 'pos' : 'neg'}">${sim.ap == null ? '-' : sgn(sim.ap * 100, 0) + '%'}</b></div><div><small>Hit rate · ${side === 'o' ? 'over' : 'under'}</small><b class="${sim.n && sim.hit / sim.n > .5 ? 'pos' : sim.n && sim.hit / sim.n < .5 ? 'neg' : ''}">${sim.n ? Math.round(sim.hit / sim.n * 100) + '%' : '-'}<i>${sim.hit} of ${sim.n}</i></b></div></div>
        <div class="pbx-scroll"><table class="pbx-pt pbx-st pbx-simt"><thead><tr><th>Date</th><th>Team</th><th>Player</th><th>Line</th><th>Result</th><th>Diff %</th></tr></thead><tbody>
          ${sim.rows.slice(0, 40).map(z => { const d = z.line > 0 ? (z.res - z.line) / z.line : null; return `<tr><td>${mdShort(z.day)}</td><td>${esc(z.team || '')}</td><td><span class="pbx-tmh sm"><b>${esc(initials(z.name))}</b><img src="${phSrc(z.pid)}" alt="" loading="lazy" onerror="this.remove()"></span>${esc(z.name.split(' ')[0][0] + '. ' + z.name.split(' ').slice(1).join(' '))}</td><td>${z.line}</td><td>${fmt(z.res)}</td><td>${d == null ? '-' : `<span class="pbx-dp ${sim.fav(d) ? 'g' : 'r'}">${sgn(d * 100, 0)}%</span>`}</td></tr>`; }).join('')}
        </tbody></table></div><p class="note">${sim.rows.length} game${sim.rows.length === 1 ? '' : 's'}. Lines are the closing lines our recorder stored, so games before it started are missing, and a small count swings hard. Context, not a bet signal.</p>`}
      </section>`;
    const tmCards = mrows.length ? `<p class="pbx-cap">His ${esc(SLABEL[s])} average without that teammate, against with. Tap a card to see only the games he missed.</p>
          <div class="pbx-tms">${mrows.map(z => { const d = z.awo != null && z.aw != null ? z.awo - z.aw : null, big = d != null && z.nwo >= 3, fav = d != null && (side === 'o' ? d > 0 : d < 0), on = DS.mate && DS.mate.id === z.m.id && DS.mate.mode === 'wo', nm = z.m.name.split(' '), st = z.m.st && /out|doubt|quest|inactive/i.test(z.m.st) ? z.m.st : null;
            return `<button type="button" class="pbx-tm${on ? ' on' : ''}" data-mate="${z.m.id}" aria-pressed="${on}" title="${esc(z.m.name)}: ${z.nwo} game${z.nwo === 1 ? '' : 's'} without, ${z.nw} with"><span class="pbx-tmh"><b>${esc(initials(z.m.name))}</b><img src="${phSrc(z.m.id)}" alt="" loading="lazy" onerror="this.remove()"></span>
              ${st ? `<span class="pbx-otag${/quest/i.test(st) ? ' q' : ''}">${/quest/i.test(st) ? 'QUES' : /doubt/i.test(st) ? 'DOUBT' : 'OUT'}</span>` : '<span class="pbx-otag-gap"></span>'}<span class="nm">${esc(nm[0][0] + '. ' + nm.slice(1).join(' '))}</span>
              <b class="d${big ? (fav ? ' pos' : ' neg') : ''}">${d == null ? '-' : sgn(d)}</b><small>${z.nwo} game${z.nwo === 1 ? '' : 's'} without</small></button>`; }).join('')}</div>` : '';
    // Suggested: only the situations that describe TONIGHT's game (his opponent sits in the top or bottom ten on a ranking, tonight's venue, rest, line, a teammate ruled out),
    // each with the hit rate it would have had for the viewed side over all his games. Ordered by sample size, never by how good the hit rate looks, and a thin sample is greyed.
    const base = all0.length ? all0.filter(okS).length / all0.length : null, sugg = [];
    const sgAdd = (key, label, a, on) => { if (a.length >= 3) sugg.push({key, label, n: a.length, hit: a.filter(okS).length / a.length, on}); };
    try{
    if (x.opp) for (const [k, l] of rkMeta){
      const n = rankOf(x.opp, k, grpP, s); if (n == null || (n > 10 && n < 21)) continue;
      const c = n <= 10 ? [1, 10] : [21, 30], cur = DS.rf[k];
      sgAdd(`rf|${k}|${c[0]}|${c[1]}`, `${l} #${n}`, all0.filter(z => rfIn(z, k, c)), !!cur && cur[0] === c[0] && cur[1] === c[1]);
    }
    for (const z of gfN) if (z.now && z.n != null) sgAdd(`gf|${z.f[0]}`, z.f[2] + ' tonight', logs0.length === all0.length ? all0.filter(gfOk(z.f)) : all0.filter(gfOk(z.f)), DS.gf === z.f[0]);
    for (const z of mrows) if (z.m.st && /out|doubt|inactive/i.test(z.m.st) && z.m.mpg >= 15) sgAdd(`mate|${z.m.id}`, `${z.m.name.split(' ')[0][0]}. ${z.m.name.split(' ').slice(1).join(' ')} out`, mateSplit(all0, z.m.id, true).wo, !!DS.mate && DS.mate.id === z.m.id && DS.mate.mode === 'wo');
    }catch(err){ console.error('suggested', err); }
    sugg.sort((a, b) => (b.n >= 8) - (a.n >= 8) || b.n - a.n);
    const sgHtml = sugg.length ? `<p class="pbx-cap">Matched to tonight's game. Hit rate shown is for ${esc(SLABEL[s])} ${side === 'o' ? 'over' : 'under'} ${r.line} over all his games (<b>${base == null ? '-' : Math.round(base * 100) + '%'}</b> overall). Tap one to apply it.</p>
          <div class="pbx-rkc">${sugg.map(z => `<button type="button" data-sg="${z.key}" aria-pressed="${z.on}" class="${z.n < 8 ? 'thin' : ''}" title="${z.n} game${z.n === 1 ? '' : 's'}${z.n < 8 ? ', a small sample' : ''}">${esc(z.label)} <b class="${z.n < 8 ? '' : z.hit > .5 ? 'pos' : z.hit < .5 ? 'neg' : ''}">${Math.round(z.hit * 100)}%</b><i>${z.n}g</i></button>`).join('')}</div>` : '';
    // The Filters panel: one tab at a time so it stays short. Ranges are dual sliders; they update in place while dragging and re-draw when released.
    const slText = (kind, lo, hi, min, max) => kind === 'rf' ? `#${lo} to #${hi}` : lo <= min && hi >= max ? 'Any' : lo <= min ? `up to ${hi}` : hi >= max ? `${lo}+` : `${lo} to ${hi}`;
    const dsl = (key, lo, hi, min, max, tick) => `<div class="pbx-ds" data-dk="${key}" data-min="${min}" data-max="${max}" style="--a:${(lo - min) / (max - min) * 100}%;--b:${(hi - min) / (max - min) * 100}%"><div class="pbx-dst"><i class="tr"></i><i class="fl"></i>${tick == null ? '' : `<i class="mk" style="left:${(tick - min) / (max - min) * 100}%" title="Tonight's opponent: #${tick}"></i>`}<input type="range" min="${min}" max="${max}" step="1" value="${lo}" data-dh="lo" aria-label="Minimum"><input type="range" min="${min}" max="${max}" step="1" value="${hi}" data-dh="hi" aria-label="Maximum"></div></div>`;
    const rngMax = {min: 48, fga: Math.max(20, Math.ceil(Math.max(0, ...all0.map(z => z[14] || 0)) / 5) * 5), tpa: Math.max(10, Math.ceil(Math.max(0, ...all0.map(z => z[17] || 0)) / 5) * 5), fta: Math.max(10, Math.ceil(Math.max(0, ...all0.map(z => z[16] || 0)) / 5) * 5)};
    const nRk = Object.keys(DS.rf).length, nSp = (DS.sp.role ? 1 : 0) + (DS.sp.mo != null ? 1 : 0), nRg = Object.keys(DS.rng).length;
    const ftabs = [['sug', 'Suggested', sugg.length ? 0 : -1], ['tm', 'Teammates', mrows.length ? (DS.mate ? 1 : 0) : -1], ['opp', 'Opp rankings', nRk], ['sp', 'Splits', nSp], ['st', 'Stats', nRg]].filter(z => z[2] >= 0 || z[0] === 'opp' || z[0] === 'sp' || z[0] === 'st');
    const ft = ftabs.some(z => z[0] === DS.ft) ? DS.ft : ftabs[0][0];
    const ftBody = ft === 'sug' ? `${sgHtml}<div class="pbx-rkc">${sugg.map(z => `<button type="button" data-sg="${z.key}" aria-pressed="${z.on}" class="${z.n < 8 ? 'thin' : ''}" title="${z.n} game${z.n === 1 ? '' : 's'}${z.n < 8 ? ', a small sample' : ''}">${esc(z.label)} <b class="${z.n < 8 ? '' : z.hit > .5 ? 'pos' : z.hit < .5 ? 'neg' : ''}">${Math.round(z.hit * 100)}%</b><i>${z.n}g</i></button>`).join('')}</div>`
      : ft === 'tm' ? tmCards
      : ft === 'opp' ? `<div class="pbx-fh"><p class="pbx-cap">${x.opp ? `Tonight he plays <b>${esc(x.opp)}</b>. ` : ''}Pick a ranking, then drag to keep only games against teams ranked in that range. 30th is friendliest for an over.</p><span class="seg">${['all', 'L5', 'L10', 'L15'].map(k => `<button type="button" data-rw="${k}" aria-pressed="${DS.rw === k}">${k === 'all' ? 'All' : k}</button>`).join('')}</span></div>
          ${trk || !rkMeta.length ? '' : '<p class="pbx-cap">Loading team rankings…</p>'}
          <div class="pbx-rkc">${rkMeta.map(([k, l, hint]) => { const n = x.opp ? rankOf(x.opp, k, grpP, s) : null, lo = n == null ? 1 : Math.max(1, n - 5), hi = n == null ? 30 : Math.min(30, n + 5);
            return `<button type="button" data-rf="${k}" data-rdef="${lo}|${hi}" title="${esc(hint)}" aria-pressed="${!!DS.rf[k]}">${esc(l)}${n == null ? '' : ` <b class="${rkCls(n)}">#${n}</b>`}</button>`; }).join('')}</div>
          ${Object.entries(DS.rf).map(([k, c]) => `<div class="pbx-sl"><div class="pbx-slh"><b>${esc(rkName[k] || k)}</b><span class="pbx-dv" data-dv>${slText('rf', c[0], c[1], 1, 30)}</span></div>${dsl('rf|' + k, c[0], c[1], 1, 30, x.opp ? rankOf(x.opp, k, grpP, s) : null)}
            <div class="pbx-slf"><button type="button" data-rset="${k}|1|10">Challenging</button><button type="button" data-rset="${k}|21|30">Favorable</button><button type="button" data-rclear="${k}">Remove</button><small>${logs0.filter(z => rfIn(z, k, c)).length} games</small></div></div>`).join('')}
          <p class="pbx-cap dim">Ranks are today's over ${trk ? `${trk.season - 1}-${String(trk.season).slice(2)} regular-season games through ${trk.through}` : 'this season'}, so an old game is matched on how its opponent looks now.</p>`
      : ft === 'sp' ? `<p class="pbx-cap">Games he started or came off the bench, and the month played. Counts are his games.</p>
          ${hasStart ? `<div class="pbx-grp"><span>Role</span><div class="pbx-rkc">${[['start', 'Starter'], ['bench', 'Bench']].map(([k, l]) => { const n = logs0.filter(z => z[START_I] === (k === 'start' ? 1 : 0)).length; return `<button type="button" data-sp="role|${k}" aria-pressed="${DS.sp.role === k}"${n ? '' : ' disabled'}>${l} <b>${n}</b></button>`; }).join('')}</div></div>` : ''}
          <div class="pbx-grp"><span>Month</span><div class="pbx-rkc">${months.map(m => { const n = logs0.filter(z => monOf(z) === m).length; return `<button type="button" data-sp="mo|${m}" aria-pressed="${DS.sp.mo === m}">${MON[m]} <b>${n}</b></button>`; }).join('')}</div></div>`
      : `<p class="pbx-cap">What he did in the game, so these are known only after it. Drag to keep games inside a range; the ends mean no limit.</p>
          <div class="pbf-stats">${RNG.map(([k, l, i]) => { const mx = rngMax[k], c = DS.rng[k] || [null, null], lo = c[0] == null ? 0 : Math.min(c[0], mx), hi = c[1] == null ? mx : Math.min(c[1], mx);
            return `<div class="pbx-sl"><div class="pbx-slh"><b>${l}</b><span class="pbx-dv" data-dv>${slText('rng', lo, hi, 0, mx)}</span></div>${dsl('rng|' + k, lo, hi, 0, mx, null)}${DS.rng[k] ? `<div class="pbx-slf"><button type="button" data-rngclear="${k}">Reset</button><small>${logs0.filter(z => { const v = z[i]; return v != null && (c[0] == null || v >= c[0]) && (c[1] == null || v <= c[1]); }).length} games</small></div>` : ''}</div>`; }).join('')}</div>`;
    const fpanel = !DS.fo ? '' : `<div class="pbx-fp">
          <div class="pbx-fth"><span class="seg pbx-ftabs">${ftabs.map(([k, l, n]) => `<button type="button" data-ft="${k}" aria-pressed="${ft === k}">${l}${n > 0 ? `<em>${n}</em>` : ''}</button>`).join('')}</span></div>
          <div class="pbf-body">${ftBody}</div>
          ${nAct ? `<div class="pbx-ff"><p class="pbx-cap dim">${wg.length} game${wg.length === 1 ? '' : 's'} left${wg.length < 8 ? ', a small sample' : ''}. Context, not a bet signal.</p><button type="button" class="pbx-clr" data-fclear="1">Clear all</button></div>` : ''}
        </div>`;
    const pmS = r.pm == null ? null : side === 'o' ? r.pm : 1 - r.pm, mkS = r.mkt == null ? null : side === 'o' ? r.mkt : 1 - r.mkt;
    const other = all.find(z => z.r === r && z.side !== side);
    const best = x.best, bestTxt = best ? `${PKN[best.bk] || best.bk} ${priceTxt(best)}` : x.pk ? `${PKN[x.pk.bk] || x.pk.bk} ${priceTxt(x.pk)}` : null;
    const verdict = r.hold ? `<b>Held.</b> ${esc(r.hold.why || r.hold.label || '')}`
      : x.gate === 'go' ? `<b>Passes the gates.</b> ${esc(bestTxt)} beats Vault's fair ${pc(x.fair)} by ${sgn(x.edge * 100)} points after fees.`
      : x.edge != null && x.edge > 0 ? `<b>Thin edge, not a play.</b> ${esc(bestTxt)} is ${sgn(x.edge * 100)} points over fair but does not clear every gate.`
      : x.edge != null ? `<b>No edge on the ${side === 'o' ? 'over' : 'under'}.</b> The best price, ${esc(bestTxt)}, costs more than Vault's fair ${pc(x.fair)}.${other && other.edge > 0 ? ` The ${side === 'o' ? 'under' : 'over'} shows ${sgn(other.edge * 100)}.` : ''}`
      : r.mu == null && bestTxt ? '<b>No model price.</b> Vault has no projection for this prop, so there is no edge to show.'
      : '<b>No priced market on this side.</b>';
    const bld = r.build, adj = bld && r.min > 0 ? PARTS.concat('bias').filter(k => bld[k] != null && Math.abs(bld[k]) >= .005) : [], amax = Math.max(.5, ...adj.map(k => Math.abs(bld[k])));
    const ev = x.sc.ev;
    const main = r.books.find(b => b.bk === r.lineFrom) || r.books[0];
    const rk = ranks(), oppRows = ['pts', 'reb', 'ast', '3pm', 'pra', 'stl', 'blk'].map(k => [k, rk && x.grp ? rk[`${x.opp}|${x.grp}|${k}`] : null]).filter(z => z[1]);
    const stB = statusFromBoard(B), injs = Object.entries(stB).filter(([pid, st]) => /out|doubt|quest|inactive/i.test(st) && PIDX[pid] && g && (PIDX[pid].t === g.away || PIDX[pid].t === g.home))
      .map(([pid, st]) => [PIDX[pid].p.name, PIDX[pid].t, st]).sort((a, b) => a[1].localeCompare(b[1]));
    const grpW = x.grp === 'G' ? 'guards' : x.grp === 'C' ? 'centers' : 'forwards';
    const pkey = pvKey(r), pw = pvW[pkey], watching = watched(r, side), both = watching && !pw.side;
    const kw = g && g.mk && g.mk.kalshi && g.mk.kalshi.win;
    root.innerHTML = `
    <div class="pbx-top"><button type="button" class="pbx-back" data-back="1">← Props</button>${sumStrip(x, all0, hist)}</div>
    <div class="pbx-detail"><div class="pbx-main">
      <section class="pbx-card2">
        <div class="pbx-dh">${face(x)}
          <div class="id">${g ? `<span class="pbx-mchip">${lgImg(g.away, 14)}${g.away} @ ${g.home}${lgImg(g.home, 14)}${etFmt(g.tip, {weekday: 'short'})} ${clock(g.tip)} ${TZL}</span>` : ''}
            <h2>${esc(r.name)} <small>${esc(r.team)}${x.grp ? ` · ${x.grp === 'G' ? 'Guard' : x.grp === 'C' ? 'Center' : 'Forward'}` : ''}${r.lu === 's' ? ' · Starter' : ''}</small> ${injTag(r)}</h2></div>
          <div class="acts">
            <span class="seg"><button type="button" data-dside="o" aria-pressed="${side === 'o'}">Over</button><button type="button" data-dside="u" aria-pressed="${side === 'u'}">Under</button></span>
            <span class="pbx-sel ${side}">${side === 'o' ? 'Over' : 'Under'} ${r.line} ${best || x.pk ? bkChip((best || x.pk).bk) + `<b>${esc(priceTxt(best || x.pk))}</b>` : ''}</span>
            ${r.kal.length > 1 ? `<select class="pbx-alt" aria-label="Kalshi alt lines"><option>Alt lines (${r.kal.length})</option>${r.kal.map(k => `<option>${k.line + .5}+: Kalshi ${Math.round(k.ask * 100)}¢ · fair ${pc(k.fair)}</option>`).join('')}</select>` : ''}
            <button class="pv-star" type="button" data-pbstar="${esc(pkey)}" data-pbside="${side}" aria-pressed="${watching}"${both ? ` title="Saved before watches kept a side. Tap to keep only the ${side === 'o' ? 'over' : 'under'}."` : ''}>${both ? '★ Watching both' : watching ? '★ Watching' : '☆ Watch'}</button>
            <button type="button" class="btn primary" data-totrk="1">Track a bet ↓</button>
          </div></div>
        ${lockBar(B, g)}
        <div class="pbx-tabs" id="pbx-stabs">${stats.map(k => `<button type="button" data-ds="${k}" class="${k === s ? 'on' : ''}">${esc(SLABEL[k])}</button>`).join('')}<span class="pbx-ul"></span></div>
        <div class="pbx-wins"><span class="seg">${WIN.map(([k, l]) => `<button type="button" data-win="${k}" aria-pressed="${DS.win === k}">${l}</button>`).join('')}<button type="button" data-win="ALL" aria-pressed="${DS.win === 'ALL'}">Max</button></span>
          <span class="pbx-step" aria-label="Last N games" data-on="${DS.win === 'N'}"><button type="button" data-nstep="-1" aria-label="Fewer games">−</button><b>L${DS.n}</b><button type="button" data-nstep="1" aria-label="More games">+</button></span>
          <button type="button" class="pbx-alt pbx-fbtn" data-fo="1" aria-expanded="${DS.fo}">Filters${nAct ? ` · ${nAct}` : ''}</button>
          <select id="pbx-mate" class="pbx-alt" aria-label="Teammate filter"><option value="">All teammates</option>${ms.map(m => `<option value="w|${m.id}"${DS.mate && DS.mate.id === m.id && DS.mate.mode === 'w' ? ' selected' : ''}>With ${esc(m.name)}</option><option value="wo|${m.id}"${DS.mate && DS.mate.id === m.id && DS.mate.mode === 'wo' ? ' selected' : ''}>Without ${esc(m.name)}${m.st ? ` (${esc(m.st.toLowerCase())} tonight)` : ''}</option>`).join('')}</select>
          <select id="pbx-gf" class="pbx-alt" aria-label="Game filter"><option value="">Any game</option>${[...new Set(GF.map(f => f[1]))].map(grp => `<optgroup label="${grp}">${gfN.filter(z => z.f[1] === grp).map(z => `<option value="${z.f[0]}"${DS.gf === z.f[0] ? ' selected' : ''}${z.n === 0 ? ' disabled' : ''}>${z.f[2]}${z.n != null ? ` (${z.n})` : ''}${z.now ? ' · tonight' : ''}</option>`).join('')}</optgroup>`).join('')}</select></div>
        ${fpanel}
        <div class="pbx-hs"><div><small>${wl[DS.win]} · ${side === 'o' ? 'over' : 'under'} ${r.line}${DS.mate ? `<span class="pbx-mf">${DS.mate.mode === 'w' ? 'With' : 'Without'} ${esc((ms.find(m => m.id === DS.mate.id) || {}).name || '')}<button type="button" data-mclear="1" aria-label="Clear teammate filter">×</button></span>` : ''}${gfDef ? `<span class="pbx-mf">${gfDef[2]}${gfDef[4] && !cx ? ' (loading)' : ''}<button type="button" data-gclear="1" aria-label="Clear game filter">×</button></span>` : ''}${actChips}</small><b class="${hw && hw.pct > .5 ? 'pos' : hw && hw.pct < .5 ? 'neg' : ''}">${hw ? Math.round(hw.pct * 100) + '%' : '-'}<i>${hw ? `${hw.h} of ${hw.n}` : ''}</i></b></div>
          ${WIN.filter(w => w[0] !== DS.win).map(([k, l]) => `<div class="w"><small>${l}</small><b class="${h[k] && h[k].pct > .5 ? 'pos' : h[k] && h[k].pct < .5 ? 'neg' : ''}">${h[k] ? Math.round(h[k].pct * 100) + '%' : '-'}</b></div>`).join('')}</div>
        <div class="pbx-chart">${chart(wg, s, r.line, r.mu, side)}</div>
        <div class="pbx-ck"><span><i class="ln"></i>Tonight's line ${r.line}</span>${r.mu != null ? `<span><i class="vl"></i>Vault projection ${fmt(r.mu)}</span>` : ''}<span><i class="sq o"></i>Hit ${side === 'o' ? 'over' : 'under'} ${r.line}</span><span><i class="sq u"></i>Missed</span>${chartKey(s)}</div>
        <div class="pbx-suph"><h4>Supporting stats <small>${wg.length} games</small></h4><span class="seg"><button type="button" data-med="0" aria-pressed="${!DS.med}">Average</button><button type="button" data-med="1" aria-pressed="${DS.med}">Median</button></span></div>
        <div class="pbx-sup">
          <div><small>Minutes</small><b>${f1(sv(MIN_I))}${r.min ? ` <i>proj ${fmt(r.min)}</i>` : ''}</b></div>
          <div><small>${esc(SLABEL[s])}</small><b>${f1(DS.med ? med(wg.map(z => gval(z, s))) : avg(wg.map(z => gval(z, s))))}</b></div>
          <div><small>Field goals</small><b>${f1(sv(GI.fgm))}/${f1(sv(GI.fga))} <i>${fgp == null ? '' : Math.round(fgp * 100) + '%'}</i></b></div>
          <div><small>3PT att.</small><b>${f1(sv(GI.tpa))} <i>${f1(sv(GI['3pm']))} made</i></b></div>
          <div><small>Free throws</small><b>${f1(sv(GI.ftm))}/${f1(sv(GI.fta))}</b></div>
          <div><small>Fouls</small><b>${f1(sv(GI.pf))}</b></div>
        </div>
      </section>

      <section class="pbx-card2 vault"><header><h3>Vault model</h3><small>Only Vault has this</small></header>
        <div class="pbx-vg"><div>
          <small>Projection, ${esc(SLABEL[s])}</small>
          <div class="big"><b>${r.mu == null ? '-' : fmt(r.mu)}</b>${r.mu != null ? `<span class="${(side === 'o' ? r.mu > r.line : r.mu < r.line) ? 'pos' : 'neg'}">${sgn(r.mu - r.line)} vs line</span>` : ''}</div>
          <small>${r.min ? `On ${fmt(r.min)} projected minutes` : ''}${r.fair != null ? ` · leans ${r.fair > .5 ? 'over' : 'under'}` : ''}${X && D.teams[r.team] ? ` · <button type="button" class="linkbtn" data-lab="${esc(r.team)}">Change minutes</button>` : ''}</small>
          <div class="probs"><div><small>Model</small><b>${pc(pmS) || '-'}</b></div><div><small>Market, no vig</small><b>${pc(mkS) || '-'}</b></div><div class="fair"><small>Vault fair</small><b>${pc(x.fair) || '-'}</b></div></div>
          <div class="verdict">${r.hold ? '<span class="pbx-gate hold">HOLD</span>' : x.gate === 'go' ? '<span class="pbx-gate go">GO</span>' : x.gate === 'watch' ? '<span class="pbx-gate watch">WATCH</span>' : ''}<p>${verdict}</p></div>
          ${ev && ev.v != null ? `<p class="note">Pinnacle no-vig check: ${esc(ev.bk)} ${esc(ev.side)} ${ev.px > 0 ? '+' : ''}${ev.px} is ${sgn(ev.v * 100)}% EV against Pinnacle's fair. This does not use the model.</p>` : ''}
        </div><div>
          <small>How the projection is built</small>
          ${bld && r.min > 0 ? `<div class="wf"><div class="base"><span>${PART_LABEL.base}</span><b>${fmt(bld.base, 2)}</b></div>${adj.map(k => { const v = bld[k], w = Math.abs(v) / amax * 50;
            return `<div class="wr"><span>${esc(PART_LABEL[k] || k)}</span><span class="trk"><i style="${v >= 0 ? `left:50%;width:${w}%` : `left:${50 - w}%;width:${w}%`}" class="${v >= 0 ? 'p' : 'n'}"></i></span><b class="${v > 0 ? 'pos' : 'neg'}">${sgn(v, 2)}</b></div>`; }).join('')}
            <div class="base tot"><span>Projection</span><b>${fmt(r.mu, 2)}</b></div></div>` : '<p class="muted">Minutes × rate only for this prop.</p>'}
          <p class="note">Fair blends the model and the no-vig market with weights fit on held-out games. Edge is fair minus the break-even of the price, after fees.</p>
        </div></div>
      </section>

      <section class="pbx-card2"><header><h3>With and without teammates</h3><small>${esc(SLABEL[s])}, ${side === 'o' ? 'over' : 'under'} ${r.line} · tap a row to filter the chart</small></header>
        ${mrows.length ? `<div class="pbx-scroll"><table class="pbx-pt pbx-st"><thead><tr><th>Teammate</th><th>Without: games</th><th>Avg</th><th>Hit</th><th>Min</th><th>With: games</th><th>Avg</th><th>Hit</th></tr></thead><tbody>
          ${mrows.map(z => `<tr class="cl${DS.mate && DS.mate.id === z.m.id ? ' main' : ''}" data-mate="${z.m.id}"><td>${esc(z.m.name)}${z.m.st && /out|doubt|quest|inactive/i.test(z.m.st) ? `<span class="pbx-otag${/quest/i.test(z.m.st) ? ' q' : ''}">${esc(z.m.st.toUpperCase())} TONIGHT</span>` : ''}</td>
            <td>${z.nwo}</td><td><b>${z.awo == null ? '-' : fmt(z.awo)}</b>${z.aw != null && z.awo != null ? ` <small class="${z.awo > z.aw ? 'pos' : 'neg'}">${sgn(z.awo - z.aw)}</small>` : ''}</td><td>${pcell(z.hwo)}</td>
            <td>${z.mwo == null ? '-' : fmt(z.mwo)}${z.mw != null && z.mwo != null ? ` <small>${sgn(z.mwo - z.mw)}</small>` : ''}</td><td class="muted">${z.nw}</td><td class="muted">${z.aw == null ? '-' : fmt(z.aw)}</td><td>${pcell(z.hw)}</td></tr>`).join('')}
        </tbody></table></div><p class="note">Last two seasons, only games where both were on the same team. Small samples swing hard; check the game count.</p>` : '<p class="note">No teammate has missed a game alongside him yet.</p>'}
      </section>

      ${simHtml}

      <section class="pbx-card2"><header><h3>Alt lines</h3><small>Hit rate at every line, the best price there and Vault's fair where it prices one</small></header>
        <div class="pbx-scroll"><table class="pbx-pt pbx-st"><thead><tr><th>${side === 'o' ? 'Over' : 'Under'}</th><th>L10</th><th>L20</th><th>${WIN[4][1]}</th><th>2 seasons</th><th>Best price</th><th>Vault fair</th><th>Edge</th></tr></thead><tbody>
          ${lad.map(z => `<tr class="${z.L === r.line ? 'main' : ''}"><td><b>${z.L}</b>${z.L === r.line ? ' <small>main</small>' : ''}</td><td>${pcell(z.l10)}</td><td>${pcell(z.l20)}</td><td>${pcell(z.s0)}</td><td>${pcell(z.both)}</td>
            <td>${z.c ? `<span class="pbx-odds" style="justify-content:flex-end">${bkChip(z.c.bk)}<b>${esc(priceTxt(z.c))}</b></span>` : '<span class="muted">-</span>'}</td><td class="v">${z.c ? pc(z.c.fair) : '-'}</td><td class="${z.c && z.c.edge > 0 ? 'pos' : z.c ? 'neg' : ''}">${z.c ? sgn(z.c.edge * 100) + '%' : '-'}</td></tr>`).join('')}
        </tbody></table></div><p class="note">Lines with no price show hit rates only. Kalshi prices include its fee; a Kalshi line of 19.5 is the 20+ rung.</p>
      </section>

      <section class="pbx-card2"><header><h3>Opportunity</h3><small>Last 15 games · darker bars are the last 5</small></header>
        <div class="pbx-o4">${[[MIN_I, 'Minutes'], [IDX.fga, 'Shots (FGA)'], [IDX.tpa, '3PT attempts'], [IDX.fta, 'Free throw att.']].map(([i, l]) => {
          const v = g15.map(z => z[i]), l5 = avg(all0.slice(0, 5).map(z => z[i])), sz = avg(all0.filter(z => z[1] === GL.current_season).map(z => z[i])), dd = l5 != null && sz != null ? l5 - sz : null;
          return `<div><small><span>${l}</span><span>L5 vs ${WIN[4][1]}</span></small><b>${l5 == null ? '-' : fmt(l5)}<i class="${dd > 0 ? 'pos' : dd < 0 ? 'neg' : ''}">${dd == null ? '' : sgn(dd)}</i></b>${spark(v, Math.min(5, v.length))}</div>`; }).join('')}</div>
        ${r.min ? `<p class="note">Vault projects ${fmt(r.min)} minutes tonight.</p>` : ''}
      </section>

      <section class="pbx-card2"><header><h3>Situations</h3><small>Last two seasons · tonight is highlighted · lines are the last DraftKings spread before tip</small></header>
        <div class="pbx-scroll"><table class="pbx-pt pbx-st"><thead><tr><th>Split</th><th>Games</th><th>Minutes</th><th>${esc(SLABEL[s])} avg</th><th>${side === 'o' ? 'Over' : 'Under'} ${r.line}</th></tr></thead><tbody>
          ${sits.map(z => `<tr class="${z.now ? 'main' : ''}"><td>${z.lbl}${z.now ? ' <small>tonight</small>' : ''}</td><td>${z.n}</td><td>${z.min == null ? '-' : fmt(z.min)}</td><td>${z.avg == null ? '-' : fmt(z.avg)}</td><td>${pcell(z.hit)}</td></tr>`).join('')}
        </tbody></table></div>
        <p class="note">Tonight: ${homeT == null ? '' : homeT ? 'home' : 'away'}${restT == null ? '' : restT === 0 ? ', second night of a back-to-back' : `, ${restT} day${restT === 1 ? '' : 's'} of rest`}${spT != null ? `, ${spT < 0 ? 'favored by ' + Math.abs(spT) : spT > 0 ? 'underdog by ' + spT : 'pick\'em'}` : ''}. Rest counts days between his own games, so a missed game reads as extra rest.${cx ? ' Result rows (won, lost, blowout, close) are only known after the game, and his own big night helps decide them, so they describe the past and cannot be picked in advance.' : ''}</p>
      </section>

      <section class="pbx-card2"><header><h3>Every price</h3><small>${side === 'o' ? 'Over' : 'Under'} side · best in green</small></header>
        <div class="pbx-scroll"><table class="pbx-pt"><thead><tr><th>Venue</th><th>Line</th><th>Over</th><th>Under</th><th>Fair (over)</th><th>Opened</th></tr></thead><tbody>
          <tr class="grp"><td colspan="6">Sportsbooks</td></tr>
          ${r.books.filter(b => b.bk !== 'Polymarket').map(b => { const isB = best && best.bk === b.bk && best.line === b.line;
            return `<tr><td><span class="bkn">${bkChip(b.bk)}${esc(b.bk)}</span></td><td>${b.line}</td><td class="${isB && side === 'o' ? 'best' : ''}">${b.o}</td><td class="${isB && side === 'u' ? 'best' : ''}">${b.u}</td><td class="v">${pc(b.fair) || '-'}</td><td class="muted">${b.l0 != null ? `${b.l0} ${b.o0 || ''}` : '-'}</td></tr>`; }).join('') || '<tr><td colspan="6" class="muted">No sportsbook line.</td></tr>'}
          ${r.books.some(b => b.bk === 'Polymarket') ? `<tr class="grp"><td colspan="6">Polymarket · ask to buy, fee included</td></tr>` + r.books.filter(b => b.bk === 'Polymarket').map(b => `<tr><td><span class="bkn">${bkChip('Polymarket')}Polymarket</span></td><td>${b.line}</td><td>Yes ${Math.round(amP(b.o) * 100)}¢</td><td>No ${Math.round(amP(b.u) * 100)}¢</td><td class="v">${pc(b.fair) || '-'}</td><td class="muted">-</td></tr>`).join('') : ''}
          ${r.kal.length ? `<tr class="grp"><td colspan="6">Kalshi ladder · YES pays if he reaches the rung</td></tr>` + r.kal.map(k => `<tr${k.line === r.line ? ' class="main"' : ''}><td><span class="bkn">${bkChip('Kalshi')}Kalshi</span></td><td>${k.line + .5}+</td><td>Yes ${Math.round(k.ask * 100)}¢</td><td>No ${Math.round((1 - k.bid) * 100)}¢</td><td class="v">${pc(k.fair)}</td><td class="muted">-</td></tr>`).join('') : ''}
          ${r.pk.length ? `<tr class="grp"><td colspan="6">Pick'em apps · flat lines judged against the ${pc(PK_BE, 1)} flex break-even</td></tr>` + r.pk.map(k => `<tr><td><span class="bkn">${bkChip(k.app)}${esc(PKN[k.app] || k.app)}</span></td><td>${k.line}</td><td>${k.o ?? 'flat'}</td><td>${k.u ?? 'flat'}</td><td class="v">${pc(k.fair) || '-'}</td><td class="muted">${k.l0 ?? '-'}</td></tr>`).join('') : ''}
        </tbody></table></div>
      </section>
      ${tracker(x)}
    </div>

    <aside class="pbx-rail">
      <section class="pbx-card2"><div class="pbx-rt">${[['matchup', 'Matchup'], ['inj', 'Injuries'], ['game', 'Game']].map(([k, l]) => `<button type="button" data-rtab="${k}" class="${DS.rtab === k ? 'on' : ''}">${l}</button>`).join('')}</div>
        <div class="pbx-rb">
        ${DS.rtab === 'matchup' ? (oppRows.length ? `<h5>${esc(x.opp)} defense vs ${grpW}</h5><table class="pbx-dt"><thead><tr><th>Stat</th><th>Per game</th><th>Rank</th></tr></thead><tbody>
            ${oppRows.map(([k, v]) => { const gd = oppGood(v[0], side); return `<tr class="${k === s ? 'on' : ''}"><td>${esc(SLABEL[k])}</td><td>${fmt(v[1])}</td><td><span class="pbx-opp ${gd > 0 ? 'h1' : gd < 0 ? 'l1' : ''}">${ord(v[0])}</span></td></tr>`; }).join('')}</tbody></table>
            <p class="note">This season, ${oppRows[0][1][2]} games. 1st allows the fewest, 30th the most. Green favors the ${side === 'o' ? 'over' : 'under'}.</p>` : '<p class="muted">No position ranks yet.</p>') + (() => {
              const gi = giForRow(x); if (!gi) return '';
              const D = gi.env.def, O = gi.env.off, sgv = side === 'o' ? 1 : -1;
              const rows = [
                ['Rim contest (FG%)', D.rim_fg, 1], ['Rim deterrence (Frq)', D.rim_freq, 1],
                ['Def glass (ORB%)', D.orb, 1], ['Forced TOV%', D.tov, s === 'tov' ? 1 : -1],
                ['Above-break 3 Frq', D.ab3_freq, 1], ['Corner 3 Frq', D.c3_freq, 1],
              ];
              if (s === 'reb' || s === 'pra' || s === 'pr' || s === 'ra') rows.push(['Opp Off ORB%', O.orb, -1]);
              if (s === 'stl' || s === 'sb') rows.push(['Opp Off TOV%', O.tov, 1]);
              if (s === 'blk' || s === 'sb') rows.push(['Opp Off Rim Frq', O.rim_freq, 1]);
              const idxPct = gi.idx != null ? gi.idx * 100 : null, gCut = giSigCut(s), idxCls = idxPct == null || gCut == null ? '' : Math.abs(gi.idx) >= gCut ? (gi.idx * sgv > 0 ? 'h1' : 'l1') : '';
              return `<h5 style="margin-top:14px">${esc(x.opp)} active 5-man impact</h5><table class="pbx-dt"><thead><tr><th>Factor</th><th>Delta</th><th>Lean</th></tr></thead><tbody>
                ${rows.map(([l, v, dir]) => { const c = Math.abs(v) < 0.25 ? '' : v * dir * sgv > 0 ? 'h1' : 'l1'; return `<tr><td>${l}</td><td>${sgn(v, 2)}%</td><td><span class="pbx-opp ${c}">${Math.abs(v) < 0.25 ? 'Flat' : v * dir > 0 ? 'Over' : 'Under'}</span></td></tr>`; }).join('')}
                ${idxPct != null ? `<tr class="on"><td><b>${esc(SLABEL[s])} index</b></td><td><b>${sgn(idxPct, 1)}%</b></td><td><span class="pbx-opp ${idxCls}">${idxPct >= 0 ? 'Over' : 'Under'}</span></td></tr>` : ''}
                </tbody></table><p class="note">5-man minutes-weighted active ${esc(x.opp)} impact (${Math.round(gi.env.cov * 100)}% min cov). Updates live when defenders sit or minutes change.</p>`;
            })() : ''}
        ${DS.rtab === 'inj' ? (injs.length ? injs.map(([n, t, st]) => `<div class="pbx-inj"><span>${esc(n)} <small>${t}</small></span><b class="${/out|inactive/i.test(st) ? 'neg' : 'warn'}">${esc(st)}</b></div>`).join('') : '<p class="muted">No one listed for either team.</p>') : ''}
        ${DS.rtab === 'game' && g ? `<div class="pbx-gc"><div><small>Tip</small><b>${clock(g.tip)} ${TZL}</b></div><div><small>Spread</small><b>${g.spread != null ? `${g.home} ${sgn(g.spread)}` : '-'}</b></div><div><small>Total</small><b>${g.total ?? '-'}</b></div><div><small>Kalshi, ${g.home} win</small><b>${kw != null ? pc(kw) : '-'}</b></div></div><p class="note">Game lines are context for the prop, not part of its edge.</p>` : ''}
        </div></section>
      ${sigCard(x, all0, hist, side)}
      ${restCard(x)}
      <section class="pbx-card2"><header><h3>Line movement</h3><small>${hist.state === 'ok' ? 'DraftKings · over price at each point' : esc(r.lineFrom || '')}</small></header>
        ${hist.state === 'ok' ? `<div class="pbx-lc">${lineChart(hist.ser)}</div>
          <table class="pbx-lm"><thead><tr><th>When (${TZL})</th><th>Line</th><th>Over</th><th>Under</th></tr></thead><tbody>
          ${hist.ser.slice().reverse().slice(0, 6).map((z, i, a) => `<tr><td${i ? ' class="muted"' : ''}>${clock(z[0])}${i === 0 ? ' · latest' : i === a.length - 1 && hist.ser.length <= 6 ? ' · open' : ''}</td><td>${i === 0 ? `<b>${z[1]}</b>` : z[1]}</td><td>${esc(z[2] || '-')}</td><td>${esc(z[3] || '-')}</td></tr>`).join('')}</tbody></table>
          <p class="note">${hist.ser.length} price change${hist.ser.length === 1 ? '' : 's'} since DraftKings posted it${hist.ser.length > 6 ? '; the latest 6 are listed' : ''}, from the recorder's polls. The table's line can come from another book.</p>`
        : `<table class="pbx-lm"><thead><tr><th>When</th><th>Line</th><th>Over</th></tr></thead><tbody>
          <tr><td>Now</td><td><b>${r.line}</b></td><td>${main ? main.o : '-'}</td></tr>
          <tr><td class="muted">Open</td><td>${main && main.l0 != null ? main.l0 : x.sc.dm != null ? r.line - x.sc.dm : '-'}</td><td>${main && main.o0 ? main.o0 : '-'}</td></tr></tbody></table>
          <p class="note">${hist.state === 'loading' ? 'Loading the move-by-move history...' : 'No DraftKings history recorded for this prop, so only open and now are shown.'}</p>`}
      </section>
    </aside></div>`;
    placeBar();
  }
  function placeBar(){
    const st = $('pbx-stabs'); if (!st) return; const on = st.querySelector('button.on'), bar = st.querySelector('.pbx-ul'); if (!on) return;
    if (DS.bar){ bar.style.transition = 'none'; bar.style.left = DS.bar[0]; bar.style.width = DS.bar[1]; void bar.offsetWidth; bar.style.transition = ''; DS.bar = null; }
    bar.style.left = on.offsetLeft + 'px'; bar.style.width = on.offsetWidth + 'px';
  }
  function trkUpdate(){ const rt = routeOf(); if (!rt) return; const x = build(PS.board).find(z => z.r.e.p === rt.pid && z.r.e.s === rt.s && z.side === rt.side); if (x && $('pbx-tro')) $('pbx-tro').innerHTML = trkReadout(x); }
  function detailClick(e){
    const t = e.target, b = t.closest('[data-back],[data-mate],[data-mclear],[data-dside],[data-ds],[data-win],[data-nstep],[data-fo],[data-rw],[data-rf],[data-ft],[data-sg],[data-sim],[data-sp],[data-spclear],[data-rset],[data-rclear],[data-rngclear],[data-fclear],[data-med],[data-rtab],[data-totrk],[data-tside],[data-tunit],[data-tsave],[data-sum]'); if (!b) return false;
    const d = b.dataset, rt = routeOf(); if (!rt && !d.back) return false;
    if (d.back){ history.length > 1 && /#propboard\//.test(location.hash) ? (location.hash = '#propboard') : goView('propboard'); return true; }
    if (d.totrk){ $('pbx-trk').scrollIntoView({behavior: 'smooth', block: 'center'}); return true; }
    if (d.sum){ if (d.sum === 'matchup' && DS.rtab !== 'matchup'){ DS.rtab = 'matchup'; rerender(); }
      const el = {vault: '.pbx-card2.vault', sig: '.pbx-sig', chart: '#pbx-stabs', matchup: '.pbx-rail .pbx-rt'}[d.sum], to = el && document.querySelector('#pbx-root ' + el);
      if (to) to.closest('.pbx-card2').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start'}); return true; }
    if (d.dside || d.tside){ DS.T = null; goProp(rt.pid, rt.s, d.dside || d.tside); return true; }
    if (d.ds){ const bar = document.querySelector('#pbx-stabs .pbx-ul'); DS.bar = bar ? [bar.style.left, bar.style.width] : null; DS.T = null; goProp(rt.pid, d.ds, rt.side); return true; }
    if (d.win){ DS.win = d.win; rerender(); return true; }
    if (d.nstep){ DS.n = Math.max(1, Math.min(100, DS.n + +d.nstep)); DS.win = 'N'; rerender(); return true; }
    if (d.fo){ DS.fo = !DS.fo; rerender(); return true; }
    if (d.rw){ DS.rw = d.rw; rerender(); return true; }
    if (d.rf){ if (DS.rf[d.rf]) delete DS.rf[d.rf]; else DS.rf[d.rf] = d.rdef.split('|').map(Number); rerender(); return true; }
    if (d.rset){ const [k, lo, hi] = d.rset.split('|'); DS.rf[k] = [+lo, +hi]; rerender(); return true; }
    if (d.rclear){ delete DS.rf[d.rclear]; rerender(); return true; }
    if (d.rngclear){ delete DS.rng[d.rngclear]; rerender(); return true; }
    if (d.ft){ DS.ft = d.ft; rerender(); return true; }
    if (d.sg){ const [k, a, b, c] = d.sg.split('|');
      if (k === 'rf'){ if (DS.rf[a] && DS.rf[a][0] === +b && DS.rf[a][1] === +c) delete DS.rf[a]; else DS.rf[a] = [+b, +c]; }
      else if (k === 'gf') DS.gf = DS.gf === a ? null : a;
      else DS.mate = DS.mate && DS.mate.id === +a && DS.mate.mode === 'wo' ? null : {mode: 'wo', id: +a};
      rerender(); return true; }
    if (d.sim){ DS.sim = d.sim; rerender(); return true; }
    if (d.sp){ const [k, v] = d.sp.split('|'), val = k === 'mo' ? +v : v; DS.sp[k] = DS.sp[k] === val ? null : val; rerender(); return true; }
    if (d.spclear){ DS.sp[d.spclear] = null; rerender(); return true; }
    if (d.fclear){ DS.rf = {}; DS.rng = {}; DS.sp = {}; rerender(); return true; }
    if (d.mate){ const id = +d.mate; DS.mate = DS.mate && DS.mate.id === id ? null : {mode: 'wo', id}; rerender(); window.scrollTo({top: 0, behavior: 'smooth'}); return true; }
    if (d.mclear){ DS.mate = null; rerender(); return true; }
    if (d.gclear){ DS.gf = null; rerender(); return true; }
    if (d.med){ DS.med = d.med === '1'; rerender(); return true; }
    if (d.rtab){ DS.rtab = d.rtab; rerender(); return true; }
    const x = build(PS.board).find(z => z.r.e.p === rt.pid && z.r.e.s === rt.s && z.side === rt.side); if (!x) return true;
    if (d.tunit){ const u = d.tunit; if (u !== DS.T.unit){ const k = trkCalc(x); if (!k.err && !k.flat){ const raw = k.c.venue === 'kalshi' ? k.cost - kFee(k.cost) : k.cost; DS.T.price = u === 'am' ? fmtAm(pToAm(raw)) : String(Math.round(raw * 1000) / 10); } DS.T.unit = u; }
      $('pbx-tprice').value = DS.T.price; document.querySelectorAll('[data-tunit]').forEach(z => z.setAttribute('aria-pressed', z.dataset.tunit === u)); trkUpdate(); return true; }
    if (d.tsave){ const k = trkCalc(x); if (k.err){ pvToast(k.err); return true; }
      const bet = pvMkBet(x.r, k.c, k.inStr, k.stake);
      if (!bet){ pvToast('Enter a price and a stake.'); return true; }
      pvBets.unshift(bet); pvSave(); pvSettle(); DS.T = null; rerender(); pvToast(bet.ex ? 'Saved to My bets. The example game is over, so it settles right away.' : 'Saved to My bets. It settles after the game.'); return true; }
    return true;
  }
  // the dual sliders of the Filters panel: update the state and the label in place while dragging (a redraw would drop the thumb), redraw on release
  function detailSlide(e){
    const t = e.target, box = t.closest('.pbx-ds'); if (!box) return;
    const [kind, k] = box.dataset.dk.split('|'), min = +box.dataset.min, max = +box.dataset.max, ins = box.querySelectorAll('input');
    let lo = +ins[0].value, hi = +ins[1].value;
    if (lo > hi){ if (t === ins[0]){ lo = hi; ins[0].value = lo; } else { hi = lo; ins[1].value = hi; } }
    box.style.setProperty('--a', (lo - min) / (max - min) * 100 + '%'); box.style.setProperty('--b', (hi - min) / (max - min) * 100 + '%');
    if (kind === 'rf') DS.rf[k] = [lo, hi];
    else { const c = [lo <= min ? null : lo, hi >= max ? null : hi]; if (c[0] == null && c[1] == null) delete DS.rng[k]; else DS.rng[k] = c; }
    const dv = box.closest('.pbx-sl').querySelector('[data-dv]');
    if (dv) dv.textContent = kind === 'rf' ? `#${lo} to #${hi}` : lo <= min && hi >= max ? 'Any' : lo <= min ? `up to ${hi}` : hi >= max ? `${lo}+` : `${lo} to ${hi}`;
  }
  function detailInput(e){
    const t = e.target; if (!DS.T) return;
    if (t.id === 'pbx-tprice'){ DS.T.price = t.value; trkUpdate(); }
    else if (t.id === 'pbx-tstake'){ DS.T.stake = +t.value || null; trkUpdate(); }
    else if (t.id === 'pbx-tven'){ const rt = routeOf(), x = build(PS.board).find(z => z.r.e.p === rt.pid && z.r.e.s === rt.s && z.side === rt.side), c = trkOpts(x)[+t.value];
      DS.T.i = +t.value; DS.T.unit = c.venue === 'kalshi' ? 'pct' : 'am'; DS.T.price = priceStr(c, DS.T.unit); DS.T.stake = null; rerender(); $('pbx-trk').scrollIntoView({block: 'center'}); }
  }

  // Quick-filter presets: every preset clears a 65%+ season win rate AND beats the no-vig market with positive ROI across both halves and all
  // three thirds of the season under the Hybrid T-15 -> T-10 lock (2026-12-16 audit: retired AST Under A -250..-115 at 63.0%, R+A Under A- Lean
  // Sim L4 at 62.3%, and vig-heavy 3PM Under B+ Sim L4 at +1.3% ROI; added Line Value · B+ · Edge 1%+ · line moved toward side · -160 to +115).
  // 7-preset suite, same order and parameters as PRESET_DEFS in scripts/build_prop_grades.py (a test compares the two).
  const PKEYS = ['grade', 'sig', 'agree', 'lvl', 'minEdge', 'maxEdge', 'oMin', 'oMax', 'oppFav', 'moved', 'paceL10', 'astAll', 'mktMin', 'mktMax', 's0Min', 'startMax', 'mpgMax'];
  const MKT_NAME = {all: 'All markets', pts: 'PTS', reb: 'REB', ast: 'AST', '3pm': '3PM', pra: 'PRA', pr: 'P+R', pa: 'P+A', ra: 'R+A'};
  const MPRESETS = {
    all: [
      {id: 'all_ap_un_val', mkt: 1, side: 'u', lbl: '★ Under · A+', tip: 'All markets · Under · Grade A+ · odds -160 to +115 · new 1/2, untested', f: {grade: 7, sig: 'any', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-160', oMax: '+115', oppFav: false, moved: 'any'}},
      {id: 'ctx_un_am_l1', mkt: 1, side: 'u', lbl: '★ Under · A- · Lean · Sim L1', tip: 'All markets · Under · Grade A- or better · signals Lean or Strong · Props Sim level 1 only · odds -160 to +115 · new 1/2, untested', f: {grade: 5, sig: 'lean', agree: null, lvl: -1, minEdge: null, maxEdge: null, oMin: '-160', oMax: '+115', oppFav: false, moved: 'any'}},
    ],
    pts: [
      {id: 'pts_am_soft_even', mkt: 1, lbl: '★ A- · Soft matchup · -125 to +125', tip: 'PTS either side · Grade A- or better · soft matchup · odds -125 to +125 · new 1/2, untested', f: {grade: 5, sig: 'any', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-125', oMax: '+125', oppFav: true, moved: 'any'}},
      {id: 'pts_am_lean_even', mkt: 1, lbl: '★ A- · Lean · -125 to +125', tip: 'PTS either side · Grade A- or better · signals Lean or Strong · odds -125 to +125', f: {grade: 5, sig: 'lean', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-125', oMax: '+125', oppFav: false, moved: 'any'}},
    ],
    reb: [
      {id: 'reb_un_am_strong', mkt: 1, side: 'u', lbl: '★ Under · A- · Strong', tip: 'REB Under · Grade A- or better · signals Strong · odds -160 to +115', f: {grade: 5, sig: 'strong', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-160', oMax: '+115', oppFav: false, moved: 'any'}},
    ],
    pra: [
      {id: 'pra_un_am_lean', mkt: 1, side: 'u', lbl: '★ Under · A- · Lean', tip: 'PRA Under · Grade A- or better · signals Lean or Strong · odds -160 to +115 · new 1/2, untested', f: {grade: 5, sig: 'lean', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-160', oMax: '+115', oppFav: false, moved: 'any'}},
      {id: 'pra_3ag_even', mkt: 1, lbl: '★ 3+ Sig · -125 to +125', tip: 'PRA either side · 3+ of 5 signals agree · odds -125 to +125', f: {grade: null, sig: 'any', agree: 3, lvl: null, minEdge: null, maxEdge: null, oMin: '-125', oMax: '+125', oppFav: false, moved: 'any'}},
    ],
    ra: [
      {id: 'ra_un_am_strong', mkt: 1, side: 'u', lbl: '★ Under · A- · Strong', tip: 'R+A Under · Grade A- or better · signals Strong · odds -160 to +115 · new 1/2, untested', f: {grade: 5, sig: 'strong', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-160', oMax: '+115', oppFav: false, moved: 'any'}},
      {id: 'ra_a_pace', mkt: 1, lbl: '★ A · Pace match', tip: 'R+A either side · Grade A or better · opponent L10 pace in the slowest 10 for an Under, the fastest 10 for an Over · odds -160 to +115 · new 1/2, untested', f: {grade: 6, sig: 'any', agree: null, lvl: null, minEdge: null, maxEdge: null, oMin: '-160', oMax: '+115', oppFav: false, moved: 'any', paceL10: 10}},
    ],
  };
  // New presets on trial, same ids and parameters as NEW_PRESET_DEFS in scripts/build_prop_grades.py (a test compares the two; docs/nba-new-presets-prereg.md).
  // Kept apart from MPRESETS: that list is the 7-preset suite, which Plays and the bots follow and which shares one combined record. These trial presets feed neither.
  const NPRESETS = {
    reb: [
      {id: 'reb_un_bench', mkt: 1, isNew: 1, side: 'u', lbl: 'Bench Rebounds Under', tip: 'REB Under · soft matchup · market chance 55% to 68% · under has hit in 60%+ of his games this season · started 5 or fewer of his last 10 · new, untested', f: {oppFav: true, mktMin: 55, mktMax: 68, s0Min: 60, startMax: 50}},
    ],
    ra: [
      {id: 'ra_bp_ast_l3', mkt: 1, isNew: 1, lbl: 'R+A · B+ · Ast allowed · Sim L3+', tip: 'R+A either side · Grade B+ or better · Props Sim level 3 or 4 · opponent among the 6 that allow the fewest assists for an Under, the most for an Over · odds -125 to +125 · new, untested', f: {grade: 4, lvl: 3, astAll: 6, oMin: '-125', oMax: '+125'}},
    ],
    pr: [
      {id: 'pr_un_3ag', mkt: 1, isNew: 1, side: 'u', lbl: 'P+R Under · 3+ Sig', tip: 'P+R Under · 3+ of 5 signals agree · odds -160 to +115 · new, untested', f: {agree: 3, oMin: '-160', oMax: '+115'}},
    ],
  };
  // every preset sets every preset key (a key it leaves out is the default), and knows its market
  [MPRESETS, NPRESETS].forEach(M => Object.entries(M).forEach(([st, l]) => l.forEach(p => { p.st = st; PKEYS.forEach(k => { if (!(k in p.f)) p.f[k] = FDEF[k]; }); })));
  const ALL_PRESETS = Object.fromEntries([MPRESETS, NPRESETS].flatMap(M => Object.values(M).flat()).map(p => [p.id, p]));
  const presetOn = p => S.stat === p.st && PKEYS.every(k => S.f[k] === p.f[k]) && (p.side ? S.side === p.side : S.side === 'all');

  // ── expanded row: a row opens in place, under itself, with two rows: the prop page's summary strip and the hit-rate chart ──
  // Every number is read from the same objects the full page uses (sumStrip, hits, windowGames): the row prices nothing.
  let xpStyled = false, xpLast = null;
  const XP = {win: 'L10'};                            // the hit-rate tab; kept while stepping with J and K so props compare like with like
  const pnRoot = () => $('pbx-root');
  const xpKey = x => `${x.r.e.p}|${x.r.e.s}|${x.side}`;
  const XP_TABS = () => [['L5', 'L5'], ['L10', 'L10'], ['L20', 'L20'], ['H2H', 'H2H'], ['S0', WIN[4][1]]];
  function panelHide(){ const root = pnRoot(); if (root) root.querySelectorAll('.pbx-xp').forEach(el => el.remove()); xpLast = null; }
  function xpClose(){                                 // fold the open row shut, then drop it
    const root = pnRoot(); if (!root) return; xpLast = null;
    root.querySelectorAll('.pbx-xp').forEach(el => { if (el.dataset.closing) return; el.dataset.closing = '1'; el.classList.remove('on', 'still'); setTimeout(() => el.remove(), 450); });
  }
  // the games behind each tab: the same windows the hit rates are counted on, so the bars always match the percentage above them
  function xpGames(r, k){ const L = r._logs || (r._logs = logsOf(r)); return k === 'S0' ? L.all.filter(g => g[1] === GL.current_season) : windowGames(r, k).gl; }
  function xpNote(x, k){
    const v = hits(x)[k], sw = x.side === 'o' ? 'over' : 'under';
    if (!v) return k === 'H2H' ? `No games against ${x.opp || 'this opponent'} yet` : 'No games logged yet';
    return k === 'H2H' ? `${v.h} of ${v.n} ${sw} against ${x.opp}` : k === 'S0' ? `${v.h} of ${v.n} ${sw} in ${WIN[4][1]}` : `${v.h} of last ${v.n} ${sw}`;
  }
  function xpChart(x, k){
    const r = x.r, s = r.e.s, side = x.side, gl = xpGames(r, k).slice().reverse();   // oldest on the left
    if (!gl.length) return `<p class="xp-none">${esc(xpNote(x, k))}.</p>`;
    const vals = gl.map(z => gval(z, s)), mu = r.mu, top = Math.max(r.line * 1.5, mu || 0, ...vals, 1), at = v => (v / top * 100).toFixed(1) + '%';
    const ok = v => side === 'o' ? v > r.line : v < r.line, n = gl.length;
    return `<div class="xp-ch${n > 20 ? ' many' : ''}${n > 34 ? ' lots' : ''}" role="img" aria-label="${n} games against the line of ${r.line}"><div class="plot">
      <i class="ln" style="bottom:${at(r.line)}"><em>${r.line}</em></i>${mu != null ? `<i class="ln mu" style="bottom:${at(mu)}"><em>Vault ${fmt(mu)}</em></i>` : ''}
      ${gl.map((z, i) => { const v = vals[i], o = GL.teams[z[2]] || ''; return `<div class="c" title="${esc(gdate(z[0]))}${o ? ' vs ' + esc(o) : ''}: ${fmt(v, v % 1 ? 1 : 0)}"><span>${fmt(v, v % 1 ? 1 : 0)}</span><b class="${v === r.line ? 'p' : ok(v) ? 'h' : 'm'}" style="height:${v > 0 ? Math.max(3, v / top * 100).toFixed(1) : 3}%;animation-delay:${Math.min(i, 20) * 20}ms"></b><small>${esc(o)}</small></div>`; }).join('')}
    </div></div>`;
  }
  function xpTabs(x, k){
    const h = hits(x), tabs = XP_TABS();
    return `<div class="xp-tabs" role="tablist" aria-label="Hit rate window" style="--n:${tabs.length};--i:${Math.max(0, tabs.findIndex(t => t[0] === k))}"><span class="xp-pill" aria-hidden="true"></span>
      ${tabs.map(([t, l]) => { const v = h[t]; return `<button type="button" role="tab" data-xwin="${t}" aria-selected="${t === k}" class="${t === k ? 'on' : ''}"><small>${esc(l)}</small><b class="${!v ? 'muted' : v.pct > .5 ? 'pos' : v.pct < .5 ? 'neg' : ''}">${v ? Math.round(v.pct * 100) + '%' : '-'}</b></button>`; }).join('')}</div>`;
  }
  function xpHtml(x){
    pick(x);
    const r = x.r, s = r.e.s, side = x.side, all0 = (r._logs || (r._logs = logsOf(r))).all.filter(z => !z[4]), hist = histFor(x.g, r.e.p, s);
    const k = XP.win, w = watched(r, side), key = pvKey(r);
    return `<div class="pbx-xp" role="region" aria-label="${esc(r.name)} ${side === 'o' ? 'over' : 'under'} ${r.line} ${esc(SLABEL[s])}"><div><div class="xp-in">
      ${sumStrip(x, all0, hist)}
      <section class="xp-hr">${xpTabs(x, k)}
        <div class="xp-bar"><p class="xp-note">${esc(xpNote(x, k))}</p><p class="xp-hint"><kbd>J</kbd><kbd>K</kbd> next or previous <kbd>Esc</kbd> close</p>
          <div class="xp-acts"><button type="button" class="xp-w${w ? ' on' : ''}" data-pbstar="${esc(key)}" data-pbside="${side}" aria-pressed="${w}" title="${w ? 'Watching this prop' : 'Watch this prop'}">${w ? '★ Watching' : '☆ Watch'}</button>
          <button type="button" class="xp-go" data-pnfull="1">Open full page<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M7 17 17 7M8 7h9v9"/></svg></button></div></div>
        ${xpChart(x, k)}
      </section></div></div></div>`;
  }
  function panelSync(B, all){
    const root = pnRoot(); if (!root) return;
    if (!S.open){ xpClose(); return; }
    const x = all.find(z => xpKey(z) === S.open);
    if (!x){ S.open = null; xpClose(); return; }
    xpCss();
    const row = [...root.querySelectorAll('.pbx-row')].find(el => { const y = root._show && root._show[+el.dataset.i]; return y && xpKey(y) === S.open; });
    root.querySelectorAll('.pbx-xp').forEach(el => { if (el.parentNode !== row) el.remove(); });
    if (!row) return;                                 // the open prop is filtered out of view: nothing to unfold
    const old = row.querySelector('.pbx-xp'), tmp = document.createElement('div'); tmp.innerHTML = xpHtml(x);
    const el = tmp.firstElementChild; el._x = x; el.addEventListener('click', panelClick);
    if (old || xpLast === S.open){ el.classList.add('on', 'still'); old ? old.replaceWith(el) : row.appendChild(el); }  // a redraw of the same prop: no replay
    else { row.appendChild(el); void el.offsetWidth; el.classList.add('on'); }      // forced reflow, not rAF: a background tab never paints
    xpLast = S.open;
  }
  function panelRows(){                               // mark the open row without redrawing the table
    const root = pnRoot(); if (!root || !root._show) return;
    root.querySelectorAll('.pbx-row').forEach(el => { const x = root._show[+el.dataset.i], on = !!x && S.open === xpKey(x); el.classList.toggle('open', on); el.querySelectorAll('[data-open]').forEach(b => b.setAttribute('aria-expanded', on)); });
  }
  function panelOpen(k){ S.open = k; panelRows(); panelSync(PS.board, build(PS.board)); }
  function panelStep(d){
    const root = pnRoot(), sh = root && root._show; if (!sh || !sh.length) return;
    const i = sh.findIndex(x => S.open === xpKey(x)), n = sh[(i + d + sh.length) % sh.length];
    xpLast = null; panelOpen(xpKey(n));
    const el = pnRoot().querySelector('.pbx-row.open'); if (el && el.scrollIntoView) el.scrollIntoView({block: 'nearest'});
  }
  function xpWin(el, k){                              // switch the hit-rate tab in place, so the pill travels instead of redrawing
    const x = el._x; if (!x || !k) return; XP.win = k;
    const tabs = el.querySelector('.xp-tabs'), i = XP_TABS().findIndex(t => t[0] === k);
    tabs.style.setProperty('--i', i);
    tabs.querySelectorAll('[data-xwin]').forEach(b => { const on = b.dataset.xwin === k; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    el.querySelector('.xp-note').textContent = xpNote(x, k);
    const ch = el.querySelector('.xp-ch, .xp-none'), tmp = document.createElement('div'); tmp.innerHTML = xpChart(x, k); if (ch) ch.replaceWith(tmp.firstElementChild);
  }
  function panelClick(e){
    const t = e.target, el = e.currentTarget;
    const wb = t.closest('[data-xwin]'); if (wb){ e.stopPropagation(); xpWin(el, wb.dataset.xwin); return; }
    const sm = t.closest('[data-sum]');
    if (sm){ e.stopPropagation(); if (sm.dataset.sum === 'chart'){ const tb = el.querySelector('.xp-tabs .on'); if (tb) tb.focus(); return; } }
    if (sm || t.closest('[data-pnfull]')){ e.stopPropagation(); const [p, st, sd] = S.open.split('|'); DS.T = null; S.scroll = listY(); goProp(+p, st, sd); return; }
    e.stopPropagation();                              // the Watch star is handled below, through the shared handler
    if (t.closest('[data-pbstar]') && pbClick(e, rerender)) return;
  }
  addEventListener('keydown', e => {
    if (routeOf() || e.metaKey || e.ctrlKey || e.altKey) return;
    const root = pnRoot(); if (!root || !root.offsetParent) return;
    const tg = e.target; if (tg && /^(input|textarea|select)$/i.test(tg.tagName)) return;
    if (e.key === '/' && !(UI.sheet && UI.sheet.open)){ const q = $('pbx-q'); if (q){ e.preventDefault(); q.focus(); } return; }
    if (!S.open || (UI.sheet && UI.sheet.open)) return;
    if (e.key === 'Escape'){ panelOpen(null); }
    else if (e.key === 'j' || e.key === 'J'){ e.preventDefault(); panelStep(1); }
    else if (e.key === 'k' || e.key === 'K'){ e.preventDefault(); panelStep(-1); }
  });
  function xpCss(){
    if (xpStyled) return; xpStyled = true;
    const st = document.createElement('style'); st.id = 'pbx-xp-css';
    st.textContent = `
.pbx-xp{display:grid;grid-template-rows:0fr;background:var(--gl-fill,var(--surface2));transition:grid-template-rows .42s var(--ease-out,cubic-bezier(.22,1,.36,1))}
.pbx-xp.on{grid-template-rows:1fr}
.pbx-xp > div{overflow:hidden;min-height:0}
.pbx-xp .xp-in{display:flex;flex-direction:column;gap:12px;padding:6px 14px 16px;opacity:0;transform:translateY(-6px);transition:opacity .2s ease,transform .42s var(--ease-out,cubic-bezier(.22,1,.36,1))}
.pbx-xp.on .xp-in{opacity:1;transform:none;transition-delay:.05s}
.pbx-xp.still,.pbx-xp.still .xp-in,.pbx-xp.still .xp-ch .c b{transition:none;animation:none}
.pbx-xp .pbx-smt[data-sum="chart"]{border-color:color-mix(in srgb,var(--pbx-g) 45%,transparent)}
.xp-hr{background:var(--surface);border:1px solid rgb(var(--ink) / .06);border-radius:16px;padding:12px 16px 8px}
.xp-tabs{position:relative;display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:4px;padding:4px;border-radius:12px;background:rgb(var(--ink) / .05)}
.xp-tabs .xp-pill{position:absolute;top:4px;bottom:4px;width:calc((100% - 8px - (var(--n) - 1) * 4px) / var(--n));left:calc(4px + var(--i) * ((100% - 8px - (var(--n) - 1) * 4px) / var(--n) + 4px));border-radius:9px;background:var(--surface);box-shadow:0 1px 3px rgb(0 0 0 / .12);transition:left var(--dur-rail,400ms) var(--ease-rail,cubic-bezier(.65,0,.35,1))}
.xp-tabs button{position:relative;z-index:1;border:0;background:none;border-radius:9px;padding:6px 0;cursor:pointer;display:flex;flex-direction:column;align-items:center;gap:1px;line-height:1.2;color:var(--fg);font:inherit}
.xp-tabs small{font-size:11.5px;font-weight:600;color:var(--fg3)}
.xp-tabs b{font-size:15px;font-weight:700;font-variant-numeric:tabular-nums}
.xp-tabs b.pos{color:var(--pbx-g)}.xp-tabs b.neg{color:var(--pbx-r)}.xp-tabs b.muted{color:var(--fg3)}
.xp-bar{display:flex;align-items:center;gap:14px;margin-top:10px}
.xp-note{margin:0;font-size:12.5px;color:var(--fg3)}
.xp-hint{margin:0 0 0 auto;font-size:11.5px;color:var(--fg3)}
.xp-hint kbd{font:600 10.5px var(--font-mono);border:1px solid rgb(var(--ink) / .15);border-bottom-width:2px;border-radius:5px;padding:0 5px;margin:0 2px;color:var(--fg2)}
.xp-acts{display:flex;gap:8px}
.xp-go{height:34px;padding:0 14px;border-radius:10px;display:inline-flex;align-items:center;gap:7px;font:700 13px var(--font-sans);background:var(--pbx-g);color:var(--bg);border:0;cursor:pointer;transition:transform var(--dur-release,500ms) var(--ease-spring,cubic-bezier(.34,1.56,.64,1)),filter .12s}
.xp-go svg{width:14px;height:14px}.xp-go:hover{filter:brightness(1.08)}.xp-go:active{transform:scale(var(--press-btn,.94));transition:transform var(--dur-press,80ms) ease-out}
.xp-w{height:34px;padding:0 12px;border-radius:10px;border:1px solid rgb(var(--ink) / .12);background:none;color:var(--fg);font:600 13px var(--font-sans);cursor:pointer}
.xp-w:hover{background:var(--surface2)}.xp-w.on{color:#e0a43a;border-color:color-mix(in srgb,#e0a43a 45%,transparent)}
.xp-ch{padding:22px 0 24px}
.xp-ch .plot{position:relative;height:120px;display:flex;align-items:flex-end;gap:10px;margin:0 46px 0 72px}
.xp-ch.many .plot{gap:4px}
.xp-ch .c{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;position:relative}
.xp-ch .c b{display:block;width:100%;max-width:46px;border-radius:5px 5px 0 0;transform-origin:bottom;animation:xpGrow .55s var(--ease-out,cubic-bezier(.22,1,.36,1)) both}
.xp-ch .c b.h{background:var(--pbx-g)}.xp-ch .c b.m{background:rgb(var(--ink) / .14)}.xp-ch .c b.p{background:var(--fg3)}
.xp-ch .c span{font-size:11.5px;font-weight:700;color:var(--fg2);margin-bottom:3px;font-variant-numeric:tabular-nums}
.xp-ch .c small{position:absolute;bottom:-19px;font-size:10.5px;color:var(--fg3);white-space:nowrap}
.xp-ch.many .c span{font-size:10px}.xp-ch.many .c small{font-size:9px}
.xp-ch.lots .c span,.xp-ch.lots .c small{display:none}
.xp-ch .ln{position:absolute;left:0;right:0;height:0;border-top:1px dashed var(--fg3);pointer-events:none;z-index:1}
.xp-ch .ln.mu{border-top:1.5px dotted var(--pbx-v)}
.xp-ch .ln em{position:absolute;right:-46px;width:40px;top:-8px;line-height:16px;font-style:normal;font-size:11px;font-variant-numeric:tabular-nums;color:var(--fg3)}
.xp-ch .ln.mu em{left:-72px;right:auto;width:66px;text-align:right;color:var(--pbx-v)}
.xp-none{margin:12px 0 8px;padding:28px 0;text-align:center;color:var(--fg3);font-size:13px;border:1px dashed rgb(var(--ink) / .14);border-radius:10px}
@keyframes xpGrow{from{transform:scaleY(0)}}
@media (prefers-reduced-motion:reduce){.pbx-xp,.pbx-xp .xp-in,.xp-ch .c b,.xp-tabs .xp-pill{transition:none!important;animation:none!important}}`;
    document.head.appendChild(st);
  }

  // ── the board list ──
  // Layout and tokens adapted from Sales CRM by Kargul Studio (MIT, licenses/sales-crm-MIT.txt). Classes are pbk-*; the shell skin (sidebar, header)
  // hangs on <html data-pbk>, which is set only while this page is open (shell()).
  const WIDE = '(min-width:821px) and (min-height:560px)';               // the table scrolls inside the page; smaller screens scroll the page itself
  const isWide = () => matchMedia(WIDE).matches;
  const IC = {
    chev: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12 5 5 9-10"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 2.7 5.8 6.3.8-4.6 4.4 1.2 6.3L12 17.2l-5.6 3.1 1.2-6.3L3 9.6l6.3-.8z"/></svg>',
    filter: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 6h18M6 12h12M10 18h4"/></svg>',
    find: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg>',
    lock: '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="7" rx="1.5" fill="currentColor"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>',
  };
  const DOTS = ['#fde047', '#f472b6', '#a78bfa', '#4ade80', '#60a5fa', '#fb923c', '#2dd4bf', '#e879f9', '#a3e635', '#38bdf8'];
  const PRESETS = Object.values(ALL_PRESETS);
  const presetLbl = p => (p.st === 'all' || p.isNew ? '' : (MKT_NAME[p.st] || p.st.toUpperCase()) + ' · ') + p.lbl.replace(/^★\s*/, '');
  const curPreset = () => PRESETS.find(presetOn) || null;
  const SORT_LBL = () => [['edge', 'Edge'], ['prop', 'Player'], ['line', 'Line'], ['odds', 'Best odds'], ['proj', 'Vault projection gap'], ['fair', 'Fair'], ['sig', 'Signals'], ['grade', 'Grade'], ['lv', 'Sim level'], ['opp', 'Opponent rank'], ['min', 'Minutes change'], ...WIN.map(([k, l]) => [k, l + ' hit rate'])];
  const SIDES = [['all', 'Over / Under'], ['o', 'Over'], ['u', 'Under']];
  const isNum = v => v != null && isFinite(v);
  const none = t => `<span class="dim"${t ? ` title="${esc(t)}"` : ''}>-</span>`;
  const onModel = x => { const g = rowSig(x); return g && (x.side === 'o' ? 'O' : 'U') === g.ms ? g : null; };
  const offModel = x => { const g = rowSig(x); return g ? `The model is on the ${g.ms === 'O' ? 'over' : 'under'}` : 'No model price'; };
  const onGrade = x => { const g = rowGrade(x); return g && g.over === (x.side === 'o') ? g : null; };

  // how many props each preset finds on this board by itself, whatever else is filtered. Counted by the list's own filter, once per board.
  let PC = {key: null, n: {}};
  function presetCounts(all){
    const key = `${cacheKey}|${all.length}|${!!trGet()}|${!!PSIG}`; if (PC.key === key) return PC.n;
    const keep = {...S}, n = {};
    try{
      for (const p of PRESETS){ Object.assign(S, {stat: p.st, side: p.side || 'all', game: 'all', q: '', mPreset: p.id, f: {...JSON.parse(JSON.stringify(FDEF)), ...p.f}}); n[p.id] = filtered(all).length; }
    } finally { Object.assign(S, keep); }
    PC = {key, n}; return n;
  }
  // the filter chips: an active preset is one chip, not one per filter it sets
  function chips(){
    const p = curPreset(), own = new Set(p ? [...PKEYS, 'odds'] : []);
    return [...(p ? [['preset', 'Preset: ' + presetLbl(p)]] : []), ...fActive().filter(([k]) => !own.has(k))];
  }

  const tag = (cls, txt, title) => `<span class="pbk-tag ${cls}"${title ? ` title="${esc(title)}"` : ''}>${txt}</span>`;
  const injC = r => { const i = r.inj && !/^available$/i.test(r.inj) ? r.inj : r.lu === 'X' ? 'Inactive' : ''; return !i ? '' : tag(/out|inactive/i.test(i) ? 'x s' : 'a s', /^question/i.test(i) ? 'Q' : /^probable/i.test(i) ? 'P' : /^doubt/i.test(i) ? 'D' : esc(i), i); };
  const L = {
    who(x, B){ const g = x.g, lk = g && B.locks && B.locks[String(g.id)]; if (!g) return esc(x.r.team);
      return `${lk ? `<span class="lk" title="${lk.late ? 'Frozen late: the recorder restarted near the lock, so this is the first look after it. ' : ''}Locked at ${clock(lk.at)} ${TZL} (${B.lock_min || 15} min before tip once both starting fives confirm, ${B.lock_fallback_min || 10} min at the latest). The line, price and grade shown are what the Track Record counts and will not change.">${IC.lock}<span class="vh">Locked. </span></span>` : ''}${g.away} @ ${g.home} · ${clock(g.tip)}`; },
    prop: x => `<span class="pr">${tag(x.side === 'o' ? 'g' : 'x', x.side === 'o' ? 'Over' : 'Under')}${esc(SLABEL[x.r.e.s])}</span>`,
    line(x){ const d = x.sc.dm; return `${x.r.line}${d ? `<span class="sub" title="Opened at ${x.r.line - d}">${d > 0 ? '▲' : '▼'} ${Math.abs(d)}</span>` : ''}`; },
    odds: x => { const c = x.best || x.pk; return c ? `<span class="od">${bkLogo(c.bk)}<span class="num">${esc(priceTxt(c))}</span>${x.best ? (x.nb > 1 ? `<small title="${x.nb - 1} more ${x.nb === 2 ? 'venue has' : 'venues have'} this line">+${x.nb - 1}</small>` : '') : '<small>pick\'em</small>'}</span>` : none('No price'); },
    proj: x => !isNum(x.r.mu) ? none('No projection yet') : `${fmt(x.r.mu)}<span class="sub ${x.diff > 0 ? 'good' : 'bad'}">${sgn(x.diff)}</span>`,
    fair: x => !isNum(x.fair) ? none('No fair price') : `<span class="fr num"><i style="--p:${Math.round(x.fair * 100)}%" aria-hidden="true"></i>${pc0(x.fair)}</span>`,
    edge: x => !isNum(x.edge) ? none() : `<span class="ed num">${x.r.hold ? tag('s', 'Hold', x.r.hold.why || x.r.hold.label || 'Held') : x.gate === 'go' ? tag('g s', 'Go') : x.gate === 'watch' ? tag('a s', 'Watch') : ''}<b class="${x.edge > 0 ? 'good' : 'bad'}">${sgn(x.edge * 100)}%</b></span>`,
    spark(x){ const s = x.r.e.s, v = xpGames(x.r, 'L10').slice(0, 10).reverse().map(g => gval(g, s)); if (!v.length) return none('No games logged yet');
      const top = Math.max(x.r.line * 1.2, 1, ...v), h = hits(x).L10;
      return `<span class="sp" role="img" aria-label="Last ${v.length} games, ${h ? h.h : 0} hit">${v.map(n => `<i class="${(x.side === 'o' ? n > x.r.line : n < x.r.line) ? 'h' : ''}" style="height:${Math.max(3, Math.round(n / top * 20))}px"></i>`).join('')}</span>`; },
    sig: x => { const g = onModel(x); return g ? `<span class="pp ${g.tier}" role="img" aria-label="${g.kf} of 5 checks agree" title="${TIER[g.tier][0]}: ${g.kf} of 5 checks agree${g.ka ? `, ${g.ka} against` : ''}">${[1, 2, 3, 4, 5].map(k => `<i${k <= g.kf ? ' class="f"' : ''}></i>`).join('')}</span>` : none(offModel(x)); },
    grade: x => { const g = onGrade(x), n = rowGrade(x); return g ? tag(/^A/.test(g.g) ? 'g' : '', g.g, gradeTip(x, g)) : none(n ? `The grade favours the ${n.over ? 'over' : 'under'}` : 'Needs a model price and 8+ games of history'); },
    lvl: x => { const g = onModel(x); return g ? tag('s', 'L' + g.lv, `Props Sim level ${g.lv} of 4`) : none(offModel(x)); },
    opp: x => { const k = x.orank; if (!k) return none(); const gd = oppGood(k[0], x.side);
      return tag('s ' + (gd > 0 ? 'g' : gd < 0 ? 'x' : ''), `${ord(k[0])}<small>${x.opp}</small>`, `${x.opp} allow ${fmt(k[1])} ${SLABEL[x.r.e.s]} a game to ${x.grp === 'G' ? 'guards' : x.grp === 'C' ? 'centers' : 'forwards'} this season (${k[2]} games). 1st allows the fewest.`); },
    min: x => { const m = minInfo(x); return m ? `<span title="Projected ${fmt(m.pm)} min; last ${m.n} games averaged ${fmt(m.avg)}">${fmt(m.pm)}<span class="sub">${sgn(m.d)}</span></span>` : none('No projected minutes or fewer than 3 recent games'); },
    hit: h => `<span class="hc num ${hcls(h)}" title="${h ? `${h.h} of ${h.n}` : 'No games'}">${h ? Math.round(h.pct * 100) + '%' : '-'}</span>`,
  };
  const COLS = () => [['prop', 'Player', 'stk1'], ['', 'Prop', ''], ['line', 'Line', 'r'], ['odds', 'Best odds', ''], ['proj', 'Vault proj', 'r v'], ['fair', 'Fair', 'r v'], ['edge', 'Edge', 'r v'], ['', 'Last 10', 'm'], ['sig', 'Signals', 'm'], ['grade', 'Grade', 'm'], ['lv', 'Sim lvl', 'm'], ['opp', 'Opp rank', 'm'], ['min', 'Minutes', 'r'], ...WIN.map(([k, l]) => [k, l, 'm'])];

  function rowHtml(x, i, B){
    const r = x.r, h = hits(x), k = xpKey(x), open = S.open === k, w = watched(r, x.side), nm = esc(r.name), sw = x.side === 'o' ? 'over' : 'under', num = (v, f) => isNum(v) ? f(v) : '-';
    return `<article class="pbx-row pbk-row${open ? ' open' : ''}" data-i="${i}" data-k="${k}">
      <div class="pbk-tr"><span class="stk0"><button type="button" class="star pbk-press" data-pbstar="${esc(pvKey(r))}" data-pbside="${x.side}" aria-pressed="${w}" aria-label="Watch ${nm} ${sw} ${r.line} ${esc(SLABEL[r.e.s])}" title="${w ? 'Watching' : 'Watch this prop'}">${IC.star}</button></span>
        <button type="button" class="stk1 pl" data-open="1" aria-expanded="${open}">${face(x)}<span class="nm"><b><span>${nm}</span>${injC(r)}</b><small>${L.who(x, B)}</small></span><span class="cv">${IC.chev}</span></button>
        <span>${L.prop(x)}</span><span class="r num">${L.line(x)}</span><span>${L.odds(x)}</span><span class="r num">${L.proj(x)}</span><span>${L.fair(x)}</span><span>${L.edge(x)}</span><span>${L.spark(x)}</span>
        <span class="m">${L.sig(x)}</span><span class="m">${L.grade(x)}</span><span class="m">${L.lvl(x)}</span><span class="m">${L.opp(x)}</span><span class="r num">${L.min(x)}</span>${WIN.map(([k2]) => `<span class="m h">${L.hit(h[k2])}</span>`).join('')}<span></span></div>
      <button type="button" class="pbk-crd" data-open="1" aria-expanded="${open}">
        <span class="c1">${face(x)}<span class="nm"><b><span>${nm}</span>${injC(r)}${w ? '<span class="ws" title="Watching">★</span>' : ''}</b><small>${L.who(x, B)}</small></span>${L.edge(x)}</span>
        <span class="c2"><span class="pr">${tag(x.side === 'o' ? 'g' : 'x', x.side === 'o' ? 'Over' : 'Under')}<b class="num">${r.line}</b> ${esc(SLABEL[r.e.s])}</span>${L.odds(x)}</span>
        <span class="c3"><span><small>Proj</small>${num(r.mu, fmt)}</span><span><small>Fair</small>${num(x.fair, pc0)}</span><span><small>Signals</small>${L.sig(x)}</span><span><small>Grade</small>${(onGrade(x) || {g: '-'}).g}</span><span><small>Opp</small>${x.orank ? ord(x.orank[0]) : '-'}</span></span>
        <span class="c4">${WIN.map(([k2, l]) => `<span><small>${l}</small>${L.hit(h[k2])}</span>`).join('')}</span>
      </button></article>`;
  }

  // ── the parts that live outside the list: preset links in the sidebar, the filter sheet and the menus. Built once, on <body> or in the sidebar, so a redraw of the list cannot close them ──
  const UI = {};
  function parts(){
    if (UI.side) return; const mk = (t, id, cls) => { const e = document.createElement(t); e.id = id; e.className = cls; return e; };
    UI.side = mk('section', 'pbk-side', 'pbk-side'); UI.side.setAttribute('aria-label', 'Presets'); $('sidebar').appendChild(UI.side);
    UI.sheet = mk('dialog', 'pbk-sheet', 'pbk-sheet'); UI.sheet.setAttribute('aria-labelledby', 'pbk-sht');
    UI.sheet.innerHTML = `<div class="shh"><h2 id="pbk-sht">Filters</h2><button type="button" class="pbk-btn ic pbk-press" data-fdone="1" aria-label="Close filters">✕</button></div><div class="shb"></div><div class="shf"><span role="status"></span><div><button type="button" class="pbk-btn pbk-press" data-freset="1">Reset</button><button type="button" class="pbk-btn pri pbk-press" data-fdone="1">Done</button></div></div>`;
    UI.menu = mk('div', 'pbk-menu', 'pbk-menu'); UI.menu.setAttribute('role', 'menu'); UI.menu.hidden = true;
    document.body.append(UI.sheet, UI.menu);
    UI.side.addEventListener('click', onClick);
    UI.sheet.addEventListener('click', e => { if (e.target === UI.sheet){ UI.sheet.close(); return; } onClick(e); });
    UI.sheet.addEventListener('change', onOdds);
    UI.sheet.addEventListener('close', () => { S.fOpen = false; const b = $('pbk-fbtn'); if (b) b.focus(); });
    UI.menu.addEventListener('click', e => { const b = e.target.closest('[data-pickv]'); if (b) menuPick(b.dataset.pickv); });
    UI.menu.addEventListener('keydown', e => { const it = [...UI.menu.querySelectorAll('button')], i = it.indexOf(document.activeElement);
      const to = {ArrowDown: (i + 1) % it.length, ArrowUp: (i - 1 + it.length) % it.length, Home: 0, End: it.length - 1}[e.key];
      if (to != null){ e.preventDefault(); it[to].focus(); }
      else if (e.key === 'Escape'){ e.preventDefault(); e.stopPropagation(); menuShut(true); }
      else if (e.key === 'Tab') menuShut(true); });
    document.addEventListener('pointerdown', e => { if (!UI.menu.hidden && !e.target.closest('#pbk-menu,[data-menu]')) menuShut(); });
    addEventListener('resize', () => { menuShut(); geo(); setTimeout(geo, 450); });      // again once the sidebar has finished collapsing
    UI.ro = window.ResizeObserver && new ResizeObserver(geo);
  }
  const MENUS = {
    sort: () => ['Sort by', S.sort, SORT_LBL()],
    side: () => ['Side', S.side, SIDES],
    preset: () => { const p = curPreset(), n = presetCounts(build(PS.board)); return ['Preset', p ? p.id : '', [['', 'None'], ...PRESETS.map(z => [z.id, presetLbl(z), z.tip, n[z.id]])]]; },
  };
  function menuOpen(btn){
    const k = btn.dataset.menu; if (!UI.menu.hidden && UI.menu.dataset.for === k){ menuShut(true); return; }
    const [l, v, o] = MENUS[k](), m = UI.menu; m.dataset.for = k; m.setAttribute('aria-label', l);
    m.innerHTML = o.map(([val, t, tip, n]) => `<button type="button" role="menuitemradio" tabindex="-1" data-pickv="${val}" aria-checked="${val === v}"><span>${esc(t)}${tip ? `<small>${esc(tip)}</small>` : ''}</span>${n != null ? `<em class="num">${n}</em>` : ''}${IC.check}</button>`).join('');
    m.hidden = false; btn.setAttribute('aria-expanded', 'true');
    const r = btn.getBoundingClientRect(); m.style.left = Math.max(12, Math.min(r.left, innerWidth - m.offsetWidth - 12)) + 'px'; m.style.top = Math.min(r.bottom + 6, Math.max(12, innerHeight - m.offsetHeight - 12)) + 'px';
    (m.querySelector('[aria-checked=true]') || m.firstElementChild).focus({preventScroll: true});
  }
  function menuShut(back){
    if (!UI.menu || UI.menu.hidden) return; UI.menu.hidden = true; const b = document.querySelector(`#pbx-root [data-menu="${UI.menu.dataset.for}"]`);
    if (b){ b.setAttribute('aria-expanded', 'false'); if (back) b.focus(); }
  }
  function menuPick(v){
    const k = UI.menu.dataset.for, p = curPreset(); menuShut(true);
    if (k === 'sort'){ if (v !== S.sort) apply({sort: v}); }
    else if (k === 'side') apply({side: v});
    else if ((p ? p.id : '') !== v) apply({preset: v || p.id});
    rerender();
  }
  function drawSide(all){
    const n = presetCounts(all);
    UI.side.innerHTML = `<h3>Presets</h3>${PRESETS.map((p, i) => `${p.isNew && !PRESETS[i - 1].isNew ? '<h3 class="pbk-new">New, untested</h3>' : ''}<button type="button" class="pbk-press${presetOn(p) ? ' on' : ''}" data-preset="${p.id}" aria-pressed="${presetOn(p)}" title="${esc(p.tip)}"><i style="background:${DOTS[i % DOTS.length]}"></i><span>${esc(presetLbl(p))}</span><em class="num">${n[p.id]}</em></button>`).join('')}`;
  }
  function drawSheet(n){
    const b = UI.sheet.querySelector('.shb'), top = b.scrollTop, a = document.activeElement, at = a && b.contains(a) ? focusSel(a) : null;
    b.innerHTML = filterPanel(); b.scrollTop = top; if (at){ const e = b.querySelector(at); if (e) e.focus({preventScroll: true}); }
    UI.sheet.querySelector('.shf > span').textContent = `${n.toLocaleString()} ${n === 1 ? 'prop matches' : 'props match'}`;
    if (S.fOpen && !UI.sheet.open) UI.sheet.showModal(); else if (!S.fOpen && UI.sheet.open) UI.sheet.close();
  }
  // a redraw replaces every node: find the control that had focus again by its data attributes
  const focusSel = e => { const own = [...e.attributes].filter(z => /^data-/.test(z.name) && z.name !== 'data-i').map(z => `[${z.name}="${CSS.escape(z.value)}"]`).join(''), row = e.closest('.pbx-row'); return !own ? (e.id ? '#' + e.id : null) : (row ? `[data-k="${CSS.escape(row.dataset.k)}"] ` : '') + e.tagName.toLowerCase() + own; };

  // the tab underline travels from where it last was, and the open dropdown is as wide as what you can see of the table
  let ulAt = null, viewSig = null;
  function geo(){
    const root = $('pbx-root'), tw = root && root.querySelector('.pbk-tw'); if (!tw || !tw.offsetWidth) return;
    tw.style.setProperty('--tw', tw.clientWidth + 'px');
    const t = root.querySelector('.pbk-tabs'), on = t.querySelector('.on'), u = t.querySelector('.ul'); if (!on) return;
    const to = [on.offsetLeft, on.offsetWidth], put = z => { u.style.left = z[0] + 'px'; u.style.width = z[1] + 'px'; };
    if (ulAt && (ulAt[0] !== to[0] || ulAt[1] !== to[1])){ u.style.transition = 'none'; put(ulAt); void u.offsetWidth; u.style.transition = ''; }
    put(to); ulAt = to;
  }
  const listY = () => { const tw = isWide() && document.querySelector('#pbx-root .pbk-tw'); return tw ? tw.scrollTop : scrollY; };
  // the page skin (ui/crm.css): 'list' is the props board, 'prop' one prop's own page, 'page' every other page
  function shell(on){ const d = document.documentElement; if (!on) { d.dataset.pbk = 'page'; menuShut(); if (UI.sheet && UI.sheet.open) UI.sheet.close(); return; } css(); d.dataset.pbk = routeOf() ? 'prop' : 'list'; }

  function render(B){
    css();
    if (view === 'propboard') shell(true);
    WIN[4][1] = szn(GL.current_season); WIN[5][1] = szn(GL.current_season - 1);
    const rt = routeOf(), rk = rt ? `${rt.pid}|${rt.s}|${rt.side}` : null;
    if (rt){ panelHide(); $('pbx-root').classList.remove('pbk'); const fresh = DS.at !== rk; if (fresh && (!DS.at || DS.at.split('|')[0] !== String(rt.pid))) DS.mate = DS.gf = null, DS.rf = {}, DS.rng = {}, DS.sp = {}; DS.at = rk;
      try{ detail(B, rt); }
      catch(err){ console.error('prop page', err); const rootEl = $('pbx-root'); if (rootEl) rootEl.innerHTML = `<button type="button" class="pbx-back" data-back="1">← Props</button><section class="pbx-card2"><p class="empty" style="padding:24px">This prop page hit an error and could not draw. Send this line along: <b>${esc(String(err && err.message || err))}</b> (${esc(location.hash)})</p></section>`; }
      if (fresh) window.scrollTo(0, 0); return; }
    const back = DS.at ? S.scroll || 0 : null; DS.at = null;            // coming back from a prop's page: land where you left the list
    const root = $('pbx-root'), games = (B.games || []).filter(g => g.tip > Date.now() / 1000).sort((a, b) => a.tip - b.tip);
    if (S.game !== 'all' && !games.some(g => String(g.id) === S.game)) S.game = 'all';
    GRK++; GST = statusFromBoard(B); GOUT = {};                 // the grade reads tonight's OUT / doubtful tags, so it is recomputed every render
    const all = build(B), lit = curPreset();
    if (lit && lit.mkt && !S.mPreset) S.mPreset = lit.id;      // filters that spell out a preset are that preset, so its count and its list always agree
    const rows = filtered(all), show = rows.slice(0, S.limit);
    const nWatch = new Set(all.filter(x => watched(x.r, x.side)).map(x => pvKey(x.r))).size;   // props watched that are still on the board
    pf.rows = show.map(x => x.r);                    // the shared drawer's Log and Watch buttons look rows up here
    const statsOn = STATS.filter(([k]) => k === 'all' || all.some(x => x.r.e.s === k)), p = curPreset(), act = chips(), nF = act.filter(([k]) => k !== 'preset' && k !== 'watch').length;
    const menuBtn = (k, l, v) => `<button type="button" class="pbk-btn fm pbk-press" data-menu="${k}" aria-haspopup="menu" aria-expanded="false"><span>${l}</span><b><u>${esc(v)}</u>${IC.chev}</b></button>`;
    const dayOf = g => etFmt(g.tip, {weekday: 'short', month: 'numeric', day: 'numeric'}), count = f => rows.filter(f).length.toLocaleString();
    const old = root.querySelector('.pbk-tw'), sig = JSON.stringify([S.stat, S.side, S.game, S.q, S.sort, S.dir, S.f]), at = {}, ae = document.activeElement, foc = ae && ae !== document.body && root.contains(ae) ? focusSel(ae) : null, openMenu = UI.menu && !UI.menu.hidden ? UI.menu.dataset.for : null;
    if (old){ at.y = sig === viewSig ? old.scrollTop : 0; ['.pbk-tw', '.pbk-tabs', '.pbk-games', '.pbk-tool'].forEach(q => { at[q] = root.querySelector(q).scrollLeft; }); }     // a redraw keeps every strip where you left it; a new filter or sort starts at the top
    viewSig = sig; parts(); root.classList.add('pbk');
    let day = '';
    root.innerHTML = `
      <div class="pbk-tabs" role="group" aria-label="Stat">${statsOn.map(([k, l]) => `<button type="button" class="${S.stat === k ? 'on' : ''}" data-stat="${k}" aria-pressed="${S.stat === k}">${k === 'all' ? 'All props' : l}</button>`).join('')}<i class="ul" aria-hidden="true"></i></div>
      <div class="pbk-games" role="group" aria-label="Game"><button type="button" class="pbk-press${S.game === 'all' ? ' on' : ''}" data-game="all" aria-pressed="${S.game === 'all'}"><b>All games</b></button>
        ${games.map(g => { const d = dayOf(g), h = d !== day ? `<span class="day">${d}</span>` : '', on = S.game === String(g.id); day = d; return `${h}<button type="button" class="pbk-press${on ? ' on' : ''}" data-game="${g.id}" aria-pressed="${on}"><b>${lgImg(g.away, 16)}${g.away}</b><b>${lgImg(g.home, 16)}${g.home}</b><small class="num">${clock(g.tip)}${g.spread != null || g.total != null ? `<br>${[g.spread != null ? `${g.home} ${sgn(g.spread)}` : '', g.total != null ? g.total : ''].filter(v => v !== '').join(' · ')}` : ''}</small></button>`; }).join('')}</div>
      <div class="pbk-tool"><div>${menuBtn('sort', 'Sort', (SORT_LBL().find(z => z[0] === S.sort) || ['', 'Edge'])[1])}${menuBtn('side', 'Side', SIDES.find(z => z[0] === S.side)[1])}${menuBtn('preset', 'Preset', p ? presetLbl(p) : 'None')}
        <label class="pbk-btn pbk-find">${IC.find}<input id="pbx-q" type="search" placeholder="Find a player" autocomplete="off" value="${esc(S.q)}" aria-label="Find a player"><kbd aria-hidden="true">/</kbd></label></div>
        <div><button type="button" class="pbk-btn wt pbk-press" data-f="watch" data-v="1" aria-pressed="${S.f.watch}" title="Show only the props you watch">${IC.star}Watching${nWatch ? ` ${nWatch}` : ''}</button><button type="button" class="pbk-btn pri pbk-press" id="pbk-fbtn" data-fopen="1" aria-haspopup="dialog">${IC.filter}Filters${nF ? `<em>${nF}</em>` : ''}</button></div></div>
      ${act.length ? `<div class="pbk-chips">${act.map(([k, l]) => `<button type="button" data-fclear="${k}" aria-label="Remove ${esc(l)}">${esc(l)} <span aria-hidden="true">✕</span></button>`).join('')}${act.length > 1 ? '<button type="button" class="clr" data-pbreset="1">Clear all</button>' : ''}</div>` : ''}
      <div class="pbk-tw"><div class="pbk-tb">
        <div class="pbk-th"><span class="stk0"></span>${COLS().map(([k, l, c]) => k ? `<button type="button" class="${c}${S.sort === k ? ' on' : ''}" data-sort="${k}"${S.sort === k ? ` aria-label="${l}, sorted ${S.dir > 0 ? 'low to high' : 'high to low'}"` : ''}>${l}${S.sort === k ? `<i aria-hidden="true">${S.dir > 0 ? '▲' : '▼'}</i>` : ''}</button>` : `<span class="${c}">${l}</span>`).join('')}<span></span></div>
        ${show.map((x, i) => rowHtml(x, i, B)).join('') || `<div class="pbk-none">${!all.length ? 'Nothing on the board yet.' : S.f.watch && !nWatch ? 'Nothing on your watch list yet. Tap a star to add a prop.' : p ? 'No props match this preset right now.' : 'No props match these filters.'}${all.length ? '<br><button type="button" class="pbk-btn pbk-press" data-pbreset="1">Clear filters</button>' : ''}</div>`}
        ${rows.length > S.limit ? `<div class="pbk-more"><button type="button" class="pbk-btn pbk-press" data-more="1">Show ${Math.min(60, rows.length - S.limit)} more</button></div>` : ''}
      </div></div>
      <div class="pbk-ft">${[[rows.length.toLocaleString(), `of ${all.length.toLocaleString()} props in view`], [count(x => x.edge > 0), 'with a positive edge'], [count(x => x.gate === 'go' && !x.r.hold), 'marked Go'], [count(x => { const g = onGrade(x); return g && Math.abs(g.t) >= 5; }), 'graded A- or better'], [nWatch, 'watching']].map(([n, l]) => `<div><b class="num">${n}</b>${l}</div>`).join('')}</div>
      <div data-about hidden><p><b>Purple columns</b> come from the Vault model.</p><p><b>Hit rates</b> are the share of games over (or under) tonight's line. The Last 10 bars are his last ten games, oldest first; green ones hit.</p><p><b>Opponent rank:</b> 1st allows the fewest to his position, 30th the most.</p><p><b>Presets</b> show how many props match each one right now, before your other filters.</p></div>`;
    ['.pbk-tw', '.pbk-tabs', '.pbk-games', '.pbk-tool'].forEach(q => { if (at[q]) root.querySelector(q).scrollLeft = at[q]; });
    geo(); if (UI.ro){ UI.ro.disconnect(); UI.ro.observe(root.querySelector('.pbk-tw')); } drawSide(all); drawSheet(rows.length);
    if (openMenu){ const b = root.querySelector(`[data-menu="${openMenu}"]`); if (b) b.setAttribute('aria-expanded', 'true'); }
    root._show = show;
    panelSync(B, all);
    if (at.y) root.querySelector('.pbk-tw').scrollTop = at.y;
    if (back != null){ if (isWide()) root.querySelector('.pbk-tw').scrollTop = back; else setTimeout(() => window.scrollTo(0, back), 0); }
    if (foc){ const e = root.querySelector(foc); if (e) e.focus({preventScroll: true}); }
    if (typeof window.__syncTicker === 'function') window.__syncTicker();
  }

  function rerender(){ renderProps(); }
  // one place that changes what the list shows; the buttons, the menus and the sidebar presets all come through here
  function apply(d){
    if (d.game){ S.game = d.game; S.limit = 60; }
    else if (d.stat){
      if (d.stat !== S.stat && S.mPreset){
        const prev = ALL_PRESETS[S.mPreset];
        PKEYS.forEach(k => { S.f[k] = FDEF[k]; });
        if (prev && prev.side) S.side = 'all';
        S.mPreset = null; save();
      }
      S.stat = d.stat; S.limit = 60;
    }
    else if (d.side){ if (d.side === 'all' || d.side === 'o' || d.side === 'u'){ S.side = d.side; S.mPreset = null; } }
    else if (d.sort){ if (S.sort === d.sort) S.dir = -S.dir; else { S.sort = d.sort; S.dir = d.sort === 'prop' ? 1 : -1; } }
    else if (d.preset){
      const f = S.f, p = ALL_PRESETS[d.preset];
      if (p){
        const on = presetOn(p);
        PKEYS.forEach(k => { f[k] = on ? FDEF[k] : p.f[k]; });
        if (on){
          if (p.side) S.side = 'all';
          S.mPreset = null;
        } else {
          if (S.stat !== p.st){ S.stat = p.st; S.limit = 60; }     // from All props: open the preset's market
          S.side = p.side || 'all';
          S.mPreset = p.mkt ? p.id : null;
        }
        S.sort = 'edge'; S.dir = -1; save(); S.limit = 60;
      }
    }
    else if (d.pbreset){ S.stat = 'all'; S.side = 'all'; S.game = 'all'; S.q = ''; S.limit = 60; S.mPreset = null; S.f = JSON.parse(JSON.stringify(FDEF)); save(); }
    else if (d.fopen){ S.fOpen = !S.fOpen; }
    else if (d.fdone){ S.fOpen = false; }
    else if (d.freset){ S.mPreset = null; S.f = JSON.parse(JSON.stringify(FDEF)); save(); }
    else if (d.fclear){ const p = curPreset(); S.limit = 60; if (d.fclear === 'preset'){ if (p) apply({preset: p.id}); } else { if (PKEYS.includes(d.fclear) || d.fclear === 'odds') S.mPreset = null; fClear(d.fclear); } }
    else if (d.more){ S.limit += 60; }
    else if (d.f){ const k = d.f, f = S.f;
      if (k === 'ven'){ f.ven[d.v] = f.ven[d.v] ? 0 : 1; if (!Object.values(f.ven).some(Boolean)) f.ven[d.v] = 1; }
      else if (k === 'oppFav' || k === 'healthy' || k === 'starters' || k === 'watch'){ f[k] = !f[k]; if (k === 'oppFav') S.mPreset = null; }
      else { const v = d.v === 'null' ? null : isNaN(+d.v) ? d.v : +d.v; f[k] = v; S.mPreset = null; }
      save(); S.limit = 60; }
  }
  function onClick(e){
    const root = e.currentTarget, t = e.target;
    if (root.id === 'pbx-root' && (pbClick(e, rerender) || detailClick(e))) return;       // Watch (and Log in any shared drawer), then the prop page's own controls
    const m = t.closest('[data-menu]'); if (m && root.contains(m)){ menuOpen(m); return; }
    const b = t.closest('[data-game],[data-stat],[data-side],[data-sort],[data-preset],[data-f],[data-fclear],[data-fopen],[data-pbreset],[data-freset],[data-fdone],[data-more],[data-w],[data-lab]');
    // closest() keeps climbing past #pbx-root: with the sidebar collapsed the page's own <html data-side="1"> matched and set the Over/Under filter to "1", which hid every prop
    if (b && root.contains(b)){
      const d = b.dataset;
      if (d.w){ pwin = d.w; rerender(); return; }
      if (d.lab){ history.replaceState(null, '', '#' + d.lab.toLowerCase()); goTeam(d.lab); return; }
      apply(d); rerender();
      if (root.id === 'pbk-side') $('app').classList.remove('open');                       // the phone drawer closes on a pick
      return;
    }
    const tr = t.closest('.pbk-tr, .pbk-crd');
    if (tr && root.contains(tr)){ const x = root._show[+tr.closest('.pbx-row').dataset.i], k = xpKey(x); panelOpen(S.open === k ? null : k); }
  }
  const onOdds = e => { const i = e.target.closest('[data-fodds]'); if (i){ S.f[i.dataset.fodds] = i.value.trim(); S.mPreset = null; save(); rerender(); } };
  function wire(){
    const root = $('pbx-root');
    root.addEventListener('click', onClick);
    root.addEventListener('submit', e => { e.preventDefault(); pbSubmit(e, rerender); });
    root.addEventListener('change', e => { if (e.target.dataset && e.target.dataset.dh){ rerender(); return; } if (e.target.id === 'pbx-tven'){ detailInput(e); return; } if (e.target.id === 'pbx-gf'){ DS.gf = e.target.value || null; rerender(); return; } if (e.target.id === 'pbx-mate'){ const v = e.target.value; DS.mate = v ? {mode: v.split('|')[0], id: +v.split('|')[1]} : null; rerender(); return; } });
    let qT = null;
    root.addEventListener('input', e => { if (e.target.dataset && e.target.dataset.dh){ detailSlide(e); return; } if (e.target.id === 'pbx-tprice' || e.target.id === 'pbx-tstake'){ detailInput(e); return; } if (e.target.id !== 'pbx-q') return; S.q = e.target.value; clearTimeout(qT);
      qT = setTimeout(() => { const at = e.target.selectionStart; rerender(); const n = $('pbx-q'); if (n){ n.focus(); n.setSelectionRange(at, at); } }, 150); });
  }

  let styled = false;
  function css(){
    if (styled) return; styled = true;
    const st = document.createElement('style'); st.id = 'pbx-css';
    st.textContent = `
#pbx-root{--pbx-g:var(--up);--pbx-r:var(--down);--pbx-v:var(--c-violet,#c4b5fd);--pbx-vbg:color-mix(in srgb,var(--pbx-v) 12%,transparent)}
.pbx-fopt{height:28px;padding:0 10px;border-radius:var(--r-pill);background:var(--chip);border:1px solid transparent;color:var(--fg2);font-weight:600;font-size:12px}
.pbx-fopt:hover{color:var(--fg)}
.pbx-fopt.on{background:var(--primary);color:var(--on-primary)}
.pbx-scroll{overflow-x:auto}
.pbx-face{position:relative;width:38px;height:38px;flex:none}
.pbx-face .hs{position:relative;display:grid;place-items:center;width:38px;height:38px;border-radius:50%;overflow:hidden;background:var(--raised);color:var(--fg3);font-size:11px}
.pbx-face .hs img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 12%}
.pbx-face .lo{position:absolute;right:-4px;bottom:-3px;width:17px;height:17px;border-radius:50%;background:var(--surface);border:1px solid rgb(var(--ink) / .12);display:grid;place-items:center}
.pbx-face .lo img{width:13px;height:13px}
.ov{color:var(--pbx-g);font-weight:700}.un{color:var(--pbx-r);font-weight:700}
.pbx-tag{font-size:10px;font-weight:700;padding:1px 5px;border-radius:4px;background:color-mix(in srgb,var(--warn) 16%,transparent);color:var(--warn)}
.pbx-tag.out{background:color-mix(in srgb,var(--pbx-r) 16%,transparent);color:var(--pbx-r)}
#pbx-root .pos{color:var(--pbx-g)}#pbx-root .neg{color:var(--pbx-r)}
.pbx-odds{display:inline-flex;align-items:center;gap:6px;font-variant-numeric:tabular-nums}
.pbx-bkl{height:22px;width:auto;max-width:60px;object-fit:contain;display:block;flex:none}.pbx-odds b{font-weight:600}.pbx-odds small{color:var(--fg3);font-size:11px}
.pbx-bk{display:inline-grid;place-items:center;min-width:20px;height:20px;padding:0 3px;border-radius:5px;font-size:9px;font-weight:800;letter-spacing:-.02em}
.pbx-gate{font-size:9px;font-weight:800;letter-spacing:.04em;padding:1px 5px;border-radius:4px}
.pbx-gate.go{background:color-mix(in srgb,var(--pbx-g) 22%,transparent);color:var(--pbx-g)}
.pbx-gate.watch{background:color-mix(in srgb,var(--warn) 18%,transparent);color:var(--warn)}
.pbx-gate.hold{background:color-mix(in srgb,var(--pbx-r) 16%,transparent);color:var(--pbx-r)}
.pbx-hc{display:inline-grid;place-items:center;width:44px;height:28px;border-radius:6px;font:500 11.5px var(--font-mono);color:var(--fg2);background:var(--surface2)}
.pbx-hc.h3{background:var(--pbx-g);color:var(--bg)}.pbx-hc.h2{background:color-mix(in srgb,var(--pbx-g) 28%,transparent);color:var(--pbx-g)}.pbx-hc.h1{background:color-mix(in srgb,var(--pbx-g) 14%,transparent);color:var(--pbx-g)}
.pbx-hc.l1{background:color-mix(in srgb,var(--pbx-r) 14%,transparent);color:var(--pbx-r)}.pbx-hc.l2{background:color-mix(in srgb,var(--pbx-r) 28%,transparent);color:var(--pbx-r)}.pbx-hc.l3{background:var(--pbx-r);color:var(--bg)}
.pbx-hc.na{background:none;color:var(--fg3)}
#pbx-root table.pbx-lm,#pbx-root table.pbx-dt,#pbx-root table.pbx-pt{min-width:0}
#pbx-root .seg button[aria-pressed="true"]{background:var(--seg-on);color:var(--fg)}
.pbx-back{display:inline-flex;align-items:center;gap:6px;margin:0 0 12px;background:none;border:0;color:var(--fg2);font-weight:600;font-size:13px;padding:0}
.pbx-back:hover{color:var(--fg)}
.pbx-detail{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px;align-items:start}
.pbx-main,.pbx-rail{display:flex;flex-direction:column;gap:16px;min-width:0}
.pbx-card2{background:var(--surface);border:1px solid rgb(var(--ink) / .06);border-radius:20px;overflow:hidden}
.pbx-card2 > header{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 16px;border-bottom:1px solid rgb(var(--ink) / .06)}
.pbx-card2 > header h3{margin:0;font-size:13.5px;font-weight:600}
.pbx-card2 > header small{color:var(--fg3);font-size:11.5px;text-align:right}
.pbx-card2.vault{border-color:color-mix(in srgb,var(--pbx-v) 35%,transparent)}
.pbx-card2.vault > header{background:linear-gradient(90deg,var(--pbx-vbg),transparent)}
.pbx-card2.vault > header h3{color:var(--pbx-v)}
.pbx-dh{display:flex;gap:14px;align-items:center;flex-wrap:wrap;padding:14px 16px}
.pbx-dh .pbx-face,.pbx-dh .pbx-face .hs{width:56px;height:56px}
.pbx-dh .pbx-face .lo{width:22px;height:22px}.pbx-dh .pbx-face .lo img{width:16px;height:16px}
.pbx-dh h2{margin:5px 0 0;font-size:20px;font-weight:700;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.pbx-dh h2 small{font-size:12px;color:var(--fg3);font-weight:500}
.pbx-mchip{display:inline-flex;align-items:center;gap:6px;font-size:11.5px;color:var(--fg2);font-weight:600;background:var(--surface2);border-radius:var(--r-pill);padding:3px 10px}
.pbx-dh .acts{margin-left:auto;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.pbx-sel{display:inline-flex;align-items:center;gap:8px;height:34px;padding:0 12px;border-radius:var(--r-pill);font-weight:700;background:color-mix(in srgb,var(--pbx-g) 14%,transparent);color:var(--pbx-g)}
.pbx-sel.u{background:color-mix(in srgb,var(--pbx-r) 14%,transparent);color:var(--pbx-r)}
.pbx-sel b{color:var(--fg)}
.pbx-alt,.pbx-trk select{height:34px;border-radius:var(--r-pill);border:1px solid rgb(var(--ink) / .12);background:var(--ctl);color:var(--fg);font:500 12.5px var(--font-sans);padding:0 12px}
.pbx-tabs{position:relative;display:flex;gap:2px;padding:0 12px;border-bottom:1px solid rgb(var(--ink) / .06);overflow-x:auto;scrollbar-width:none}
.pbx-tabs::-webkit-scrollbar{display:none}
.pbx-tabs button{flex:none;padding:11px 10px;background:none;border:0;color:var(--fg3);font-weight:600;font-size:12px}
.pbx-tabs button:hover,.pbx-tabs button.on{color:var(--fg)}
.pbx-tabs .pbx-ul{position:absolute;bottom:0;height:2px;border-radius:2px;background:var(--pbx-g);transition:left 400ms var(--ease-rail,cubic-bezier(.65,0,.35,1)),width 400ms var(--ease-rail,cubic-bezier(.65,0,.35,1))}
.pbx-wins{padding:12px 16px 4px}
.pbx-hs{display:flex;align-items:flex-end;gap:22px;flex-wrap:wrap;padding:6px 16px}
.pbx-hs small{display:block;color:var(--fg3);font-size:11px;font-weight:600;margin-bottom:3px}
.pbx-hs > div:first-child b{font-size:30px;font-weight:700;letter-spacing:-.02em}
.pbx-hs > div:first-child b i{font-style:normal;font-size:12px;color:var(--fg3);margin-left:6px;font-weight:500}
.pbx-hs .w b{font:600 13px var(--font-mono)}
.pbx-chart{padding:8px 12px 4px}
.pbx-chart svg{display:block;width:100%;height:auto}
.pbx-chart .gl{stroke:rgb(var(--ink) / .07)}
.pbx-chart .ax{font:500 10px var(--font-sans);fill:var(--fg3)}.pbx-chart .ax.sm{font-size:9.5px}
.pbx-chart .lb{font:600 11px var(--font-sans);fill:var(--fg)}
.pbx-chart .o0{fill:var(--pbx-g)}.pbx-chart .o1{fill:color-mix(in srgb,var(--pbx-g) 72%,#000)}.pbx-chart .o2{fill:color-mix(in srgb,var(--pbx-g) 52%,#000)}
.pbx-chart .u0{fill:var(--pbx-r)}.pbx-chart .u1{fill:color-mix(in srgb,var(--pbx-r) 72%,#000)}.pbx-chart .u2{fill:color-mix(in srgb,var(--pbx-r) 52%,#000)}
.pbx-chart .gh{fill:rgb(var(--ink) / .05);stroke:rgb(var(--ink) / .2);stroke-width:1.2;stroke-dasharray:3 4}
.pbx-chart .gl.z{stroke:rgb(var(--ink) / .2);stroke-width:1.5}
.pbx-chart .p0{fill:var(--fg3)}.pbx-chart .p1,.pbx-chart .p2{fill:color-mix(in srgb,var(--fg3) 72%,#000)}
.pbx-chart .hit{fill:transparent}
@media (hover:hover){.pbx-chart svg>g{transition:opacity 120ms ease-out}.pbx-chart svg:has(g:hover)>g:not(:hover){opacity:.45}}
.pbx-chart .gt{font:500 10px var(--font-sans);fill:var(--fg3)}.pbx-chart .gt.sm{font-size:8px;letter-spacing:-.02em}
.pbx-chart .lb.in{fill:#0b0b0c}
/* numbers sitting on a dashed line get a halo in the card colour so the line never runs through them */
.pbx-chart :is(.lb:not(.in),.gt,.so){paint-order:stroke;stroke:var(--surface);stroke-width:3px;stroke-linejoin:round}
.pbx-chart .gt .gm{font-weight:700;fill:var(--fg)}
.pbx-chart .sg{font:700 10px var(--font-mono);fill:rgb(0 0 0 / .78);pointer-events:none}.pbx-chart .sg .sk,.pbx-chart .sg.sk{font-weight:500;fill:rgb(0 0 0 / .55)}
.pbx-chart .sg.lt{fill:rgb(255 255 255 / .9)}.pbx-chart .sg.lt .sk{fill:rgb(255 255 255 / .65)}
/* light theme: the bars are dark green / red, so the numbers inside them go white */
:root[data-theme="light"] .pbx-chart :is(.sg,.lb.in){fill:#fff}:root[data-theme="light"] .pbx-chart .sg .sk,:root[data-theme="light"] .pbx-chart .sg.sk{fill:rgb(255 255 255 / .72)}
.pbx-chart .so{font:600 9px var(--font-mono);fill:var(--fg2)}.pbx-chart .so .sk{font-weight:500;fill:var(--fg3)}
.pbx-chart .ln{stroke:var(--fg);stroke-width:1.5;stroke-dasharray:5 4;opacity:.85}
.pbx-chart .vl{stroke:var(--pbx-v);stroke-width:1.5;stroke-dasharray:2 3}
.pbx-chart .tg{fill:var(--fg)}.pbx-chart .tt{font:700 10.5px var(--font-mono);fill:var(--bg)}
.pbx-chart .vtg{fill:var(--pbx-v)}.pbx-chart .vtt{font:700 10.5px var(--font-mono);fill:var(--bg)}
.pbx-ck{display:flex;gap:14px;flex-wrap:wrap;padding:0 16px 10px;color:var(--fg3);font-size:11px}
.pbx-ck span{display:inline-flex;align-items:center;gap:5px}
.pbx-ck i{display:inline-block;width:14px;border-top:1.5px dashed var(--fg)}.pbx-ck i.vl{border-top:1.5px dotted var(--pbx-v)}
.pbx-ck i.sq{width:9px;height:9px;border:0;border-radius:2px}.pbx-ck i.o,.pbx-ck i.o0{background:var(--pbx-g)}.pbx-ck i.u{background:var(--pbx-r)}
.pbx-ck i.o1{background:color-mix(in srgb,var(--pbx-g) 72%,#000)}.pbx-ck i.o2{background:color-mix(in srgb,var(--pbx-g) 52%,#000)}
.pbx-ck i.gh{width:10px;height:10px;border:1.2px dashed rgb(var(--ink) / .35);border-radius:3px;background:rgb(var(--ink) / .05)}
.pbx-ck .na{opacity:.7}
.pbx-suph{display:flex;justify-content:space-between;align-items:center;padding:10px 16px 0}
.pbx-suph h4{margin:0;font-size:12.5px}.pbx-suph small{color:var(--fg3);font-weight:500}
.pbx-sup{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));margin-top:10px;border-top:1px solid rgb(var(--ink) / .06)}
.pbx-sup > div{padding:12px 16px;border-right:1px solid rgb(var(--ink) / .06)}
.pbx-sup > div:last-child{border-right:0}
.pbx-sup small,.pbx-tro small,.probs small,.pbx-gc small{display:block;color:var(--fg3);font-size:11px;font-weight:600}
.pbx-sup b{display:block;font:600 15px var(--font-mono);margin-top:3px}
.pbx-sup i,.pbx-tro i{font-style:normal;font-size:11px;color:var(--fg3);font-weight:500}
.pbx-vg{display:grid;grid-template-columns:1.1fr 1fr}
.pbx-vg > div{padding:14px 16px}
.pbx-vg > div + div{border-left:1px solid rgb(var(--ink) / .06)}
.pbx-vg > div > small{color:var(--fg3);font-size:11.5px}
.pbx-vg .big{display:flex;align-items:baseline;gap:10px;margin:2px 0}
.pbx-vg .big b{font-size:34px;font-weight:700;letter-spacing:-.03em}
.pbx-vg .big span{font-weight:600}
.probs{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:14px}
.probs > div{background:var(--surface2);border-radius:10px;padding:8px 10px}
.probs b{display:block;font-size:16px;font-weight:600;margin-top:2px}
.probs .fair{background:var(--pbx-vbg);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-v) 35%,transparent)}
.probs .fair b,.pbx-tro b.v,.pbx-pt td.v{color:var(--pbx-v)}
.pbx-vg .verdict{margin-top:12px;padding:10px 12px;border-radius:10px;background:var(--surface2);display:flex;gap:10px;align-items:flex-start;font-size:12.5px;color:var(--fg2)}
.pbx-vg .verdict p{margin:0}.pbx-vg .verdict b{color:var(--fg)}
#pbx-root .note{color:var(--fg3);font-size:11px;line-height:1.45;margin:10px 0 0}
.pbx-card2 > .note{padding:0 16px 12px}
.wf{display:flex;flex-direction:column;gap:6px;margin-top:8px}
.wf .base{display:flex;justify-content:space-between;font-size:12px;padding-bottom:6px;border-bottom:1px solid rgb(var(--ink) / .06)}
.wf .base.tot{border-bottom:0;border-top:1px solid rgb(var(--ink) / .06);padding:6px 0 0}
.wf .wr{display:grid;grid-template-columns:110px 1fr 48px;gap:8px;align-items:center;font-size:11.5px;color:var(--fg2)}
.wf .wr b{text-align:right;font:600 11.5px var(--font-mono)}
.wf .trk{position:relative;height:8px;border-radius:4px;background:var(--surface2)}
.wf .trk:before{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:rgb(var(--ink) / .15)}
.wf .trk i{position:absolute;top:0;height:8px;border-radius:4px}.wf .trk i.p{background:var(--pbx-g)}.wf .trk i.n{background:var(--pbx-r)}
.pbx-pt,.pbx-lm,.pbx-dt{width:100%;min-width:0;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums}
.pbx-pt th,.pbx-lm th{color:var(--fg3);font-weight:600;font-size:11px;text-align:right;padding:8px 16px;background:var(--surface2);white-space:nowrap}
.pbx-pt td,.pbx-lm td{padding:8px 16px;text-align:right;border-top:1px solid rgb(var(--ink) / .06);white-space:nowrap}
.pbx-pt th:first-child,.pbx-pt td:first-child,.pbx-lm th:first-child,.pbx-lm td:first-child{text-align:left}
.pbx-pt tr.grp td{background:var(--surface2);color:var(--fg3);font-size:10.5px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;padding:6px 16px}
.pbx-pt tr.main td{background:var(--pbx-vbg)}
.pbx-pt td.best{color:var(--pbx-g);font-weight:700}
.pbx-pt .bkn{display:inline-flex;align-items:center;gap:8px;font-weight:600}
.pbx-trk{display:flex;flex-direction:column;gap:12px;padding:14px 16px 16px}
.pbx-trk .row{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}
.pbx-trk label{display:flex;flex-direction:column;gap:5px;font-size:11px;font-weight:600;color:var(--fg3)}
.pbx-trk input{height:34px;width:96px;border-radius:8px;border:1px solid rgb(var(--ink) / .12);background:var(--ctl);color:var(--fg);font:600 13px var(--font-mono);padding:0 10px}
.pbx-trk input:focus,.pbx-trk select:focus{outline:2px solid color-mix(in srgb,var(--pbx-g) 60%,transparent);outline-offset:1px}
.pbx-trk .pr{display:flex;gap:6px;align-items:center}
.pbx-trk .act{display:flex;gap:12px;align-items:center}.pbx-trk .act .muted{flex:1;font-size:11.5px}
.pbx-tro{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));border:1px solid rgb(var(--ink) / .08);border-radius:12px;overflow:hidden}
.pbx-tro > div{padding:9px 12px;border-right:1px solid rgb(var(--ink) / .08)}
.pbx-tro > div:last-child{border-right:0}
.pbx-tro b{display:block;font-size:14px;font-weight:600;margin-top:2px;font-variant-numeric:tabular-nums}
.pbx-call{display:inline-block;font-size:10.5px;font-weight:800;letter-spacing:.04em;padding:2px 8px;border-radius:5px}
.pbx-call.bet{background:color-mix(in srgb,var(--pbx-g) 22%,transparent);color:var(--pbx-g)}.pbx-call.lean{background:color-mix(in srgb,var(--warn) 18%,transparent);color:var(--warn)}.pbx-call.pass{background:var(--surface2);color:var(--fg3)}
.pbx-mine{border-top:1px solid rgb(var(--ink) / .06);padding:4px 16px 12px}
.pbx-mine > div{display:grid;grid-template-columns:1fr auto auto auto auto;gap:14px;align-items:center;padding:8px 0;border-bottom:1px solid rgb(var(--ink) / .06);font-size:12px}
.pbx-mine .linkbtn{display:inline-block;margin-top:8px}
.pbx-rt{display:flex;gap:4px;padding:10px 12px 0}
.pbx-rt button{flex:1;padding:7px;border-radius:10px;background:none;border:0;color:var(--fg3);font-weight:600;font-size:12px}
.pbx-rt button.on{background:var(--nav-on);color:var(--fg)}
.pbx-rb{padding:12px 16px 16px}
.pbx-rb h5{margin:0 0 8px;font-size:12px}
.pbx-dt th{color:var(--fg3);font-weight:600;font-size:11px;text-align:right;padding:6px 0}
.pbx-dt td{text-align:right;padding:7px 0;border-top:1px solid rgb(var(--ink) / .06)}
.pbx-dt th:first-child,.pbx-dt td:first-child{text-align:left}
.pbx-dt tr.on td{font-weight:700}
/* prop signals card: verdict, agreement meter, agree ladder, check tiles */
.pbx-sig header{margin-bottom:4px}
.pbx-rest-b{padding:12px 16px}.pbx-rest-bar{display:flex;height:6px;border-radius:3px;overflow:hidden;background:rgb(var(--ink) / .08);margin:0 0 8px}.pbx-rest-bar u{display:block;height:100%}.pbx-rest-bar .o{background:var(--fg2)}.pbx-rest-bar .n{background:var(--fg3);opacity:.55}
.pbx-rest-v{margin:0 0 6px;font-size:13px}.pbx-rest-v b{color:var(--fg)}.pbx-rest-b .note{margin:0;padding:0;font-size:11.5px;color:var(--fg3)}
.pbx-gr{display:inline-flex;align-items:center;justify-content:center;min-width:34px;padding:2px 7px;border-radius:999px;background:rgb(var(--ink) / .06);color:var(--fg3);font:600 12px var(--font-mono)}
.pbx-gr.am,.pbx-gr.a,.pbx-gr.ap{color:var(--pbx-g)}
.pbx-gr.am{background:color-mix(in srgb,var(--pbx-g) 12%,transparent)}
.pbx-gr.a{background:color-mix(in srgb,var(--pbx-g) 20%,transparent)}
.pbx-gr.ap{background:var(--pbx-g);color:var(--bg)}
.pbx-gr.bp,.pbx-gr.b{color:var(--fg2)}
.pbx-gr.d{color:var(--fg3);opacity:.7}
.pbx-sv{margin:8px 16px 12px;padding:14px;border-radius:14px;background:rgb(var(--ink) / .035);border:1px solid rgb(var(--ink) / .08)}
.pbx-sv.strong{background:color-mix(in srgb,var(--pbx-g) 9%,transparent);border-color:color-mix(in srgb,var(--pbx-g) 32%,transparent)}
.pbx-sv.against{background:color-mix(in srgb,var(--pbx-r) 7%,transparent);border-color:color-mix(in srgb,var(--pbx-r) 28%,transparent)}
.pbx-sv .h{display:flex;align-items:baseline;gap:8px}.pbx-sv .h b{font-size:20px;font-weight:700;letter-spacing:-.01em}.pbx-sv .h span{color:var(--fg2);font-size:12.5px;text-transform:capitalize}
.pbx-sv.strong .h b{color:var(--pbx-g)}.pbx-sv.lean .h b{color:color-mix(in srgb,var(--pbx-g) 70%,var(--fg))}.pbx-sv.against .h b{color:var(--pbx-r)}
.pbx-mtr{display:flex;align-items:center;gap:4px;margin:10px 0 8px}
.pbx-mtr i{flex:1;max-width:34px;height:6px;border-radius:3px;background:rgb(var(--ink) / .1)}
.pbx-mtr i.a{background:var(--pbx-g)}.pbx-mtr i.d{background:var(--pbx-r)}
.pbx-mtr span{margin-left:8px;color:var(--fg2);font-size:11.5px;white-space:nowrap}
.pbx-sv .hl{margin:0;font-size:12px;color:var(--fg2)}.pbx-sv .hl b{font:600 12.5px var(--font-mono);color:var(--fg)}.pbx-sv .hl span{color:var(--fg3)}
.pbx-sv .hl b.pos{color:var(--pbx-g)}.pbx-sv .hl b.neg{color:var(--pbx-r)}
.pbx-lad{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin:0 16px 12px}
.pbx-lad div{display:flex;flex-direction:column;gap:1px;padding:8px 9px;border-radius:10px;border:1px solid rgb(var(--ink) / .07)}
.pbx-lad div.on{border-color:color-mix(in srgb,var(--pbx-g) 45%,transparent);background:color-mix(in srgb,var(--pbx-g) 7%,transparent)}
.pbx-lad small{color:var(--fg3);font-size:10px}.pbx-lad b{font:600 13px var(--font-mono)}
.pbx-lad i{font:500 10.5px var(--font-mono);font-style:normal;color:var(--fg3)}.pbx-lad i.pos{color:var(--pbx-g)}.pbx-lad i.neg{color:var(--pbx-r)}
.pbx-lad em{font-style:normal;font-size:9.5px;color:var(--fg3)}
.pbx-sg{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin:0 16px 10px}
.pbx-stile{display:flex;flex-direction:column;gap:3px;padding:9px 10px;border-radius:10px;background:rgb(var(--ink) / .03);border:1px solid rgb(var(--ink) / .06);border-left:3px solid rgb(var(--ink) / .12);min-width:0}
.pbx-stile.a{border-left-color:var(--pbx-g)}.pbx-stile.d{border-left-color:var(--pbx-r)}.pbx-stile.m{border-left-color:var(--pbx-v)}.pbx-stile.ctx{opacity:.7;border-left-style:dashed}
.pbx-stile .t{display:flex;align-items:center;gap:6px}.pbx-stile .t small{color:var(--fg3);font-size:10.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pbx-stile .t span{margin-left:auto;font-size:9.5px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--fg3)}
.pbx-stile.a .t span{color:var(--pbx-g)}.pbx-stile.d .t span{color:var(--pbx-r)}.pbx-stile.m .t span{color:var(--pbx-v)}
.pbx-stile b{font:600 13px var(--font-mono);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pbx-stile i{font-style:normal;font-size:10px;color:var(--fg3)}.pbx-stile i.pos{color:var(--pbx-g)}.pbx-stile i.neg{color:var(--pbx-r)}
.pbx-sig .note a{color:var(--fg);text-decoration:underline}
.pbx-inj{display:flex;justify-content:space-between;padding:7px 0;border-top:1px solid rgb(var(--ink) / .06);font-size:12px}
.pbx-inj:first-child{border-top:0}.pbx-inj small{color:var(--fg3)}
.pbx-inj b.neg{color:var(--pbx-r)}.pbx-inj b.warn{color:var(--warn)}
.pbx-gc{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.pbx-gc > div{background:var(--surface2);border-radius:10px;padding:9px 10px}
.pbx-gc b{display:block;font-size:14px;font-weight:600;margin-top:2px}
.pbx-card2 > .pbx-lm + .note{padding:0 16px 12px}
.pbx-wins{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.pbx-wins .pbx-alt{max-width:260px}.pbx-wins #pbx-mate{margin-left:auto}
.pbx-mf{display:inline-flex;align-items:center;gap:6px;margin-left:12px;padding:1px 4px 1px 9px;border-radius:var(--r-pill);background:color-mix(in srgb,var(--warn) 16%,transparent);color:var(--warn);font-weight:700}
.pbx-mf button{background:none;border:0;color:inherit;font-size:13px;padding:0 3px}
.pbx-lo{margin-left:12px;color:var(--warn);font-weight:700}
.pbx-step{display:inline-flex;align-items:center;height:34px;border-radius:var(--r-pill);border:1px solid rgb(var(--ink) / .12);background:var(--ctl);overflow:hidden}
.pbx-step[data-on="true"]{border-color:var(--primary);background:color-mix(in srgb,var(--primary) 14%,transparent)}
.pbx-step button{background:none;border:0;color:var(--fg);width:30px;height:100%;font-size:15px;cursor:pointer}
.pbx-step b{font:600 12.5px var(--font-sans);min-width:30px;text-align:center;font-variant-numeric:tabular-nums}
.pbx-fbtn{cursor:pointer}.pbx-fbtn[aria-expanded="true"]{border-color:var(--primary)}
.pbx-fp{margin:12px 16px 8px;padding:6px;border-radius:14px;background:var(--surface2)}
.pbx-fth{display:flex;padding:6px 6px 0}
.pbx-ftabs{display:flex;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;min-width:0}.pbx-ftabs button{white-space:nowrap;padding:0 11px;flex:0 0 auto}
.pbx-ftabs em{font-style:normal;font-size:10.5px;font-weight:700;margin-left:6px;padding:1px 6px;border-radius:var(--r-pill);background:var(--primary);color:var(--on-primary,var(--bg))}
.pbx-ff{display:flex;align-items:center;justify-content:space-between;gap:10px}.pbx-clr{flex:0 0 auto;background:none;border:0;color:var(--fg2);font:600 12.5px var(--font-sans);cursor:pointer;padding:6px 8px;border-radius:8px}.pbx-clr:hover{color:var(--fg);background:var(--ctl)}
.pbf-body{display:grid;gap:16px;padding:16px 14px 14px}
.pbx-fh{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}.pbx-fh .pbx-cap{flex:1 1 260px}
.pbx-cap{margin:0;font-size:12.5px;line-height:1.55;color:var(--fg2)}.pbx-cap b{color:var(--fg)}.pbx-cap.dim{font-size:11.5px;color:var(--fg3);padding:0 14px 10px}.pbf-body > .pbx-cap.dim{padding:0}
.pbx-grp{display:grid;grid-template-columns:64px 1fr;gap:10px;align-items:start}.pbx-grp > span{font:600 12px var(--font-sans);color:var(--fg3);text-transform:uppercase;letter-spacing:.04em;padding-top:10px}
.pbf-stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 28px}
.pbx-sl{display:grid;gap:6px;padding:12px 14px;border-radius:12px;background:var(--ctl)}.pbf-stats .pbx-sl{background:none;padding:0}
.pbx-slh{display:flex;justify-content:space-between;align-items:baseline;gap:10px}.pbx-slh b{font-size:13px}.pbx-dv{font:700 13px var(--font-mono);font-variant-numeric:tabular-nums;color:var(--primary)}
.pbx-slf{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.pbx-slf small{margin-left:auto;color:var(--fg3);font-size:11.5px}
.pbx-slf button{height:28px;padding:0 11px;border-radius:var(--r-pill);border:1px solid rgb(var(--ink) / .12);background:none;color:var(--fg2);font:500 12px var(--font-sans);cursor:pointer}.pbx-slf button:hover{color:var(--fg);border-color:rgb(var(--ink) / .3)}
.pbx-ds{--a:0%;--b:100%}.pbx-dst{position:relative;height:30px}
.pbx-dst .tr,.pbx-dst .fl{position:absolute;top:13px;height:4px;border-radius:2px}.pbx-dst .tr{left:0;right:0;background:rgb(var(--ink) / .16)}.pbx-dst .fl{left:var(--a);right:calc(100% - var(--b));background:var(--primary)}
.pbx-dst .mk{position:absolute;top:5px;width:2px;height:20px;margin-left:-1px;background:var(--fg3);border-radius:1px;opacity:.7}
.pbx-dst input{position:absolute;left:0;top:0;width:100%;height:30px;margin:0;background:none;pointer-events:none;-webkit-appearance:none;appearance:none}
.pbx-dst input::-webkit-slider-runnable-track{background:none;height:30px}.pbx-dst input::-moz-range-track{background:none}
.pbx-dst input::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;pointer-events:auto;width:22px;height:22px;margin-top:4px;border-radius:50%;background:var(--bg);border:2px solid var(--primary);box-shadow:0 1px 4px rgb(0 0 0 / .35);cursor:grab}
.pbx-dst input::-moz-range-thumb{pointer-events:auto;width:18px;height:18px;border-radius:50%;background:var(--bg);border:2px solid var(--primary);cursor:grab}
.pbx-dst input:focus-visible::-webkit-slider-thumb{outline:2px solid var(--primary);outline-offset:2px}
.pbx-dst input:active::-webkit-slider-thumb{cursor:grabbing;transform:scale(1.08)}
@media (max-width:640px){.pbx-fp{margin:10px 8px 6px}.pbf-stats{grid-template-columns:1fr}.pbx-grp{grid-template-columns:1fr}.pbx-grp > span{padding-top:0}.pbx-dst input::-webkit-slider-thumb{width:26px;height:26px;margin-top:2px}}
.pbx-wins .pbx-fbtn{margin-left:auto}.pbx-wins #pbx-mate{margin-left:0}.pbx-wins .pbx-alt:not(.pbx-fbtn){flex:1 1 220px;max-width:340px}
.pbx-rkc{display:flex;flex-wrap:wrap;gap:8px}
.pbx-rkc button{height:34px;padding:0 12px;border-radius:var(--r-pill);border:1px solid rgb(var(--ink) / .12);background:var(--ctl);color:var(--fg);font:500 12.5px var(--font-sans);cursor:pointer}
.pbx-rkc button b{margin-left:3px;font-weight:700}.pbx-rkc button[aria-pressed="true"]{border-color:var(--primary);background:color-mix(in srgb,var(--primary) 16%,transparent)}
.pbx-rkc b.pos{color:var(--pbx-g)}.pbx-rkc b.neg{color:var(--pbx-r)}
.pbx-tms{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;scrollbar-width:thin}
.pbx-tm{flex:0 0 auto;width:104px;display:grid;justify-items:center;gap:3px;padding:10px 6px 8px;border-radius:12px;border:1px solid rgb(var(--ink) / .1);background:var(--ctl);color:var(--fg);cursor:pointer}
.pbx-tm.on{border-color:var(--primary);background:color-mix(in srgb,var(--primary) 14%,transparent)}
.pbx-tmh{position:relative;width:44px;height:44px;border-radius:50%;overflow:hidden;background:var(--surface2);display:grid;place-items:center;font-size:12px;font-weight:700;color:var(--fg3)}
.pbx-tmh img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 12%}
.pbx-tm .pbx-otag{margin:0}.pbx-otag-gap{height:15px}
.pbx-tm .nm{font-size:12px;font-weight:600;max-width:96px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pbx-tm .d{font:700 14px var(--font-mono);color:var(--fg3)}.pbx-tm .d.pos{color:var(--pbx-g)}.pbx-tm .d.neg{color:var(--pbx-r)}
.pbx-sim3{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:6px 16px 10px}
.pbx-sim3 > div{background:var(--surface2);border-radius:10px;padding:9px 10px;text-align:center}
.pbx-sim3 small{display:block;font-size:10.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--fg3)}
.pbx-sim3 b{display:block;font:700 20px var(--font-mono);margin-top:2px}.pbx-sim3 b i{font:500 11px var(--font-sans);font-style:normal;color:var(--fg3);margin-left:6px}
.pbx-sim3 b.pos{color:var(--pbx-g)}.pbx-sim3 b.neg{color:var(--pbx-r)}
.pbx-tmh.sm{display:inline-grid;width:24px;height:24px;font-size:9px;vertical-align:middle;margin-right:8px}
.pbx-simt th:nth-child(-n+3),.pbx-simt td:nth-child(-n+3){text-align:left}
.pbx-dp{display:inline-block;min-width:44px;text-align:center;padding:2px 8px;border-radius:6px;font-weight:700;font-size:12px}
.pbx-dp.g{background:color-mix(in srgb,var(--pbx-g) 22%,transparent);color:var(--pbx-g)}.pbx-dp.r{background:color-mix(in srgb,var(--pbx-r) 22%,transparent);color:var(--pbx-r)}
.pbx-rkc button i{font-style:normal;font-size:10.5px;color:var(--fg3);margin-left:5px}.pbx-rkc button.thin{opacity:.6}
.pbx-tm small{font-size:10.5px;color:var(--fg3)}
.pbx-st td small{color:var(--fg3);font-weight:500}
.pbx-st tr.cl{cursor:pointer}.pbx-st tr.cl:hover td{background:var(--surface2)}
.pbx-st .pbx-hc{height:24px}
.pbx-otag{font-size:9.5px;font-weight:800;padding:1px 5px;border-radius:4px;margin-left:6px;background:color-mix(in srgb,var(--pbx-r) 16%,transparent);color:var(--pbx-r)}
.pbx-otag.q{background:color-mix(in srgb,var(--warn) 16%,transparent);color:var(--warn)}
.pbx-o4{display:grid;grid-template-columns:repeat(4,minmax(0,1fr))}
.pbx-o4 > div{padding:12px 16px;border-right:1px solid rgb(var(--ink) / .06)}
.pbx-o4 > div:last-child{border-right:0}
.pbx-o4 small{display:flex;justify-content:space-between;color:var(--fg3);font-size:11px;font-weight:600}
.pbx-o4 b{display:block;font:600 18px var(--font-mono);margin:2px 0 6px}
.pbx-o4 b i{font-style:normal;font-size:11px;margin-left:5px}
.pbx-o4 svg{display:block;width:100%;height:44px}
.pbx-o4 rect{fill:var(--raised)}.pbx-o4 rect.r5{fill:var(--fg3)}
.pbx-lc{padding:8px 12px 0}.pbx-lc svg{display:block;width:100%;height:auto}
.pbx-lc .gl{stroke:rgb(var(--ink) / .07)}.pbx-lc .ax{font:500 9.5px var(--font-sans);fill:var(--fg3)}
.pbx-lc .st{stroke:var(--pbx-g);stroke-width:2;fill:none}.pbx-lc .pt{fill:var(--pbx-g)}.pbx-lc .px{font:600 9px var(--font-mono);fill:var(--fg2)}
/* Glass: faint fill + one inset ring, soft pills instead of solid chips.
   Tints are rgb(var(--ink) / a) so one rule serves dark and light. No backdrop-filter on purpose (onyx scroll stutter). */
#pbx-root{--gl-fill:rgb(var(--ink) / .04);--gl-ring:rgb(var(--ink) / .10);--gl-hi:rgb(var(--ink) / .16);--gl-line:rgb(var(--ink) / .07)}
#pbx-root .pbx-face .hs{box-shadow:inset 0 0 0 1px var(--gl-ring)}
/* Player page remake: bigger face and name, large hit rate, 13px floor, sentence-case labels */
.pbx-dh{padding:22px 24px;gap:18px}
.pbx-dh .pbx-face,.pbx-dh .pbx-face .hs{width:80px;height:80px}.pbx-dh .pbx-face .lo{width:30px;height:30px;right:-6px;bottom:-4px}.pbx-dh .pbx-face .lo img{width:22px;height:22px}
.pbx-dh h2{font-size:32px;font-weight:800;letter-spacing:-.03em}.pbx-dh h2 small{font-size:14px}
.pbx-mchip{font-size:13px;padding:4px 12px}
.pbx-sel{height:42px;font-size:16px;padding:0 16px}
.pbx-alt,.pbx-trk select{height:40px;font-size:13px}
.pbx-tabs button{font-size:14px;padding:14px 12px}
.pbx-card2{border-radius:24px}
.pbx-card2 > header{padding:16px 20px}.pbx-card2 > header h3{font-size:17px;font-weight:700}.pbx-card2 > header small{font-size:13px}
.pbx-wins{padding:16px 20px 6px}
.pbx-hs{padding:10px 20px}.pbx-hs small{font-size:13px}.pbx-hs > div:first-child b{font-size:48px;font-weight:800}.pbx-hs > div:first-child b i{font-size:14px}.pbx-hs .w b{font-size:14px}
.pbx-chart .ax,.pbx-chart .gt,.pbx-chart .so,.pbx-chart .sg{font-size:11px}.pbx-chart .ax.sm,.pbx-chart .gt.sm{font-size:10px}.pbx-chart .lb,.pbx-chart .tt,.pbx-chart .vtt{font-size:12px}
.pbx-ck{font-size:13px;padding:0 20px 12px}
.pbx-suph{padding:14px 20px 0}.pbx-suph h4{font-size:15px}
.pbx-sup > div{padding:14px 20px}.pbx-sup small,.pbx-tro small,.probs small,.pbx-gc small{font-size:13px}.pbx-sup b{font-size:19px;font-weight:700}.pbx-sup i,.pbx-tro i{font-size:13px}
.pbx-back{font-size:14px}
/* Player Props remake: bigger faces and names, sentence-case headers, 13px floor, roomier rows */
.pbx-face,.pbx-face .hs{width:44px;height:44px}.pbx-face .hs{font-size:13px}.pbx-face .lo{width:22px;height:22px;right:-5px;bottom:-4px}.pbx-face .lo img{width:16px;height:16px}
.pbx-tag,.pbx-gate{font-size:13px;padding:2px 6px}
.pbx-bk{min-width:24px;height:24px;font-size:13px}
.pbx-cap{font-size:13px}
#pbx-root .pbx-face .lo{box-shadow:0 0 0 1px var(--gl-ring)}
#pbx-root .pbx-gate,#pbx-root .pbx-gate.go,#pbx-root .pbx-gate.watch,#pbx-root .pbx-gate.hold{padding:2px 7px;border-radius:999px;box-shadow:inset 0 0 0 1px currentColor;background:transparent;color:var(--fg2);font-size:9px}
#pbx-root .pbx-tag{border-radius:999px;box-shadow:inset 0 0 0 1px currentColor;background:transparent}
#pbx-root .pbx-gr{background:var(--gl-fill);box-shadow:inset 0 0 0 1px var(--gl-ring),inset 0 1px 0 var(--gl-ring)}
#pbx-root .pbx-gr.am,#pbx-root .pbx-gr.a{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-g) 45%,transparent)}
#pbx-root .pbx-gr.ap{background:color-mix(in srgb,var(--pbx-g) 22%,transparent);color:var(--pbx-g);box-shadow:inset 0 0 0 1.5px var(--pbx-g)}
#pbx-root .pbx-hc{width:46px;height:26px;border-radius:999px;font-weight:600;background:var(--gl-fill);box-shadow:inset 0 0 0 1px var(--gl-ring)}
#pbx-root .pbx-hc.h3{background:color-mix(in srgb,var(--pbx-g) 24%,transparent);color:var(--pbx-g);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-g) 55%,transparent),inset 0 1px 0 color-mix(in srgb,var(--pbx-g) 30%,transparent)}
#pbx-root .pbx-hc.h2{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-g) 32%,transparent)}
#pbx-root .pbx-hc.h1{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-g) 18%,transparent)}
#pbx-root .pbx-hc.l1{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-r) 18%,transparent)}
#pbx-root .pbx-hc.l2{box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-r) 32%,transparent)}
#pbx-root .pbx-hc.l3{background:color-mix(in srgb,var(--pbx-r) 24%,transparent);color:var(--pbx-r);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-r) 55%,transparent),inset 0 1px 0 color-mix(in srgb,var(--pbx-r) 30%,transparent)}
#pbx-root .pbx-hc.na{background:none;box-shadow:none}
#pbx-root .pbx-bk{box-shadow:inset 0 1px 0 rgba(255,255,255,.28),0 0 0 1px rgba(0,0,0,.18)}
@media (max-width:760px){
  .pbx-o4{grid-template-columns:1fr 1fr}
  .pbx-o4 > div:nth-child(2){border-right:0}
  .pbx-o4 > div:nth-child(-n+2){border-bottom:1px solid rgb(var(--ink) / .06)}
  .pbx-wins .pbx-alt{margin-left:0;max-width:none;width:100%}
  .pbx-detail{grid-template-columns:minmax(0,1fr)}
  .pbx-dh .acts{margin-left:0;width:100%}
  .pbx-sup{grid-template-columns:repeat(3,minmax(0,1fr))}
  .pbx-sup > div:nth-child(3){border-right:0}
  .pbx-sup > div:nth-child(-n+3){border-bottom:1px solid rgb(var(--ink) / .06)}
  .pbx-vg{grid-template-columns:1fr}
  .pbx-vg > div + div{border-left:0;border-top:1px solid rgb(var(--ink) / .06)}
  .pbx-tro{grid-template-columns:repeat(2,1fr)}
  .pbx-tro > div{border-bottom:1px solid rgb(var(--ink) / .08)}
  .pbx-trk .act{flex-direction:column;align-items:stretch}
  .pbx-pt th,.pbx-pt td{padding:8px 10px}
   /* presets: one sideways row on a phone */
  .pbx-scroll{overflow:visible}
}
/* summary strip on the prop page: five tiles; on a wide screen it sits on one row with the back button */
.pbx-top{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;margin:0 0 14px}
.pbx-top .pbx-back{margin:0;justify-self:start}
@media (min-width:1100px){.pbx-top{grid-template-columns:auto minmax(0,1fr);gap:16px;align-items:center}}
#pbx-root .pbx-card2{scroll-margin-top:72px}                                   /* a tile's jump lands below the sticky header */
.pbx-sum{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;min-width:0}
.pbx-smt{display:flex;flex-direction:column;gap:3px;min-width:0;padding:10px 14px 11px;border-radius:16px;background:var(--surface);border:1px solid rgb(var(--ink) / .06);color:var(--fg);text-align:left;font:inherit}
button.pbx-smt{cursor:pointer;transition:transform var(--dur-release,500ms) var(--ease-spring,cubic-bezier(.34,1.56,.64,1)),border-color .12s ease}
button.pbx-smt:hover{border-color:rgb(var(--ink) / .16)}
button.pbx-smt:active{transform:scale(var(--press-card,.975));transition:transform var(--dur-press,80ms) ease-out}
.pbx-smt.warn{border-color:color-mix(in srgb,#e0a43a 40%,transparent)}
.pbx-smt > small{display:flex;justify-content:space-between;align-items:center;gap:6px;font:600 10.5px var(--font-mono);letter-spacing:.06em;text-transform:uppercase;color:var(--fg3);white-space:nowrap}
.pbx-smt > small em{font-style:normal;letter-spacing:.01em;text-transform:none;font-weight:500;overflow:hidden;text-overflow:ellipsis}
.pbx-smt > small em.ut{font-size:9.5px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;padding:1px 6px;border-radius:999px;background:color-mix(in srgb,#e0a43a 16%,transparent);color:#c98a1e}
.pbx-smt .big{display:flex;align-items:center;gap:8px;min-height:30px;white-space:nowrap}
.pbx-smt .big > b{font-size:23px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums;line-height:1.1}
.pbx-smt .big > b.v{color:var(--pbx-v)}
.pbx-smt .big > span{font-size:12px;color:var(--fg2);font-variant-numeric:tabular-nums;overflow:hidden;text-overflow:ellipsis}
.pbx-smt .big.muted{font-size:23px;color:var(--fg3)}
.pbx-smt .big .gs{line-height:1.2;white-space:normal}
.pbx-smt .pbx-gr{min-width:36px;height:30px;font-size:15px;border-radius:9px}
.pbx-smt .pbx-gr.off{color:var(--pbx-r);background:color-mix(in srgb,var(--pbx-r) 12%,transparent)}
.pbx-smt > p{margin:0;font-size:11.5px;color:var(--fg3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pbx-smt .pts,.pbx-smt .mtr{display:flex;gap:3px;margin-top:3px}
.pbx-smt .pts i,.pbx-smt .mtr i{flex:1;height:5px;border-radius:3px;background:rgb(var(--ink) / .12)}
.pbx-smt .dots{display:flex;gap:3px;margin-top:3px}.pbx-smt .dots i{flex:1;max-width:12px;height:9px;border-radius:2px;background:rgb(var(--ink) / .16)}
.pbx-smt i.a{background:var(--pbx-g)!important}.pbx-smt i.d{background:var(--pbx-r)!important}
.pbx-smt .pbar{position:relative;height:6px;margin:6px 0 2px;border-radius:3px;background:rgb(var(--ink) / .08)}
.pbx-smt .pbar i{position:absolute;top:0;bottom:0}
.pbx-smt .pbar .fl{background:var(--pbx-vbg)}
.pbx-smt .pbar .ln{width:2px;top:-4px;bottom:-4px;margin-left:-1px;background:var(--fg2);border-radius:1px}
.pbx-smt .pbar .mu{width:11px;height:11px;top:-2.5px;margin-left:-5.5px;border-radius:50%;background:var(--pbx-v);box-shadow:0 0 0 3px var(--pbx-vbg)}
@media (max-width:1099px){
  .pbx-sum{display:flex;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none}
  .pbx-sum::-webkit-scrollbar{display:none}
  .pbx-smt{flex:0 0 172px;scroll-snap-align:start}
}
@media (prefers-reduced-motion:reduce){button.pbx-smt,button.pbx-smt:active{transition:none}}
@media (prefers-reduced-motion:reduce){.pbx-tabs .pbx-ul{transition:none}}
.pbx-hc{font-size:13px;font-weight:600}.pbx-two b,.pbx-odds b{font-size:16px;font-weight:700}
.pbx-opp{font-size:13px;font-weight:600;border-radius:999px;padding:3px 9px;background:var(--gl-fill);box-shadow:inset 0 0 0 1px var(--gl-ring)}.pbx-opp small{color:var(--fg3);font-weight:400;margin-left:3px}
.pbx-opp.h1{color:var(--pbx-g);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-g) 32%,transparent)}.pbx-opp.l1{color:var(--pbx-r);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--pbx-r) 32%,transparent)}
/* ── Player Props layout (adapted from Sales CRM by Kargul Studio, MIT). Its colours, shell and small parts are shared by every NBA page: ui/crm.css ── */
.pbk-side{display:none}
html[data-pbk=list] .pbk-side{display:flex;order:2;flex-direction:column;gap:1px;padding-top:14px;border-top:1px solid var(--border)}
.pbk-side h3{margin:0 0 6px;padding:0 10px;font:500 12px/1 var(--font-sans);color:var(--fg3)}
.pbk-side h3.pbk-new{margin:12px 0 6px}
.pbk-side button{display:flex;align-items:center;gap:8px;min-height:32px;padding:0 6px 0 10px;border:0;border-radius:8px;background:none;color:var(--fg2);font-size:12.5px;text-align:left;cursor:pointer}
.pbk-side button:hover{color:var(--fg);background:var(--k-hover)}
.pbk-side button.on{color:var(--fg);background:var(--raised);box-shadow:var(--k-lift)}
.pbk-side button i{width:8px;height:8px;border-radius:50%;flex:none}.pbk-side button span{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pbk-side em,.pbk-menu em{font:500 11px/1 var(--font-sans);font-variant-numeric:tabular-nums;padding:4px 7px;border-radius:99px;background:var(--tnb);border:1px solid var(--tnl);color:var(--tn)}
.pbk-side .pbk-press:active,.pbk-games .pbk-press:active{transform:scale(.975)}
/* tabs, games, toolbar */
.pbk-tabs{position:relative;display:flex;gap:18px;padding:0 16px;border-bottom:1px solid var(--border);overflow-x:auto;scrollbar-width:none;flex:none}.pbk-tabs::-webkit-scrollbar,.pbk-games::-webkit-scrollbar,.pbk-tool::-webkit-scrollbar{display:none}
.pbk-tabs button{height:36px;padding:0;border:0;background:none;font-size:12.5px;color:var(--fg3);white-space:nowrap;flex:none;cursor:pointer;transition:color .15s}.pbk-tabs button:hover,.pbk-tabs button.on{color:var(--fg)}.pbk-tabs button.on{font-weight:500}.pbk .pbk-tabs button:focus-visible{outline-offset:-2px}
.pbk-tabs .ul{position:absolute;bottom:0;height:2px;border-radius:2px;background:linear-gradient(90deg,var(--k-focus),var(--fg));transition:left var(--dur-rail,400ms) var(--ease-rail,cubic-bezier(.65,0,.35,1)),width var(--dur-rail,400ms) var(--ease-rail,cubic-bezier(.65,0,.35,1))}
.pbk-games{display:flex;gap:6px;padding:12px 16px 2px;overflow-x:auto;scrollbar-width:none;flex:none}
.pbk-games button{display:flex;align-items:center;gap:9px;height:42px;padding:0 12px;border:0;border-radius:10px;flex:none;background:none;box-shadow:inset 0 0 0 1px var(--border);color:var(--fg3);font-size:12px;text-align:left;cursor:pointer}
.pbk-games button:hover{background:var(--k-hover)}.pbk-games button.on{background:var(--raised);color:var(--fg2);box-shadow:var(--k-lift)}
.pbk-games b{font-weight:500;color:var(--fg);display:flex;align-items:center;gap:4px}.pbk-games img{width:16px;height:16px;object-fit:contain}.pbk-games small{font-size:11px;line-height:1.35;white-space:nowrap}
.pbk-games .day{display:flex;align-items:center;flex:none;padding:0 4px 0 8px;font-size:12px;color:var(--fg3)}
.pbk-tool{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding:12px 16px;flex:none}.pbk-tool > div{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.pbk-chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px 12px;flex:none}
.pbk-chips button{display:inline-flex;align-items:center;gap:7px;min-height:26px;padding:3px 10px;border-radius:99px;font-size:12px;border:1px solid var(--tbl);background:var(--tbb);color:var(--tb);cursor:pointer}.pbk-chips button.clr{background:none;border-color:transparent;color:var(--fg2)}
/* table */
.pbk-tw{border-top:1px solid var(--border);overflow-x:auto;container-type:inline-size;scrollbar-width:thin;scrollbar-color:color-mix(in srgb,var(--fg) 22%,transparent) transparent}
.pbk-tb{min-width:1660px}
.pbk-th,.pbk-tr{display:grid;grid-template-columns:40px 230px minmax(108px,1.1fr) minmax(66px,.6fr) minmax(114px,1fr) minmax(82px,.8fr) minmax(126px,1.1fr) minmax(98px,.9fr) minmax(88px,.8fr) minmax(74px,.7fr) minmax(62px,.6fr) minmax(58px,.6fr) minmax(92px,.8fr) minmax(74px,.7fr) repeat(6,minmax(56px,.5fr)) 12px;align-items:center}
.pbk-th{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--border);height:36px;font-size:12px;color:var(--fg3)}
.pbk-th > *{display:flex;align-items:center;gap:4px;height:35px;padding:0 8px;border:0;background:var(--bg);color:inherit;font:inherit;white-space:nowrap}.pbk-th button{cursor:pointer}.pbk-th button:hover,.pbk-th button.on{color:var(--fg)}.pbk-th button.v{color:var(--k-model)}.pbk .pbk-th button:focus-visible{outline-offset:-2px}
.pbk-th .r{justify-content:flex-end}.pbk-th .m{justify-content:center}.pbk-th i{font-style:normal;font-size:8px}
.pbk-row{border-bottom:1px solid var(--border);scroll-margin:36px 0 0}
.pbk-tr{height:54px;cursor:pointer;font-size:14px;line-height:1.15}.pbk-tr > *{padding:0 8px;min-width:0}.pbk-tr > .h{padding:0 4px}:is(.pbk-th,.pbk-tr) > :last-child{padding:0}
.pbk-tr .r{text-align:right}.pbk-tr .m{display:flex;justify-content:center}
.pbk .stk0{position:sticky;left:0;z-index:2}.pbk .stk1{position:sticky;left:40px;z-index:2}.pbk-th .stk0,.pbk-th .stk1{z-index:6}
.pbk-tr .stk0,.pbk-tr .stk1{height:54px;display:flex;align-items:center;background:var(--bg);border:0;color:var(--fg);transition:background-color .15s}.pbk-tr .stk0{padding:0}
.pbk-tr:hover,.pbk-tr:hover :is(.stk0,.stk1){background:color-mix(in srgb,var(--fg) 3%,var(--bg))}
.pbk-row.open > .pbk-tr,.pbk-row.open > .pbk-tr :is(.stk0,.stk1){background:var(--surface)}
.pbk .star{width:32px;height:40px;display:grid;place-items:center;margin-left:4px;padding:0;border:0;background:none;color:var(--fg3);cursor:pointer}.pbk .star svg{width:16px;height:16px;opacity:.6}.pbk .star:hover svg{opacity:1}.pbk .star[aria-pressed=true]{color:var(--k-gold)}.pbk .star[aria-pressed=true] svg{opacity:1}.pbk .star[aria-pressed=true] path{fill:currentColor}
.pbk .pl{gap:10px;width:100%;padding:0 4px 0 6px;text-align:left;cursor:pointer;font:inherit}.pbk .pl:focus-visible{outline-offset:-2px}
.pbk .nm{flex:1;min-width:0}.pbk .nm b{display:flex;align-items:center;gap:6px;font-weight:500;line-height:1.3}.pbk .nm b > span:first-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pbk .nm b .pbk-tag{flex:none}
.pbk .nm small{display:block;font-size:12px;color:var(--fg3);white-space:nowrap;margin-top:2px;overflow:hidden;text-overflow:ellipsis}.pbk .lk svg{width:10px;height:10px;margin-right:3px;vertical-align:-1px;color:var(--fg2)}
.pbk .cv{display:grid;flex:none}.pbk .cv svg{width:14px;color:var(--fg3);transition:transform .42s var(--ease-out,cubic-bezier(.22,1,.36,1))}.pbk .open .cv svg{transform:rotate(180deg);color:var(--fg)}
#pbx-root.pbk .pbk-row .pbx-face,#pbx-root.pbk .pbk-row .pbx-face .hs{width:36px;height:36px}#pbx-root.pbk .pbk-row .pbx-face .lo{width:18px;height:18px;right:-5px;bottom:-4px;background:var(--bg)}#pbx-root.pbk .pbk-row .pbx-face .lo img{width:13px;height:13px}
.pbk .pr{display:flex;align-items:center;gap:7px;white-space:nowrap}.pbk .sub{display:block;font-size:11.5px;color:var(--fg3);margin-top:3px;white-space:nowrap}.pbk .sub.good{color:var(--up)}.pbk .sub.bad{color:var(--down)}
.pbk .od{display:flex;align-items:center;gap:7px;white-space:nowrap}.pbk .od small{font-size:11.5px;color:var(--fg3)}.pbk .od .pbx-bk{min-width:27px;height:20px;font-size:10px;padding:0 4px}
.pbk .fr{display:flex;align-items:center;justify-content:flex-end;gap:9px}.pbk .fr i{width:68px;height:10px;border-radius:1px;background:linear-gradient(90deg,var(--k-model) var(--p),var(--k-track) 0);-webkit-mask:repeating-linear-gradient(90deg,#000 0 2.5px,transparent 2.5px 4px);mask:repeating-linear-gradient(90deg,#000 0 2.5px,transparent 2.5px 4px)}
.pbk .ed{display:flex;align-items:center;justify-content:flex-end;gap:7px}.pbk .ed b{font-weight:400}
.pbk .sp{display:flex;align-items:flex-end;gap:2px;height:20px;justify-content:center}.pbk .sp i{width:5px;border-radius:1px;background:var(--k-track)}.pbk .sp i.h{background:var(--k-hit)}
.pbk .pp{display:inline-flex;gap:2px}.pbk .pp i{width:8px;height:12px;border-radius:2px;background:var(--k-track)}.pbk .pp.strong .f{background:var(--k-hit)}.pbk .pp.lean .f{background:#4f94ea}.pbk .pp.split .f{background:var(--fg3)}.pbk .pp.against .f{background:var(--down)}
.pbk .hc{display:inline-grid;place-items:center;min-width:46px;height:25px;border-radius:6px;font-size:13px;color:var(--fg2);background:color-mix(in srgb,var(--fg) 5%,transparent)}
.pbk .hc:is(.h1,.h2,.h3){color:var(--tg)}.pbk .hc.h1{background:color-mix(in srgb,var(--k-hit) 14%,transparent)}.pbk .hc.h2{background:color-mix(in srgb,var(--k-hit) 25%,transparent)}.pbk .hc.h3{background:color-mix(in srgb,var(--k-hit) 38%,transparent)}
.pbk .hc:is(.l1,.l2,.l3){color:var(--tr)}.pbk .hc.l1{background:color-mix(in srgb,var(--down) 11%,transparent)}.pbk .hc.l2{background:color-mix(in srgb,var(--down) 19%,transparent)}.pbk .hc.l3{background:color-mix(in srgb,var(--down) 29%,transparent)}.pbk .hc.na{color:var(--fg3);background:none}
.pbk-crd{display:none}
[data-density=compact] :is(.pbk-tr,.pbk-tr .stk0,.pbk-tr .stk1){height:46px}
.pbk-more,.pbk-none{position:sticky;left:0;width:var(--tw,100cqw);text-align:center}.pbk-more{padding:16px}.pbk-none{padding:56px 16px;color:var(--fg2);line-height:1.5}.pbk-none .pbk-btn{margin-top:14px}
.pbk-ft{display:grid;grid-template-columns:repeat(5,1fr);border-top:1px solid var(--border);font-size:12.5px;flex:none}.pbk-ft div{padding:11px 14px;border-right:1px solid var(--border);color:var(--fg3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pbk-ft div:last-child{border:0}.pbk-ft b{font-weight:500;color:var(--fg);margin-right:7px}
/* the dropdown: same markup and styles as before, held to the visible width while the table scrolls sideways */
html[data-pbk]:not([data-palette],[data-contrast],[data-shade]) #pbx-root.pbk .pbx-xp{--surface:#252525;--surface2:#2a2a2a;--fg:#e2e2e2;--fg2:#a6a6a6;--fg3:#929292}
#pbx-root.pbk .pbx-xp{position:sticky;left:0;width:var(--tw,100cqw);line-height:1.5}
html[data-pbk][data-theme=light]:not([data-palette],[data-contrast],[data-shade]) #pbx-root.pbk .pbx-xp{--surface:#fff;--surface2:#f1f1f3;--fg:#1d1e22;--fg2:#5a5d66;--fg3:#686c75}
html[data-pbk=list] #v-props{padding:0;gap:0}html[data-pbk=list] #pbanner:not([hidden]){margin:0 16px 12px}
@media (min-width:821px) and (min-height:560px){
html[data-pbk=list] .inset{height:100vh;height:100dvh;overflow:hidden}
html[data-pbk=list] #v-props:not([hidden]),html[data-pbk=list] #pv-full:not([hidden]),html[data-pbk=list] #pbx-root:not([hidden]){display:flex;flex-direction:column;flex:1;min-height:0;gap:0;margin:0}
html[data-pbk=list] .pbk-tw{flex:1;min-height:0;overflow:auto}
}
/* menus and the filter sheet */
.pbk-menu{position:fixed;z-index:60;min-width:200px;max-width:min(380px,calc(100vw - 24px));max-height:min(62vh,560px);overflow:auto;padding:5px;border-radius:12px;background:var(--k-pop);color:var(--fg);box-shadow:var(--k-popsh);transform-origin:top left;animation:pbkpop .18s var(--ease-out,cubic-bezier(.22,1,.36,1))}.pbk-menu[hidden]{display:none}
@keyframes pbkpop{from{opacity:0;transform:scale(.96) translateY(-4px)}}
.pbk-menu button{display:flex;width:100%;align-items:center;gap:12px;min-height:34px;padding:7px 9px;border:0;border-radius:8px;background:none;color:inherit;font-size:13px;line-height:1.35;text-align:left;cursor:pointer}.pbk-menu button > span{flex:1}.pbk-menu button:hover,.pbk-menu button:focus-visible{background:var(--k-hover);outline:0}.pbk-menu button:focus-visible{box-shadow:inset 0 0 0 2px var(--k-focus)}
.pbk-menu svg{width:14px;flex:none;visibility:hidden}.pbk-menu [aria-checked=true] svg{visibility:visible}.pbk-menu small{display:block;font-size:12px;color:var(--fg2);margin-top:2px}
.pbk-sheet{margin:0 0 0 auto;padding:0;width:min(480px,100vw);height:100vh;height:100dvh;max-height:none;max-width:none;border:0;border-left:1px solid var(--k-line);background:var(--bg);color:var(--fg)}.pbk-sheet[open]{display:flex;flex-direction:column;animation:pbksh .4s var(--ease-sheet,cubic-bezier(.32,.72,0,1))}.pbk-sheet::backdrop{background:rgb(0 0 0 / .5)}
@keyframes pbksh{from{transform:translateX(100%)}}
.pbk-sheet .shh,.pbk-sheet .shf{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:14px 20px}.pbk-sheet .shh{padding-top:calc(14px + env(safe-area-inset-top,0px));border-bottom:1px solid var(--k-line)}.pbk-sheet h2{margin:0;font:500 16px/1.2 var(--font-sans)}
.pbk-sheet .shb{flex:1;overflow:auto;overscroll-behavior:contain}.pbk-sheet .shf{padding-bottom:calc(14px + env(safe-area-inset-bottom,0px));border-top:1px solid var(--k-line);font-size:13px;color:var(--fg2)}.pbk-sheet .shf > div{display:flex;gap:8px}
.pbk-sheet .fs{padding:16px 20px;border-bottom:1px solid var(--border)}.pbk-sheet .fs h3{margin:0 0 10px;font:500 13px/1.3 var(--font-sans);color:var(--fg2)}.pbk-sheet .fs > div{display:flex;flex-wrap:wrap;gap:6px;align-items:center;color:var(--fg3)}
.pbk-sheet .pbx-fopt{height:32px;padding:0 12px;border:0;border-radius:99px;background:none;font:400 13px/1 var(--font-sans);color:var(--fg2);box-shadow:inset 0 0 0 1px var(--k-line);cursor:pointer}.pbk-sheet .pbx-fopt:hover{background:var(--k-hover);color:var(--fg)}.pbk-sheet .pbx-fopt.on{color:var(--tb);background:var(--tbb);box-shadow:inset 0 0 0 1px var(--tbl)}
.pbk-sheet input{width:92px;height:34px;border-radius:8px;border:1px solid var(--k-line);background:var(--surface);color:var(--fg);padding:0 10px;font:400 13px var(--font-sans)}
@media (max-width:820px){
html[data-pbk=list] #pbx-root{margin:0}
.pbk-tb{min-width:0}.pbk-th,.pbk-tr,.pbk-ft{display:none}.pbk-tw{overflow:visible}
.pbk-tabs{position:sticky;top:0;z-index:9;background:var(--bg);padding:0 16px}.pbk-tabs button{height:44px;font-size:14px}
.pbk-games{padding-top:10px}.pbk-games button{height:46px}
.pbk-tool{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;justify-content:flex-start;padding:10px 16px}.pbk-tool > div{flex-wrap:nowrap;flex:none}.pbk-tool > div:last-child{order:-1}.pbk .pbk-btn,.pbk-sheet .pbk-btn{height:44px;padding:0 14px}.pbk .pbk-btn.fm{padding:0}.pbk-sheet .pbk-btn.ic{width:44px;padding:0}.pbk-find kbd{display:none}.pbk-find input,.pbk-sheet input{font-size:16px}
.pbk-chips button{min-height:36px}.pbk-sheet .pbx-fopt{height:44px;padding:0 15px}.pbk-sheet input{height:44px}.pbk-menu button{min-height:44px}
.pbk-crd{display:block;width:100%;text-align:left;padding:13px 16px;border:0;background:none;color:var(--fg);font:400 14px/1.25 var(--font-sans);cursor:pointer}.pbk-row.open .pbk-crd{background:var(--surface)}.pbk .pbk-crd:focus-visible{outline-offset:-2px}
.pbk-crd .c1,.pbk-crd .c2{display:flex;align-items:center;gap:11px}.pbk-crd .c1 .nm b{font-size:16px}.pbk-crd .c1 .ed b{font-size:18px;font-weight:500}.pbk-crd .ws{color:var(--k-gold)}
.pbk-crd .c2{justify-content:space-between;margin-top:11px}.pbk-crd .c2 .pr{font-size:15px}.pbk-crd .c2 .pr b{font-weight:500}
.pbk-crd .c3{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin-top:12px}.pbk-crd .c3 > span{display:flex;flex-direction:column;gap:5px;align-items:flex-start;font-variant-numeric:tabular-nums}.pbk-crd .c3 small,.pbk-crd .c4 small{font-size:11.5px;color:var(--fg3)}
.pbk-crd .c4{display:grid;grid-template-columns:repeat(6,1fr);gap:4px;margin-top:11px}.pbk-crd .c4 > span{display:flex;flex-direction:column;align-items:center;gap:4px}.pbk .pbk-crd .hc{min-width:0;width:100%}
/* the dropdown on a phone */
.pbx-xp .xp-hint{display:none}.pbx-xp .xp-in{padding:10px 12px 14px}.pbx-xp .xp-bar{flex-wrap:wrap}.pbx-xp .xp-acts{margin-left:auto}.pbx-xp .xp-acts button{height:44px}.pbx-xp .xp-hr{padding:10px 10px 6px}
.pbx-xp .xp-ch .plot{margin:0 28px 0 52px;gap:4px}.pbx-xp .xp-ch .ln em{right:-30px;width:28px}.pbx-xp .xp-ch .ln.mu em{left:-54px;width:50px;font-size:10px}.pbx-xp .xp-ch.many .plot{gap:2px}.pbx-xp .xp-ch.many .c small{display:none}
}
@media (prefers-reduced-motion:reduce){.pbk-press,.pbk-press:active,.pbk-tabs .ul,.pbk .cv svg,.pbk-btn.fm svg{transition:none;transform:none}.pbk .open .cv svg{transform:rotate(180deg)}.pbk-menu,.pbk-sheet[open]{animation:none}}`;
    document.head.appendChild(st);
  }

  let wired = false;
  return {
    shell,
    render(B){ if (!wired){ wire(); wired = true; } render(B); },
    setGame(gid){ S.game = gid ? String(gid) : 'all'; S.limit = 60; },
    getGame(){ return S.game; },
    trackCard,
    gradeCard,
    presetCard,
    _t: {S, FDEF, PKEYS, MPRESETS, NPRESETS, ALL_PRESETS, useOf, sideMkt, presetOn, fActive, fClear, paceAligned, astAligned, trGet, rowSig, rowGrade, filtered, priceOnly, sumStrip},   // test hook (tests/props_board.test.mjs)
    gradePlays(){ const el = $('tpgr'); if (el) gplDraw(el); const pr = $('tppr'); if (pr && pr.querySelector('.ppl')) pplDraw(pr); },   // a board refresh can bring a new lock
    _list: {S, FDEF, ALL_PRESETS, presetOn, presetCounts, chips, apply, filterPanel, rowHtml},      // test hook (tests/nba_props_table.test.mjs)
  };
})();
