"""Local PGL lifecycle webhook relay, Discord delivery, and map-break decisions."""

import argparse
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from . import discord_hooks, final_veto
from . import flyquest_veto
from .events import init_journal, open_journal, record, stage_rows
from .inplay import conditional_fair, fitted_prior
from .model import ROOT
from .paper import now
from .trade import STATE, initialize, shared_client, trade

PORT = 18762
UNTIL = datetime.fromisoformat("2026-12-14T08:00:00+00:00")  # Midnight Pacific after the final.
KINDS = ("game_start", "map_end", "game_finish", "result_correction")


def health(db, key, value):
    with db:
        db.execute(
            """INSERT INTO health VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value
               WHERE health.value<>excluded.value""",
            (key, str(value)),
        )


def relay_server(path, key, port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/health":
                self.send_error(404)
                return
            with open_journal(path) as db:
                data = dict(db.execute("SELECT key,value FROM health"))
                data["pending_hooks"] = db.execute(
                    "SELECT count(*) FROM events WHERE received=0"
                ).fetchone()[0]
                data["pending_discord"] = db.execute(
                    "SELECT count(*) FROM events WHERE discord IS NULL"
                ).fetchone()[0]
            data.update(service="singapore-live-watch", pid=os.getpid())
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(data).encode())

        def do_POST(self):
            if self.path not in ["/hooks/" + kind for kind in KINDS]:
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 16384:
                    self.send_error(400)
                    return
                body = self.rfile.read(length)
                signature = hmac.digest(key, body, "sha256").hex()
                if not hmac.compare_digest(
                    self.headers.get("X-Signature", ""), signature
                ):
                    self.send_error(403)
                    return
                event = json.loads(body)
                with open_journal(path) as db:
                    row = db.execute(
                        "SELECT payload FROM events WHERE id=? AND kind=?",
                        (event["id"], self.path.split("/")[-1]),
                    ).fetchone()
                    if not row or json.loads(row[0]) != event:
                        self.send_error(409)
                        return
                    db.execute(
                        "UPDATE events SET received=1 WHERE id=?", (event["id"],)
                    )
            except (ValueError, KeyError):
                self.send_error(400)
                return
            self.send_response(204)
            self.end_headers()

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def post_local(client, url, key, body, kind):
    raw = body.encode()
    response = client.post(
        f"{url}/hooks/{kind}",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Signature": hmac.digest(key, raw, "sha256").hex(),
        },
    )
    response.raise_for_status()


def notice(e):
    a, b = e["teams"]
    score = "–".join(map(str, e["score"]))
    if e["kind"] == "game_start":
        text = f"Match started · {a} vs {b} (BO{e['bo']})"
    elif e["kind"] == "result_correction":
        if e["status"] == "end":
            scores = ", ".join(
                f"{m['map'].removeprefix('de_')} " + "–".join(map(str, m["rounds"]))
                for m in e["maps"]
            )
            text = f"Result correction · {a} {score} {b} · Final map scores {scores}"
        else:
            text = f"Result correction · match is live · {a} {score} {b}"
    elif e["kind"] == "game_finish":
        text = f"Match finished · {a} {score} {b}"
        if e["consistent"]:
            text += f" · winner {e['teams'][e['score'].index(max(e['score']))]}"
            if e["disputed"]:
                text += " · PGL revised earlier scores"
        else:
            text += " · official map totals require review"
    else:
        m = e["maps"][e["number"] - 1]
        rounds = "–".join(map(str, m["rounds"]))
        text = f"Map {m['number']} ended · {a} {rounds} {b} on {m['map'].removeprefix('de_')} · {m['winner']} won"
        if (
            e["consistent"]
            and e["status"] == "live"
            and e["number"] == len(e["maps"])
            and not e["disputed"]
        ):
            fair = conditional_fair(e, fitted_prior())
            text += f"\nSeries {score} · Model gives {a} {fair['p']:.1%} to win ({fair['low']:.1%}–{fair['high']:.1%} across scenarios)."
    label = f"Stage {e['stage']}" if e["stage"] < 4 else "Playoffs"
    observed = datetime.fromtimestamp(e["observed"], now().tzinfo).strftime(
        "%H:%M:%S UTC"
    )
    return (
        f"PGL Singapore Major · {label} · {e['round']}\n{text}\nObserved {observed}."
        + (" Catch-up observation." if not e["timely"] else "")
    )


def worker(stop, path, role, step):
    with open_journal(path) as db, httpx.Client(timeout=10) as client:
        while not stop.is_set():
            try:
                delay = step(db, client)
                health(db, role + "_error", "")
            except Exception as exc:  # noqa: BLE001 — isolate workers so a feed failure cannot stop polling.
                # Exception text can contain authenticated URLs or private account responses.
                status = getattr(getattr(exc, "response", None), "status_code", None)
                health(
                    db,
                    role + "_error",
                    f"{type(exc).__name__} {status or ''} at {now().isoformat()}",
                )
                delay = 8
                if status == 429:
                    delay = max(
                        delay, float(exc.response.headers.get("retry-after", "15"))
                    )
            stop.wait(delay)


