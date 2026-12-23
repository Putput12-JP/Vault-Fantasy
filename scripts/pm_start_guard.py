#!/usr/bin/env python3
"""Start-time sanity check for the Polymarket wallet ledger (Sharps V3 ledger integrity, finding 1).

The ledger freezes every wallet's holding at cutoff = game start - 15 min. It used to trust Gamma's `gameStartTime` (gst) alone.
For 62 events gst sat more than 30 minutes AFTER the real tip (up to 29 h), so in-play fills were graded as T-15 holdings.

Rule (pure, no I/O): cutoff = min(gst, independent kickoff) - 900, where the independent kickoff is the ESPN scheduled start matched by
the two teams. gst later than the kickoff is the harmful direction; gst earlier than the kickoff is harmless and keeps gst.
When no independent kickoff exists the row is judged on what the market itself says:
  - the game start moved since the wallet's fills were read (`moved`), or
  - the market closed less than a sport minimum duration after the listed start (a postponement, or a start placeholder).
Either way the row is QUARANTINED: flagged, kept out of every wallet record, never estimated.

Nothing here invents a number: kickoffs are stored ESPN values, minimum durations are fixed constants measured in docs/pm-ledger.md.
"""
import datetime as dt
import re
import time

TOL = 10 * 60                      # gst and the independent kickoff may differ by this much before the gap is flagged
MAX_GAP = 36 * 3600                # gst and kickoff further apart than this (the audit's worst real case was 29 h) are a conflict
CUTOFF_SEC = 15 * 60              # same T-15 freeze as build_pm_ledger.CUTOFF_SEC
# A market cannot honestly resolve sooner than this after the real start. One fixed floor for every sport: the ledger's own
# moneyline markets close at least 154 min (NBA, p1), 171 (CBB), 173 (CFB) and 178 (NFL) after the start, so 2 h is under every
# real game and above every postponement placeholder (docs/pm-ledger.md, "Start-time guard").
MIN_DURATION = {"nba": 120 * 60, "nfl": 120 * 60, "cfb": 120 * 60, "cbb": 120 * 60}
DEFAULT_MIN = 120 * 60


def _norm(s):
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in (s or "")).split())


