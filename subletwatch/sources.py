"""
Where listings come from.

Two kinds of source:

  * Craigslist, read through its published RSS feeds. RSS is what the
    feeds are for, so this is the intended way in -- no HTML scraping.
    The tradeoff is that the feed only carries recent items, which is
    why the schedule polls often instead of trying to backfill.

  * University off-campus housing boards, which are plain public HTML.
    These are the ones worth having: listings arrive pre-tagged with a
    lease length and a sublet/shared-housing category, which is exactly
    the filtering Facebook can't do.

Every adapter returns a list of dicts with the same keys and swallows its
own errors. One dead source must never take down the run -- if a site
changes its markup, the others still report in the morning.
"""

import re
import time
import logging
import urllib.parse
import xml.etree.ElementTree as ET

import requests

log = logging.getLogger(__name__)

UA = ("SubletWatch/1.0 (personal apartment search; "
      "contact: set CONTACT_EMAIL in config)")
TIMEOUT = 25
POLITE_DELAY = 1.5  # seconds between requests to the same host


def _get(url, accept=None):
    headers = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    if accept:
        headers["Accept"] = accept
    resp = requests.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=True)
    resp.raise_for_status()
    return resp


def _describe(exc):
    """Short, readable reason for a failed request."""
    resp = getattr(exc, "response", None)
    if resp is not None:
        return f"HTTP {resp.status_code} {resp.reason or ''}".strip()
    return f"{type(exc).__name__}: {exc}"[:200]


def _blank(source, url):
    return {
        "source": source, "url": url, "title": "", "location": "",
        "price_text": "", "lease_text": "", "beds": None, "body": "",
    }


# ----------------------------------------------------------------------
# Craigslist (RSS)
# ----------------------------------------------------------------------

# Craigslist retired its own RSS feeds. ?format=rss returns a web page
# now, not a feed, and there is no replacement address -- no amount of
# URL-guessing brings it back.
#
# That leaves two honest options, and this file takes the first:
#
#   1. Open RSS (openrss.org), a public service that renders a feed from
#      a Craigslist page. Their servers do the fetching, not ours. The
#      tradeoff is a third-party dependency that can be slow, rate
#      limited, or simply not cover a given page.
#   2. Check Craigslist by hand. It's one bookmark, and the "sublets &
#      temporary" category is small enough to skim in under a minute.
#
# What this file deliberately does NOT do is call Craigslist's internal
# search JSON. It isn't a published interface, Craigslist withdrew
# machine access on purpose, and they have a long history of enforcing
# that. Not worth the risk on a personal apartment search.
OPENRSS = "https://openrss.org/"

CRAIGSLIST_PAGES = {
    # "sub" = sublets & temporary: the densest single source of
    # Jan-start sublets in the Boston area.
    "craigslist_boston_sublets": [
        "boston.craigslist.org/search/sub",
        "www.craigslist.org/search/area/boston?cat=sub",
    ],
    # "roo" = rooms & shares: more rooms-in-apartments, which is the
    # realistic option under a $1,900 ceiling.
    "craigslist_boston_rooms": [
        "boston.craigslist.org/search/roo",
        "www.craigslist.org/search/area/boston?cat=roo",
    ],
}

CRAIGSLIST_FEEDS = {
    name: [OPENRSS + page for page in pages]
    for name, pages in CRAIGSLIST_PAGES.items()
}

# The plain Craigslist URLs, for the manual bookmark in the README.
CRAIGSLIST_BROWSE = {
    name: "https://" + pages[0] for name, pages in CRAIGSLIST_PAGES.items()
}

# RSS 1.0 / RDF, which is what Craigslist serves.
NS = {
    "rss": "http://purl.org/rss/1.0/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
}


