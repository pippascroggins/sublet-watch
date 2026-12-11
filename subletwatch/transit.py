"""
Rough door-to-door transit time to South Station, in minutes.

These are hand-built estimates for ranking only -- they are not routing
results. The point is to separate "15 minutes on the Red Line" from
"55 minutes on the B branch", which is the difference that actually
matters when you're picking a neighborhood sight-unseen.

Red Line and Silver Line run directly into South Station.
Orange Line riders get off at Downtown Crossing and walk ~5 min.
Green Line riders transfer at Park St, which costs ~10 min.
"""

import re

# neighborhood / city keyword -> (minutes, how you'd get there)
TRANSIT_TABLE = [
    # --- Walk or almost ---
    ("south station",      (3,  "you're on top of it")),
    ("fort point",         (7,  "walk")),
    ("seaport",            (12, "walk or Silver Line")),
    ("leather district",   (5,  "walk")),
    ("chinatown",          (8,  "walk")),
    ("downtown crossing",  (8,  "walk")),
    ("financial district", (8,  "walk")),
    ("beacon hill",        (18, "Red Line from Charles/MGH")),
    ("north end",          (18, "walk or Orange Line")),

    # --- South End / Back Bay ---
    ("south end",          (15, "Orange Line from Back Bay or Tufts Medical")),
    ("back bay",           (16, "Orange Line, 2 stops")),

    # --- Red Line, direct (the sweet spot) ---
    ("south boston",       (18, "Red Line from Broadway/Andrew")),
    ("southie",            (18, "Red Line from Broadway/Andrew")),
    ("andrew square",      (14, "Red Line, direct")),
    ("broadway",           (12, "Red Line, direct")),
    ("kendall",            (14, "Red Line, direct")),
    ("central square",     (17, "Red Line, direct")),
    ("cambridgeport",      (20, "Red Line from Central")),
    ("harvard square",     (21, "Red Line, direct")),
    ("harvard sq",         (21, "Red Line, direct")),
    ("porter square",      (25, "Red Line, direct")),
    ("porter sq",          (25, "Red Line, direct")),
    ("davis square",       (28, "Red Line, direct")),
    ("davis sq",           (28, "Red Line, direct")),
    ("jfk",                (16, "Red Line, direct")),
    ("savin hill",         (20, "Red Line, direct")),
    ("fields corner",      (22, "Red Line, direct")),
    ("ashmont",            (27, "Red Line, direct")),
    ("quincy",             (30, "Red Line or commuter rail")),
    ("braintree",          (36, "Red Line, direct")),
    ("alewife",            (33, "Red Line, direct")),

    # --- Orange Line -> Downtown Crossing + walk ---
    ("charlestown",        (24, "Orange Line from Community College")),
    ("sullivan square",    (24, "Orange Line")),
    ("assembly",           (26, "Orange Line")),
    ("roxbury",            (25, "Orange Line from Ruggles/Jackson Sq")),
    ("jackson square",     (26, "Orange Line")),
    ("jamaica plain",      (30, "Orange Line from Green St/Stony Brook")),
    ("stony brook",        (28, "Orange Line")),
    ("forest hills",       (32, "Orange Line, direct-ish")),
    ("roslindale",         (38, "Orange Line via Forest Hills, or commuter rail")),
    ("malden",             (32, "Orange Line, direct-ish")),
    ("medford",            (34, "Orange Line or Green Line Ext")),
    ("somerville",         (28, "Red or Orange depending on the corner")),
    ("union square",       (30, "Green Line Ext, transfer at Park")),
    ("east somerville",    (27, "Orange Line from Sullivan")),
    ("prospect hill",      (28, "Orange Line from Sullivan")),
    ("winter hill",        (33, "bus + Orange Line")),
    ("magoun",             (32, "Green Line Ext")),
    ("wellington",         (30, "Orange Line")),

    # --- Green Line (the slow ones) ---
    ("fenway",             (28, "Green Line, transfer at Park St")),
    ("longwood",           (32, "Green Line D/E, transfer at Park St")),
    ("mission hill",       (33, "Orange from Roxbury Crossing")),
    ("brookline",          (38, "Green Line C/D, transfer at Park St")),
    ("coolidge corner",    (38, "Green Line C, transfer at Park St")),
    ("allston",            (45, "Green Line B -- slow, or bus to Red Line")),
    ("brighton",           (50, "Green Line B -- slowest option here")),
    ("packard",            (47, "Green Line B")),
    ("oak square",         (55, "bus + Green Line B")),
    ("newton",             (40, "commuter rail to South Station (direct)")),
    ("west newton",        (40, "commuter rail, direct")),
    ("waltham",            (45, "commuter rail via Porter/North Station")),
    ("belmont",            (38, "bus to Harvard, then Red Line")),
    ("watertown",          (42, "bus to Harvard, then Red Line")),
    ("arlington",          (40, "bus to Alewife, then Red Line")),

    # --- Blue Line ---
    ("east boston",        (28, "Blue Line to State, then walk")),
    ("eastie",             (28, "Blue Line to State, then walk")),
    ("revere",             (38, "Blue Line")),
    ("chelsea",            (30, "Silver Line SL3, direct")),

    # --- Out of range ---
    ("worcester",          (95, "too far")),
    ("brockton",           (70, "commuter rail")),
    ("salem",              (60, "commuter rail to North Station")),
    ("duxbury",            (80, "no good transit")),
    ("groton",             (95, "no good transit")),
    ("westborough",        (75, "commuter rail")),
    ("hampton beach",      (120, "different state")),
    ("woburn",             (45, "commuter rail")),
    ("dedham",             (40, "commuter rail")),
    ("needham",            (42, "commuter rail")),
    ("framingham",         (55, "commuter rail, direct")),
    ("natick",             (50, "commuter rail, direct")),
]

