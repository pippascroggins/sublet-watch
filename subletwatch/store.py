"""
SQLite storage. One file, no server.

Dedupe is by content hash of (normalized title + rent + location) rather
than by URL, because the same room gets reposted under a fresh URL every
few days -- especially on Craigslist. Hashing the content means a repost
doesn't show up as new and doesn't re-notify.

Human state (contacted / dismissed) is kept in the same row and survives
every refresh, so the list stays useful rather than resetting daily.
"""

import re
import sqlite3
import hashlib
import datetime as dt
import json

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    fingerprint   TEXT PRIMARY KEY,
    source        TEXT NOT NULL,
    url           TEXT,
    title         TEXT,
    location      TEXT,
    rent          INTEGER,
    beds          INTEGER,
    available_from TEXT,
    available_to  TEXT,
    commute_min   INTEGER,
    commute_how   TEXT,
    verdict       TEXT,
    score         INTEGER,
    reasons       TEXT,
    warnings      TEXT,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    notified      INTEGER NOT NULL DEFAULT 0,
    status        TEXT NOT NULL DEFAULT 'new'
);
CREATE INDEX IF NOT EXISTS idx_score ON listings(score DESC);
CREATE INDEX IF NOT EXISTS idx_first_seen ON listings(first_seen DESC);
"""


def fingerprint(rec, fields):
    """Stable identity for a listing, resilient to reposting."""
    title = re.sub(r"[^a-z0-9]+", " ", (rec.get("title") or "").lower()).strip()
    # Collapse the marketing noise that changes between reposts.
    for filler in ("last minute specials", "no fee", "available now",
                   "must see", "price drop", "reduced"):
        title = title.replace(filler, "")
    title = re.sub(r"\s+", " ", title).strip()
    key = "|".join([
        title[:120],
        str(fields.get("rent") or ""),
        re.sub(r"[^a-z0-9]+", "", (rec.get("location") or "").lower())[:40],
    ])
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert(conn, rec, fields, result):
    """
    Insert or refresh one listing.

    Returns True if this row is newly seen (so it belongs in today's
    "new since yesterday" section), False if we already had it.
    """
    fp = fingerprint(rec, fields)
    now = dt.datetime.now().isoformat(timespec="seconds")

    existing = conn.execute(
        "SELECT fingerprint FROM listings WHERE fingerprint = ?", (fp,)
    ).fetchone()

    def iso(d):
        return d.isoformat() if d else None

    if existing:
        conn.execute(
            """UPDATE listings SET last_seen = ?, score = ?, verdict = ?,
                   reasons = ?, warnings = ?, url = COALESCE(?, url)
               WHERE fingerprint = ?""",
            (now, result["score"], result["verdict"],
             json.dumps(result["reasons"]), json.dumps(result["warnings"]),
             rec.get("url"), fp))
        return False

    conn.execute(
        """INSERT INTO listings (fingerprint, source, url, title, location,
               rent, beds, available_from, available_to, commute_min,
               commute_how, verdict, score, reasons, warnings,
               first_seen, last_seen)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (fp, rec.get("source"), rec.get("url"), rec.get("title"),
         rec.get("location"), fields.get("rent"), fields.get("beds"),
         iso(fields.get("available_from")), iso(fields.get("available_to")),
         fields.get("commute_minutes"), fields.get("commute_how"),
         result["verdict"], result["score"],
         json.dumps(result["reasons"]), json.dumps(result["warnings"]),
         now, now))
    return True


def mark_notified(conn, fingerprints):
    conn.executemany("UPDATE listings SET notified = 1 WHERE fingerprint = ?",
                     [(f,) for f in fingerprints])


def live(conn, verdicts=("match", "review"), max_age_days=21):
    """
    Listings worth showing: good verdicts, seen recently.

    A listing that stops appearing in the feeds is almost always taken,
    so anything not seen for three weeks drops off on its own.
    """
    cutoff = (dt.datetime.now() - dt.timedelta(days=max_age_days)
              ).isoformat(timespec="seconds")
    marks = ",".join("?" * len(verdicts))
    rows = conn.execute(
        f"""SELECT * FROM listings
            WHERE verdict IN ({marks})
              AND last_seen >= ?
              AND status != 'dismissed'
            ORDER BY score DESC, first_seen DESC""",
        (*verdicts, cutoff)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["reasons"] = json.loads(d["reasons"] or "[]")
        d["warnings"] = json.loads(d["warnings"] or "[]")
        out.append(d)
    return out


def set_status(conn, fp, status):
    conn.execute("UPDATE listings SET status = ? WHERE fingerprint = ?",
                 (status, fp))
    conn.commit()


def stats(conn):
    row = conn.execute(
        """SELECT COUNT(*) AS total,
                  SUM(verdict='match')  AS matches,
                  SUM(verdict='review') AS reviews,
                  SUM(verdict='reject') AS rejects
           FROM listings""").fetchone()
    return dict(row)
