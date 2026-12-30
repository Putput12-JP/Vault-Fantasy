/* Vault Fantasy — Native Sharp Betting Calculators
   Mounted both natively inside index.html (#bt-v-calc) and standalone in calculators.html.
   Includes: No-Vig (Mult / Power / Additive / Worst-Case), EV & Kelly, Arbitrage & Hedge,
   Bonus Bet (SNR) & Profit Boost, Parlay (with correlation & boost), Pick'em (Power & Flex),
   CLV & 5-way Odds Converter (American / Decimal / Fractional / Implied % / Exchange ¢).
*/
(function (root) {
  'use strict';

  function injectStyles() {
    if (document.getElementById('vc-styles')) return;
    const s = document.createElement('style');
    s.id = 'vc-styles';
    s.textContent = `
.vc-root{--vc-s1:var(--s1,#13161e);--vc-s2:var(--s2,#1a1e29);--vc-s3:var(--s3,#232837);--vc-b:var(--border,rgba(255,255,255,.08));--vc-b2:var(--border2,rgba(255,255,255,.14));--vc-b3:var(--border3,rgba(255,255,255,.24));--vc-t:var(--text,#f4f5f8);--vc-t2:var(--text2,#b8c0d0);--vc-m:var(--muted,#8590a6);--vc-acc:var(--accent2,#8fb4e0);--vc-pri:var(--primary,#8fb4e0);--vc-onpri:var(--on-primary,#0b0f17);--vc-g:var(--value,var(--rb,#22c55e));--vc-r:var(--red2,var(--red,#ef4444));--vc-gold:var(--gold,#eab308);--vc-mono:var(--font-mono,ui-monospace,monospace);--vc-sans:var(--font-sans,system-ui,sans-serif);color:var(--vc-t);font-family:var(--vc-sans)}
.vc-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:14px;margin-bottom:16px}
.vc-kick{font:700 10.5px var(--vc-mono);letter-spacing:.12em;text-transform:uppercase;color:var(--vc-acc)}
.vc-h1{font-size:32px;font-weight:900;letter-spacing:-.03em;line-height:1.08;margin:6px 0 6px;color:var(--vc-t)}
.vc-lede{font-size:13.5px;color:var(--vc-t2);max-width:680px;line-height:1.5;margin:0}
.vc-ctx{display:none;align-items:center;gap:8px;padding:7px 12px;border-radius:var(--radius-md,10px);background:color-mix(in srgb,var(--vc-acc) 12%,var(--vc-s1));border:1px solid color-mix(in srgb,var(--vc-acc) 35%,transparent);font:600 12px var(--vc-mono);color:var(--vc-t);margin-bottom:12px}
.vc-ctx.on{display:flex}
.vc-ctx .vc-ctx-x{margin-left:auto;background:none;border:0;color:var(--vc-m);cursor:pointer;font-size:14px;padding:0 4px}
.vc-tabs{display:flex;flex-wrap:wrap;gap:6px;padding:5px;border-radius:var(--radius-lg,16px);background:var(--vc-s1);border:1px solid var(--vc-b2);margin-bottom:16px}
.vc-tab{appearance:none;border:1px solid transparent;background:transparent;color:var(--vc-t2);font:700 12.5px var(--vc-sans);padding:8px 13px;border-radius:var(--radius-md,10px);cursor:pointer;transition:background .15s ease,color .15s ease,border-color .15s ease;white-space:nowrap}
.vc-tab:hover{color:var(--vc-t);background:var(--vc-s2)}
.vc-tab.on{background:var(--vc-pri);color:var(--vc-onpri);border-color:transparent}
.vc-panel{display:none}
.vc-panel.on{display:block}
.vc-card{background:var(--vc-s1);border:1px solid var(--vc-b2);border-radius:var(--radius-lg,16px);padding:20px;margin-bottom:14px}
.vc-card-hd{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.vc-card h2{font-size:19px;font-weight:800;letter-spacing:-.015em;margin:0;color:var(--vc-t)}
.vc-sub{font-size:13px;color:var(--vc-m);margin:4px 0 0;max-width:720px;line-height:1.45}
.vc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px}
.vc-grid-2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.vc-field{display:flex;flex-direction:column;gap:5px;min-width:0}
.vc-field>span{font:700 11px var(--vc-mono);letter-spacing:.06em;text-transform:uppercase;color:var(--vc-m)}
.vc-inwrap{display:flex;align-items:stretch;gap:0;width:100%}
.vc-in,.vc-sel{width:100%;font-family:var(--vc-mono);font-size:15px;font-weight:600;font-variant-numeric:tabular-nums;color:var(--vc-t)!important;background:var(--vc-s2)!important;border:1px solid var(--vc-b2)!important;border-radius:var(--radius-md,10px)!important;padding:9px 12px;outline:none;transition:border-color .15s ease,box-shadow .15s ease}
.vc-in:focus,.vc-sel:focus{border-color:var(--vc-acc)!important;box-shadow:0 0 0 3px color-mix(in srgb,var(--vc-acc) 18%,transparent)!important}
.vc-inwrap .vc-in{border-top-right-radius:0!important;border-bottom-right-radius:0!important;border-right:0!important;min-width:0;flex:1}
.vc-sgn{flex:none;width:38px;border:1px solid var(--vc-b2);border-top-right-radius:var(--radius-md,10px);border-bottom-right-radius:var(--radius-md,10px);background:var(--vc-s3);color:var(--vc-t2);font:800 14px var(--vc-mono);cursor:pointer;display:grid;place-items:center;transition:background .12s ease,color .12s ease}
.vc-sgn:hover{background:var(--vc-b2);color:var(--vc-t)}
.vc-sel{-webkit-appearance:none;-moz-appearance:none;appearance:none;padding-right:32px;cursor:pointer;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'><path d='M2.5 4.5l3.5 3.5 3.5-3.5' fill='none' stroke='%238a93a8' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'/></svg>");background-repeat:no-repeat;background-position:right 11px center;background-size:11px}
.vc-sel option{background:var(--vc-s1);color:var(--vc-t)}
.vc-out{display:grid;grid-template-columns:repeat(auto-fit,minmax(148px,1fr));gap:10px;margin-top:16px}
.vc-kpi{background:var(--vc-s2);border:1px solid var(--vc-b);border-radius:var(--radius-md,10px);padding:11px 13px;min-width:0}
.vc-kpi.hi{border-color:color-mix(in srgb,var(--vc-g) 40%,transparent);background:color-mix(in srgb,var(--vc-g) 8%,var(--vc-s2))}
.vc-kpi.lo{border-color:color-mix(in srgb,var(--vc-r) 35%,transparent);background:color-mix(in srgb,var(--vc-r) 6%,var(--vc-s2))}
.vc-kpi .k{font:700 9.5px var(--vc-mono);letter-spacing:.1em;text-transform:uppercase;color:var(--vc-m)}
.vc-kpi .v{font:800 21px var(--vc-mono);font-variant-numeric:tabular-nums;margin-top:3px;color:var(--vc-t);line-height:1.15}
.vc-kpi .s{font:600 11px var(--vc-mono);color:var(--vc-m);margin-top:3px;font-variant-numeric:tabular-nums}
.vc-kpi .v.good,.vc-good{color:var(--vc-g)}
.vc-kpi .v.bad,.vc-bad{color:var(--vc-r)}
.vc-kpi .v.gold{color:var(--vc-gold)}
.vc-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:center}
.vc-btn{appearance:none;font:700 12px var(--vc-sans);padding:8px 13px;border-radius:var(--radius-md,10px);border:1px solid var(--vc-b2);background:var(--vc-s2);color:var(--vc-t);cursor:pointer;transition:border-color .14s ease,background .14s ease,transform var(--dur-release,.3s) var(--ease-spring,ease)}
.vc-btn:hover:not(:disabled){border-color:var(--vc-b3);background:var(--vc-s3)}
.vc-btn:active:not(:disabled){transform:scale(.97)}
.vc-btn:disabled{opacity:.42;cursor:not-allowed}
.vc-btn.pri{background:var(--vc-pri);color:var(--vc-onpri);border-color:transparent}
.vc-btn.sm{padding:6px 10px;font-size:11.5px}
.vc-pills{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
.vc-pill{appearance:none;font:700 11.5px var(--vc-mono);padding:5px 10px;border-radius:999px;border:1px solid var(--vc-b2);background:var(--vc-s2);color:var(--vc-t2);cursor:pointer}
.vc-pill:hover{border-color:var(--vc-b3);color:var(--vc-t)}
.vc-pill.on{background:color-mix(in srgb,var(--vc-acc) 18%,transparent);border-color:var(--vc-acc);color:var(--vc-t)}
.vc-legs{display:grid;gap:8px}
.vc-leg{display:grid;grid-template-columns:1fr 1fr auto;gap:8px;align-items:end}
.vc-hint{font-size:12px;color:var(--vc-m);margin-top:12px;line-height:1.5}
.vc-banner{display:flex;align-items:center;gap:10px;padding:10px 13px;border-radius:var(--radius-md,10px);margin-top:12px;font-size:12.5px;line-height:1.45;border:1px solid var(--vc-b2);background:var(--vc-s2);color:var(--vc-t2)}
.vc-banner.good{border-color:color-mix(in srgb,var(--vc-g) 42%,transparent);background:color-mix(in srgb,var(--vc-g) 10%,transparent);color:var(--vc-t)}
.vc-banner.warn{border-color:color-mix(in srgb,var(--vc-gold) 42%,transparent);background:color-mix(in srgb,var(--vc-gold) 9%,transparent);color:var(--vc-t)}
.vc-table{width:100%;border-collapse:collapse;margin-top:12px;font:600 12px var(--vc-mono);font-variant-numeric:tabular-nums}
.vc-table th,.vc-table td{padding:7px 10px;text-align:right;border-bottom:1px solid var(--vc-b)}
.vc-table th:first-child,.vc-table td:first-child{text-align:left}
.vc-table th{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--vc-m)}
.vc-range{width:100%;accent-color:var(--vc-acc);margin-top:6px}
.vc-span2{grid-column:span 2}
@media(max-width:760px){
  .vc-grid-2{grid-template-columns:1fr}
  .vc-span2{grid-column:auto}
  .vc-h1{font-size:26px}
  .vc-card{padding:15px}
  .vc-leg{grid-template-columns:1fr 1fr auto}
}
`;
    document.head.appendChild(s);
  }

  // ── Pure Math Engine ────────────────────────────────────────────────────
  function parseStrictNum(raw) {
    const s = String(raw == null ? '' : raw).trim().replace(/[$,%\s]/g, '');
    if (!s || !/^[+-]?(\d+\.?\d*|\.\d+)$/.test(s)) return null;
    const v = Number(s);
    return Number.isFinite(v) ? v : null;
  }
  function amToDec(a) {
    if (a == null || !Number.isFinite(a) || a === 0 || (a > -100 && a < 100)) return null;
    return a > 0 ? 1 + a / 100 : 1 + 100 / (-a);
  }
  function decToAm(d) {
    if (!(d > 1) || !Number.isFinite(d)) return null;
    return d >= 2 ? Math.round((d - 1) * 100) : Math.round(-100 / (d - 1));
  }
  function decToFrac(d) {
    if (!(d > 1) || !Number.isFinite(d)) return '–';
    const x = d - 1;
    let bestN = 1, bestD = 1, bestErr = Infinity;
    for (let den = 1; den <= 20; den++) {
      const num = Math.max(1, Math.round(x * den));
      const err = Math.abs(num / den - x);
      if (err < bestErr - 1e-9) { bestErr = err; bestN = num; bestD = den; }
    }
    const gcd = (a, b) => b ? gcd(b, a % b) : a;
    const g = gcd(bestN, bestD);
    return (bestN / g) + '/' + (bestD / g);
  }
  function fmtAm(a) { return a == null ? '–' : (a > 0 ? '+' : '') + a; }
  function cleanZero(v, eps) { return Math.abs(v) < (eps || 1e-4) ? 0 : v; }
  function fmtPct(p, dp) {
    if (p == null || !Number.isFinite(p)) return '–';
    const v = cleanZero(p * 100, 0.005);
    return v.toFixed(dp == null ? 1 : dp) + '%';
  }
  function fmtSignedPct(p, dp) {
    if (p == null || !Number.isFinite(p)) return '–';
    const v = cleanZero(p * 100, 0.05);
    return (v > 0 ? '+' : '') + v.toFixed(dp == null ? 1 : dp) + '%';
  }
  function fmtUsd(v) {
    if (v == null || !Number.isFinite(v)) return '–';
    const c = cleanZero(v, 0.005);
    return (c < 0 ? '-$' : '$') + Math.abs(c).toFixed(2);
  }
  function sgnCls(v, eps) {
    const c = cleanZero(v || 0, eps || 1e-4);
    return c > 0 ? 'good' : c < 0 ? 'bad' : '';
  }

  // Devig methods for 2 or 3 outcomes (accepts array of implied probs)
  function devigProbs(imps, method) {
    const sum = imps.reduce((a, b) => a + b, 0);
    if (!(sum > 0)) return null;
    if (method === 'add') {
      const over = sum - 1;
      const out = imps.map(p => p - over / imps.length);
      if (out.some(p => p <= 0)) return imps.map(p => p / sum);
      return out;
    }
    if (method === 'power') {
      if (sum <= 1) return imps.map(p => p / sum);
      let lo = 1, hi = 12;
      for (let i = 0; i < 48; i++) {
        const mid = (lo + hi) / 2;
        const s = imps.reduce((a, p) => a + Math.pow(p, mid), 0);
        if (s > 1) lo = mid; else hi = mid;
      }
      const k = (lo + hi) / 2;
      const raw = imps.map(p => Math.pow(p, k));
      const rs = raw.reduce((a, b) => a + b, 0);
      return raw.map(p => p / rs);
    }
    if (method === 'worst') {
      const m1 = devigProbs(imps, 'mult');
      const m2 = devigProbs(imps, 'power');
      const m3 = devigProbs(imps, 'add');
      return imps.map((_, i) => Math.min(m1[i], m2[i], m3[i]));
    }
    // Multiplicative (default)
    return imps.map(p => p / sum);
  }

  function comb(n, k) {
    if (k < 0 || k > n) return 0;
    let r = 1;
    for (let i = 1; i <= Math.min(k, n - k); i++) r = r * (n - i + 1) / i;
    return r;
  }
  function flexEv(n, p, payouts) {
    let ev = -1;
    for (const [hits, mult] of payouts) {
      ev += comb(n, hits) * Math.pow(p, hits) * Math.pow(1 - p, n - hits) * mult;
    }
    return ev;
  }
  function flexBreakEven(n, payouts) {
    let lo = 0.01, hi = 0.999;
    for (let i = 0; i < 50; i++) {
      const mid = (lo + hi) / 2;
      if (flexEv(n, mid, payouts) < 0) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }

  // Standard Pick'em presets (Power + Flex/Insured)
  const PICKEM_PRESETS = {
    'pp2p': { label: 'PrizePicks 2-Pick Power (3x)', n: 2, payouts: [[2, 3]] },
    'pp3p': { label: 'PrizePicks 3-Pick Power (6x)', n: 3, payouts: [[3, 6]] },
    'pp3f': { label: 'PrizePicks 3-Pick Flex (3x / 1x)', n: 3, payouts: [[3, 3], [2, 1]] },
    'pp4p': { label: 'PrizePicks 4-Pick Power (10x)', n: 4, payouts: [[4, 10]] },
    'pp4f': { label: 'PrizePicks 4-Pick Flex (6x / 1.5x)', n: 4, payouts: [[4, 6], [3, 1.5]] },
    'pp5f': { label: 'PrizePicks 5-Pick Flex (10x / 2x / 0.4x)', n: 5, payouts: [[5, 10], [4, 2], [3, 0.4]] },
    'pp6f': { label: 'PrizePicks 6-Pick Flex (25x / 2x / 0.4x)', n: 6, payouts: [[6, 25], [5, 2], [4, 0.4]] },
    'ud3i': { label: 'Underdog 3-Pick Insured (3x / 1x)', n: 3, payouts: [[3, 3], [2, 1]] },
    'ud5i': { label: 'Underdog 5-Pick Insured (10x / 2.5x)', n: 5, payouts: [[5, 10], [4, 2.5]] },
    'custom': { label: 'Custom Power Play', n: 3, payouts: [[3, 6]] },
  };

  function oddsInputHTML(id, val, placeholder) {
    return '<div class="vc-inwrap"><input class="vc-in" id="' + id + '" type="text" inputmode="text" autocomplete="off" spellcheck="false" value="' + (val != null ? val : '') + '"' + (placeholder ? ' placeholder="' + placeholder + '"' : '') + '><button type="button" class="vc-sgn" data-flip="' + id + '" title="Flip + / − sign (iOS friendly)" aria-label="Flip sign">±</button></div>';
  }
  function kpiHTML(k, v, cls, sub, boxCls) {
    return '<div class="vc-kpi' + (boxCls ? ' ' + boxCls : '') + '"><div class="k">' + k + '</div><div class="v' + (cls ? ' ' + cls : '') + '">' + v + '</div>' + (sub ? '<div class="s">' + sub + '</div>' : '') + '</div>';
  }

  function mount(hostOrSel, opts) {
    injectStyles();
    const host = typeof hostOrSel === 'string' ? document.querySelector(hostOrSel) : hostOrSel;
    if (!host) return null;
    const standalone = !!(opts && opts.standalone);
    const pfx = (opts && opts.prefix) || 'vc';
    const id = k => pfx + '-' + k;
    const $ = k => host.querySelector('#' + id(k));

    host.innerHTML = `
<div class="vc-root">
  <div class="vc-head">
    <div>
      <div class="vc-kick">Sharp Betting Suite · Runs locally in your browser</div>
      <h1 class="vc-h1">Betting Calculators</h1>
      <p class="vc-lede">Strip sportsbook hold with Multiplicative, Power, or Worst-Case devig, size EV bets with fractional Kelly, split arbitrage &amp; live hedges, convert bonus bets, price correlated parlays, and check Pick'em Flex break-evens.</p>
    </div>
  </div>
  <div class="vc-ctx" id="${id('ctx')}"><span id="${id('ctx-lbl')}"></span><button type="button" class="vc-ctx-x" id="${id('ctx-x')}" aria-label="Clear context">✕</button></div>
  <nav class="vc-tabs" role="tablist" aria-label="Calculator tools">
    <button type="button" class="vc-tab on" data-vctab="novig" role="tab">No-Vig &amp; Sharp EV</button>
    <button type="button" class="vc-tab" data-vctab="evkelly" role="tab">EV &amp; Kelly</button>
    <button type="button" class="vc-tab" data-vctab="arb" role="tab">Arb &amp; Hedge</button>
    <button type="button" class="vc-tab" data-vctab="promo" role="tab">Bonus &amp; Boost</button>
    <button type="button" class="vc-tab" data-vctab="parlay" role="tab">Parlay</button>
    <button type="button" class="vc-tab" data-vctab="pickem" role="tab">Pick'em (Power &amp; Flex)</button>
    <button type="button" class="vc-tab" data-vctab="clv" role="tab">CLV &amp; Converter</button>
  </nav>

  <!-- 1. NO-VIG & SHARP-TO-SOFT EV -->
  <section class="vc-panel on" data-vcpanel="novig">
    <div class="vc-card">
      <div class="vc-card-hd">
        <div>
          <h2>No-Vig Fair Odds &amp; Sharp-to-Soft EV</h2>
          <p class="vc-sub">Enter a sharp book's two-way (or 3-way) odds to remove the vig, then optionally paste a soft book's price on Side A to compute instant expected value without copy-paste rounding.</p>
        </div>
      </div>
      <div class="vc-pills" id="${id('nv-methods')}">
        <button type="button" class="vc-pill on" data-nvm="power" title="Power method — adjusts for favorite-longshot bias (what Vault uses)">Power (Recommended)</button>
        <button type="button" class="vc-pill" data-nvm="mult" title="Proportional / multiplicative scaling">Multiplicative</button>
        <button type="button" class="vc-pill" data-nvm="add" title="Equal margin subtracted from each side">Additive</button>
        <button type="button" class="vc-pill" data-nvm="worst" title="Most conservative fair probability across all 3 methods">Worst-Case</button>
      </div>
      <div class="vc-grid">
        <label class="vc-field"><span>Side A sharp odds</span>${oddsInputHTML(id('nv-a'), '-110')}</label>
        <label class="vc-field"><span>Side B sharp odds</span>${oddsInputHTML(id('nv-b'), '-110')}</label>
        <label class="vc-field"><span>Side C (optional 3-way)</span>${oddsInputHTML(id('nv-c'), '', 'e.g. +240')}</label>
        <label class="vc-field"><span>Soft book odds on Side A (opt.)</span>${oddsInputHTML(id('nv-soft'), '', 'e.g. +105')}</label>
      </div>
      <div class="vc-out" id="${id('nv-out')}"></div>
      <div id="${id('nv-alert')}"></div>
      <div class="vc-actions" id="${id('nv-acts')}"></div>
    </div>
  </section>

  <!-- 2. EV & KELLY -->
  <section class="vc-panel" data-vcpanel="evkelly">
    <div class="vc-card">
      <div class="vc-card-hd">
        <div>
          <h2>Expected Value &amp; Kelly Criterion</h2>
          <p class="vc-sub">Measure your true edge and optimal bankroll fraction in one place. Vault's board defaults to Quarter Kelly (0.25×) to protect against estimation error.</p>
        </div>
      </div>
      <div class="vc-grid">
        <label class="vc-field"><span>Odds you can get</span>${oddsInputHTML(id('ev-odds'), '+120')}</label>
        <label class="vc-field"><span>True win chance (%)</span><input class="vc-in" id="${id('ev-p')}" type="text" inputmode="decimal" value="48"></label>
        <label class="vc-field"><span>Bankroll ($)</span><input class="vc-in" id="${id('ev-bank')}" type="text" inputmode="decimal" value="1000"></label>
        <label class="vc-field"><span>Kelly fraction</span><select class="vc-sel" id="${id('ev-frac')}"><option value="1">Full Kelly (1.0×)</option><option value="0.5">Half Kelly (0.5×)</option><option value="0.25" selected>Quarter Kelly (0.25×)</option><option value="0.125">Eighth Kelly (0.125×)</option></select></label>
        <label class="vc-field"><span>Custom stake ($, optional)</span><input class="vc-in" id="${id('ev-stake')}" type="text" inputmode="decimal" value="100"></label>
      </div>
      <div class="vc-out" id="${id('ev-out')}"></div>
    </div>
  </section>

  <!-- 3. ARBITRAGE & HEDGE -->
  <section class="vc-panel" data-vcpanel="arb">
    <div class="vc-grid-2">
      <div class="vc-card">
        <div class="vc-card-hd">
          <div>
            <h2>2-Way Arbitrage Calculator</h2>
            <p class="vc-sub">Split a total stake across two opposing books to lock equal profit regardless of outcome.</p>
          </div>
        </div>
        <div class="vc-grid">
          <label class="vc-field"><span>Book A odds</span>${oddsInputHTML(id('arb-a'), '+108')}</label>
          <label class="vc-field"><span>Book B odds</span>${oddsInputHTML(id('arb-b'), '+104')}</label>
          <label class="vc-field"><span>Total stake ($)</span><input class="vc-in" id="${id('arb-st')}" type="text" inputmode="decimal" value="200"></label>
          <label class="vc-field"><span>Round stakes</span><select class="vc-sel" id="${id('arb-rnd')}"><option value="0.01" selected>Exact ($0.01)</option><option value="1">Nearest $1</option><option value="5">Nearest $5</option></select></label>
        </div>
        <div class="vc-out" id="${id('arb-out')}"></div>
      </div>

      <div class="vc-card">
        <div class="vc-card-hd">
          <div>
            <h2>Live / Futures Hedge Calculator</h2>
            <p class="vc-sub">Lock in guaranteed profit on an open ticket, live bet, or final parlay leg.</p>
          </div>
        </div>
        <div class="vc-grid">
          <label class="vc-field"><span>Original bet odds</span>${oddsInputHTML(id('hdg-o1'), '+450')}</label>
          <label class="vc-field"><span>Original stake ($)</span><input class="vc-in" id="${id('hdg-s1')}" type="text" inputmode="decimal" value="100"></label>
          <label class="vc-field"><span>Hedge side odds</span>${oddsInputHTML(id('hdg-o2'), '-130')}</label>
          <label class="vc-field"><span>Hedge % (<span id="${id('hdg-pct-lbl')}">100%</span> equal)</span><input class="vc-range" id="${id('hdg-pct')}" type="range" min="0" max="100" step="5" value="100"></label>
        </div>
        <div class="vc-out" id="${id('hdg-out')}"></div>
      </div>
    </div>
  </section>

  <!-- 4. BONUS BET (SNR) & PROFIT BOOST -->
  <section class="vc-panel" data-vcpanel="promo">
    <div class="vc-grid-2">
      <div class="vc-card">
        <div class="vc-card-hd">
          <div>
            <h2>Bonus Bet / Free Bet Converter (SNR)</h2>
            <p class="vc-sub">Stake-not-returned bonus bets convert best on longshots (+300 to +700) hedged against a tight favorite.</p>
          </div>
        </div>
        <div class="vc-grid">
          <label class="vc-field"><span>Bonus bet amount ($)</span><input class="vc-in" id="${id('bn-amt')}" type="text" inputmode="decimal" value="50"></label>
          <label class="vc-field"><span>Bonus bet odds</span>${oddsInputHTML(id('bn-o1'), '+400')}</label>
          <label class="vc-field"><span>Hedge book odds</span>${oddsInputHTML(id('bn-o2'), '-430')}</label>
        </div>
        <div class="vc-out" id="${id('bn-out')}"></div>
      </div>

      <div class="vc-card">
        <div class="vc-card-hd">
          <div>
            <h2>Profit Boost EV Calculator</h2>
            <p class="vc-sub">Calculate the true boosted odds and EV% of a DraftKings / FanDuel 25%–50% profit boost token.</p>
          </div>
        </div>
        <div class="vc-grid">
          <label class="vc-field"><span>Original book odds</span>${oddsInputHTML(id('pb-odds'), '+110')}</label>
          <label class="vc-field"><span>Profit boost (%)</span><input class="vc-in" id="${id('pb-boost')}" type="text" inputmode="decimal" value="30"></label>
          <label class="vc-field"><span>Fair win chance (%)</span><input class="vc-in" id="${id('pb-p')}" type="text" inputmode="decimal" value="47"></label>
          <label class="vc-field"><span>Max stake ($)</span><input class="vc-in" id="${id('pb-st')}" type="text" inputmode="decimal" value="25"></label>
        </div>
        <div class="vc-out" id="${id('pb-out')}"></div>
      </div>
    </div>
  </section>

  <!-- 5. PARLAY -->
  <section class="vc-panel" data-vcpanel="parlay">
    <div class="vc-card">
      <div class="vc-card-hd">
        <div>
          <h2>Parlay &amp; Same-Game Correlation Calculator</h2>
          <p class="vc-sub">Combine 2–10 legs with optional fair probabilities, profit boost, and same-game correlation (Gaussian copula lift for correlated QB/WR legs).</p>
        </div>
      </div>
      <div class="vc-legs" id="${id('p-legs')}"></div>
      <div class="vc-actions">
        <button type="button" class="vc-btn" id="${id('p-add')}">+ Add leg</button>
        <span class="vc-hint" style="margin:0" id="${id('p-legcnt')}">2 of 10 legs</span>
      </div>
      <div class="vc-grid" style="margin-top:14px">
        <label class="vc-field"><span>Stake ($)</span><input class="vc-in" id="${id('p-stake')}" type="text" inputmode="decimal" value="25"></label>
        <label class="vc-field"><span>Profit boost (%, opt.)</span><input class="vc-in" id="${id('p-boost')}" type="text" inputmode="decimal" value="0"></label>
        <label class="vc-field"><span>Same-game correlation ρ (<span id="${id('p-rho-lbl')}">0.00</span>)</span><input class="vc-range" id="${id('p-rho')}" type="range" min="-0.40" max="0.60" step="0.05" value="0"></label>
      </div>
      <div class="vc-out" id="${id('p-out')}"></div>
      <div id="${id('p-note')}"></div>
    </div>
  </section>

  <!-- 6. PICK'EM (POWER & FLEX) -->
  <section class="vc-panel" data-vcpanel="pickem">
    <div class="vc-card">
      <div class="vc-card-hd">
        <div>
          <h2>Pick'em Break-Even &amp; EV (Power &amp; Flex)</h2>
          <p class="vc-sub">Exact binomial EV and per-leg break-even rate for PrizePicks Power/Flex, Underdog Standard/Insured, and custom multipliers.</p>
        </div>
      </div>
      <div class="vc-grid">
        <label class="vc-field vc-span2"><span>Entry type</span><select class="vc-sel" id="${id('pk-preset')}">${Object.entries(PICKEM_PRESETS).map(([k, v]) => '<option value="' + k + '"' + (k === 'pp5f' ? ' selected' : '') + '>' + v.label + '</option>').join('')}</select></label>
        <label class="vc-field"><span>Picks</span><input class="vc-in" id="${id('pk-n')}" type="text" inputmode="numeric" value="5"></label>
        <label class="vc-field"><span>Top payout (x)</span><input class="vc-in" id="${id('pk-x')}" type="text" inputmode="decimal" value="10"></label>
        <label class="vc-field"><span>Your win chance per leg (%)</span><input class="vc-in" id="${id('pk-p')}" type="text" inputmode="decimal" value="55"></label>
      </div>
      <div class="vc-out" id="${id('pk-out')}"></div>
      <div id="${id('pk-tbl')}"></div>
    </div>
  </section>

  <!-- 7. CLV & ODDS CONVERTER -->
  <section class="vc-panel" data-vcpanel="clv">
    <div class="vc-grid-2">
      <div class="vc-card">
        <div class="vc-card-hd">
          <div>
            <h2>Closing Line Value (CLV) Calculator</h2>
            <p class="vc-sub">Compare the odds you bet against the sharp closing two-way market (Pinnacle / Novig) to measure true long-term edge.</p>
          </div>
        </div>
        <div class="vc-grid">
          <label class="vc-field"><span>Odds you bet</span>${oddsInputHTML(id('clv-bet'), '+115')}</label>
          <label class="vc-field"><span>Close sharp (your side)</span>${oddsInputHTML(id('clv-c1'), '-105')}</label>
          <label class="vc-field"><span>Close sharp (other side)</span>${oddsInputHTML(id('clv-c2'), '-105')}</label>
        </div>
        <div class="vc-out" id="${id('clv-out')}"></div>
      </div>

      <div class="vc-card">
        <div class="vc-card-hd">
          <div>
            <h2>5-Way Odds Converter</h2>
            <p class="vc-sub">Type in any box or tap a preset to convert American, Decimal, Fractional, Implied %, and Exchange cents (Kalshi / Polymarket).</p>
          </div>
        </div>
        <div class="vc-pills" id="${id('oc-presets')}">
          ${['-150', '-120', '-115', '-110', '+100', '+120', '+150', '+250'].map(v => '<button type="button" class="vc-pill" data-ocpre="' + v + '">' + v + '</button>').join('')}
        </div>
        <div class="vc-grid">
          <label class="vc-field"><span>American</span>${oddsInputHTML(id('oc-am'), '-110')}</label>
          <label class="vc-field"><span>Decimal</span><input class="vc-in" id="${id('oc-dec')}" type="text" inputmode="decimal"></label>
          <label class="vc-field"><span>Implied prob (%)</span><input class="vc-in" id="${id('oc-p')}" type="text" inputmode="decimal"></label>
          <label class="vc-field"><span>Exchange price (¢)</span><input class="vc-in" id="${id('oc-cents')}" type="text" inputmode="decimal"></label>
          <label class="vc-field"><span>Fractional (approx.)</span><input class="vc-in" id="${id('oc-frac')}" type="text" readonly></label>
        </div>
      </div>
    </div>
  </section>
</div>`;

    // ── Tabs & ± sign-flip wiring ──────────────────────────────────────────
    let activeTab = 'novig';
    function setTab(t) {
      if (!host.querySelector('[data-vcpanel="' + t + '"]')) return;
      activeTab = t;
      host.querySelectorAll('.vc-tab').forEach(b => b.classList.toggle('on', b.dataset.vctab === t));
      host.querySelectorAll('.vc-panel').forEach(p => p.classList.toggle('on', p.dataset.vcpanel === t));
    }
    host.querySelectorAll('.vc-tab').forEach(b => b.addEventListener('click', () => setTab(b.dataset.vctab)));

    host.addEventListener('click', e => {
      const flip = e.target.closest && e.target.closest('[data-flip]');
      if (!flip) return;
      const inp = host.querySelector('#' + flip.dataset.flip);
      if (!inp) return;
      const raw = inp.value.trim();
      if (!raw) inp.value = '-';
      else if (raw.startsWith('-')) inp.value = '+' + raw.slice(1);
      else if (raw.startsWith('+')) inp.value = '-' + raw.slice(1);
      else inp.value = '-' + raw;
      inp.dispatchEvent(new Event('input', { bubbles: true }));
      inp.focus();
    });

    const ctxBar = $('ctx'), ctxLbl = $('ctx-lbl');
    $('ctx-x').onclick = () => { ctxBar.classList.remove('on'); };

    function bind(keys, fn) {
      keys.forEach(k => {
        const el = $(k); if (!el) return;
        el.addEventListener('input', fn);
        el.addEventListener('change', fn);
      });
      fn();
    }

    // ── 1. No-Vig & Sharp EV ───────────────────────────────────────────────
    let nvMethod = 'power';
    host.querySelectorAll('[data-nvm]').forEach(b => b.addEventListener('click', () => {
      nvMethod = b.dataset.nvm;
      host.querySelectorAll('[data-nvm]').forEach(x => x.classList.toggle('on', x.dataset.nvm === nvMethod));
      calcNoVig();
    }));

    function calcNoVig() {
      const da = amToDec(parseStrictNum($('nv-a').value));
      const db = amToDec(parseStrictNum($('nv-b').value));
      const cRaw = $('nv-c').value.trim();
      const dc = cRaw ? amToDec(parseStrictNum(cRaw)) : null;
      if (!da || !db || (cRaw && !dc)) {
        $('nv-out').innerHTML = kpiHTML('Enter valid American odds', '–', '', 'e.g. -110 or +105 (not between -99 and +99)');
        $('nv-alert').innerHTML = ''; $('nv-acts').innerHTML = '';
        return;
      }
      const imps = dc ? [1 / da, 1 / db, 1 / dc] : [1 / da, 1 / db];
      const sum = imps.reduce((a, b) => a + b, 0);
      const hold = 1 - 1 / sum;
      const vig = sum - 1;
      const fairs = devigProbs(imps, nvMethod);
      const fa = fairs[0], fb = fairs[1], fc = fairs[2];

      let html =
        kpiHTML('Hold / Vig', fmtPct(hold, 2), hold < 0 ? 'good' : '', 'Overround ' + fmtSignedPct(vig, 2), hold < 0 ? 'hi' : '')
        + kpiHTML('Side A Fair', fmtPct(fa, 2), '', 'Fair odds ' + fmtAm(decToAm(1 / fa)))
        + kpiHTML('Side B Fair', fmtPct(fb, 2), '', 'Fair odds ' + fmtAm(decToAm(1 / fb)));
      if (fc != null) html += kpiHTML('Side C Fair', fmtPct(fc, 2), '', 'Fair odds ' + fmtAm(decToAm(1 / fc)));

      const softDec = amToDec(parseStrictNum($('nv-soft').value));
      if (softDec) {
        const ev = fa * softDec - 1;
        const edgePts = (fa - 1 / softDec) * 100;
        html += kpiHTML('Side A Soft EV', fmtSignedPct(ev, 2), sgnCls(ev), 'Edge ' + (cleanZero(edgePts, 0.05) > 0 ? '+' : '') + cleanZero(edgePts, 0.05).toFixed(1) + ' pts', ev > 0.0005 ? 'hi' : ev < -0.0005 ? 'lo' : '');
      }
      $('nv-out').innerHTML = html;

      if (sum < 0.9995) {
        const arbRoi = (1 / sum - 1) * 100;
        $('nv-alert').innerHTML = '<div class="vc-banner good"><b>Arbitrage detected (+' + arbRoi.toFixed(2) + '% guaranteed ROI)</b> — combined implied probability is ' + (sum * 100).toFixed(2) + '%. Send straight to the Arbitrage calculator for exact stake splits.</div>';
      } else {
        $('nv-alert').innerHTML = '';
      }

      const sendOdds = softDec ? $('nv-soft').value.trim() : $('nv-a').value.trim();
      $('nv-acts').innerHTML =
        '<button type="button" class="vc-btn sm pri" data-send-ev="a">Send Side A (' + fmtPct(fa, 1) + ') to EV &amp; Kelly →</button>'
        + '<button type="button" class="vc-btn sm" data-send-ev="b">Send Side B (' + fmtPct(fb, 1) + ') to EV &amp; Kelly →</button>'
        + (!dc ? '<button type="button" class="vc-btn sm" data-send-arb="1">Send pair to Arb →</button>' : '');
      $('nv-acts').querySelectorAll('[data-send-ev]').forEach(btn => {
        btn.onclick = () => {
          const isA = btn.dataset.sendEv === 'a';
          $('ev-odds').value = isA ? sendOdds : $('nv-b').value.trim();
          $('ev-p').value = ((isA ? fa : fb) * 100).toFixed(2);
          calcEvKelly();
          setTab('evkelly');
        };
      });
      const arbBtn = $('nv-acts').querySelector('[data-send-arb]');
      if (arbBtn) arbBtn.onclick = () => {
        $('arb-a').value = $('nv-a').value.trim();
        $('arb-b').value = $('nv-b').value.trim();
        calcArb();
        setTab('arb');
      };
    }
    bind(['nv-a', 'nv-b', 'nv-c', 'nv-soft'], calcNoVig);

    // ── 2. EV & Kelly ──────────────────────────────────────────────────────
    function calcEvKelly() {
      const d = amToDec(parseStrictNum($('ev-odds').value));
      const pPct = parseStrictNum($('ev-p').value);
      const bank = parseStrictNum($('ev-bank').value);
      const frac = parseFloat($('ev-frac').value) || 0.25;
      const stake = parseStrictNum($('ev-stake').value);
      if (!d || pPct == null || !(pPct > 0 && pPct < 100)) {
        $('ev-out').innerHTML = kpiHTML('Enter valid odds & win %', '–', '', 'Win chance must be between 0 and 100');
        return;
      }
      const p = pPct / 100, b = d - 1, imp = 1 / d;
      const ev = p * b - (1 - p);
      const edge = (p - imp) * 100;
      const fullK = (b * p - (1 - p)) / b;
      const useK = Math.max(0, fullK * frac);
      const recStake = bank != null && bank > 0 ? useK * bank : null;
      const fairAm = decToAm(1 / p);
      $('ev-out').innerHTML =
        kpiHTML('Expected Value', fmtSignedPct(ev, 2), sgnCls(ev), fmtUsd(ev * 100) + ' per $100', ev > 0.0005 ? 'hi' : ev < -0.0005 ? 'lo' : '')
        + kpiHTML('Edge vs Price', (cleanZero(edge, 0.05) > 0 ? '+' : '') + cleanZero(edge, 0.05).toFixed(1) + ' pts', sgnCls(edge, 0.05), 'Break-even ' + fmtPct(imp, 1) + ' · Fair ' + fmtAm(fairAm))
        + kpiHTML('Recommended Stake', fullK > 0 ? (recStake != null ? fmtUsd(recStake) : fmtPct(useK, 2)) : 'No bet', fullK > 0 ? 'good' : 'bad', fullK > 0 ? fmtPct(useK, 2) + ' of bankroll (Full ' + fmtPct(fullK, 2) + ')' : 'Negative edge — pass')
        + (stake != null && stake > 0 ? kpiHTML('EV on $' + stake.toFixed(0), fmtUsd(ev * stake), sgnCls(ev), 'To win ' + fmtUsd(stake * b)) : '');
    }
    bind(['ev-odds', 'ev-p', 'ev-bank', 'ev-frac', 'ev-stake'], calcEvKelly);

    // ── 3A. Arbitrage ──────────────────────────────────────────────────────
    function calcArb() {
      const da = amToDec(parseStrictNum($('arb-a').value));
      const db = amToDec(parseStrictNum($('arb-b').value));
      const tot = parseStrictNum($('arb-st').value);
      const rnd = parseFloat($('arb-rnd').value) || 0.01;
      if (!da || !db || !(tot > 0)) {
        $('arb-out').innerHTML = kpiHTML('Enter both odds & stake', '–');
        return;
      }
      const invSum = 1 / da + 1 / db;
      const roi = (1 / invSum) - 1;
      const roundTo = v => Math.round(v / rnd) * rnd;
      const sA = roundTo(tot * (1 / da) / invSum);
      const sB = roundTo(tot - sA);
      const pA = sA * da - (sA + sB), pB = sB * db - (sA + sB);
      const minP = Math.min(pA, pB);
      $('arb-out').innerHTML =
        kpiHTML('Arb ROI', fmtSignedPct(roi, 2), sgnCls(roi), invSum < 1 ? 'Guaranteed arb' : 'Hold ' + fmtPct(1 - 1 / invSum, 2), roi > 0.0005 ? 'hi' : 'lo')
        + kpiHTML('Stake Side A', fmtUsd(sA), '', 'Profit if A: ' + fmtUsd(pA))
        + kpiHTML('Stake Side B', fmtUsd(sB), '', 'Profit if B: ' + fmtUsd(pB))
        + kpiHTML('Guaranteed Profit', fmtUsd(minP), sgnCls(minP), 'Total out: ' + fmtUsd(sA + sB), minP > 0.005 ? 'hi' : '');
    }
    bind(['arb-a', 'arb-b', 'arb-st', 'arb-rnd'], calcArb);

    // ── 3B. Live / Futures Hedge ───────────────────────────────────────────
    function calcHedge() {
      const d1 = amToDec(parseStrictNum($('hdg-o1').value));
      const s1 = parseStrictNum($('hdg-s1').value);
      const d2 = amToDec(parseStrictNum($('hdg-o2').value));
      const pctH = parseFloat($('hdg-pct').value);
      $('hdg-pct-lbl').textContent = pctH + '%';
      if (!d1 || !d2 || !(s1 > 0)) {
        $('hdg-out').innerHTML = kpiHTML('Enter original & hedge odds', '–');
        return;
      }
      const pay1 = s1 * d1;
      const equalHedge = pay1 / d2;
      const s2 = equalHedge * (pctH / 100);
      const profOrig = pay1 - s1 - s2;
      const profHedge = s2 * d2 - s1 - s2;
      $('hdg-out').innerHTML =
        kpiHTML('Hedge Stake', fmtUsd(s2), '', 'Full equal hedge: ' + fmtUsd(equalHedge))
        + kpiHTML('If Original Wins', fmtUsd(profOrig), sgnCls(profOrig), 'Payout ' + fmtUsd(pay1))
        + kpiHTML('If Hedge Wins', fmtUsd(profHedge), sgnCls(profHedge), 'Payout ' + fmtUsd(s2 * d2))
        + kpiHTML('Guaranteed Min', fmtUsd(Math.min(profOrig, profHedge)), sgnCls(Math.min(profOrig, profHedge)), 'ROI on orig: ' + fmtSignedPct(Math.min(profOrig, profHedge) / s1, 1));
    }
    bind(['hdg-o1', 'hdg-s1', 'hdg-o2', 'hdg-pct'], calcHedge);

    // ── 4A. Bonus Bet (SNR) ────────────────────────────────────────────────
    function calcBonus() {
      const B = parseStrictNum($('bn-amt').value);
      const d1 = amToDec(parseStrictNum($('bn-o1').value));
      const d2 = amToDec(parseStrictNum($('bn-o2').value));
      if (!(B > 0) || !d1 || !d2) {
        $('bn-out').innerHTML = kpiHTML('Enter bonus & both odds', '–');
        return;
      }
      const winBonus = B * (d1 - 1); // stake not returned
      const hedgeStake = winBonus / d2;
      const profit = winBonus - hedgeStake;
      const conv = profit / B;
      $('bn-out').innerHTML =
        kpiHTML('Conversion Rate', fmtPct(conv, 1), conv >= 0.7 ? 'good' : conv >= 0.55 ? 'gold' : 'bad', conv >= 0.7 ? 'Sharp conversion (70%+)' : 'Try longer odds (+350 to +600)', conv >= 0.7 ? 'hi' : '')
        + kpiHTML('Guaranteed Cash', fmtUsd(profit), sgnCls(profit), 'Risk-free return')
        + kpiHTML('Hedge Stake', fmtUsd(hedgeStake), '', 'At ' + $('bn-o2').value.trim())
        + kpiHTML('Bonus Net Win', fmtUsd(winBonus), '', 'Stake not returned');
    }
    bind(['bn-amt', 'bn-o1', 'bn-o2'], calcBonus);

    // ── 4B. Profit Boost EV ────────────────────────────────────────────────
    function calcBoost() {
      const d = amToDec(parseStrictNum($('pb-odds').value));
      const boost = parseStrictNum($('pb-boost').value);
      const pPct = parseStrictNum($('pb-p').value);
      const st = parseStrictNum($('pb-st').value);
      if (!d || boost == null || boost < 0 || pPct == null || !(pPct > 0 && pPct < 100)) {
        $('pb-out').innerHTML = kpiHTML('Enter odds, boost % & win %', '–');
        return;
      }
      const dBoost = 1 + (d - 1) * (1 + boost / 100);
      const p = pPct / 100;
      const ev = p * dBoost - 1;
      const baseEv = p * d - 1;
      $('pb-out').innerHTML =
        kpiHTML('Boosted Odds', fmtAm(decToAm(dBoost)), 'good', 'Decimal ' + dBoost.toFixed(3))
        + kpiHTML('Boosted EV %', fmtSignedPct(ev, 2), sgnCls(ev), 'Unboosted ' + fmtSignedPct(baseEv, 1), ev > 0.0005 ? 'hi' : 'lo')
        + (st > 0 ? kpiHTML('Expected Profit', fmtUsd(ev * st), sgnCls(ev), 'Net win ' + fmtUsd(st * (dBoost - 1))) : '');
    }
    bind(['pb-odds', 'pb-boost', 'pb-p', 'pb-st'], calcBoost);

    // ── 5. Parlay (with correlation & boost) ───────────────────────────────
    const legsEl = $('p-legs');
    let legSeq = 0;
    function updateLegState() {
      const cnt = legsEl.children.length;
      $('p-legcnt').textContent = cnt + ' of 10 legs';
      $('p-add').disabled = cnt >= 10;
      [].forEach.call(legsEl.children, (row, i) => {
        row.querySelector('.vc-leg-o-lbl').textContent = 'Leg ' + (i + 1) + ' odds';
        row.querySelector('.vc-leg-rm').disabled = cnt <= 2;
      });
    }
    function addLeg(odds, p) {
      if (legsEl.children.length >= 10) return;
      const lid = id('pl-' + (++legSeq));
      const row = document.createElement('div');
      row.className = 'vc-leg';
      row.innerHTML =
        '<label class="vc-field"><span class="vc-leg-o-lbl">Leg odds</span>' + oddsInputHTML(lid, odds || '') + '</label>'
        + '<label class="vc-field"><span>Fair win % (opt.)</span><input class="vc-in pl-p" type="text" inputmode="decimal" value="' + (p || '') + '" placeholder="e.g. 52.4"></label>'
        + '<button type="button" class="vc-btn vc-leg-rm" aria-label="Remove leg">✕</button>';
      row.querySelector('.vc-leg-rm').onclick = () => { if (legsEl.children.length > 2) { row.remove(); updateLegState(); calcParlay(); } };
      row.querySelectorAll('input').forEach(inp => inp.addEventListener('input', calcParlay));
      legsEl.appendChild(row);
      updateLegState();
    }
    function calcParlay() {
      const rho = parseFloat($('p-rho').value) || 0;
      $('p-rho-lbl').textContent = (rho > 0 ? '+' : '') + rho.toFixed(2);
      const st = parseStrictNum($('p-stake').value);
      const boost = Math.max(0, parseStrictNum($('p-boost').value) || 0);
      let dec = 1, fairIndep = 1, fairCount = 0, valid = 0;
      const ps = [];
      [].forEach.call(legsEl.children, row => {
        const d = amToDec(parseStrictNum(row.querySelector('.vc-inwrap input').value));
        if (!d) return;
        valid++; dec *= d;
        const pp = parseStrictNum(row.querySelector('.pl-p').value);
        if (pp != null && pp > 0 && pp < 100) { fairIndep *= pp / 100; fairCount++; ps.push(pp / 100); }
      });
      if (valid < 2) {
        $('p-out').innerHTML = kpiHTML('Add at least 2 valid legs', '–');
        $('p-note').innerHTML = '';
        return;
      }
      const dBoost = 1 + (dec - 1) * (1 + boost / 100);
      let html =
        kpiHTML('Parlay Odds', fmtAm(decToAm(dBoost)), '', 'Decimal ' + dBoost.toFixed(2) + (boost > 0 ? ' (incl. +' + boost + '% boost)' : ''))
        + kpiHTML('Implied Chance', fmtPct(1 / dBoost, 2), '', 'Needs ' + fmtPct(1 / dBoost, 2) + ' to break even');
      if (st > 0) html += kpiHTML('Total Payout', fmtUsd(st * dBoost), '', 'Net profit ' + fmtUsd(st * (dBoost - 1)));

      let note = '';
      if (fairCount === valid) {
        // Apply VaultBettingMath-style pairwise correlation adjustment (clamped [0, min(ps)])
        let fairAdj = fairIndep;
        if (Math.abs(rho) > 0.001) {
          const avgP = ps.reduce((a, b) => a + b, 0) / ps.length;
          const lift = Math.pow(1 + rho * (1 - avgP), valid - 1);
          fairAdj = Math.max(1e-6, Math.min(Math.min(...ps), fairIndep * lift));
        }
        const ev = fairAdj * dBoost - 1;
        html += kpiHTML('True Win Chance', fmtPct(fairAdj, 2), '', 'Fair odds ' + fmtAm(decToAm(1 / fairAdj)) + (Math.abs(rho) > 0.001 ? ' (ρ=' + rho.toFixed(2) + ')' : ''));
        html += kpiHTML('Parlay EV %', fmtSignedPct(ev, 2), sgnCls(ev), st > 0 ? 'EV ' + fmtUsd(ev * st) : '', ev > 0.0005 ? 'hi' : 'lo');
      } else if (fairCount > 0) {
        note = '<div class="vc-banner warn">Enter fair win % on all ' + valid + ' legs (' + fairCount + '/' + valid + ' filled) to unlock True Win Chance &amp; Parlay EV%.</div>';
      }
      $('p-out').innerHTML = html;
      $('p-note').innerHTML = note;
    }
    addLeg('-110', '52.4'); addLeg('-110', '52.4');
    $('p-add').onclick = () => { addLeg('', ''); calcParlay(); };
    bind(['p-stake', 'p-boost', 'p-rho'], calcParlay);

    // ── 6. Pick'em (Power & Flex) ──────────────────────────────────────────
    function currentPickemPayouts() {
      const key = $('pk-preset').value;
      if (key !== 'custom' && PICKEM_PRESETS[key]) return PICKEM_PRESETS[key];
      const n = Math.max(1, Math.min(12, Math.round(parseStrictNum($('pk-n').value) || 3)));
      const x = parseStrictNum($('pk-x').value) || 6;
      return { label: 'Custom ' + n + '-Pick (' + x + 'x)', n, payouts: [[n, x]] };
    }
    $('pk-preset').addEventListener('change', () => {
      const p = PICKEM_PRESETS[$('pk-preset').value];
      if (p && $('pk-preset').value !== 'custom') {
        $('pk-n').value = p.n;
        $('pk-x').value = p.payouts[0][1];
      }
      calcPickem();
    });
    ['pk-n', 'pk-x'].forEach(k => $(k).addEventListener('input', () => { $('pk-preset').value = 'custom'; calcPickem(); }));
    $('pk-p').addEventListener('input', calcPickem);

    function calcPickem() {
      const spec = currentPickemPayouts();
      const n = spec.n, payouts = spec.payouts, topX = payouts[0][1];
      const pPct = parseStrictNum($('pk-p').value);
      if (!(n >= 1) || !(topX > 1)) {
        $('pk-out').innerHTML = kpiHTML('Enter picks & multiplier', '–');
        $('pk-tbl').innerHTML = '';
        return;
      }
      const isFlex = payouts.length > 1;
      const be = isFlex ? flexBreakEven(n, payouts) : Math.pow(1 / topX, 1 / n);
      const beAm = decToAm(1 / be);
      let html =
        kpiHTML('Break-Even / Leg', fmtPct(be, 2), '', 'Implied ' + fmtAm(beAm) + ' per leg')
        + kpiHTML('Break-Even Odds', '1 in ' + (Number.isInteger(topX) ? topX : topX.toFixed(1)), '', isFlex ? 'Top tier (' + n + '/' + n + ' hits)' : 'All ' + n + ' must hit');

      let tbl = '';
      if (pPct != null && pPct > 0 && pPct < 100) {
        const p = pPct / 100;
        const ev = flexEv(n, p, payouts);
        const allHit = Math.pow(p, n);
        const anyCash = payouts.reduce((s, [h]) => s + comb(n, h) * Math.pow(p, h) * Math.pow(1 - p, n - h), 0);
        html +=
          kpiHTML('Entry EV %', fmtSignedPct(ev, 2), sgnCls(ev), fmtUsd(ev * 100) + ' per $100', ev > 0.0005 ? 'hi' : 'lo')
          + kpiHTML(isFlex ? 'Any Cash Rate' : 'Actual Hit Rate', fmtPct(anyCash, 1), '', 'All ' + n + ' hit: ' + fmtPct(allHit, 1) + ' (1 in ' + (1 / Math.max(allHit, 1e-6)).toFixed(1) + ')');
        tbl = '<table class="vc-table"><thead><tr><th>Outcome</th><th>Payout</th><th>Hit Chance</th><th>EV Share</th></tr></thead><tbody>'
          + payouts.map(([h, m]) => {
            const pr = comb(n, h) * Math.pow(p, h) * Math.pow(1 - p, n - h);
            return '<tr><td>' + h + ' of ' + n + ' correct</td><td>' + m + '×</td><td>' + fmtPct(pr, 2) + '</td><td>+' + (pr * m * 100).toFixed(1) + '%</td></tr>';
          }).join('')
          + '<tr><td>Miss (' + (payouts[payouts.length - 1][0] - 1) + ' or fewer)</td><td>0×</td><td>' + fmtPct(1 - anyCash, 2) + '</td><td>-100.0% stake</td></tr></tbody></table>';
      }
      $('pk-out').innerHTML = html;
      $('pk-tbl').innerHTML = tbl;
    }
    calcPickem();

    // ── 7A. CLV Calculator ─────────────────────────────────────────────────
    function calcClv() {
      const dBet = amToDec(parseStrictNum($('clv-bet').value));
      const d1 = amToDec(parseStrictNum($('clv-c1').value));
      const d2 = amToDec(parseStrictNum($('clv-c2').value));
      if (!dBet || !d1 || !d2) {
        $('clv-out').innerHTML = kpiHTML('Enter bet & closing 2-way odds', '–');
        return;
      }
      const fair = devigProbs([1 / d1, 1 / d2], 'power')[0];
      const betImp = 1 / dBet;
      const clvPts = (fair - betImp) * 100;
      const expRoi = fair * dBet - 1;
      $('clv-out').innerHTML =
        kpiHTML('Closing Fair Prob', fmtPct(fair, 2), '', 'Close fair odds ' + fmtAm(decToAm(1 / fair)))
        + kpiHTML('CLV (Prob Edge)', (cleanZero(clvPts, 0.05) > 0 ? '+' : '') + cleanZero(clvPts, 0.05).toFixed(2) + ' pts', sgnCls(clvPts, 0.05), 'Bet implied ' + fmtPct(betImp, 2), clvPts > 0.05 ? 'hi' : clvPts < -0.05 ? 'lo' : '')
        + kpiHTML('Expected ROI', fmtSignedPct(expRoi, 2), sgnCls(expRoi), expRoi > 0 ? 'Beat the closing line' : 'Worse than close');
    }
    bind(['clv-bet', 'clv-c1', 'clv-c2'], calcClv);

    // ── 7B. 5-Way Odds Converter ───────────────────────────────────────────
    let ocBusy = false;
    function setConvFromDec(d, skip) {
      if (!d || !(d > 1)) return;
      ocBusy = true;
      const p = 100 / d;
      if (skip !== 'am') $('oc-am').value = fmtAm(decToAm(d));
      if (skip !== 'dec') $('oc-dec').value = d.toFixed(3);
      if (skip !== 'p') $('oc-p').value = p.toFixed(2);
      if (skip !== 'cents') $('oc-cents').value = p.toFixed(1);
      $('oc-frac').value = decToFrac(d);
      ocBusy = false;
    }
    $('oc-am').addEventListener('input', () => { if (ocBusy) return; const d = amToDec(parseStrictNum($('oc-am').value)); if (d) setConvFromDec(d, 'am'); });
    $('oc-dec').addEventListener('input', () => { if (ocBusy) return; const d = parseStrictNum($('oc-dec').value); if (d > 1) setConvFromDec(d, 'dec'); });
    $('oc-p').addEventListener('input', () => { if (ocBusy) return; const p = parseStrictNum($('oc-p').value); if (p > 0 && p < 100) setConvFromDec(100 / p, 'p'); });
    $('oc-cents').addEventListener('input', () => { if (ocBusy) return; const c = parseStrictNum($('oc-cents').value); if (c > 0 && c < 100) setConvFromDec(100 / c, 'cents'); });
    host.querySelectorAll('[data-ocpre]').forEach(b => b.onclick = () => { $('oc-am').value = b.dataset.ocpre; const d = amToDec(parseStrictNum(b.dataset.ocpre)); if (d) setConvFromDec(d, 'am'); });
    setConvFromDec(amToDec(-110), 'am');

    // Public API for deep-linking from Game Markets / Player Props
    const api = {
      open(payload) {
        if (!payload) return;
        if (payload.label) { ctxLbl.textContent = 'Prefilled from ' + payload.label; ctxBar.classList.add('on'); }
        if (payload.tab) setTab(payload.tab);
        if (payload.sideA != null) $('nv-a').value = fmtAm(payload.sideA);
        if (payload.sideB != null) $('nv-b').value = fmtAm(payload.sideB);
        if (payload.softOdds != null) $('nv-soft').value = fmtAm(payload.softOdds);
        if (payload.odds != null) $('ev-odds').value = fmtAm(payload.odds);
        if (payload.fairProb != null) $('ev-p').value = (payload.fairProb * 100).toFixed(2);
        calcNoVig();
        calcEvKelly();
      },
      setTab
    };
    return api;
  }

  root.VaultCalculators = {
    mount,
    devigProbs,
    amToDec,
    decToAm,
    flexEv,
    flexBreakEven
  };
})(typeof window !== 'undefined' ? window : globalThis);