# Zip codes are more reliable than neighborhood names when present.
ZIP_TABLE = {
    "02210": (7, "Fort Point, walk"),
    "02110": (6, "walk"),
    "02111": (5, "Chinatown, walk"),
    "02116": (16, "Back Bay"),
    "02118": (15, "South End"),
    "02127": (18, "South Boston, Red Line"),
    "02125": (20, "Dorchester, Red Line"),
    "02124": (26, "Dorchester, Red Line"),
    "02122": (22, "Dorchester, Red Line"),
    "02129": (24, "Charlestown, Orange Line"),
    "02130": (30, "Jamaica Plain, Orange Line"),
    "02131": (38, "Roslindale"),
    "02115": (28, "Fenway/Longwood, Green Line"),
    "02215": (28, "Fenway, Green Line"),
    "02134": (45, "Allston, Green Line B"),
    "02135": (50, "Brighton, Green Line B"),
    "02446": (38, "Brookline, Green Line C"),
    "02445": (40, "Brookline, Green Line"),
    "02139": (18, "Cambridge, Red Line"),
    "02138": (21, "Cambridge, Red Line"),
    "02140": (26, "Cambridge, Red Line"),
    "02141": (16, "East Cambridge, Red Line"),
    "02142": (14, "Kendall, Red Line"),
    "02143": (26, "Somerville, Red Line"),
    "02144": (28, "Somerville, Red Line"),
    "02145": (27, "Somerville, Orange Line"),
    "02155": (34, "Medford"),
    "02128": (28, "East Boston, Blue Line"),
    "02150": (30, "Chelsea, Silver Line"),
    "02148": (32, "Malden, Orange Line"),
    "02169": (30, "Quincy, Red Line"),
    "02171": (32, "Quincy, Red Line"),
    "02184": (36, "Braintree, Red Line"),
    "02461": (40, "Newton, commuter rail"),
    "02465": (40, "West Newton, commuter rail"),
    "02478": (38, "Belmont, bus + Red Line"),
}

UNKNOWN = (None, "couldn't tell from the listing")


def commute_minutes(text):
    """
    Best guess at minutes to South Station from a listing's location text.

    Returns (minutes, explanation). minutes is None when we can't tell --
    callers should treat that as "needs a human look", not as a rejection.
    """
    if not text:
        return UNKNOWN

    low = text.lower()

    # Zip code wins when we have one.
    for zipcode in re.findall(r"\b(\d{5})\b", low):
        if zipcode in ZIP_TABLE:
            return ZIP_TABLE[zipcode]

    # Otherwise longest matching neighborhood name wins, so that
    # "west newton" beats "newton" and "harvard square" beats nothing.
    best = None
    for needle, value in TRANSIT_TABLE:
        if needle in low:
            if best is None or len(needle) > len(best[0]):
                best = (needle, value)
    if best:
        return best[1]

    return UNKNOWN