def watch(execute):
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "events.sqlite3"
    key = secrets.token_bytes(32)
    with open_journal(path) as db:
        init_journal(db)
    server = relay_server(path, key, PORT)  # Binding also prevents duplicate watchers.
    url = f"http://127.0.0.1:{PORT}"
    settings = discord_hooks.settings()
    hook = None
    stop = threading.Event()
    venue = shared_client() if execute else None

    def poll(db, client):
        all_rows, stamps = [], {}
        for stage in range(1, 5):
            rows, stamps[stage] = stage_rows(client, stage)
            all_rows.extend(rows)
        timestamp = time.time()
        record(db, all_rows, stamps, timestamp)
        starts = [
            datetime.fromisoformat(g["start"]).timestamp()
            for g in all_rows
            if g["status"] == "upcoming"
        ]
        upcoming = [s for s in starts if s >= timestamp]
        health(
            db,
            "next_start_utc",
            datetime.fromtimestamp(min(upcoming), now().tzinfo).isoformat()
            if upcoming
            else "",
        )
        active = any(
            g["status"] == "live" or (g["status"] == "end" and not g["consistent"])
            for g in all_rows
        ) or any(
            -7200 < s - timestamp < 1200 for s in starts
        )
        delay = 6 if active else 90
        health(db, "poll_interval_s", delay)
        return delay

    def deliver_local(db, client):
        for r in db.execute(
            "SELECT * FROM events WHERE received=0 ORDER BY rowid LIMIT 20"
        ).fetchall():
            post_local(client, url, key, r["payload"], r["kind"])
        return 1

    def deliver_discord(db, client):
        nonlocal hook
        for r in db.execute(
            "SELECT * FROM events WHERE received=1 AND discord IS NULL ORDER BY rowid LIMIT 10"
        ).fetchall():
            if hook is None:
                hook = discord_hooks.incoming(client, settings)
            mid = discord_hooks.deliver(
                db, client, settings, hook, r["id"], notice(json.loads(r["payload"]))
            )
            if not mid:
                break
            with db:
                db.execute("UPDATE events SET discord=? WHERE id=?", (mid, r["id"]))
        return 2

    def decide(db, client):
        def record_quote(candidate, evidence):
            with db:
                db.execute(
                    "INSERT INTO map_quotes VALUES(?,?,?,?,?)",
                    (
                        candidate["event_id"],
                        now().isoformat(),
                        candidate["ticker"],
                        candidate["side"],
                        json.dumps(evidence),
                    ),
                )

        rows = db.execute(
            """SELECT e.*,coalesce(a.n,0) AS tries FROM events e
            LEFT JOIN attempts a ON a.id=e.id WHERE received=1 AND decision IS NULL
            AND coalesce(a.retry_at,0)<=? ORDER BY e.rowid DESC LIMIT 20""",
            (time.time(),),
        ).fetchall()
        for r in rows:
            event = json.loads(r["payload"])
            result = {"state": "recorded"}
            if (
                event["kind"] == "map_end"
                and event["timely"]
                and not event["disputed"]
                and event["consistent"]
                and event["status"] == "live"
                and event["bo"] > 1
            ):
                result = {
                    "fair": conditional_fair(event, fitted_prior()),
                    "state": "expired",
                }
                if 0 <= time.time() - event["observed"] <= 90:
                    with open_journal(STATE / "orders.sqlite3") as orders:
                        initialize(orders)
                        trader = venue or shared_client()
                        receipt = trade(
                            orders,
                            client,
                            trader,
                            execute,
                            map_event=event,
                            record_quote=record_quote,
                        )
                        result.update(
                            state=(
                                "filled"
                                if receipt and receipt["debit_c"]
                                else "checked"
                            ),
                            receipt=receipt,
                            checks=r["tries"] + 1,
                        )
                    if receipt is None and time.time() - event["observed"] < 82:
                        with db:
                            db.execute(
                                "INSERT OR REPLACE INTO attempts VALUES(?,?,?)",
                                (event["id"], time.time() + 7, r["tries"] + 1),
                            )
                        continue
            with db:
                db.execute(
                    "UPDATE events SET decision=? WHERE id=?",
                    (json.dumps(result), event["id"]),
                )
        return 1

    with open_journal(path) as db:
        health(db, "mode", "live" if execute else "preview")
        health(db, "watch_until", UNTIL.isoformat())
    threads = [threading.Thread(target=server.serve_forever, daemon=True)]
    for role, fn in (
        ("poll", poll),
        ("local", deliver_local),
        ("discord", deliver_discord),
        ("decisions", decide),
        ("final_veto", lambda db, client: final_veto.step(db, client, execute)),
        ("flyquest_veto", flyquest_veto.step),
        ("flyquest_react", lambda db, client: flyquest_veto.react(db, client, execute)),
        ("simulation", refresh_tournament),
    ):
        threads.append(
            threading.Thread(target=worker, args=(stop, path, role, fn), daemon=True)
        )
    for thread in threads:
        thread.start()
    try:
        while now() < UNTIL and all(t.is_alive() for t in threads):
            stop.wait(3)
    finally:
        stop.set()
        server.shutdown()
        server.server_close()


def refresh_tournament(db, client):
    latest = db.execute(
        "SELECT max(rowid) FROM events WHERE received=1 AND simulation=0"
    ).fetchone()[0]
    if latest is not None:
        # Compute off the feed thread; newer events stay pending for the next snapshot.
        result = subprocess.run(
            [sys.executable, "-m", "analysis.singapore_kalshi.live"],
            cwd=ROOT,
            capture_output=True,
            check=False,
            timeout=3600,
        )
        if result.returncode:
            raise RuntimeError("Tournament simulation needs refresh")
        with db:
            db.execute(
                "UPDATE events SET simulation=1 WHERE received=1 AND rowid<=?",
                (latest,),
            )
        health(db, "last_simulation", now().isoformat())
    return 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if now() < UNTIL:
        watch(args.execute)
