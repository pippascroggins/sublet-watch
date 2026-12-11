"""
Pull structured fields out of messy listing text.

Design rule that matters: when a field can't be parsed confidently we
return None and mark the listing low-confidence. We never guess a value
and then filter on the guess. In a market this tight, wrongly dropping a
good listing costs far more than showing one extra to glance at, so
"unknown" always survives to the review pile.
"""

import re
import datetime as dt

# Normalize the various dashes listings use in ranges.
DASHES = "‐‑‒–—―−"


def _norm(text):
    if not text:
        return ""
    out = text
    for d in DASHES:
        out = out.replace(d, "-")
    return re.sub(r"\s+", " ", out)


# ----------------------------------------------------------------------
# Rent
# ----------------------------------------------------------------------

# Anything outside this band is a listing-site display artifact
# (we saw real "$1 - $1/bedroom" and "$0" rows), not a real rent.
PLAUSIBLE_MIN = 300
PLAUSIBLE_MAX = 12000

_MONEY = r"\$\s?([\d,]+(?:\.\d{2})?)"


def _money_values(text):
    vals = []
    for raw in re.findall(_MONEY, text):
        try:
            vals.append(int(round(float(raw.replace(",", "")))))
        except ValueError:
            continue
    return vals


def parse_rent(text, beds=None):
    """
    Return (monthly_rent_per_person, note) or (None, reason).

    Handles the shapes that actually show up:
      "$1,200"                       -> 1200
      "$1,000 - $1,250/bedroom"      -> 1000  (low end, already per bed)
      "$1,850 plus fees"             -> 1850
      "$7,650 total monthly" + 5 bed -> 1530  (divided out)
      "$450/week"                    -> 1949  (annualized / 12)
      "$0" / "$1 - $1/bedroom"       -> None  (display artifact)
    """
    t = _norm(text)
    low = t.lower()
    vals = [v for v in _money_values(t) if PLAUSIBLE_MIN <= v <= PLAUSIBLE_MAX]
    if not vals:
        return None, "no usable price in the listing"

    weekly = bool(re.search(r"/\s?w(ee)?k|per week|weekly", low))
    daily = bool(re.search(r"/\s?day|per day|day-?use|nightly", low))
    per_bed = bool(re.search(r"/\s?bed|per bed|/\s?bedroom|a bedroom", low))
    total = bool(re.search(r"total monthly|total rent|whole (apt|unit|apartment)", low))

    amount = min(vals)  # low end of any range -- the optimistic read

    if daily:
        return None, "priced per day, not a rental"
    if weekly:
        # 52 weeks / 12 months
        return int(round(amount * 52 / 12)), "converted from a weekly rate"

    if per_bed:
        return amount, "already per bedroom"

    if total and beds and beds > 1:
        return int(round(amount / beds)), f"${amount} total split {beds} ways"

    # No per-bed marker, but a big number with several beds is clearly a
    # whole-unit price (e.g. $7,650 for a 5 bed).
    if beds and beds > 1 and amount > 3000:
        return int(round(amount / beds)), f"${amount} looks like whole-unit, split {beds} ways"

    return amount, "taken as the monthly rent"


# ----------------------------------------------------------------------
# Lease length
# ----------------------------------------------------------------------

def parse_lease_months(text):
    """Return lease length in months, or None."""
    t = _norm(text).lower()
    m = re.search(r"(\d{1,2})\s*(?:-|\s)?\s*month(?:s)?\s*lease", t)
    if m:
        return int(m.group(1))
    m = re.search(r"lease[:\s]*(\d{1,2})\s*month", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,2})\s*month(?:s)?\b", t)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 24:
            return n
    if re.search(r"month[\s-]?to[\s-]?month|monthly basis", t):
        return 1
    return None


# ----------------------------------------------------------------------
# Dates
# ----------------------------------------------------------------------

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))

# Academic shorthand. Listings say "spring semester" far more often than
# they give real dates, and it reliably means mid-Jan to mid-May.
SEASONS = {
    "spring semester": ((1, 15), (5, 20)),
    "spring sublet":   ((1, 15), (5, 20)),
    "spring 2027":     ((1, 15), (5, 20)),
    "2nd semester":    ((1, 15), (5, 20)),
    "second semester": ((1, 15), (5, 20)),
    "summer":          ((6, 1),  (8, 31)),
    "fall":            ((9, 1),  (12, 31)),
}