def _try_feed(url):
    """Fetch one candidate URL and return its items, or [] if it isn't a feed."""
    try:
        resp = _get(url, accept="application/rss+xml, application/xml, text/xml")
    except Exception as exc:
        log.debug("  %s -> %s", url, exc)
        return []
    # A redirect that drops ?format=rss lands us on an HTML page, which is
    # the most likely failure. Detect it before trying to parse XML.
    head = resp.content[:400].lstrip()
    if head[:1] != b"<" or head[:9].lower().startswith(b"<!doctype"):
        log.debug("  %s -> got HTML, not a feed", url)
        return []
    try:
        root = ET.fromstring(resp.content)
    except Exception as exc:
        log.debug("  %s -> unparseable (%s)", url, exc)
        return []
    return root.findall(".//rss:item", NS) or root.findall(".//item")


def fetch_craigslist(name, urls):
    out = []
    if isinstance(urls, str):
        urls = [urls]

    items = []
    for url in urls:
        items = _try_feed(url)
        if items:
            log.debug("%s: using %s", name, url)
            break
        time.sleep(0.5)

    if not items:
        log.warning("%s: none of %d candidate feed URLs returned items. "
                    "Craigslist may have changed its feed format -- see "
                    "CRAIGSLIST_FEEDS in subletwatch/sources.py",
                    name, len(urls))
        return out

    for item in items:
        def text(tag):
            el = item.find(f"rss:{tag}", NS)
            if el is None:
                el = item.find(tag)
            return (el.text or "").strip() if el is not None else ""

        title = text("title")
        if not title:
            continue
        link = text("link") or item.get(
            "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}about", "")
        rec = _blank(name, link)
        rec["title"] = title
        rec["body"] = text("description")
        # Craigslist puts the neighborhood in the title as a trailing
        # parenthetical: "Studio sublet (Cambridge)".
        m = re.search(r"\(([^)]{2,40})\)\s*$", title)
        rec["location"] = m.group(1) if m else ""
        rec["price_text"] = title  # the price is in the title
        out.append(rec)

    log.info("%s: %d listings", name, len(out))
    return out


# ----------------------------------------------------------------------
# University off-campus housing boards (Off Campus Partners platform)
# ----------------------------------------------------------------------

# These boards all run the same software, so one adapter covers them.
# "extras-Furnished" is a useful default filter: on a four-week
# relocation, unfurnished is mostly a non-starter.
OCP_BOARDS = {
    "offcampus_bu":           "https://offcampus.bu.edu",
    "offcampus_tufts":        "https://offcampus.tufts.edu",
    "offcampus_bc":           "https://offcampushousing.bc.edu",
    # Northeastern runs the same platform on a different hostname.
    "offcampus_northeastern": "https://aptsearch.northeastern.edu",
}

# How many result pages to walk per board.
#
# This matters more than it looks. Page 1 of these boards is sorted by
# the site's own default, which puts large property-management listings
# -- mostly 12-month leases -- at the top. The student sublets that are
# the entire reason for using these boards sit several pages back. Only
# reading page 1 means collecting exactly the listings we then throw
# away for being 12-month leases.
OCP_MAX_PAGES = 8


