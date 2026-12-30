import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

function loadBrowserGlobal(filePath, globalName) {
  const code = fs.readFileSync(filePath, 'utf8');
  const sandbox = { window: {}, globalThis: null, Math, Number, String, Array, Object, Set, Map, JSON, Date, isFinite, parseFloat, parseInt };
  sandbox.globalThis = sandbox;
  sandbox.window = sandbox;
  vm.runInNewContext(code, sandbox, { filename: filePath });
  return sandbox[globalName];
}

const VC = loadBrowserGlobal('vault-calculators.js', 'VaultCalculators');
const VR = loadBrowserGlobal('vault-record.js', 'VaultRecord');

test('VaultCalculators: American <-> Decimal odds conversion', () => {
  assert.equal(VC.amToDec(-110).toFixed(4), '1.9091');
  assert.equal(VC.amToDec(150), 2.5);
  assert.equal(VC.amToDec(100), 2);
  assert.equal(VC.amToDec(-100), 2);
  assert.equal(VC.amToDec(0), null);
  assert.equal(VC.amToDec(50), null);
  assert.equal(VC.decToAm(2.5), 150);
  assert.equal(VC.decToAm(1.9090909), -110);
  assert.equal(VC.decToAm(1), null);
});

test('VaultCalculators: Devig methods (mult, power, add, worst) sum to 1 and preserve heavy-favorite Shin/Power shift', () => {
  // Asymmetric line: -300 / +240 -> raw implied 0.75 + 0.2941176 = 1.0441176
  const dA = VC.amToDec(-300);
  const dB = VC.amToDec(240);
  const raw = [1 / dA, 1 / dB];
  const mMult = VC.devigProbs(raw, 'mult');
  const mPow = VC.devigProbs(raw, 'power');
  const mAdd = VC.devigProbs(raw, 'add');
  const mWorst = VC.devigProbs(raw, 'worst');

  for (const res of [mMult, mPow, mAdd]) {
    assert.ok(Math.abs(res[0] + res[1] - 1) < 1e-6);
  }
  // Power method puts more vig on the longshot than multiplicative, giving favorite higher true prob
  assert.ok(mPow[0] > mMult[0], `Expected power fav (${mPow[0]}) > mult fav (${mMult[0]})`);
  // Worst-case returns conservative min for each side
  assert.ok(Math.abs(mWorst[0] - Math.min(mMult[0], mPow[0], mAdd[0])) < 1e-9);
  assert.ok(Math.abs(mWorst[1] - Math.min(mMult[1], mPow[1], mAdd[1])) < 1e-9);
});

test('VaultCalculators: Pick\'em Flex exact binomial break-even matches 54.25% on 5-pick (10x/2x/0.4x)', () => {
  const pay5 = [[5, 10], [4, 2], [3, 0.4]];
  const be5 = VC.flexBreakEven(5, pay5);
  assert.ok(Math.abs(be5 - 0.5425) < 0.001, `5-pick Flex BE was ${(be5 * 100).toFixed(3)}%`);
  const evAtBe = VC.flexEv(5, be5, pay5);
  assert.ok(Math.abs(evAtBe) < 1e-5);

  const pay6 = [[6, 25], [5, 2], [4, 0.4]];
  const be6 = VC.flexBreakEven(6, pay6);
  assert.ok(Math.abs(be6 - 0.5421) < 0.001, `6-pick Flex BE was ${(be6 * 100).toFixed(3)}%`);
});

