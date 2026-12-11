"""
Runs the parsers over real listing text and prints a pass/fail table.

Run with:  python3 tests/test_parsers.py
"""

import sys
import os
import datetime as dt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from subletwatch import extract, score, transit          # noqa: E402
from tests.fixtures import FIXTURES, PRICES, BEDS        # noqa: E402

TODAY = dt.date(2026, 12, 11)

CFG = {
    "budget_max": 1900,
    "budget_comfortable": 1500,
    "move_in_by": dt.date(2027, 1, 15),
    "need_through": dt.date(2027, 6, 30),
    "min_stay_months": 4,
    "max_commute_minutes": 50,
    "good_commute_minutes": 30,
    "allow_shared_apartment": True,
    "allow_private_studio": True,
    "require_furnished": False,
    "roommates": {
        "exclude_female_only": True,
        "prefer_all_male": True,
        "prefer_grad_or_professional": True,
    },
}


def run_one(label, title, location, lease_text):
    price = PRICES.get(label, "")
    beds = BEDS.get(label)
    blob = f"{title} {price}"
    fields = extract.extract_all(
        title=blob, location=location, lease_text=lease_text, beds=beds
    )
    # the real pipeline injects these the same way
    mins, how = transit.commute_minutes(f"{location} {title}")
    fields["commute_minutes"] = mins
    fields["commute_how"] = how
    # re-run date parse pinned to the test date for reproducibility
    s, e, c = extract.parse_window(f"{blob} {lease_text}", today=TODAY)
    fields["available_from"], fields["available_to"], fields["date_confidence"] = s, e, c
    result = score.evaluate(fields, CFG, today=TODAY)
    return fields, result


def main():
    passed = failed = 0
    rows = []

    for label, title, location, lease_text, want in FIXTURES:
        fields, result = run_one(label, title, location, lease_text)
        problems = []

        if "rent" in want and fields["rent"] != want["rent"]:
            problems.append(f"rent {fields['rent']} != {want['rent']}")
        if "verdict" in want and result["verdict"] != want["verdict"]:
            problems.append(f"verdict {result['verdict']} != {want['verdict']}")
        if "covers_june" in want:
            end = fields["available_to"]
            got = bool(end and end >= CFG["need_through"])
            if got != want["covers_june"]:
                problems.append(f"covers_june {got} != {want['covers_june']}")

        ok = not problems
        passed += ok
        failed += (not ok)
        rows.append((ok, label, fields, result, problems))

    width = max(len(r[1]) for r in rows)
    for ok, label, fields, result, problems in rows:
        mark = "PASS" if ok else "FAIL"
        rent = f"${fields['rent']}" if fields["rent"] else "  ? "
        mins = fields["commute_minutes"]
        mins_s = f"{mins:>3}m" if mins is not None else "  ?m"
        s = fields["available_from"]
        e = fields["available_to"]
        dates = f"{s:%b %d}" if s else "   ?  "
        dates += f" -> {e:%b %Y}" if e else " -> ?       "
        print(f"{mark}  {label:<{width}}  {rent:>6} {mins_s}  {dates}  "
              f"{result['verdict']:<6} {result['score']:>3}")
        if problems:
            for p in problems:
                print(f"      ^ {p}")

    print(f"\n{passed} passed, {failed} failed")

    print("\n--- what the digest would actually say for the top matches ---")
    scored = [(r[3]["score"], r[1], r[2], r[3]) for r in rows
              if r[3]["verdict"] == "match"]
    for sc, label, fields, result in sorted(scored, reverse=True)[:5]:
        print(f"\n[{sc}] {label}")
        for reason in result["reasons"]:
            print(f"   + {reason}")
        for warn in result["warnings"]:
            print(f"   ! {warn}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
