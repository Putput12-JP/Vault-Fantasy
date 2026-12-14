// Vault NBA refresh trigger. Starts the recorder and the daily job on time and serves the page's Refresh button.
//   cron */10      -> recorder, unless a run is already in progress or queued (its own loop covers game windows)
//   cron 23 11     -> daily job
//   cron */10, at 14:2x 17:2x 21:2x 03:2x UTC -> the daily job again (late box scores; the free plan's 5 cron limit leaves no room for own crons)
//   cron */10, at 15:xx and 19:xx UTC -> the daily job again if it has not succeeded since 10:30 UTC today (GitHub sometimes
//                     never starts a runner: the Oct 5 run died with 'job not acquired')
//   GET /board     -> the live board from the nba-live branch, with raw.githubusercontent's 5 minute CDN cache bypassed (15 s here)
//   POST {what}    -> a person asked: 'prices' (recorder) or 'daily'; a cooldown keeps it from being spammed.
//                     'prices' while a recorder run is in progress answers {error:'running'} and starts nothing (its loop is already polling)

const ORIGINS = ['https://vaultfantasy.com', 'https://www.vaultfantasy.com', 'http://localhost:4173', 'http://localhost:8000'];
const FLOW = { prices: 'nba-snapshots.yml', daily: 'nba-daily.yml' };
const COOLDOWN_S = { prices: 60, daily: 300 };

const gh = (env, path, init = {}) => fetch(`https://api.github.com/repos/${env.REPO}/actions/${path}`, {
  ...init,
  headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'vault-nba-refresh' },
});

async function busy(env, wf) {
  for (const status of ['in_progress', 'queued']) {
    const r = await gh(env, `workflows/${wf}/runs?status=${status}&per_page=1`);
    if (r.ok && (await r.json()).total_count > 0) return status;
  }
  return null;
}

async function dispatch(env, what, force) {
  const wf = FLOW[what];
  if (!force) { const b = await busy(env, wf); if (b) return { ok: true, skipped: b }; }
  const r = await gh(env, `workflows/${wf}/dispatches`, { method: 'POST', body: JSON.stringify({ ref: env.REF }) });
  return { ok: r.status === 204, status: r.status };
}

const cors = origin => ({
  'Access-Control-Allow-Origin': ORIGINS.includes(origin) ? origin : ORIGINS[0],
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type',
  Vary: 'Origin',
});

export default {
  async scheduled(event, env) {
    const what = event.cron === '23 11 * * *' ? 'daily' : 'prices';
    const r = await dispatch(env, what, false);
    console.log('cron', event.cron, what, JSON.stringify(r));
    if (!r.ok) console.error('dispatch failed', what, r.status);
    const t = new Date(event.scheduledTime);
    // The box score feed has landed after the 11:23 run: start the daily job again through the day (skipped while one is running).
    if (what === 'prices' && [14, 17, 21, 3].includes(t.getUTCHours()) && t.getUTCMinutes() >= 20 && t.getUTCMinutes() < 30) {
      console.log('daily extra', JSON.stringify(await dispatch(env, 'daily', false)));
    }
    if (what === 'prices' && (t.getUTCHours() === 15 || t.getUTCHours() === 19) && t.getUTCMinutes() < 10) {
      const since = `${t.toISOString().slice(0, 10)}T10:30:00Z`;
      const ok = await gh(env, `workflows/${FLOW.daily}/runs?status=success&created=${encodeURIComponent('>=' + since)}&per_page=1`);
      if (ok.ok && (await ok.json()).total_count === 0) {
        const d = await dispatch(env, 'daily', false);
        console.log('daily retry', JSON.stringify(d));
      }
    }
  },

  async fetch(req, env) {
    const origin = req.headers.get('Origin') || '';
    const h = { ...cors(origin), 'Content-Type': 'application/json' };
    const out = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: h });
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: h });
    if (req.method === 'GET' && new URL(req.url).pathname === '/board') {
      // raw.githubusercontent served this worker boards ~3.4 min older than the branch head even with a
      // fresh query string (measured 2026-12-13: worker 382 s old vs raw/API 179 s), so read the branch
      // through the contents API, which is always current, and hold it 15 s in this colo's cache.
      const key = new Request(`https://nba-refresh.internal/board`);
      let body = await caches.default.match(key).then(r => r ? r.text() : null);
      if (body == null) {
        const api = await fetch(`https://api.github.com/repos/${env.REPO}/contents/board.json?ref=nba-live`, {
          headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: 'application/vnd.github.raw', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'vault-nba-refresh' } });
        const r = api.ok ? api : await fetch(`https://raw.githubusercontent.com/${env.REPO}/nba-live/board.json?r=${Date.now()}`);
        if (!r.ok) return new Response(r.body, { status: r.status, headers: h });
        body = await r.text();
        await caches.default.put(key, new Response(body, { headers: { 'Cache-Control': 'public, max-age=15' } }));
      }
      return new Response(body, { headers: { ...h, 'Cache-Control': 'public, max-age=15' } });
    }
    if (req.method !== 'POST') return out({ ok: true, service: 'nba-refresh' });
    if (!ORIGINS.includes(origin)) return out({ ok: false, error: 'origin' }, 403);
    let what = 'prices';
    try { what = (await req.json()).what || 'prices'; } catch (e) { /* default */ }
    if (!FLOW[what]) return out({ ok: false, error: 'what' }, 400);

    const cache = caches.default, key = new Request(`https://nba-refresh.internal/cooldown/${what}`);
    if (await cache.match(key)) return out({ ok: false, error: 'cooldown', retry: COOLDOWN_S[what] }, 429);
    // A recorder already looping through the game window polls every few minutes on its own. A new run would only queue behind it
    // (one recorder at a time) and the next press would cancel it, so say so instead: the page just reloads the board.
    if (what === 'prices') {
      const rr = await gh(env, `workflows/${FLOW.prices}/runs?status=in_progress&per_page=1`);
      if (rr.ok && (await rr.json()).total_count > 0) return out({ ok: false, error: 'running' });
    }
    const r = await dispatch(env, what, true);
    if (r.ok) await cache.put(key, new Response('1', { headers: { 'Cache-Control': `max-age=${COOLDOWN_S[what]}` } }));
    return out({ ok: r.ok, status: r.status }, r.ok ? 202 : 502);
  },
};
