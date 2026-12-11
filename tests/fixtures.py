"""
Real listing text, copied from live Craigslist Boston and the BU / BC
off-campus housing boards in Nov-Dec 2026.

These are the actual shapes the parsers have to survive -- en-dash price
ranges, "plus fees", per-bedroom vs whole-unit pricing, "spring
semester" instead of dates, and the lister's own housemate wording.
Each entry carries what a human says the right answer is.
"""

# (label, title, location, lease_text, expectation)
FIXTURES = [
    (
        "harvard_dec_to_june",
        "Jan-June Fully Furnished Close to Harvard Sq",
        "Cambridge/Belmont",
        "",
        {"rent": 1260, "verdict": "match", "covers_june": True},
    ),
    (
        "longwood_2br_whole_unit",
        "Furnished 2BR ap. Dec 1 2026 to June 30 2027",
        "Brookline",
        "",
        {"rent": 1600, "verdict": "match", "covers_june": True},
    ),
    (
        "south_end_oct_to_may",
        "Spacious sublet in South End, October to May (maybe longer)",
        "South End",
        "",
        {"rent": 1500, "verdict": "match", "covers_june": False},
    ),
    (
        "female_only_berklee",
        "Female subletter wanted, room near Berklee",
        "Boston",
        "",
        {"verdict": "reject", "because": "female only"},
    ),
    (
        "bc_female_tenants_only",
        "Spacious room in beautiful home near BC, BU; 65Bus to Longwood "
        "Medical area. Female tenants only",
        "100 Nottinghill Road, Boston, MA 02135",
        "7 Month Lease",
        {"verdict": "reject", "because": "female only"},
    ),
    (
        "brighton_spring_semester",
        "FURNISHED BEDROOM AVAILABLE January 1, 2027 Spring Semester",
        "231 Foster Street, Boston, MA 02135",
        "5 Month Lease",
        {"rent": 1200, "verdict": "match", "covers_june": False},
    ),
    (
        "brighton_spring_renovated",
        "SPRING SEMESTER, FURNISHED BEDROOM IN RENOVATED HOUSE IN GREAT "
        "LOCATION. ALL UTILITIES INCLUDED",
        "231 Foster St, Brighton, MA 02135",
        "5 Month Lease",
        {"rent": 1200, "verdict": "match", "covers_june": False},
    ),
    (
        "june_start_too_late",
        "153 Foster St, Sublet June 2027 - Aug 2027",
        "153 Foster St Apt 1, Brighton, MA 02135",
        "3 Month Lease",
        {"verdict": "reject", "because": "starts after the Jan 15 deadline"},
    ),
    (
        "april_start_too_late",
        "Sunny Furnished Room Available April 1st 2027 Near Porter Square "
        "Red Line",
        "315 Beacon St, Somerville, MA 02143",
        "5 Month Lease",
        {"verdict": "reject", "because": "starts after the Jan 15 deadline"},
    ),
    (
        "one_month_too_short",
        "Room for Rent in Beautiful Brighton House",
        "21 Peaceable St, Boston, MA 02135",
        "1 Month Lease",
        {"verdict": "reject", "because": "shorter than 4 months"},
    ),
    (
        "over_budget_spring",
        "SPRING SUBLET - Spacious Apartment with Parking",
        "Duck Village, Somerville",
        "",
        {"verdict": "reject", "because": "over budget"},
    ),
    (
        "cambridgeport_no_dates",
        "1Bed1Bath MagazineSt - MemorialDr Cambridgeport, heat and water "
        "included",
        "Cambridgeport, Cambridge MA",
        "6 Month Lease",
        {"rent": 1680, "verdict": "match", "because": "date unknown, ranked lower"},
    ),
    (
        "somerville_bedrooms_range",
        "Last Minute Specials! Deluxe, Furnished Bedrooms minutes to "
        "Harvard, MIT!",
        "11 Elm Street, Somerville, MA 02144",
        "4 Month Lease",
        {"rent": 1000, "verdict": "match", "because": "date unknown, ranked lower"},
    ),
    (
        "brighton_studio_at_ceiling",
        "Furnished Studio Parking AC Pool Laundry",
        "1415 Commonwealth Ave Apt 502, Brighton, MA 02135",
        "6 Month Lease",
        {"rent": 1895, "verdict": "match", "because": "date unknown, ranked lower"},
    ),
    (
        "worcester_weekly",
        "Weekly quiet room",
        "Worcester",
        "",
        {"verdict": "reject", "because": "way too far"},
    ),
    (
        "display_artifact_price",
        "Deluxe, Furnished bedrooms near Tufts, Harvard, MIT, BU",
        "762 Broadway, Somerville, MA 02144",
        "12 Month Lease",
        {"rent": None, "verdict": "review", "because": "no readable price, so budget was never checked"},
    ),
    (
        "all_male_apartment",
        "Spring 2027 Sublet (January-May) - furnished bedroom in a "
        "4-bedroom, all-male apartment, grad students",
        "70 Chester Street, Boston, MA 02134",
        "4 Month Lease",
        {"rent": 1300, "verdict": "match", "covers_june": False},
    ),
]

# Prices that only appear in the listing text, not the title, keyed by label.
PRICES = {
    "harvard_dec_to_june": "$1,260",
    "longwood_2br_whole_unit": "$3,200",
    "south_end_oct_to_may": "$1,500",
    "female_only_berklee": "$1,500",
    "bc_female_tenants_only": "$1,215/bedroom total monthly",
    "brighton_spring_semester": "$1,200/bedroom plus fees",
    "brighton_spring_renovated": "$1,200 - $1,600/bedroom",
    "june_start_too_late": "$7,650 total monthly",
    "april_start_too_late": "$1,200/bedroom plus fees",
    "one_month_too_short": "$1,900/bedroom",
    "over_budget_spring": "$3,400",
    "cambridgeport_no_dates": "$1,680 total monthly",
    "somerville_bedrooms_range": "$1,000 – $1,250/bedroom",
    "brighton_studio_at_ceiling": "$1,895 plus fees",
    "worcester_weekly": "$259",
    "display_artifact_price": "$1 – $1/bedroom",
    "all_male_apartment": "$1,300 /Bedroom",
}

BEDS = {
    "longwood_2br_whole_unit": 2,
    "june_start_too_late": 5,
    "brighton_spring_renovated": 7,
    "all_male_apartment": 4,
    "somerville_bedrooms_range": 1,
}
