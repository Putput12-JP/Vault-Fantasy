import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import test from 'node:test';

test('Rebuilt Sleeper rookie ADP board contains 0 veterans (100% years_exp === 0)', () => {
  const rookie = JSON.parse(fs.readFileSync('data/adp_sleeper_rookie.json', 'utf8'));
  assert.ok(Array.isArray(rookie.players) && rookie.players.length >= 100, `Expected >= 100 rookies, got ${rookie.players?.length}`);
  const vets = rookie.players.filter(p => p.years_exp !== 0);
  assert.equal(vets.length, 0, `Found ${vets.length} veteran(s) in rookie ADP: ${vets.slice(0, 5).map(p => p.name).join(', ')}`);
});

test('Data pipelines: 2027 Sleeper ADP season, dynasty_sf & ESPN 170 sentinel fix, 2026 Redraft Strategy season', () => {
  const slPy = fs.readFileSync('scripts/build_sleeper_adp.py', 'utf8');
  assert.ok(slPy.includes('_CUR_YEAR + 2'), 'build_sleeper_adp.py should roll SEASONS dynamically through next year');
  assert.ok(slPy.includes('mode == "rookie" and exp != 0'), 'build_sleeper_adp.py must filter veterans out of rookie board');

  const adpPy = fs.readFileSync('scripts/build_adp_data.py', 'utf8');
  assert.ok(adpPy.includes("'dynasty_sf': ('Dynasty Startup (SF)',    True,  2, 1,   'dynasty_sf')"), 'build_adp_data.py should define dynasty_sf');
  assert.ok(adpPy.includes('ESPN_SENTINEL_ADP = 169.95'), 'build_adp_data.py should filter ESPN 170.0 sentinel values');

  const rsPy = fs.readFileSync('scripts/build_redraft_strategy.py', 'utf8');
  assert.ok(rsPy.includes('"2026"'), 'build_redraft_strategy.py should include 2026 season');
});

test('ADP Explorer & Redraft Strategy UI wiring and inline script syntax in index.html', () => {
  const html = fs.readFileSync('index.html', 'utf8');
  // Parse every non-module, non-JSON inline script cleanly
  let count = 0, m;
  const re = /<script([^>]*)>([\s\S]*?)<\/script>/gi;
  while ((m = re.exec(html))) {
    if (/\bsrc=/.test(m[1]) || /ld\+json|application\/json|module/i.test(m[1])) continue;
    count++;
    new vm.Script(m[2], { filename: `index.html#script-${count}` });
  }
  assert.ok(count >= 30, `Expected >= 30 inline scripts, parsed ${count}`);

  // ADP Explorer checks
  assert.ok(html.includes('<option value="dynasty_sf">Dynasty, Superflex</option>'));
  assert.ok(html.includes('<option value="superflex">Redraft, Superflex</option>'));
  assert.ok(html.includes("if (_adpScoring === 'superflex')  return 'redraft_sf';"));
  assert.ok(html.includes("if (_adpScoring === 'dynasty_sf') return 'dynasty_sf';"));
  assert.ok(html.includes('sleeper_adp_history_${k}.json'));
  assert.ok(html.includes('const _adpValidEspn ='));
  assert.ok(html.includes("let _adpSort    = 'sladp';"));

  // Redraft Strategy checks
  assert.ok(html.includes('<button data-v="std">Standard</button>'));
  assert.ok(html.includes("'by_slot'"));
  assert.ok(html.includes('function renderSlots()'));
  assert.ok(html.includes('id="rs-seg-teams"'));
  assert.ok(html.includes('id="rs-decyear"'));
});

test('Redraft Strategy by_slot and Sleeper ADP history data files are populated and readable', () => {
  const bySlot = JSON.parse(fs.readFileSync('data/redraft_strategy_by_slot.json', 'utf8'));
  const d = bySlot.data || {};
  assert.ok(d['ppr|1qb|12'] && d['ppr|1qb|12']['1']?.bestArchetype?.arch, 'Expected 12-team PPR 1QB slot data');
  assert.ok(d['std|1qb|12'] && d['std|1qb|12']['1'], 'Expected 12-team Standard 1QB slot data');
  assert.ok(d['ppr|sf|12'] && d['ppr|sf|12']['1'], 'Expected 12-team PPR SF slot data');

  const hist = JSON.parse(fs.readFileSync('data/sleeper_adp_history_redraft_sf.json', 'utf8'));
  assert.ok(Array.isArray(hist.dates) && hist.dates.length >= 30, 'Expected >= 30 days of Redraft SF ADP history');
  assert.ok(Object.keys(hist.adp || {}).length >= 100, 'Expected >= 100 players in Redraft SF ADP history');

  const dynSf = JSON.parse(fs.readFileSync('data/adp_dynasty_sf_12team.json', 'utf8'));
  assert.ok(dynSf.players && dynSf.players.length >= 400, 'Expected >= 400 players in adp_dynasty_sf_12team.json');

  for (const f of ['ppr', 'superflex']) {
    const d = JSON.parse(fs.readFileSync(`data/adp_${f}_12team.json`, 'utf8'));
    const validEspn = d.players.filter(p => p.adpEspn != null && p.adpEspn > 0 && p.adpEspn < 500);
    const at170 = d.players.filter(p => p.adpEspn === 170);
    assert.ok(validEspn.length >= 150, `Expected >= 150 valid ESPN ADPs in ${f}, got ${validEspn.length}`);
    assert.ok(at170.length <= 1, `Found ${at170.length} duplicate ESPN 170.0 sentinels in ${f}`);
  }
});
