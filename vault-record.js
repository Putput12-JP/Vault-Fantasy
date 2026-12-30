/* Vault Fantasy — Unified Public Betting Record & Ledger Engine
   Single source of truth for record.html AND index.html (#bt-v-record).
   Canonical scoring rules:
   - Anchored grades apply from Week 3+ (Weeks 1-2 predate anchor weights and keep unanchored grade).
   - When market-anchoring flips a prop's side (anchor_side !== side), beat_close is cleared to null
     so opposite-side CLV never corrupts the Beat-the-Close metric.
   - Always reports BOTH Total Units (cumulative) and ROI % (per unit risked), never per-bet average as "u".
   - Unpriced rows count in W-L / Win % and are excluded from price-based Units/ROI (flat -110 mode includes all).
*/
(function (root) {
  'use strict';

  const MK = {
    pass_yd: 'Pass Yds', pass_td: 'Pass TD', pass_cmp: 'Completions', pass_att: 'Pass Att',
    pass_int: 'Pass INT', pass_rush_yd: 'Pass + Rush Yds', long_pass: 'Longest Comp',
    rush_yd: 'Rush Yds', rush_td: 'Rush TD', rush_att: 'Rush Att', long_rush: 'Longest Rush',
    rec: 'Receptions', rec_yd: 'Rec Yds', rec_td: 'Rec TD', rush_rec_yd: 'Rush + Rec Yds',
    long_rec: 'Longest Rec', anytime_td: 'Anytime TD', rush_rec_td: 'Rush + Rec TD'
  };
  const GL = { spread: 'Spread', total: 'Total', ml: 'Moneyline' };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }
  function payOf(a) {
    const n = Number(a);
    if (!Number.isFinite(n) || n === 0) return null;
    return n > 0 ? n / 100 : 100 / (-n);
  }
  function fmtAm(a) { return a == null ? '–' : (a > 0 ? '+' : '') + a; }
  function fmtPct(v, dp) { return v == null || !Number.isFinite(v) ? '–' : (v * 100).toFixed(dp == null ? 1 : dp) + '%'; }
  function fmtU(v) {
    if (v == null || !Number.isFinite(v)) return '–';
    const c = Math.abs(v) < 0.05 ? 0 : v;
    return (c > 0 ? '+' : c < 0 ? '−' : '') + Math.abs(c).toFixed(1) + 'u';
  }
  function fmtRoi(v) {
    if (v == null || !Number.isFinite(v)) return '–';
    const p = v * 100;
    const c = Math.abs(p) < 0.05 ? 0 : p;
    return (c > 0 ? '+' : c < 0 ? '−' : '') + Math.abs(c).toFixed(1) + '%';
  }
  function tone(v, mid) {
    if (v == null || !Number.isFinite(v)) return '';
    const d = v - (mid || 0);
    return d > 1e-4 ? 'good' : d < -1e-4 ? 'bad' : '';
  }

  // Canonical prop normalization (matches settle_bets.py + record.html)
  function normalizeProps(rawProps, gradeMode) {
    const mode = gradeMode || 'anchor';
    const out = [];
    (rawProps || []).forEach(p => {
      const hasRes = p.won_close != null || p.push;
      if (!hasRes) return;
      const q = {
        week: p.week, season: p.season, name: p.name, team: p.team, pos: p.pos, opp: p.opp,
        market: p.market, line: p.line_close != null ? p.line_close : p.line_open,
        proj: p.proj, actual: p.actual, push: !!p.push,
        side: p.side, won: p.push ? null : (p.won_close ? 1 : 0),
        beat: p.beat_close == null ? null : (p.beat_close ? 1 : 0),
        grade: p.grade,
        open_over: p.open_over, open_under: p.open_under,
        close_over: p.close_over, close_under: p.close_under,
        p_model: p.p_model, p_market: p.p_market
      };
      if (mode === 'anchor') {
        if (p.week >= 3) {
          if (p.grade_anchor != null && p.anchor_side && p.won_anchor != null && !p.push) {
            q.grade = p.grade_anchor;
            q.side = p.anchor_side;
            q.won = p.won_anchor ? 1 : 0;
            q.p_model = p.p_anchor != null ? p.p_anchor : p.p_model;
            if (p.anchor_side !== p.side) q.beat = null; // never keep opposite-side CLV
          } else {
            q.grade = null;
          }
        }
      } else if (mode === 'flat') {
        q.grade = p.grade_flat != null ? p.grade_flat : p.grade;
      }
      out.push(q);
    });
    return out;
  }

  function sidePrice(p, pxMode) {
    if (pxMode === 'flat') return -110;
    if (pxMode === 'posted') return p.posted_price != null ? p.posted_price : null;
    if (pxMode === 'open') return p.side === 'over' ? p.open_over : p.side === 'under' ? p.open_under : p.price_open;
    return p.side === 'over' ? p.close_over : p.side === 'under' ? p.close_under : p.price_close;
  }

  function agg(rows, pxMode) {
    const mode = pxMode || 'close';
    let n = 0, w = 0, push = 0, pn = 0, units = 0, cn = 0, cb = 0;
    (rows || []).forEach(p => {
      if (p.push) { push++; return; }
      if (p.won == null) return;
      n++;
      if (p.won === 1) w++;
      const px = sidePrice(p, mode);
      const pay = payOf(px);
      if (pay != null) {
        pn++;
        units += p.won === 1 ? pay : -1;
      }
      if (p.beat != null) { cn++; if (p.beat === 1) cb++; }
    });
    return {
      n, w, l: n - w, push,
      wr: n ? w / n : null,
      pn, units: pn ? units : null,
      roi: pn ? units / pn : null,
      cn, clv: cn ? cb / cn : null
    };
  }

  function normalizeGames(rawGames) {
    return (rawGames || []).filter(g => g.market && g.market !== 'final' && (g.won_close != null || g.push)).map(g => {
      let px = -110;
      if (g.market === 'ml') {
        if (g.price_close != null) px = g.price_close;
        else if (g.price_open != null) px = g.price_open;
        else if (g.side === 'home' && g.ml_close != null) px = g.ml_close;
        else if (g.p_market > 0 && g.p_market < 1) {
          px = g.p_market >= 0.5 ? -Math.round(100 * g.p_market / (1 - g.p_market)) : Math.round(100 * (1 - g.p_market) / g.p_market);
        } else px = null;
      }
      return {
        week: g.week, away: g.away, home: g.home, market: g.market, side: g.side,
        push: !!g.push, won: g.push ? null : (g.won_close ? 1 : 0),
        beat: g.beat_close == null ? null : (g.beat_close ? 1 : 0),
        price_close: px, price_open: px, close_over: px, close_under: px, open_over: px, open_under: px
      };
    });
  }

  function normalizeBestBets(picks) {
    return (picks || []).filter(x => x.result === 'W' || x.result === 'L' || x.result === 'P').map(x => ({
      week: x.week, name: x.name, team: x.team, pos: x.pos, opp: x.opp,
      market: x.market, side: x.side, line: x.line, actual: x.actual,
      grade: x.grade, book: x.book,
      push: x.result === 'P', won: x.result === 'P' ? null : (x.result === 'W' ? 1 : 0),
      beat: x.beat_close == null ? null : (x.beat_close ? 1 : 0),
      posted_price: x.price,
      close_over: x.side === 'over' ? x.price_close : null,
      close_under: x.side === 'under' ? x.price_close : null,
      open_over: x.side === 'over' ? x.price : null,
      open_under: x.side === 'under' ? x.price : null
    }));
  }

  function injectStyles() {
    if (document.getElementById('vr-styles')) return;
    const s = document.createElement('style');
    s.id = 'vr-styles';
    s.textContent = `
.vr-root{--vr-s1:var(--s1,#13161e);--vr-s2:var(--s2,#1a1e29);--vr-s3:var(--s3,#232837);--vr-b:var(--border,rgba(255,255,255,.08));--vr-b2:var(--border2,rgba(255,255,255,.14));--vr-t:var(--text,#f4f5f8);--vr-t2:var(--text2,#b8c0d0);--vr-m:var(--muted,#8590a6);--vr-acc:var(--accent2,#8fb4e0);--vr-pri:var(--primary,#8fb4e0);--vr-onpri:var(--on-primary,#0b0f17);--vr-g:var(--value,var(--rb,#22c55e));--vr-r:var(--red2,var(--red,#ef4444));--vr-gold:var(--gold,#eab308);--vr-mono:var(--font-mono,ui-monospace,monospace);--vr-sans:var(--font-sans,system-ui,sans-serif);color:var(--vr-t);font-family:var(--vr-sans)}
.vr-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:14px;margin-bottom:14px}
.vr-kick{font:700 10.5px var(--vr-mono);letter-spacing:.14em;text-transform:uppercase;color:var(--vr-acc)}
.vr-h1{font-size:32px;font-weight:900;letter-spacing:-.03em;line-height:1.08;margin:6px 0 6px}
.vr-lede{font-size:13.5px;color:var(--vr-t2);max-width:740px;line-height:1.5;margin:0}
.vr-upd{font:600 11.5px var(--vr-mono);color:var(--vr-m);margin-top:8px}
.vr-ctl{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:10px 14px;border-radius:var(--radius-lg,16px);background:var(--vr-s1);border:1px solid var(--vr-b2);margin:14px 0}
.vr-seg{display:inline-flex;gap:3px;padding:3px;border-radius:var(--radius-md,10px);background:var(--vr-s2);border:1px solid var(--vr-b)}
.vr-seg button{appearance:none;border:0;background:transparent;color:var(--vr-t2);font:700 12px var(--vr-sans);padding:6px 11px;border-radius:7px;cursor:pointer;white-space:nowrap}
.vr-seg button.on{background:var(--vr-pri);color:var(--vr-onpri)}
.vr-sel,.vr-search{font:600 12.5px var(--vr-sans);color:var(--vr-t)!important;background:var(--vr-s2)!important;border:1px solid var(--vr-b2)!important;border-radius:var(--radius-md,10px)!important;padding:7px 11px;outline:none}
.vr-sel{-webkit-appearance:none;appearance:none;padding-right:28px;cursor:pointer;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'><path d='M2.5 4.5l3.5 3.5 3.5-3.5' fill='none' stroke='%238a93a8' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/></svg>")!important;background-repeat:no-repeat!important;background-position:right 10px center!important;background-size:11px!important}
.vr-sel option{background:var(--vr-s1);color:var(--vr-t)}
.vr-search{min-width:165px;flex:1 1 180px}
.vr-search::placeholder{color:var(--vr-m)}
.vr-search:focus{border-color:var(--vr-acc)!important;box-shadow:0 0 0 3px color-mix(in srgb,var(--vr-acc) 16%,transparent)!important}
.vr-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:14px 0}
.vr-kpi{background:var(--vr-s1);border:1px solid var(--vr-b2);border-radius:var(--radius-lg,16px);padding:14px 16px}
.vr-kpi .k{font:700 10px var(--vr-mono);letter-spacing:.11em;text-transform:uppercase;color:var(--vr-m)}
.vr-kpi .v{font:800 26px var(--vr-mono);font-variant-numeric:tabular-nums;margin-top:4px;line-height:1.1}
.vr-kpi .t{font-size:12px;color:var(--vr-m);margin-top:4px;font-variant-numeric:tabular-nums}
.vr-good{color:var(--vr-g)} .vr-bad{color:var(--vr-r)} .vr-gold{color:var(--vr-gold)}
.vr-callout{padding:12px 15px;border-radius:var(--radius-md,10px);border:1px solid color-mix(in srgb,var(--vr-gold) 35%,transparent);background:color-mix(in srgb,var(--vr-gold) 8%,var(--vr-s1));font-size:12.5px;color:var(--vr-t2);line-height:1.5;margin:12px 0}
.vr-callout b{color:var(--vr-t)}
.vr-sec{margin-top:22px}
.vr-sechd{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:8px}
.vr-sec h2{font-size:18px;font-weight:800;margin:0;letter-spacing:-.01em}
.vr-sub{font-size:12.5px;color:var(--vr-m);margin:2px 0 10px;max-width:780px}
.vr-card{background:var(--vr-s1);border:1px solid var(--vr-b2);border-radius:var(--radius-lg,16px);overflow:hidden}
.vr-pad{padding:16px}
.vr-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch}
.vr-two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.vr-tbl{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
.vr-tbl th,.vr-tbl td{padding:10px 13px;text-align:right;white-space:nowrap}
.vr-tbl th:first-child,.vr-tbl td:first-child{text-align:left}
.vr-tbl thead th{font:700 10px var(--vr-mono);letter-spacing:.1em;text-transform:uppercase;color:var(--vr-m);border-bottom:1px solid var(--vr-b2);background:var(--vr-s2)}
.vr-tbl tbody tr+tr td{border-top:1px solid var(--vr-b)}
.vr-tbl td.n{font-family:var(--vr-mono);font-weight:600}
.vr-g{display:inline-grid;place-items:center;width:24px;height:24px;border-radius:6px;font:800 12px var(--vr-mono);background:var(--vr-s3);color:var(--vr-t)}
.vr-g.a{background:color-mix(in srgb,var(--vr-g) 22%,transparent);color:var(--vr-g)}
.vr-g.b{background:color-mix(in srgb,var(--vr-acc) 20%,transparent);color:var(--vr-acc)}
.vr-g.f{background:color-mix(in srgb,var(--vr-r) 18%,transparent);color:var(--vr-r)}
.vr-chart svg{display:block;width:100%;height:auto}
.vr-res{font:700 11px var(--vr-mono);padding:3px 8px;border-radius:999px}
.vr-res.w{background:color-mix(in srgb,var(--vr-g) 18%,transparent);color:var(--vr-g)}
.vr-res.l{background:color-mix(in srgb,var(--vr-r) 16%,transparent);color:var(--vr-r)}
.vr-pg{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-top:1px solid var(--vr-b);font:600 12px var(--vr-mono);color:var(--vr-m)}
.vr-pg button{appearance:none;background:var(--vr-s2);border:1px solid var(--vr-b2);color:var(--vr-t);font:700 12px var(--vr-sans);padding:5px 11px;border-radius:8px;cursor:pointer}
.vr-pg button:disabled{opacity:.4;cursor:not-allowed}
.vr-empty{padding:24px;text-align:center;color:var(--vr-m);font-size:13px}
@media(max-width:900px){.vr-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.vr-two{grid-template-columns:1fr}}
@media(max-width:600px){.vr-h1{font-size:25px}.vr-tbl th,.vr-tbl td{padding:8px 9px;font-size:12px}}
`;
    document.head.appendChild(s);
  }

  function equitySvg(weekRows) {
    if (!weekRows.length) return '<div class="vr-empty">No weekly data on current filters.</div>';
    const W = 720, H = 200, pL = 48, pR = 16, pT = 18, pB = 28;
    let cum = 0;
    const pts = weekRows.map(r => { cum += (r.u || 0); return { wk: r.wk, u: r.u || 0, cum }; });
    const vals = [0, ...pts.map(p => p.cum), ...pts.map(p => p.u)];
    const lo = Math.min(...vals), hi = Math.max(...vals);
    const pad = Math.max(1, (hi - lo) * 0.14);
    const yMin = lo - pad, yMax = hi + pad;
    const X = i => pL + (pts.length === 1 ? (W - pL - pR) / 2 : i / (pts.length - 1) * (W - pL - pR));
    const Y = v => pT + (1 - (v - yMin) / (yMax - yMin)) * (H - pT - pB);
    const y0 = Y(0);
    const bw = Math.max(8, Math.min(24, (W - pL - pR) / Math.max(pts.length, 4) * 0.45));
    let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Weekly and cumulative units chart">`;
    svg += `<line x1="${pL}" y1="${y0.toFixed(1)}" x2="${W - pR}" y2="${y0.toFixed(1)}" stroke="var(--vr-b2)" stroke-dasharray="3 3"/>`;
    svg += `<text x="${pL - 6}" y="${(y0 + 3).toFixed(1)}" text-anchor="end" fill="var(--vr-m)" font-family="var(--vr-mono)" font-size="10">0u</text>`;
    svg += `<text x="${pL - 6}" y="${pT + 6}" text-anchor="end" fill="var(--vr-m)" font-family="var(--vr-mono)" font-size="10">${yMax >= 0 ? '+' : ''}${yMax.toFixed(0)}u</text>`;
    svg += `<text x="${pL - 6}" y="${H - pB}" text-anchor="end" fill="var(--vr-m)" font-family="var(--vr-mono)" font-size="10">${yMin.toFixed(0)}u</text>`;
    // Weekly bars
    pts.forEach((p, i) => {
      const cx = X(i), yv = Y(p.u), top = Math.min(y0, yv), h = Math.max(1.5, Math.abs(yv - y0));
      const fill = p.u >= 0 ? 'color-mix(in srgb,var(--vr-g) 45%,transparent)' : 'color-mix(in srgb,var(--vr-r) 45%,transparent)';
      svg += `<rect x="${(cx - bw / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${fill}"><title>Wk ${p.wk}: ${fmtU(p.u)} (Cum ${fmtU(p.cum)})</title></rect>`;
      svg += `<text x="${cx.toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="var(--vr-m)" font-family="var(--vr-mono)" font-size="10">W${p.wk}</text>`;
    });
    // Cumulative equity line
    const d = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${X(i).toFixed(1)},${Y(p.cum).toFixed(1)}`).join(' ');
    const lc = cum >= 0 ? 'var(--vr-g)' : 'var(--vr-r)';
    svg += `<path d="${d}" fill="none" stroke="${lc}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>`;
    pts.forEach((p, i) => {
      svg += `<circle cx="${X(i).toFixed(1)}" cy="${Y(p.cum).toFixed(1)}" r="3.2" fill="${lc}"><title>Through Wk ${p.wk}: ${fmtU(p.cum)}</title></circle>`;
    });
    svg += '</svg>';
    return svg;
  }

  function mount(hostOrSel, opts) {
    injectStyles();
    const host = typeof hostOrSel === 'string' ? document.querySelector(hostOrSel) : hostOrSel;
    if (!host) return null;
    const base = (opts && opts.dataBase) || 'data';

    const state = {
      scope: 'ab',      // 'ab' | 'all' | 'shadow' | 'card'
      px: 'close',      // 'close' | 'open' | 'flat' | 'posted'
      gm: 'anchor',     // 'anchor' | 'px' | 'flat'
      week: 'all',
      mkt: 'all',
      side: 'all',
      q: '',
      page: 0
    };
    let L = null, S = null, BB = null;

    host.innerHTML = '<div class="vr-root"><div class="vr-empty">Loading verified betting ledger…</div></div>';

    Promise.all([
      fetch(base + '/bet_results.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null),
      fetch(base + '/edge_scoreboard.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).catch(() => null),
      fetch(base + '/best_bets_record.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).catch(() => null)
    ]).then(([ledger, score, bb]) => {
      if (!ledger || !ledger.props) throw new Error('ledger unavailable');
      L = ledger; S = score; BB = bb;
      draw();
    }).catch(() => {
      host.innerHTML = '<div class="vr-root"><div class="vr-empty">Could not load the betting ledger right now.</div></div>';
    });

    function draw() {
      const isBB = state.scope === 'shadow' || state.scope === 'card';
      const pxMode = isBB ? (state.px === 'open' ? 'posted' : state.px) : (state.px === 'posted' ? 'close' : state.px);
      let raw;
      if (state.scope === 'shadow') raw = normalizeBestBets(BB && BB.shadow_picks);
      else if (state.scope === 'card') raw = normalizeBestBets(BB && BB.picks);
      else raw = normalizeProps(L.props, state.gm);

      const allWeeks = [...new Set(raw.map(p => p.week).filter(w => w != null))].sort((a, b) => a - b);
      const allMkts = [...new Set(raw.map(p => p.market).filter(Boolean))].sort((a, b) => (MK[a] || a).localeCompare(MK[b] || b));
      const q = state.q.trim().toLowerCase();

      const pass = (p, skip) =>
        (skip === 'scope' || state.scope !== 'ab' || p.grade === 'A' || p.grade === 'B') &&
        (skip === 'week' || state.week === 'all' || String(p.week) === String(state.week)) &&
        (skip === 'mkt' || state.mkt === 'all' || p.market === state.mkt) &&
        (skip === 'side' || state.side === 'all' || p.side === state.side) &&
        (!q || (p.name || '').toLowerCase().includes(q) || (p.team || '').toLowerCase().includes(q));

      const filtered = raw.filter(p => pass(p));
      const allScope = raw.filter(p => pass(p, 'scope'));
      const kpi = agg(filtered, pxMode);
      const gen = L.generated ? new Date(L.generated).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '';

      // Weekly series for chart & table
      const wkRows = allWeeks.map(wk => {
        const a = agg(raw.filter(p => p.week === wk && pass(p, 'week')), pxMode);
        return { wk, a, u: a.units || 0 };
      }).filter(r => r.a.n > 0);

      // Grade ladder (from allScope so A-F always show when viewing A+B or All)
      const gradeRows = ['A', 'B', 'C', 'D', 'F'].map(g => {
        const a = agg(allScope.filter(p => p.grade === g), pxMode);
        return { g, a };
      }).filter(r => r.a.n > 0);

      // Game lines
      const games = normalizeGames(L.games);
      const gameRows = ['spread', 'total', 'ml'].map(m => ({ m, a: agg(games.filter(g => g.market === m), 'close') })).filter(r => r.a.n > 0);

      // Market table
      const mktRows = allMkts.map(m => ({ m, a: agg(raw.filter(p => p.market === m && pass(p, 'mkt')), pxMode) }))
        .filter(r => r.a.n > 0).sort((x, y) => y.a.n - x.a.n);

      // Model vs Market log-loss (edge_scoreboard.json)
      const llRows = S && S.markets ? Object.keys(S.markets).map(k => ({ k, m: S.markets[k] }))
        .filter(x => x.m.model_logloss != null && x.m.market_logloss != null && x.m.n >= 30)
        .sort((a, b) => b.m.n - a.m.n) : [];

      // Recent settled picks (paginated)
      const settledList = filtered.filter(p => !p.push && p.won != null)
        .sort((a, b) => (b.week - a.week) || String(a.grade || 'Z').localeCompare(String(b.grade || 'Z')) || String(a.name || '').localeCompare(String(b.name || '')));
      const perPage = 25, maxPage = Math.max(0, Math.ceil(settledList.length / perPage) - 1);
      if (state.page > maxPage) state.page = 0;
      const slice = settledList.slice(state.page * perPage, (state.page + 1) * perPage);

      const pxLbl = pxMode === 'posted' ? 'posted price' : pxMode === 'open' ? 'opening price' : pxMode === 'flat' ? 'flat −110' : 'closing price';
      const scopeLbl = { ab: 'A + B grades', all: 'All graded props', shadow: 'Best Bets (all pre-game)', card: 'Best Bets (locked card)' }[state.scope];
      const tbl = (head, body) => '<table class="vr-tbl"><thead><tr>' + head.map(h => '<th>' + h + '</th>').join('') + '</tr></thead><tbody>' + body + '</tbody></table>';

      host.innerHTML = `<div class="vr-root">
  <div class="vr-head">
    <div>
      <div class="vr-kick">Verified Betting Ledger · NFL ${esc(L.season || '2026')}</div>
      <h1 class="vr-h1">Public Track Record</h1>
      <p class="vr-lede">Every graded prop and game call settles automatically against official box scores. Total Units and ROI% are always shown separately — nothing removed, no retroactive edits.</p>
      <div class="vr-upd">Updated ${esc(gen)} · ${L.props.filter(p => p.won_close != null && !p.push).length.toLocaleString()} settled props · ${games.filter(g => !g.push).length} settled game calls</div>
    </div>
  </div>

  <div class="vr-ctl">
    <div class="vr-seg" data-vrgrp="scope">
      <button type="button" data-v="ab" class="${state.scope === 'ab' ? 'on' : ''}">A + B Grades</button>
      <button type="button" data-v="all" class="${state.scope === 'all' ? 'on' : ''}">All Props</button>
      <button type="button" data-v="shadow" class="${state.scope === 'shadow' ? 'on' : ''}">Best Bets (All)</button>
      <button type="button" data-v="card" class="${state.scope === 'card' ? 'on' : ''}">Locked Card</button>
    </div>
    <div class="vr-seg" data-vrgrp="px">
      ${isBB ? `<button type="button" data-v="posted" class="${pxMode === 'posted' ? 'on' : ''}">Posted px</button>` : `<button type="button" data-v="open" class="${pxMode === 'open' ? 'on' : ''}">Open px</button>`}
      <button type="button" data-v="close" class="${pxMode === 'close' ? 'on' : ''}">Close px</button>
      <button type="button" data-v="flat" class="${pxMode === 'flat' ? 'on' : ''}">Flat −110</button>
    </div>
    ${!isBB ? `<select class="vr-sel" id="vr-gm" aria-label="Grade basis">
      <option value="anchor"${state.gm === 'anchor' ? ' selected' : ''}>Live: Anchored grades</option>
      <option value="px"${state.gm === 'px' ? ' selected' : ''}>Unanchored (price-aware)</option>
      <option value="flat"${state.gm === 'flat' ? ' selected' : ''}>Legacy: Flat −110 grades</option>
    </select>` : ''}
    <select class="vr-sel" id="vr-wk" aria-label="Week"><option value="all">All weeks</option>${allWeeks.map(w => `<option value="${w}"${String(state.week) === String(w) ? ' selected' : ''}>Week ${w}</option>`).join('')}</select>
    <select class="vr-sel" id="vr-mkt" aria-label="Market"><option value="all">All markets</option>${allMkts.map(m => `<option value="${m}"${state.mkt === m ? ' selected' : ''}>${esc(MK[m] || m)}</option>`).join('')}</select>
    <select class="vr-sel" id="vr-side" aria-label="Side"><option value="all">Over &amp; Under</option><option value="over"${state.side === 'over' ? ' selected' : ''}>Over only</option><option value="under"${state.side === 'under' ? ' selected' : ''}>Under only</option></select>
    <input class="vr-search" id="vr-q" type="search" placeholder="Search player or team…" value="${esc(state.q)}">
  </div>

  <div class="vr-kpis">
    <div class="vr-kpi"><div class="k">${esc(scopeLbl)}</div><div class="v">${kpi.w.toLocaleString()}–${kpi.l.toLocaleString()}</div><div class="t">${fmtPct(kpi.wr)} win rate · ${kpi.n.toLocaleString()} settled${kpi.push ? ' · ' + kpi.push + ' push' : ''}</div></div>
    <div class="vr-kpi"><div class="k">Total Units</div><div class="v ${tone(kpi.units)}">${fmtU(kpi.units)}</div><div class="t">at ${pxLbl} (${kpi.pn.toLocaleString()} priced)</div></div>
    <div class="vr-kpi"><div class="k">ROI %</div><div class="v ${tone(kpi.roi)}">${fmtRoi(kpi.roi)}</div><div class="t">per 1u risked (${pxLbl})</div></div>
    <div class="vr-kpi"><div class="k">Beat the Close</div><div class="v ${tone(kpi.clv, 0.5)}">${fmtPct(kpi.clv)}</div><div class="t">${kpi.cn ? 'of ' + kpi.cn.toLocaleString() + ' with same-side CLV' : 'no same-side CLV'}</div></div>
  </div>

  <div class="vr-callout"><b>Honest calibration note:</b> Full-board letter grades are still being calibrated — standalone Grade A picks are not yet monotonically beating Grade B/C, and Rush Yds was added to the C-cap list (<code>WEAK_MK</code>) after a −5.6% log-loss season. Switch to <b>Best Bets (All)</b> to inspect the strictly pre-game price-shopped subset alongside full-board results.</div>

  <div class="vr-sec">
    <div class="vr-sechd"><h2>Cumulative P&amp;L &amp; Weekly Units</h2><span class="vr-sub" style="margin:0">${esc(scopeLbl)} · ${pxLbl}</span></div>
    <div class="vr-card vr-pad vr-chart">${equitySvg(wkRows)}</div>
  </div>

  <div class="vr-sec vr-two">
    <div>
      <h2>By Grade</h2>
      <p class="vr-sub">Cumulative units and ROI% at ${pxLbl} (same-side CLV only).</p>
      <div class="vr-card vr-scroll">${gradeRows.length ? tbl(['Grade', 'Settled', 'W–L', 'Win %', 'Units', 'ROI', 'Beat Close'], gradeRows.map(({ g, a }) =>
        `<tr><td><span class="vr-g ${g.toLowerCase()}">${g}</span></td><td class="n">${a.n.toLocaleString()}</td><td class="n">${a.w}–${a.l}</td><td class="n">${fmtPct(a.wr)}</td><td class="n ${tone(a.units)}">${fmtU(a.units)}</td><td class="n ${tone(a.roi)}">${fmtRoi(a.roi)}</td><td class="n ${tone(a.clv, 0.5)}">${fmtPct(a.clv)}</td></tr>`
      ).join('')) : '<div class="vr-empty">No graded picks on current filter.</div>'}</div>
    </div>
    <div>
      <h2>Game Markets</h2>
      <p class="vr-sub">Raw model calls vs closing line (context only — runs level with market).</p>
      <div class="vr-card vr-scroll">${gameRows.length ? tbl(['Market', 'Settled', 'W–L', 'Win %', 'Units', 'ROI', 'Beat Close'], gameRows.map(({ m, a }) =>
        `<tr><td>${GL[m] || m}</td><td class="n">${a.n}</td><td class="n">${a.w}–${a.l}</td><td class="n">${fmtPct(a.wr)}</td><td class="n ${tone(a.units)}">${fmtU(a.units)}</td><td class="n ${tone(a.roi)}">${fmtRoi(a.roi)}</td><td class="n ${tone(a.clv, 0.5)}">${fmtPct(a.clv)}</td></tr>`
      ).join('')) : '<div class="vr-empty">No settled games yet.</div>'}</div>
    </div>
  </div>

  <div class="vr-sec vr-two">
    <div>
      <h2>By Market (${esc(scopeLbl)})</h2>
      <p class="vr-sub">Filtered by your current scope, week, and side.</p>
      <div class="vr-card vr-scroll">${mktRows.length ? tbl(['Market', 'W–L', 'Win %', 'Units', 'ROI'], mktRows.map(({ m, a }) =>
        `<tr><td>${esc(MK[m] || m)}</td><td class="n">${a.w}–${a.l}</td><td class="n">${fmtPct(a.wr)}</td><td class="n ${tone(a.units)}">${fmtU(a.units)}</td><td class="n ${tone(a.roi)}">${fmtRoi(a.roi)}</td></tr>`
      ).join('')) : '<div class="vr-empty">No markets match.</div>'}</div>
    </div>
    <div>
      <h2>Model vs. Closing Market (Log-Loss)</h2>
      <p class="vr-sub">Raw unanchored model probability vs closing no-vig market (lower log-loss = better).</p>
      <div class="vr-card vr-scroll">${llRows.length ? tbl(['Stat', 'n', 'Vault LL', 'Market LL', 'Better', 'CLV'], llRows.map(({ k, m }) => {
        const vb = m.model_logloss < m.market_logloss;
        return `<tr><td>${esc(MK[k] || k)}</td><td class="n">${m.n.toLocaleString()}</td><td class="n">${m.model_logloss.toFixed(3)}</td><td class="n">${m.market_logloss.toFixed(3)}</td><td class="${vb ? 'vr-good' : 'vr-bad'}">${vb ? 'Vault' : 'Market'}</td><td class="n ${tone(m.clv_beat_rate, 0.5)}">${fmtPct(m.clv_beat_rate)}</td></tr>`;
      }).join('')) : '<div class="vr-empty">Scoreboard unavailable.</div>'}</div>
    </div>
  </div>

  <div class="vr-sec">
    <div class="vr-sechd"><h2>Settled Picks Ledger</h2><span class="vr-sub" style="margin:0">${settledList.length.toLocaleString()} settled picks matching filters</span></div>
    <div class="vr-card vr-scroll">
      ${slice.length ? tbl(['Player', 'Wk', 'Market', 'Pick', 'Actual', 'Grade', 'Price', 'Result'], slice.map(p => {
        const px = sidePrice(p, pxMode);
        return `<tr><td><b>${esc(p.name)}</b> <span style="color:var(--vr-m);font-size:11px">${esc(p.team || '')}${p.opp ? ' vs ' + esc(p.opp) : ''}</span></td><td class="n">${p.week}</td><td>${esc(MK[p.market] || p.market)}</td><td class="n">${p.side === 'over' ? 'O' : 'U'} ${p.line != null ? p.line : '–'}</td><td class="n">${p.actual != null ? p.actual : '–'}</td><td class="n">${p.grade ? `<span class="vr-g ${p.grade.toLowerCase()}">${p.grade}</span>` : '–'}</td><td class="n">${fmtAm(px)}</td><td><span class="vr-res ${p.won ? 'w' : 'l'}">${p.won ? 'WON' : 'LOST'}</span></td></tr>`;
      }).join('')) : '<div class="vr-empty">No settled picks match your filters.</div>'}
      ${settledList.length > perPage ? `<div class="vr-pg"><span>Showing ${state.page * perPage + 1}–${Math.min(settledList.length, (state.page + 1) * perPage)} of ${settledList.length.toLocaleString()}</span><span style="display:flex;gap:6px"><button type="button" id="vr-prev"${state.page <= 0 ? ' disabled' : ''}>← Prev</button><button type="button" id="vr-next"${state.page >= maxPage ? ' disabled' : ''}>Next →</button></span></div>` : ''}
    </div>
  </div>
</div>`;

      host.querySelectorAll('[data-vrgrp]').forEach(grp => {
        const k = grp.dataset.vrgrp;
        grp.querySelectorAll('button').forEach(b => b.onclick = () => {
          state[k] = b.dataset.v;
          if (k === 'scope') {
            if ((b.dataset.v === 'shadow' || b.dataset.v === 'card') && state.px === 'open') state.px = 'posted';
            if ((b.dataset.v === 'ab' || b.dataset.v === 'all') && state.px === 'posted') state.px = 'close';
          }
          state.page = 0; draw();
        });
      });
      const gmSel = host.querySelector('#vr-gm'); if (gmSel) gmSel.onchange = () => { state.gm = gmSel.value; state.page = 0; draw(); };
      const wkSel = host.querySelector('#vr-wk'); if (wkSel) wkSel.onchange = () => { state.week = wkSel.value; state.page = 0; draw(); };
      const mkSel = host.querySelector('#vr-mkt'); if (mkSel) mkSel.onchange = () => { state.mkt = mkSel.value; state.page = 0; draw(); };
      const sdSel = host.querySelector('#vr-side'); if (sdSel) sdSel.onchange = () => { state.side = sdSel.value; state.page = 0; draw(); };
      const qIn = host.querySelector('#vr-q');
      if (qIn) {
        qIn.oninput = () => { state.q = qIn.value; state.page = 0; draw(); const el = host.querySelector('#vr-q'); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } };
      }
      const prev = host.querySelector('#vr-prev'); if (prev) prev.onclick = () => { state.page = Math.max(0, state.page - 1); draw(); };
      const next = host.querySelector('#vr-next'); if (next) next.onclick = () => { state.page = Math.min(maxPage, state.page + 1); draw(); };
    }
    return { redraw: () => L && draw() };
  }

  root.VaultRecord = { mount, normalizeProps, normalizeGames, normalizeBestBets, agg, payOf };
})(typeof window !== 'undefined' ? window : globalThis);