def fetch_ocp(name, base):
    """
    Scrape one Off Campus Partners board.

    Deliberately loose: it finds links to /housing/property/... and reads
    the text around each one, rather than depending on exact class names.
    Class names churn; the URL shape has been stable. If a board starts
    returning zero, that's the signal to look at its markup -- not a
    reason for the whole run to fail.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        log.warning("%s: beautifulsoup4 not installed", name)
        return []

    out, seen = [], set()
    paths = ["/housing"] + [f"/housing/page-{n}"
                            for n in range(2, OCP_MAX_PAGES + 1)]
    pages_read = 0

    for path in paths:
        url = urllib.parse.urljoin(base, path)
        try:
            resp = _get(url)
        except Exception as exc:
            if path == "/housing":
                # If the first page fails, the rest will too. Say why at
                # warning level -- this is the line that explains a run
                # with 0 listings (e.g. "403 Forbidden" when a site
                # blocks GitHub's servers).
                log.warning("%s: could not load %s -- %s", name, url,
                            _describe(exc))
                break
            log.debug("%s: %s (%s)", name, url, exc)
            continue
        pages_read += 1

        soup = BeautifulSoup(resp.text, "html.parser")
        anchors = soup.select('a[href*="/housing/property/"]')
        if not anchors:
            if path == "/housing":
                log.warning("%s: no property links found -- markup may have "
                            "changed, or the board may require a login", name)
            else:
                log.debug("%s: %s empty, stopping pagination", name, path)
            break  # past the last page of results, or the board is dead

        before = len(seen)
        for a in anchors:
            href = urllib.parse.urljoin(base, a.get("href", ""))
            if href in seen:
                continue
            seen.add(href)

            # Walk up to the card that contains this link so we pick up
            # the price / beds / lease text shown alongside it.
            card = a
            for _ in range(4):
                if card.parent is None:
                    break
                card = card.parent
                if len(card.get_text(" ", strip=True)) > 60:
                    break
            blob = card.get_text(" ", strip=True)

            rec = _blank(name, href)
            rec["title"] = a.get_text(" ", strip=True) or blob[:120]
            rec["body"] = blob
            rec["price_text"] = blob
            # These boards print the lease length verbatim, e.g. "5 Month Lease".
            m = re.search(r"(\d{1,2})\s*Month\s*Lease", blob, re.I)
            rec["lease_text"] = m.group(0) if m else ""
            m = re.search(r"(\d{1,2})\s*Bed", blob, re.I)
            rec["beds"] = int(m.group(1)) if m else None
            # Street address with a zip is the best location signal we get.
            m = re.search(r"([\w .'-]+,\s*[A-Za-z .]+,\s*[A-Z]{2}\s*\d{5})", blob)
            rec["location"] = m.group(1) if m else rec["title"]
            out.append(rec)

        if len(seen) == before:
            # Every link on this page was one we already had, which means
            # the site is serving the same page again rather than
            # paginating. Stop instead of fetching seven identical pages.
            log.debug("%s: %s added nothing new, stopping", name, path)
            break

        time.sleep(POLITE_DELAY)

    log.info("%s: %d listings across %d page(s)", name, len(out), pages_read)
    return out


# ----------------------------------------------------------------------

def fetch_detail(rec):
    """
    Fetch one listing's own page and return its text.

    Listing cards don't carry availability dates; the detail pages do
    ("Available January 01, 2027", "Lease ends 5/31/27"). Fetching every
    detail page would mean a thousand requests a run, so this is only
    called for the handful of promising listings whose dates we couldn't
    read off the card -- cheap filter first, expensive lookup second.

    Returns "" on any failure; the caller keeps the card-level data.
    """
    url = rec.get("url") or ""
    if not url.startswith("http"):
        return ""
    try:
        from bs4 import BeautifulSoup
        resp = _get(url)
        soup = BeautifulSoup(resp.text, "html.parser")
    except Exception as exc:
        log.debug("detail %s: %s", url, exc)
        return ""

    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    main = soup.find("main") or soup.find(id="content") or soup.body or soup
    text = main.get_text(" ", strip=True)
    # Detail pages carry a lot of site boilerplate; the listing itself is
    # near the top, and 6k characters is well past where it ends.
    return text[:6000]


def enrich(records, limit=60):
    """Fetch detail pages for up to `limit` records, appending to body."""
    done = 0
    for rec in records:
        if done >= limit:
            break
        extra = fetch_detail(rec)
        if extra:
            rec["body"] = (rec.get("body", "") + " | " + extra).strip(" |")
            rec["enriched"] = True
            done += 1
        time.sleep(POLITE_DELAY * 0.5)
    log.info("fetched %d detail page(s) for date information", done)
    return done


def fetch(source_names):
    """Run the named sources and return one combined list."""
    listings = []
    for name in source_names:
        if name in CRAIGSLIST_FEEDS:
            listings += fetch_craigslist(name, CRAIGSLIST_FEEDS[name])
            time.sleep(POLITE_DELAY)
        elif name in OCP_BOARDS:
            listings += fetch_ocp(name, OCP_BOARDS[name])
        else:
            log.warning("unknown source in config: %s", name)
    return listings


def available_sources():
    return sorted(list(CRAIGSLIST_FEEDS) + list(OCP_BOARDS))
