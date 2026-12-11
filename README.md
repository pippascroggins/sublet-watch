# Sublet Watch — Boston

Watches Boston sublet listings, throws out everything that doesn't fit,
and keeps a ranked page of the ones that do.

Built for a specific search: move in by **Jan 15 2027**, need somewhere
through roughly **end of June**, **$1,900/month** ceiling, commuting to
**South Station**, would rather live with men or in a mixed house,
ideally with grad students or young professionals.

All of that lives in `config.yaml` and can be changed by editing numbers.

---

## The two-minute version

Two ways to run it. Pick one.

**A. On your own laptop** — simplest to understand, but it only checks
for new listings while the laptop is awake and you've run it.

**B. On GitHub, automatically** — checks every 30 minutes on its own,
gives you a web page that updates itself, and costs nothing. A bit more
setup the first time. **This is the one worth doing**, because the whole
point is catching listings in the first hour they're posted.

---

## Option A — run it on your laptop

You need Python. On a Mac it's already there. On Windows, install it
from <https://python.org/downloads> and **tick "Add Python to PATH"** on
the first screen of the installer.

Then, once:

```
pip install -r requirements.txt
```

Then any time you want to check:

- **Mac:** double-click `check-now.command`
- **Windows:** double-click `check-now.bat`

A page opens with everything it found. Run it again whenever; it
remembers what it has already shown you.

If double-clicking doesn't work, open Terminal (Mac) or Command Prompt
(Windows), `cd` into this folder, and run `python3 run.py --open`.

---

## Option B — run it automatically on GitHub

1. Make a free account at <https://github.com> if you don't have one.
2. Make a new **private** repository called `sublet-watch`.
3. Upload every file from this folder into it (GitHub's web uploader
   handles drag-and-drop; drag the whole folder in).
4. Go to **Settings → Pages**. Under "Build and deployment", set
   Source = `Deploy from a branch`, Branch = `main`, folder = `/docs`.
   Save.

   **If Pages says "Upgrade or make this repository public":** that's
   expected on a free account — GitHub Pages only serves private repos
   on paid plans. Either make the repo public (nothing in here is
   secret, as long as `ntfy_topic` stays blank in `config.yaml` and
   lives in an Actions secret instead), or keep it private and deploy
   through Cloudflare Pages or Netlify, both of which serve from a
   private GitHub repo for free. Everything else in this setup is
   unaffected either way.
5. Go to **Actions**, click `Sublet Watch` in the sidebar, then
   **Run workflow**. The first run takes about a minute.

You now have a web page that refreshes itself every 30 minutes.
Bookmark it on your phone. The URL looks like:

```
https://<your-github-username>.github.io/sublet-watch/
```

### Phone notifications (optional, 2 minutes, free)

Good sublets go fast, so a daily check is often too slow. To get a push
the moment something strong appears:

1. Install the **ntfy** app (iPhone or Android).
2. In the app, subscribe to a topic — make up something no one would
   guess, like `boston-sublet-7f3k9q`.
3. In your repo: **Settings → Secrets and variables → Actions →
   New repository secret**. Name it `NTFY_TOPIC`, value is that same
   topic name.

That's it. No account, no API key.

---

## Before you hand this to someone else

Run this first:

```
python3 run.py --check-sources
```

It reports how many listings each source returns and saves nothing. Every
source should show a non-zero count and a sample title. If one shows `0`,
fix or disable it **before** handing the tool over — a run that finds
nothing looks identical to a broken tool, and whoever you gave it to
probably can't tell the difference.

Then run it for real a couple of times over a day or two, so the page
has actual listings on it when they first open it.

---

## Changing what it looks for

Open `config.yaml`. It's plain text with comments. The settings people
actually end up changing:

| Setting | What it does |
|---|---|
| `budget_max` | Hard ceiling. Anything above it is dropped. |
| `move_in_by` | Listings that can't start by this date are dropped. |
| `need_through` | Listings ending earlier still show, flagged as needing a bridge. |
| `max_commute_minutes` | Hard cutoff on rough transit time to South Station. |
| `min_stay_months` | Drops the 1-month and weekly rentals. |
| `require_furnished` | Set to `true` to see only furnished places. |

**If you're seeing too few listings**, raise `max_commute_minutes` to 60
or `budget_max` a little, and re-run. **Too many**, lower
`good_commute_minutes` to 25 so the close ones rank higher.

---

## What it watches

- **University off-campus housing boards** — BU, Tufts, BC and
  Northeastern. These are the good ones, and they're the backbone of
  this tool: listings arrive already tagged with a lease length and a
  sublet/shared-housing category, and students leaving for a spring
  semester abroad are the main source of January-to-May sublets in this
  city. Each board is walked several pages deep on purpose — see below.