def _last_day(year, month):
    if month == 12:
        return dt.date(year, 12, 31)
    return dt.date(year, month + 1, 1) - dt.timedelta(days=1)


def _mk(year, month, day):
    try:
        return dt.date(year, month, day)
    except ValueError:
        return _last_day(year, month)


def _mk_end(year, month, day=None):
    """
    End of a range. A month named with no day means the END of that month:
    "Jan-June" runs through June 30, not June 28. Getting this wrong makes
    a listing that exactly covers the window look one day short.
    """
    if day is None:
        return _last_day(year, month)
    return _mk(year, month, day)


def parse_window(text, today=None):
    """
    Return (available_from, available_to, confidence).

    confidence is "explicit" when real dates were found, "inferred" for
    academic shorthand, "open" for available-now with no end, and None
    when nothing could be read.
    """
    today = today or dt.date.today()
    t = _norm(text)
    low = t.lower()

    def year_for(month, hinted=None):
        """
        Pick the year that puts this month closest to today, preferring the
        future on a tie.

        Naively picking "the next occurrence" breaks on listings posted a
        little while ago: a post saying "October to May" read in December
        means last October, not next October. Nearest-to-today handles
        both directions.
        """
        if hinted:
            return hinted
        best, best_dist = None, None
        for y in (today.year - 1, today.year, today.year + 1):
            dist = abs((_mk(y, month, 15) - today).days)
            # strict < means a later year wins ties, i.e. prefer the future
            if best_dist is None or dist < best_dist:
                best, best_dist = y, dist
        return best

    hinted_years = [int(y) for y in re.findall(r"\b(20\d{2})\b", low)]
    hint = hinted_years[0] if hinted_years else None
    hint_end = hinted_years[-1] if hinted_years else None

    # --- numeric range: 11/1-8/31 or 1/1/2027 - 6/30/2027 ---
    m = re.search(
        r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\s*(?:-|to|thru|through|until)\s*"
        r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", low)
    if m:
        m1, d1, y1, m2, d2, y2 = m.groups()
        y1 = int(y1) + 2000 if y1 and len(y1) == 2 else (int(y1) if y1 else year_for(int(m1), hint))
        y2 = int(y2) + 2000 if y2 and len(y2) == 2 else (int(y2) if y2 else None)
        start = _mk(y1, int(m1), int(d1))
        if y2 is None:
            y2 = y1 if int(m2) >= int(m1) else y1 + 1
        end = _mk(y2, int(m2), int(d2))
        return start, end, "explicit"

    # --- month-name range: "Dec 1 2026 to June 30 2027", "Jan-June", "Jan-May" ---
    m = re.search(
        rf"\b({_MONTH_RE})\.?\s*(\d{{1,2}})?(?:,?\s*(20\d{{2}}))?\s*"
        rf"(?:-|to|thru|through|until|till)\s*"
        rf"({_MONTH_RE})\.?\s*(\d{{1,2}})?(?:,?\s*(20\d{{2}}))?", low)
    if m:
        mo1, d1, y1, mo2, d2, y2 = m.groups()
        n1, n2 = MONTHS[mo1], MONTHS[mo2]
        y1 = int(y1) if y1 else year_for(n1, hint)
        y2 = int(y2) if y2 else (y1 if n2 >= n1 else y1 + 1)
        start = _mk(y1, n1, int(d1) if d1 else 1)
        end = _mk_end(y2, n2, int(d2) if d2 else None)
        return start, end, "explicit"

    # --- single start date: "available January 1, 2027", "1/1/2027" ---
    m = re.search(rf"\b({_MONTH_RE})\.?\s*(\d{{1,2}})(?:st|nd|rd|th)?,?\s*(20\d{{2}})?", low)
    if m:
        mo, d, y = m.groups()
        n = MONTHS[mo]
        start = _mk(int(y) if y else year_for(n, hint), n, int(d))
        end = None
        # a trailing "till Feb 2027" style end
        m2 = re.search(rf"(?:till|until|through|thru)\s*({_MONTH_RE})\.?\s*(20\d{{2}})?", low)
        if m2:
            n2 = MONTHS[m2.group(1)]
            y2 = int(m2.group(2)) if m2.group(2) else (start.year if n2 >= n else start.year + 1)
            end = _mk_end(y2, n2)
        return start, end, "explicit"

    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b", low)
    if m:
        return _mk(int(m.group(3)), int(m.group(1)), int(m.group(2))), None, "explicit"

    # --- academic shorthand ---
    for phrase, ((sm, sd), (em, ed)) in SEASONS.items():
        if phrase in low:
            sy = hint or year_for(sm)
            ey = hint_end or (sy if em >= sm else sy + 1)
            return _mk(sy, sm, sd), _mk(ey, em, ed), "inferred"

    # --- "available now" ---
    if re.search(r"\bavail(?:able)?\s*(?:now|immediately)|\bnow\b|asap", low):
        return today, None, "open"

    return None, None, None


# ----------------------------------------------------------------------
# Housemates
# ----------------------------------------------------------------------

# These match the lister's own words about who they want. They are not
# inferences about anybody.
FEMALE_ONLY = [
    r"female\s+(?:tenants?|subletters?|roommates?|students?)\s+only",
    r"females?\s+only", r"women\s+only", r"woman\s+only",
    r"girls?\s+only", r"girls?\s+preferred", r"female\s+preferred",
    r"all[\s-]?female", r"all[\s-]?girls?", r"female\s+subletter\s+wanted",
    r"looking\s+for\s+a?\s*female", r"seeking\s+female",
]
MALE_SIGNAL = [
    r"all[\s-]?male", r"males?\s+only", r"male\s+preferred",
    r"male\s+roommates?", r"guys?\s+only", r"all[\s-]?guys?",
    r"male\s+subletter", r"looking\s+for\s+a?\s*male", r"seeking\s+male",
]
PRO_SIGNAL = [
    r"young\s+professionals?", r"working\s+professionals?", r"professionals?\s+only",
    r"grad\s+students?", r"graduate\s+students?", r"phd", r"post[\s-]?doc",
    r"med\s+students?", r"law\s+students?", r"mba", r"residents?\s+and\s+fellows?",
    r"professional\s+household",
]
UNDERGRAD_SIGNAL = [r"undergrad", r"freshman", r"sophomore", r"dorm"]


def _any(patterns, text):
    return [p for p in patterns if re.search(p, text)]


def parse_household(text):
    """Return a dict of housemate signals found in the lister's own wording."""
    low = _norm(text).lower()
    return {
        "female_only": bool(_any(FEMALE_ONLY, low)),
        "male_signal": bool(_any(MALE_SIGNAL, low)),
        "professional_signal": bool(_any(PRO_SIGNAL, low)),
        "undergrad_signal": bool(_any(UNDERGRAD_SIGNAL, low)),
    }


# ----------------------------------------------------------------------
# Misc flags
# ----------------------------------------------------------------------

def parse_beds(text):
    t = _norm(text).lower()
    m = re.search(r"(\d{1,2})\s*(?:bed|bd|br)\b", t)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 12:
            return n
    if re.search(r"\bstudio\b", t):
        return 0
    return None


def parse_flags(text):
    low = _norm(text).lower()
    return {
        "furnished": bool(re.search(r"furnish", low)),
        "studio": bool(re.search(r"\bstudio\b", low)),
        "shared": bool(re.search(r"shared housing|roommate|housemate|room in|bedroom in|private bedroom|room for rent", low)),
        "no_fee": bool(re.search(r"no\s*fee|fee[\s-]?free", low)),
        "broker_fee": bool(re.search(r"broker fee|plus fees|fee:", low)),
        "utilities_included": bool(re.search(r"utilities included|all included|incl\.? utilities|heat included", low)),
        "parking": bool(re.search(r"parking", low)),
        "laundry": bool(re.search(r"laundry|washer", low)),
    }


def extract_all(title, body="", location="", beds=None, lease_text=""):
    """Run every parser over a listing and return one flat dict."""
    blob = " | ".join(x for x in (title, location, lease_text, body) if x)
    beds = beds if beds is not None else parse_beds(blob)
    rent, rent_note = parse_rent(blob, beds=beds)
    start, end, conf = parse_window(blob)
    out = {
        "beds": beds,
        "rent": rent,
        "rent_note": rent_note,
        "lease_months": parse_lease_months(lease_text or blob),
        "available_from": start,
        "available_to": end,
        "date_confidence": conf,
    }
    out.update(parse_household(blob))
    out.update(parse_flags(blob))
    return out
