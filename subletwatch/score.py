"""
Turn extracted fields into a verdict and a 0-100 score.

Three verdicts:
  "match"  -- clears every hard filter, ranked by score
  "review" -- something couldn't be parsed; a human should glance at it
  "reject" -- definitively fails a hard filter

Unparseable fields never cause a reject. A listing with no price is a
"review", not a no. The cost of missing a good sublet is a month in a
hotel; the cost of an extra row to skim is five seconds.
"""

import datetime as dt


def _months_between(a, b):
    if not a or not b:
        return None
    return (b.year - a.year) * 12 + (b.month - a.month) + (b.day - a.day) / 30.0


def evaluate(fields, cfg, today=None):
    """
    fields: output of extract.extract_all
    cfg:    parsed config.yaml
    Returns dict with verdict, score, reasons, warnings.
    """
    today = today or dt.date.today()
    move_in_by = cfg["move_in_by"]
    need_through = cfg["need_through"]
    budget = cfg["budget_max"]
    comfy = cfg.get("budget_comfortable", budget * 0.8)
    rm = cfg.get("roommates", {})

    reasons, warnings, unknowns = [], [], []
    score = 0.0

    # ---------------- hard filters ----------------

    # Housemates: the lister's own stated restriction.
    if rm.get("exclude_female_only") and fields.get("female_only"):
        return {"verdict": "reject", "score": 0,
                "reasons": ["lister is looking for women only"],
                "warnings": [], "unknowns": []}

    # Rent
    rent = fields.get("rent")
    if rent is None:
        unknowns.append("rent")
    elif rent > budget:
        return {"verdict": "reject", "score": 0,
                "reasons": [f"${rent}/mo is over the ${budget} ceiling"],
                "warnings": [], "unknowns": []}

    # Commute
    mins = fields.get("commute_minutes")
    if mins is None:
        unknowns.append("location")
    elif mins > cfg["max_commute_minutes"]:
        return {"verdict": "reject", "score": 0,
                "reasons": [f"~{mins} min to South Station, over the "
                            f"{cfg['max_commute_minutes']} min cutoff"],
                "warnings": [], "unknowns": []}

    # Move-in timing
    start = fields.get("available_from")
    end = fields.get("available_to")
    if start is None:
        unknowns.append("start date")
    elif start > move_in_by:
        return {"verdict": "reject", "score": 0,
                "reasons": [f"not available until {start:%b %-d}, after the "
                            f"{move_in_by:%b %-d} deadline"],
                "warnings": [], "unknowns": []}

    # Length of stay
    span = _months_between(start, end)
    lease = fields.get("lease_months")
    effective = span if span is not None else lease
    if effective is None:
        unknowns.append("length of stay")
    elif effective < cfg["min_stay_months"]:
        return {"verdict": "reject", "score": 0,
                "reasons": [f"only ~{effective:.0f} months, under the "
                            f"{cfg['min_stay_months']} month minimum"],
                "warnings": [], "unknowns": []}

    # Housing type
    if fields.get("studio") and not cfg.get("allow_private_studio", True):
        return {"verdict": "reject", "score": 0,
                "reasons": ["studio, and you only want shared apartments"],
                "warnings": [], "unknowns": []}
    if fields.get("shared") and not cfg.get("allow_shared_apartment", True):
        return {"verdict": "reject", "score": 0,
                "reasons": ["shared apartment, and you only want a private place"],
                "warnings": [], "unknowns": []}
    if cfg.get("require_furnished") and not fields.get("furnished"):
        return {"verdict": "reject", "score": 0,
                "reasons": ["not listed as furnished"],
                "warnings": [], "unknowns": []}

    # ---------------- soft scoring ----------------

    # Rent, 30 pts
    if rent is not None:
        if rent <= comfy:
            score += 30
            reasons.append(f"${rent}/mo, comfortably under budget")
        else:
            frac = (budget - rent) / max(budget - comfy, 1)
            score += 15 + 15 * max(0.0, min(1.0, frac))
            reasons.append(f"${rent}/mo, near the top of budget")
    else:
        score += 12  # neutral-ish so unknowns still surface

    # Commute, 25 pts
    if mins is not None:
        good = cfg["good_commute_minutes"]
        how = (fields.get("commute_how") or "").strip()
        suffix = f" ({how})" if how else ""
        if mins <= good:
            score += 25
            reasons.append(f"~{mins} min to South Station{suffix}")
        else:
            frac = (cfg["max_commute_minutes"] - mins) / max(cfg["max_commute_minutes"] - good, 1)
            score += 10 + 15 * max(0.0, min(1.0, frac))
            reasons.append(f"~{mins} min commute{suffix}")
    else:
        score += 10

    # Date coverage, 25 pts
    if end is not None:
        short = _months_between(end, need_through) or 0
        if end >= need_through:
            score += 25
            reasons.append(f"covers you through {end:%b %Y}")
        elif short < 0.5:
            # a few days short is a non-event; don't cry wolf
            score += 23
            reasons.append(f"runs to {end:%b %-d}, essentially the full window")
        else:
            score += max(5, 25 - short * 6)
            unit = "month" if short < 1.5 else "months"
            warnings.append(
                f"ends {end:%b %-d} -- about {short:.0f} {unit} short of "
                f"{need_through:%b %Y}, so you'd need a bridge")
    elif start is not None:
        score += 16
        warnings.append("no end date given -- ask whether it can run through June")
    else:
        score += 8

    # Housemates, 12 pts
    if fields.get("male_signal") and rm.get("prefer_all_male"):
        score += 7
        reasons.append("lister mentions male housemates")
    if fields.get("professional_signal") and rm.get("prefer_grad_or_professional"):
        score += 5
        reasons.append("grad students / professionals mentioned")
    if fields.get("undergrad_signal"):
        score -= 4
        warnings.append("reads like an undergrad house")

    # Practicalities, 8 pts -- furnished matters a lot on a 4-week move
    if fields.get("furnished"):
        score += 5
        reasons.append("furnished")
    if fields.get("utilities_included"):
        score += 2
        reasons.append("utilities included")
    if fields.get("no_fee"):
        score += 1
        reasons.append("no broker fee")
    elif fields.get("broker_fee"):
        score -= 3
        warnings.append("mentions fees -- check for a broker fee")

    if fields.get("date_confidence") == "inferred":
        warnings.append("dates guessed from \"spring semester\" wording -- confirm them")

    # Unknowns cost points, so a listing we can fully verify outranks an
    # equivalent one we can't -- but most of them don't change the verdict.
    #
    # The university boards don't print availability dates on their
    # listing cards, so "start date unknown" is the normal case, not a
    # defect. Treating any unknown as "needs review" turned the entire
    # feed into an 800-item review queue, which is precisely the
    # scrolling problem this tool exists to remove.
    #
    # Only an unknown rent forces a review, because it's the one field
    # whose absence means a hard filter never actually ran: a listing
    # with no readable price could be $900 or $4,000, and showing it as
    # a match would be a lie about the budget.
    score -= 4 * len([u for u in unknowns if u != "rent"])
    score = int(max(0, min(100, round(score))))

    blocking = [u for u in unknowns if u == "rent"]
    verdict = "review" if blocking else "match"

    if unknowns:
        warnings.append("couldn't read: " + ", ".join(unknowns))

    return {"verdict": verdict, "score": score, "reasons": reasons,
            "warnings": warnings, "unknowns": unknowns,
            # Listings worth spending a detail-page fetch on: they look
            # good but we couldn't read their dates off the card.
            "wants_detail": bool(unknowns) and score >= 45}