- **Craigslist Boston** — `sublets & temporary` and `rooms & shares`,
  via Open RSS. See the caveat below.

### Why the boards are read several pages deep

Page 1 of these boards is sorted by the site's own default, which puts
large property-management listings — mostly 12-month leases — at the
top. The student sublets this tool exists to find sit several pages
back. Reading only page 1 collects precisely the listings that then get
filtered out for being 12-month leases, and reports a confident zero.

`OCP_MAX_PAGES` in `subletwatch/sources.py` controls the depth. Eight is
a reasonable default; raise it if matches look thin.

The boards share a lot of inventory with each other (they all syndicate
the same landlord listings), so expect heavy overlap between them. That
is handled — deduplication is by listing content, not URL, so the same
room on three boards is stored once.

### The Craigslist caveat

**Craigslist removed its own RSS feeds and has not brought them back.**
`?format=rss` returns a web page now, not a feed. There is no
replacement address.

So Craigslist is read through [Open RSS](https://openrss.org), a public
service that renders a feed from a Craigslist page. Their servers do the
fetching. It works, but it's someone else's free service — it can be
slow, rate limited, or not cover a particular page.

**If `--check-sources` shows 0 for the Craigslist sources, that's the
expected failure, not a bug in this tool.** Comment them out in
`config.yaml` and check Craigslist by hand instead:

- <https://boston.craigslist.org/search/sub> — sublets & temporary
- <https://boston.craigslist.org/search/roo> — rooms & shares

The `sub` category is small enough to skim in under a minute. Worth
doing once a day regardless of what the tool reports, since it's the
one source where a good listing can appear and vanish the same morning.

What this tool deliberately does **not** do is call Craigslist's
internal search JSON. It isn't a published interface, Craigslist
withdrew machine access on purpose, and they have a history of enforcing
that. Not worth it on a personal apartment search.

To turn a source off, put a `#` in front of its line in `config.yaml`.

---

## How it decides

Every listing gets one of three verdicts:

- **match** — cleared every hard filter. Ranked by score.
- **check** — something couldn't be read (usually no start date). Shown
  anyway, because a missing field is not a reason to hide a listing.
- dropped — failed a hard filter: over budget, too far, starts too late,
  too short, or the lister said they want women only.

The score (0–100) weighs rent, commute, how much of the window it
covers, furnished, utilities, and whether the lister mentions male
housemates or grad students / professionals.

**Treat the score as a sort order, not a judgement.** A 60 with the right
dates beats an 85 in the wrong neighbourhood.

### The gender filter, precisely

It matches the **lister's own words** — phrases like "female tenants
only", "girls preferred", "all-male apartment". It never infers anything
about anyone from names, photos, or anything else. Listings asking for
women only are dropped; listings mentioning male housemates get a small
bump; everything else is unaffected, which means mixed houses rank
normally.

---

## Getting a second opinion from Claude

There's no API key anywhere in this project, on purpose — a Claude Pro
subscription doesn't include API access, and setting up separate API
billing for this would be silly.

Instead, each run writes `docs/review-pack.md`, and the same text sits
at the bottom of the results page under *"Paste-ready pack for a second
opinion in Claude."* Copy it into a normal Claude chat and ask which
three to message first, or what to ask a particular lister. That uses
the Pro plan exactly as it's meant to be used.

---

## When something breaks

**"No listings came back from any source."** Run
`python3 run.py --dry-run`. If that works, the code is fine and a
website changed its markup or its URL. Check `subletwatch/sources.py`.

**One source returns 0 but others work.** Normal and survivable — a
board may have changed its HTML or started requiring a login. Comment it
out in `config.yaml` and carry on.

**Checking everything still works:** `python3 run.py --selftest` runs the
parsers against 17 real listings and prints a pass/fail table. If that's
green, the filtering logic is sound.

---

## A thing the tool can't solve for you

Spring-semester sublets overwhelmingly run **January to mid-May**, but
you need somewhere through **June or July**. That gap is real, and no
amount of filtering makes it go away. Three ways out, in rough order of
how well they tend to work:

1. **Ask for a longer end date up front.** Many student listers are
   flexible about June — they just wrote "spring semester" because that's
   how they think about the calendar. It costs one message to ask.
2. **Target Jan 1 → Aug 31.** Boston's leases turn over on September 1,
   so landlords find that end date unusually easy to say yes to.
3. **Plan a short bridge** for June. Least pleasant, but it keeps the
   best January options open rather than ruling them out.

Listings that end before `need_through` are flagged, not hidden, for
exactly this reason.
