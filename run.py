#!/usr/bin/env python3
"""
Sublet Watch -- one run of the whole pipeline.

    python3 run.py              fetch, score, write the page, push alerts
    python3 run.py --dry-run    same thing on bundled sample listings,
                                no network at all (good first check)
    python3 run.py --selftest   just run the parser tests
    python3 run.py --open       write the page and open it in a browser

Exit code is 0 on success even when some sources fail, so a scheduled run
doesn't report failure just because one website changed its markup.
"""

import argparse
import logging
import sys
import os
import webbrowser

from subletwatch import config, sources, extract, score, store, digest, transit

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "listings.db")
OUT_PATH = os.path.join(HERE, "docs", "index.html")
PACK_PATH = os.path.join(HERE, "docs", "review-pack.md")

log = logging.getLogger("subletwatch")


def sample_listings():
    """Bundled real listing text, so --dry-run exercises everything."""
    sys.path.insert(0, HERE)
    from tests.fixtures import FIXTURES, PRICES, BEDS
    out = []
    for label, title, location, lease_text, _ in FIXTURES:
        out.append({
            "source": "sample_data",
            "url": f"https://example.invalid/{label}",
            "title": f"{title} {PRICES.get(label, '')}".strip(),
            "location": location,
            "price_text": PRICES.get(label, ""),
            "lease_text": lease_text,
            "beds": BEDS.get(label),
            "body": "",
        })
    return out


def score_one(rec, cfg):
    """Extract and score a single record. Returns (fields, result)."""
    fields = extract.extract_all(
        title=rec.get("title", ""),
        body=rec.get("body", ""),
        location=rec.get("location", ""),
        beds=rec.get("beds"),
        lease_text=rec.get("lease_text", ""),
    )
    mins, how = transit.commute_minutes(
        " ".join([rec.get("location", ""), rec.get("title", "")]))
    fields["commute_minutes"] = mins
    fields["commute_how"] = how
    return fields, score.evaluate(fields, cfg)


def process(listings, cfg, conn, use_detail=True):
    """
    Two passes.

    First, score everything on what the listing card says -- cheap, no
    extra requests. Then take the promising ones whose dates we couldn't
    read, fetch their own pages, and score them again with the real
    dates. Filtering before enriching keeps this to a few dozen extra
    requests instead of a thousand.
    """
    scored = []
    for rec in listings:
        fields, result = score_one(rec, cfg)
        scored.append([rec, fields, result])

    if use_detail:
        candidates = [row for row in scored if row[2].get("wants_detail")]
        candidates.sort(key=lambda row: row[2]["score"], reverse=True)
        limit = cfg.get("detail_fetch_limit", 60)
        if candidates:
            log.info("looking up dates for the %d most promising unknowns",
                     min(limit, len(candidates)))
            recs = [row[0] for row in candidates[:limit]]
            sources.enrich(recs, limit=limit)
            for row in candidates[:limit]:
                if row[0].get("enriched"):
                    row[1], row[2] = score_one(row[0], cfg)

    new_fps, counts = [], {"match": 0, "review": 0, "reject": 0}
    for rec, fields, result in scored:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        is_new = store.upsert(conn, rec, fields, result)
        if is_new and result["verdict"] in ("match", "review"):
            new_fps.append(store.fingerprint(rec, fields))

    conn.commit()
    return new_fps, counts


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="use bundled sample listings, no network")
    ap.add_argument("--selftest", action="store_true",
                    help="run the parser tests and exit")
    ap.add_argument("--open", action="store_true",
                    help="open the page when done")
    ap.add_argument("--no-detail", action="store_true",
                    help="skip the detail-page lookups (faster, but dates "
                         "stay unknown for most listings)")
    ap.add_argument("--check-sources", action="store_true",
                    help="report how many listings each source returns, and "
                         "exit without saving anything")
    ap.add_argument("--config", default=os.path.join(HERE, "config.yaml"))
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(message)s")

    if args.selftest:
        sys.path.insert(0, HERE)
        from tests.test_parsers import main as t
        return t()

    cfg = config.load(args.config)

    if args.check_sources:
        # Hand-off check: prove every source is alive before anyone relies
        # on it. A source returning 0 is the one failure mode that makes
        # the whole tool look broken while reporting success.
        print("Checking each source. This takes a few seconds.\n")
        worst = 0
        for name in cfg["sources"]:
            try:
                got = sources.fetch([name])
            except Exception as exc:
                print(f"  {name:<28} ERROR  {exc}")
                worst = 2
                continue
            if got:
                sample = (got[0]["title"] or "")[:52]
                print(f"  {name:<28} {len(got):>4}   e.g. {sample}")
            else:
                print(f"  {name:<28}    0   <-- returned nothing")
                worst = max(worst, 1)
        print()
        if worst == 0:
            print("All sources alive. Safe to hand over.")
        elif worst == 1:
            print("At least one source returned nothing. If the others look\n"
                  "healthy you can comment the dead one out in config.yaml;\n"
                  "if Craigslist is the one that's empty, check\n"
                  "CRAIGSLIST_FEEDS in subletwatch/sources.py.")
        else:
            print("A source raised an error. Re-run with -v for detail.")
        return 0

    if args.dry_run:
        log.info("dry run: using bundled sample listings")
        listings = sample_listings()
    else:
        log.info("fetching from: %s", ", ".join(cfg["sources"]))
        listings = sources.fetch(cfg["sources"])

    if not listings:
        if os.environ.get("GITHUB_ACTIONS"):
            # Shows as a yellow warning on the run in the Actions tab, so
            # an empty run no longer looks identical to a healthy one.
            print("::warning title=No listings::Every source returned 0 "
                  "listings, so the page was not updated. See the "
                  "'Check the listings' step for the reason.")
        log.error("No listings came back from any source.")
        log.error("Try:  python3 run.py --dry-run   to check the rest works.")
        log.error("If that's fine, a source URL or its markup has changed.")
        return 0  # not a crash; tomorrow's run may well succeed

    log.info("got %d listings", len(listings))

    conn = store.connect(DB_PATH)
    new_fps, counts = process(listings, cfg, conn,
                              use_detail=not args.no_detail and not args.dry_run)
    log.info("%d match, %d need a look, %d filtered out (%d new)",
             counts.get("match", 0), counts.get("review", 0),
             counts.get("reject", 0), len(new_fps))

    rows = store.live(conn)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        fh.write(digest.render_page(rows, new_fps, cfg))
    with open(PACK_PATH, "w", encoding="utf-8") as fh:
        fh.write(digest.review_pack(rows, cfg))
    log.info("wrote %s", OUT_PATH)

    new_rows = [r for r in rows if r["fingerprint"] in set(new_fps)]
    pushed = digest.push_new_matches(cfg, new_rows)
    if pushed:
        log.info("pushed %d instant alert(s)", pushed)
        store.mark_notified(conn, [r["fingerprint"] for r in new_rows])
        conn.commit()

    conn.close()

    if args.open:
        webbrowser.open("file://" + OUT_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
