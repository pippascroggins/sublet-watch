"""
Outputs: the page he bookmarks, the push notification, and a paste-ready
pack for a second opinion from Claude.

The page is one static HTML file with no build step and no JavaScript
dependencies, so it works as a local file, on GitHub Pages, or emailed
to himself.
"""

import html
import json
import datetime as dt

import requests

NTFY_URL = "https://ntfy.sh/{topic}"


# ----------------------------------------------------------------------
# Push
# ----------------------------------------------------------------------

def push(topic, title, body, click_url=None):
    """Fire one ntfy notification. Never raises -- a failed push must not
    break the run."""
    if not topic:
        return False
    try:
        headers = {"Title": title, "Priority": "default", "Tags": "house"}
        if click_url:
            headers["Click"] = click_url
        requests.post(NTFY_URL.format(topic=topic),
                      data=body.encode("utf-8"), headers=headers, timeout=10)
        return True
    except Exception:
        return False


def push_new_matches(cfg, new_rows):
    """Instant alert for high scorers. Speed is the whole point: sublets
    go to whoever messages first, not whoever evaluates best."""
    topic = (cfg.get("ntfy_topic") or "").strip()
    if not topic or not new_rows:
        return 0
    threshold = cfg.get("instant_push_score", 70)
    hot = [r for r in new_rows if r["score"] >= threshold]
    for r in hot:
        rent = f"${r['rent']}" if r["rent"] else "price unclear"
        where = r["location"] or "location unclear"
        mins = f"{r['commute_min']} min to South Station" if r["commute_min"] else ""
        body = " · ".join(x for x in (rent, where, mins) if x)
        push(topic, f"[{r['score']}] {r['title'][:60]}", body, r["url"])
    return len(hot)


# ----------------------------------------------------------------------
# Review pack -- for his own Claude Pro account
# ----------------------------------------------------------------------

def review_pack(rows, cfg, limit=25):
    """
    A compact markdown block he can paste into a Claude chat.

    This is the LLM layer, minus the API key: the pipeline does the
    deterministic work, and the judgement call on ambiguous wording
    happens in a normal Claude conversation on his existing Pro plan.
    """
    lines = [
        "I'm looking for a short-term sublet in Boston. Here are listings "
        "my filter flagged. For each, tell me: does it plausibly fit, what "
        "would you ask the lister, and which three should I message first?",
        "",
        f"- Budget: ${cfg['budget_max']}/mo max",
        f"- Must move in by: {cfg['move_in_by']}",
        f"- Need housing through: {cfg['need_through']} (later is fine)",
        "- Office is at South Station; commuting by T",
        "- Would rather live with men or in a mixed house; "
        "grad students or young professionals preferred",
        "",
        "---",
        "",
    ]
    for i, r in enumerate(rows[:limit], 1):
        rent = f"${r['rent']}/mo" if r["rent"] else "price unclear"
        window = ""
        if r["available_from"]:
            window = r["available_from"]
            window += f" to {r['available_to']}" if r["available_to"] else " onward"
        lines.append(f"**{i}. {r['title']}**")
        lines.append(f"- {rent} · {r['location'] or 'location unclear'}"
                     + (f" · ~{r['commute_min']} min to South Station"
                        if r["commute_min"] else ""))
        if window:
            lines.append(f"- Available: {window}")
        if r["warnings"]:
            lines.append(f"- Flags: {'; '.join(r['warnings'])}")
        if r["url"]:
            lines.append(f"- {r['url']}")
        lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# HTML page
# ----------------------------------------------------------------------

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="900">
<title>Sublet Watch &mdash; Boston</title>
<style>
  :root {{
    --bg: #fbfaf8; --card: #fff; --ink: #1a1a18; --muted: #6b6b66;
    --line: #e5e3dd; --good: #1f7a4d; --warn: #9a6b00; --accent: #2b5fa8;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #16161a; --card: #1e1e24; --ink: #ececea; --muted: #9a9a95;
      --line: #2e2e36; --good: #4fbf85; --warn: #d9a521; --accent: #7aa7e8;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 20px 16px 64px; background: var(--bg); color: var(--ink);
    font: 16px/1.5 ui-sans-serif, -apple-system, "Segoe UI", system-ui, sans-serif;
  }}
  .wrap {{ max-width: 760px; margin: 0 auto; }}
  h1 {{ font-size: 1.4rem; margin: 0 0 4px; letter-spacing: -.01em; }}
  .meta {{ color: var(--muted); font-size: .85rem; margin-bottom: 24px; }}
  h2 {{
    font-size: .78rem; text-transform: uppercase; letter-spacing: .09em;
    color: var(--muted); margin: 32px 0 12px; font-weight: 600;
  }}
  .card {{
    background: var(--card); border: 1px solid var(--line); border-radius: 10px;
    padding: 14px 16px; margin-bottom: 10px;
  }}
  .card.new {{ border-left: 3px solid var(--accent); }}
  .top {{ display: flex; gap: 12px; align-items: baseline; }}
  .score {{
    flex: 0 0 auto; font-variant-numeric: tabular-nums; font-weight: 700;
    font-size: 1.05rem; min-width: 2.2em;
  }}
  .s-hi {{ color: var(--good); }} .s-mid {{ color: var(--ink); }}
  .s-lo {{ color: var(--muted); }}
  .title {{ font-weight: 600; }}
  .title a {{ color: inherit; text-decoration: none; }}
  .title a:hover {{ text-decoration: underline; }}
  .facts {{
    color: var(--muted); font-size: .88rem; margin: 5px 0 0;
    display: flex; flex-wrap: wrap; gap: 4px 14px;
  }}
  ul {{ margin: 9px 0 0; padding-left: 18px; font-size: .88rem; }}
  li.good::marker {{ color: var(--good); }}
  li.warn {{ color: var(--warn); }}
  .pill {{
    display: inline-block; font-size: .7rem; text-transform: uppercase;
    letter-spacing: .05em; padding: 1px 7px; border-radius: 999px;
    border: 1px solid var(--line); color: var(--muted); margin-left: 6px;
    vertical-align: 2px;
  }}
  details {{ margin-top: 28px; }}
  summary {{ cursor: pointer; color: var(--muted); font-size: .9rem; }}
  pre {{
    white-space: pre-wrap; background: var(--card); border: 1px solid var(--line);
    border-radius: 8px; padding: 12px; font-size: .78rem; overflow-x: auto;
    margin-top: 10px;
  }}
  .empty {{ color: var(--muted); font-style: italic; }}
  footer {{
    margin-top: 40px; padding-top: 16px; border-top: 1px solid var(--line);
    color: var(--muted); font-size: .8rem;
  }}
