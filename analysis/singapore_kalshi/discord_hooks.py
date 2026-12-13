"""Deliver tournament events to the existing Discord channel's incoming webhook."""

import time

from dotenv import dotenv_values

from .model import ROOT

API = "https://discord.com/api/v10"
HOOK_NAME = "PGL Singapore Major"


def settings():
    config = dotenv_values(ROOT.parent / "sports-sim/.env", interpolate=False)
    return config["DISCORD_CHANNEL_ID"], {
        "Authorization": "Bot " + config["DISCORD_BOT_TOKEN"]
    }


def incoming(client, config, *, create=False):
    channel, headers = config
    who = client.get(API + "/users/@me", headers=headers)
    who.raise_for_status()
    url = API + f"/channels/{channel}/webhooks"
    response = client.get(url, headers=headers)
    response.raise_for_status()
    owned = [
        h
        for h in response.json()
        if h["name"] == HOOK_NAME
        and h["type"] == 1
        and (h.get("user") or {}).get("id") == who.json()["id"]
    ]
    if not owned and create:
        response = client.post(url, headers=headers, json={"name": HOOK_NAME})
        response.raise_for_status()
        owned = [response.json()]
    if (
        len(owned) != 1
        or owned[0]["channel_id"] != channel
        or not owned[0].get("token")
    ):
        raise RuntimeError("Singapore Discord webhook configuration requires review")
    return owned[0]["id"], owned[0]["token"]


def send(client, config, hook, text, eid):
    channel, _ = config
    hook_id, token = hook
    res = client.post(
        API + f"/webhooks/{hook_id}/{token}",
        params={"wait": "true"},
        json={
            "allowed_mentions": {"parse": []},
            "embeds": [{"description": text, "footer": {"text": eid}}],
        },
    )
    # Keep the token-bearing request URL out of errors.
    if res.status_code != 200:
        raise RuntimeError(f"Discord webhook delivery HTTP {res.status_code}")
    value = res.json()
    if (
        value["webhook_id"] != hook_id
        or value["channel_id"] != channel
        or not value["id"]
    ):
        raise ValueError("Discord webhook receipt mismatch")
    return value["id"]


def recover(client, config, hook_id, eid, since):
    """Look up a lost acknowledgement before retrying an external message."""
    channel, headers = config
    after = str(max(0, (int(since * 1000) - 10000 - 1420070400000) << 22))
    for _ in range(30):
        res = client.get(
            API + f"/channels/{channel}/messages",
            headers=headers,
            params={"limit": 100, "after": after},
        )
        res.raise_for_status()
        page = res.json()
        for message in page:
            if message.get("webhook_id") == hook_id and any(
                x.get("footer", {}).get("text") == eid
                for x in message.get("embeds", [])
            ):
                return message["id"]
        if len(page) < 100:
            return None
        end = max(int(m["id"]) for m in page)
        if end <= int(after):
            break
        after = str(end)
    raise RuntimeError("Discord acknowledgement history incomplete")


def deliver(db, client, config, hook, eid, text):
    with db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute(
            "SELECT started,receipt FROM discord_attempts WHERE id=?", (eid,)
        ).fetchone()
        if not prior:
            db.execute(
                "INSERT INTO discord_attempts VALUES(?,?,NULL)", (eid, time.time())
            )
    if prior and prior["receipt"]:
        return prior["receipt"]
    mid = None
    if prior:
        mid = recover(client, config, hook[0], eid, prior["started"])
        if not mid and time.time() - prior["started"] < 15:
            return None
    if not mid:
        with db:
            db.execute(
                "UPDATE discord_attempts SET started=? WHERE id=?", (time.time(), eid)
            )
        mid = send(client, config, hook, text, eid)
    with db:
        db.execute("UPDATE discord_attempts SET receipt=? WHERE id=?", (mid, eid))
    return mid
