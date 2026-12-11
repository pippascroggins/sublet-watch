"""Load and sanity-check config.yaml."""

import datetime as dt
import os

REQUIRED = ["budget_max", "move_in_by", "need_through", "min_stay_months",
            "max_commute_minutes", "good_commute_minutes"]

DEFAULTS = {
    "budget_comfortable": None,     # filled from budget_max below
    "min_stay_months": 4,
    "max_commute_minutes": 50,
    "good_commute_minutes": 30,
    "allow_shared_apartment": True,
    "allow_private_studio": True,
    "require_furnished": False,
    "ntfy_topic": "",
    "instant_push_score": 70,
    "sources": ["craigslist_boston_sublets", "craigslist_boston_rooms",
                "offcampus_bu", "offcampus_tufts", "offcampus_bc"],
    "roommates": {
        "exclude_female_only": True,
        "prefer_all_male": True,
        "prefer_grad_or_professional": True,
    },
}


def _as_date(value, label):
    if isinstance(value, dt.date):
        return value
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise SystemExit(
        f"config.yaml: '{label}' should be a date like 2027-01-15, got {value!r}")


def load(path="config.yaml"):
    try:
        import yaml
    except ImportError:
        raise SystemExit(
            "PyYAML isn't installed. Run:  pip install -r requirements.txt")

    if not os.path.exists(path):
        raise SystemExit(f"Can't find {path}. Run this from the project folder.")

    with open(path, "r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh) or {}

    for key, val in DEFAULTS.items():
        if key not in cfg or cfg[key] is None:
            cfg[key] = val
    # merge nested roommate defaults rather than replacing the block
    rm = dict(DEFAULTS["roommates"])
    rm.update(cfg.get("roommates") or {})
    cfg["roommates"] = rm

    missing = [k for k in REQUIRED if cfg.get(k) in (None, "")]
    if missing:
        raise SystemExit("config.yaml is missing: " + ", ".join(missing))

    cfg["move_in_by"] = _as_date(cfg["move_in_by"], "move_in_by")
    cfg["need_through"] = _as_date(cfg["need_through"], "need_through")

    if cfg["budget_comfortable"] is None:
        cfg["budget_comfortable"] = int(cfg["budget_max"] * 0.8)

    # When running on GitHub Actions the push topic comes from a repo
    # secret instead of the file, so it isn't committed to the repo.
    env_topic = os.environ.get("NTFY_TOPIC", "").strip()
    if env_topic:
        cfg["ntfy_topic"] = env_topic

    if cfg["need_through"] <= cfg["move_in_by"]:
        raise SystemExit("config.yaml: need_through must be after move_in_by")
    if cfg["good_commute_minutes"] > cfg["max_commute_minutes"]:
        raise SystemExit(
            "config.yaml: good_commute_minutes can't exceed max_commute_minutes")

    return cfg