</style>
</head>
<body><div class="wrap">
<h1>Sublet Watch &mdash; Boston</h1>
<div class="meta">
  Updated {updated} &middot; {n_match} matches, {n_review} to check &middot;
  {n_new} new since the last run &middot; budget ${budget}/mo &middot;
  move in by {move_in}
</div>

<h2>New since last run</h2>
{new_html}

<h2>All current matches</h2>
{match_html}

<h2>Needs a human look</h2>
{review_html}

<details>
<summary>Paste-ready pack for a second opinion in Claude</summary>
<pre>{pack}</pre>
</details>

<footer>
  Scores are a ranking aid, not a verdict &mdash; a 60 with the right dates
  beats an 85 in the wrong neighbourhood. Commute times are rough estimates
  to South Station, not routed directions. &ldquo;Needs a human look&rdquo;
  means a field couldn&rsquo;t be parsed, not that the listing is bad.
</footer>
</div></body></html>
"""


def _card(r, is_new=False):
    cls = "card new" if is_new else "card"
    score = r["score"]
    sc = "s-hi" if score >= 70 else ("s-mid" if score >= 50 else "s-lo")

    title = html.escape(r["title"] or "(untitled)")
    if r["url"]:
        title = (f'<a href="{html.escape(r["url"])}" target="_blank" '
                 f'rel="noopener">{title}</a>')

    facts = []
    if r["rent"]:
        facts.append(f"${r['rent']:,}/mo")
    else:
        facts.append("price unclear")
    if r["location"]:
        facts.append(html.escape(r["location"][:60]))
    if r["commute_min"]:
        facts.append(f"~{r['commute_min']} min to South Station")
    if r["available_from"]:
        w = r["available_from"]
        w += f" → {r['available_to']}" if r["available_to"] else " onward"
        facts.append(w)
    if r["beds"]:
        facts.append(f"{r['beds']} bed")

    pill = ""
    if r["verdict"] == "review":
        pill = '<span class="pill">check</span>'

    bullets = "".join(
        f'<li class="good">{html.escape(x)}</li>' for x in r["reasons"][:4]
    ) + "".join(
        f'<li class="warn">{html.escape(x)}</li>' for x in r["warnings"][:3]
    )
    bullets = f"<ul>{bullets}</ul>" if bullets else ""

    src = html.escape((r["source"] or "").replace("_", " "))
    return f"""<div class="{cls}">
  <div class="top">
    <div class="score {sc}">{score}</div>
    <div>
      <div class="title">{title}{pill}</div>
      <div class="facts">{' &middot; '.join(facts)}</div>
    </div>
  </div>
  {bullets}
  <div class="facts" style="margin-top:7px;opacity:.7">via {src}</div>
</div>"""


def _section(rows, empty_msg, is_new=False):
    if not rows:
        return f'<p class="empty">{empty_msg}</p>'
    return "\n".join(_card(r, is_new=is_new) for r in rows)


# A page nobody scrolls to the bottom of is the problem this tool was
# built to remove. These sources carry hundreds of live listings, so the
# page shows the best of each bucket and says how many it left out.
MAX_MATCHES = 40
MAX_REVIEWS = 20
MAX_NEW = 25


def _trim(rows, cap):
    """Return (shown, hidden_count). Rows arrive already sorted by score."""
    return rows[:cap], max(0, len(rows) - cap)


def render_page(rows, new_fingerprints, cfg):
    matches = [r for r in rows if r["verdict"] == "match"]
    reviews = [r for r in rows if r["verdict"] == "review"]
    new_rows = [r for r in rows if r["fingerprint"] in set(new_fingerprints)]

    shown_m, hidden_m = _trim(matches, MAX_MATCHES)
    shown_r, hidden_r = _trim(reviews, MAX_REVIEWS)
    shown_n, hidden_n = _trim(new_rows, MAX_NEW)

    def more(n, what):
        if not n:
            return ""
        return (f'<p class="empty">{n} more {what} not shown — raise the '
                f'caps in digest.py, or tighten config.yaml so fewer qualify.</p>')

    return PAGE.format(
        updated=dt.datetime.now().strftime("%a %b %d, %-I:%M %p"),
        n_match=len(matches), n_review=len(reviews), n_new=len(new_rows),
        budget=cfg["budget_max"], move_in=cfg["move_in_by"],
        new_html=_section(shown_n, "Nothing new this run.", is_new=True)
                 + more(hidden_n, "new"),
        match_html=_section(shown_m, "No matches yet — try widening the "
                                     "commute or budget in config.yaml.")
                   + more(hidden_m, "matches"),
        review_html=_section(shown_r, "Nothing pending.")
                    + more(hidden_r, "to check"),
        pack=html.escape(review_pack(shown_m + shown_r, cfg)),
    )