def parse_iso(s):
    """ESPN event dates ('2026-01-24T00:00Z') -> epoch seconds, or None."""
    if not s:
        return None
    try:
        return int(dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _name_match(out, team):
    """A Polymarket outcome name ('Bulls', 'Abilene Christian Wildcats') against an ESPN displayName ('Chicago Bulls')."""
    a, b = _norm(out), _norm(team)
    return bool(a) and bool(b) and (a == b or b.endswith(" " + a) or a.endswith(" " + b) or b.startswith(a + " "))


def match_kickoff(team_outs, espn_events):
    """Scheduled start (epoch) of the ESPN event whose two teams are `team_outs` (the non-Over/Under outcome names of the game's
    markets), or None. Both teams must match exactly one ESPN event; two candidate events (a doubleheader) give None, never a guess.
    espn_events: [{"date": iso, "teams": [displayName, displayName], "aliases": [[...], [...]] (optional: displayName, location,
    short name, name, abbreviation per team)}]. College outcomes are school names ('UConn'), pro outcomes nicknames ('Bulls')."""
    outs = sorted({o for o in team_outs if _norm(o) not in ("over", "under", "yes", "no")})
    if len(outs) != 2:
        return None
    hits = []
    for e in espn_events or []:
        teams = e.get("aliases") or [[x] for x in (e.get("teams") or [])]
        if len(teams) != 2:
            continue
        # each outcome names exactly one of the two teams, and each team is named by exactly one outcome
        a = [[any(_name_match(o, x) for x in tm) for tm in teams] for o in outs]
        if (a[0][0] and a[1][1] and not a[0][1] and not a[1][0]) or (a[0][1] and a[1][0] and not a[0][0] and not a[1][1]):
            ts = parse_iso(e.get("date"))
            if ts:
                hits.append(ts)
    return hits[0] if len(hits) == 1 else None


def effective_start(sport, gst, closed_at, kickoff=None, moved=False):
    """-> (start, status, reason). `start` is the epoch the T-15 cutoff hangs from (None when quarantined).
    `closed_at` is the close time of a market that cannot resolve early (a moneyline or spread, or the event's moneyline for a totals
    market: KickoffSource.closed_ref); None skips the closed-early check.
    status: "ok" (gst agrees or is earlier than the kickoff), "gst_late" (gst later than the kickoff by more than TOL: start = kickoff),
            "quarantine" (reason says why). reason: None, "gst_moved", "closed_early", "no_game_start", "kickoff_conflict"."""
    if not gst:
        return None, "quarantine", "no_game_start"
    start, status = gst, "ok"
    if kickoff:
        if abs(gst - kickoff) > MAX_GAP:           # a rescheduled game or a wrong ESPN match: neither number can be trusted
            return None, "quarantine", "kickoff_conflict"
        if gst - kickoff > TOL:
            start, status = kickoff, "gst_late"
        else:
            start = min(gst, kickoff)
    elif moved:
        return None, "quarantine", "gst_moved"
    if closed_at is not None and closed_at < start + MIN_DURATION.get(sport, DEFAULT_MIN):
        return None, "quarantine", "closed_early"
    return start, status, None


def cutoff_for(sport, gst, closed_at, kickoff=None, moved=False):
    """(cutoff, status, reason): the freeze time, or None when the market is quarantined."""
    start, status, reason = effective_start(sport, gst, closed_at, kickoff, moved)
    return (None if start is None else start - CUTOFF_SEC), status, reason


def _values_snapshot(d):
    """list(d.values()), retried if another thread resizes d mid-copy."""
    while True:
        try:
            return list(d.values())
        except RuntimeError:
            time.sleep(0)  # yield, then retry


class KickoffReader:
    """Independent kickoffs from ESPN scoreboards, one request per sport and date, cached for the run. A failed read is cached as
    empty, so a market with no kickoff falls back to the quarantine rule rather than to trusting gst. `fetch(sport, date)` returns
    ESPN events as [{"date", "teams"}] or raises; tests pass a fake."""

    def __init__(self, fetch):
        self.fetch, self.cache, self.failed = fetch, {}, []

    def _day(self, sport, date):
        k = (sport, date)
        if k not in self.cache:
            try:
                self.cache[k] = self.fetch(sport, date) or []
            except Exception:  # noqa: BLE001  a failed read must not stop the ledger; it just yields no kickoff
                self.cache[k] = []
                self.failed.append(k)
        return self.cache[k]

    def kickoff(self, sport, slug_date, team_outs):
        """Scheduled start for a game dated `slug_date` (YYYY-MM-DD): that day first, then the day after and before."""
        try:
            d0 = dt.date.fromisoformat(slug_date)
        except (TypeError, ValueError):
            return None
        for off in (0, 1, -1):
            ko = match_kickoff(team_outs, self._day(sport, (d0 + dt.timedelta(days=off)).isoformat()))
            if ko:
                return ko
        return None


class KickoffSource:
    """Kickoff for a ledger market fact. The two teams come from the moneyline and spread outcomes of the same event (a totals market
    only lists Over and Under), indexed from `markets` and re-indexed when an event is not in the index yet and markets has grown."""

    def __init__(self, reader, markets):
        self.reader, self.markets, self.teams, self.seen, self.cache = reader, markets, {}, -1, {}
        self.ml_close, self.seen_ml = {}, -1

    @staticmethod
    def event(slug):
        m = re.match(r"^(.*?-(\d{4}-\d{2}-\d{2}))", slug or "")
        return (m.group(1), m.group(2)) if m else (None, None)

    def _index(self):
        # worker threads add markets while this runs: iterate a snapshot, and record the snapshot's size so growth after it re-indexes
        snap = _values_snapshot(self.markets)
        self.seen = len(snap)
        self.teams = {}
        for m in snap:
            if m.get("mt") in ("moneyline", "spreads"):
                e, _ = self.event(m.get("slug"))
                if e:
                    self.teams.setdefault(e, set()).update(m.get("outs") or [])

    def closed_ref(self, fact):
        """The close time the closed-early check reads for this market. A moneyline or spread cannot resolve before the game is
        played, so its own close counts. A totals market CAN (an Over on a line the game has already passed resolves mid-game: 110 NFL
        and 119 CFB totals closed under 2 h after the start with the game on time), so it borrows its event's moneyline close; None
        (no check) when the event's moneyline is not in `markets`."""
        if fact.get("mt") != "totals":
            return fact.get("closed_at")
        e, _ = self.event(fact.get("slug"))
        if e not in self.ml_close and len(self.markets) != self.seen_ml:
            snap = _values_snapshot(self.markets)
            self.seen_ml = len(snap)
            ml_close = {}
            for m in snap:
                if m.get("mt") == "moneyline" and m.get("closed_at") is not None:
                    ee, _ = self.event(m.get("slug"))
                    if ee:
                        ml_close[ee] = m["closed_at"]
            self.ml_close = ml_close
        return self.ml_close.get(e)

    def get(self, fact):
        e, date = self.event(fact.get("slug"))
        if not e:
            return None
        if e not in self.teams and len(self.markets) != self.seen:
            self._index()
        outs = self.teams.get(e) or (set(fact.get("outs") or []) if fact.get("mt") in ("moneyline", "spreads") else set())
        if not outs:
            return None
        key = (e, frozenset(outs))
        if key not in self.cache:
            self.cache[key] = self.reader.kickoff(e.split("-", 1)[0], date, outs)
        return self.cache[key]