test('VaultRecord: normalizeProps gates anchor grades to week >= 3 and clears beat_close on flipped sides', () => {
  const rows = [
    // Week 1: even if grade_anchor/anchor_side exist, week < 3 must keep unanchored grade & side
    {
      week: 1, name: 'Wk1 Player', market: 'rec_yd', side: 'over', grade: 'B',
      won_close: true, beat_close: true, open_over: -110, close_over: -115,
      grade_anchor: 'A', anchor_side: 'under', won_anchor: false
    },
    // Week 4 flipped side: anchor_side !== side -> uses anchor grade/side/won, clears beat to null
    {
      week: 4, name: 'Wk4 Flipped', market: 'rec_yd', side: 'over', grade: 'C',
      won_close: false, beat_close: true, open_under: -110, close_under: -110,
      grade_anchor: 'B', anchor_side: 'under', won_anchor: true
    },
    // Week 4 same side: keeps beat_close
    {
      week: 4, name: 'Wk4 Same', market: 'rec_yd', side: 'under', grade: 'B',
      won_close: true, beat_close: true, open_under: -110, close_under: -120,
      grade_anchor: 'A', anchor_side: 'under', won_anchor: true
    }
  ];
  const norm = VR.normalizeProps(rows, 'anchor');
  assert.equal(norm.length, 3);
  assert.equal(norm[0].grade, 'B');
  assert.equal(norm[0].side, 'over');
  assert.equal(norm[0].beat, 1);

  assert.equal(norm[1].grade, 'B');
  assert.equal(norm[1].side, 'under');
  assert.equal(norm[1].won, 1);
  assert.equal(norm[1].beat, null);

  assert.equal(norm[2].grade, 'A');
  assert.equal(norm[2].side, 'under');
  assert.equal(norm[2].won, 1);
  assert.equal(norm[2].beat, 1);
});

test('VaultRecord: agg returns cumulative Total Units AND separate ROI % on live bet_results.json', () => {
  const ledger = JSON.parse(fs.readFileSync('data/bet_results.json', 'utf8'));
  const norm = VR.normalizeProps(ledger.props, 'anchor');
  const ab = norm.filter(p => p.grade === 'A' || p.grade === 'B');
  const s = VR.agg(ab, 'close');
  assert.ok(s.n >= 100, 'Expected settled A+B props');
  assert.ok(s.pn > 0 && s.pn <= s.n);
  // Cumulative units must equal roi * pn (never divided by n twice!)
  assert.ok(Math.abs(s.units - s.roi * s.pn) < 1e-6);
  for (let i = 0; i < norm.length; i++) {
    const q = norm[i];
    if (q.week <= 2) {
      assert.ok(q.grade == null || ['A', 'B', 'C', 'D', 'F'].includes(q.grade));
    }
  }
});

test('WEAK_MK parity: rush_yd added across index.html, scripts/build_best_bets.mjs, and scripts/settle_bets.py', () => {
  const expected = ['pass_yd', 'pass_cmp', 'pass_int', 'rush_rec_yd', 'pass_att', 'rush_att', 'rush_yd'];

  const html = fs.readFileSync('index.html', 'utf8');
  const htmlMatch = html.match(/const WEAK_MK\s*=\s*\{([^}]+)\}/);
  assert.ok(htmlMatch, 'WEAK_MK not found in index.html');
  for (const mk of expected) assert.ok(htmlMatch[1].includes(mk), `Missing ${mk} in index.html WEAK_MK`);

  const mjs = fs.readFileSync('scripts/build_best_bets.mjs', 'utf8');
  const mjsMatch = mjs.match(/const WEAK_MK\s*=\s*new Set\(\[([^\]]+)\]\)/);
  assert.ok(mjsMatch, 'WEAK_MK not found in scripts/build_best_bets.mjs');
  for (const mk of expected) assert.ok(mjsMatch[1].includes(`'${mk}'`), `Missing ${mk} in build_best_bets.mjs WEAK_MK`);

  const py = fs.readFileSync('scripts/settle_bets.py', 'utf8');
  const pyMatch = py.match(/WEAK_MK\s*=\s*\{([^}]+)\}/);
  assert.ok(pyMatch, 'WEAK_MK not found in scripts/settle_bets.py');
  for (const mk of expected) assert.ok(pyMatch[1].includes(`"${mk}"`), `Missing ${mk} in settle_bets.py WEAK_MK`);
});

test('Admin gating preserved on record.html, track-record/index.html, and index.html betting subviews', () => {
  assert.ok(fs.readFileSync('record.html', 'utf8').includes('VaultAdmin.requireAdmin'));
  assert.ok(fs.readFileSync('track-record/index.html', 'utf8').includes('VaultAdmin.requireAdmin'));
  assert.ok(fs.readFileSync('track-record/index.html', 'utf8').includes('noindex'));
  const html = fs.readFileSync('index.html', 'utf8');
  assert.ok(html.includes('/vault-calculators.js?v=20261230a'));
  assert.ok(html.includes('/vault-record.js?v=20261230a'));
});
