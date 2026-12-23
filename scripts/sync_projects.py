#!/usr/bin/env python3
"""Add a project card to projects.html for any public repo not already listed.

Run by .github/workflows/sync-projects.yml. Safe to run manually too:
    python3 scripts/sync_projects.py
"""
import html as htmllib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

# Settings. In a workflow GITHUB_REPOSITORY_OWNER is always set, so a copy of
# this script works for whoever owns the repo. SKIP_REPOS is comma-separated.
USERNAME = os.environ.get("SYNC_USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "codemastervy"
SKIP_REPOS = {USERNAME, f"{USERNAME}.github.io"} | {
    name.strip() for name in os.environ.get("SKIP_REPOS", "").split(",") if name.strip()}
PROJECTS_FILE = Path(__file__).resolve().parent.parent / "projects.html"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

GRID_CLOSE = "        </div>\n      </div>\n    </section>"

THUMBS_DIR = PROJECTS_FILE.parent / "assets" / "thumbs"
EMPTY_THUMB = '<div class="project-thumb"></div>'


def thumb_html(name, title):
    """The card's header image, if one has been dropped into assets/thumbs.

    A card only gets an image when a file named after the repo exists there
    (`assets/thumbs/<repo>.png`, `.jpg` or `.webp`). Nothing is downloaded:
    add the file by hand and the next run wires it in.
    """
    for ext in ("png", "jpg", "jpeg", "webp"):
        if (THUMBS_DIR / f"{name}.{ext}").is_file():
            return (f'<div class="project-thumb"><img src="assets/thumbs/{name}.{ext}" '
                    f'alt="{title} screenshot" loading="lazy"></div>')
    return EMPTY_THUMB


def fetch_page(page):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USERNAME}
    # Authenticated requests get a 5,000/hour rate limit tied to this repo's
    # token instead of the 60/hour limit shared by every unauthenticated
    # caller on GitHub's runner IPs.
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=created&page={page}",
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_repos():
    """Every public repo, 100 at a time."""
    repos, page = [], 1
    while True:
        batch = fetch_page(page)
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def text(value):
    """Repo metadata as safe HTML: a "<" in a description must not become markup."""
    return htmllib.escape(value or "", quote=True)


def description(repo):
    return text(repo["description"] or f"See the {repo['name']} repository on GitHub for details.")


def chips_html(repo):
    tags = repo.get("topics") or ([repo["language"]] if repo.get("language") else [])
    return "".join(f'<span class="chip">{text(title_case(t))}</span>' for t in tags[:3] or ["Project"])


def existing_repo_names(html):
    return set(re.findall(rf'github\.com/{USERNAME}/([\w.-]+)"', html))


def format_date(created_at):
    year, month = created_at[:4], int(created_at[5:7])
    return f"{MONTHS[month - 1]} {year} to Present"


# Words .title() gets wrong ("Ha Tv App", "Typescript").
SPECIAL_WORDS = {"tv": "TV", "ha": "HA", "rov": "ROV", "smb": "SMB", "nas": "NAS", "api": "API",
                 "ui": "UI", "ios": "iOS", "macos": "macOS", "pwa": "PWA", "typescript": "TypeScript",
                 "javascript": "JavaScript", "github": "GitHub", "obs": "OBS", "dns": "DNS", "arc": "ARC",
                 "nvr": "NVR", "dvd": "DVD", "html": "HTML", "css": "CSS", "hacs": "HACS", "ci": "CI"}


def title_case(name):
    words = re.sub(r"[-_]+", " ", name).split()
    return " ".join(SPECIAL_WORDS.get(w.lower(), w[:1].upper() + w[1:].lower()) for w in words)


def app_link_html(repo):
    """A link to the running app, for repos whose GitHub "website" is set."""
    url = (repo.get("homepage") or "").strip()
    if not url.startswith("https://"):
        return ""
    return (f'<a class="repo-link" href="{text(url)}" target="_blank" rel="noopener">Open the app →</a>\n'
            f'            ')


def infer_category(repo):
    """Pick the filter bucket a new repo belongs in.

    The filter buttons on projects.html are driven by each card's
    data-category, so a card without one is invisible to every filter except
    "Everything". Matched against topics first (they're deliberate), then
    language, then a default of "systems" -- the safest bucket, since an
    uncategorised repo here is far more often infrastructure than an app.
    """
    topics = {t.lower() for t in (repo.get("topics") or [])}
    language = (repo.get("language") or "").lower()

    media_signals = {"video", "video-editing", "design", "obs", "streaming",
                     "photography", "drone", "audio"}
    app_signals = {"ios", "macos", "swift", "swiftui", "android", "app",
                   "game", "gamedev", "unity", "flutter", "react-native",
                   "web-app", "pwa"}
    leadership_signals = {"leadership", "teaching", "mentoring", "community"}

    if topics & leadership_signals:
        return "leadership"
    if topics & media_signals:
        return "media"
    if topics & app_signals:
        return "app-dev"
    if language in {"swift", "kotlin", "dart", "c#", "objective-c"}:
        return "app-dev"
    return "systems"


def build_card(repo):
    name = repo["name"]
    title = title_case(name)
    date = format_date(repo["created_at"])
    # data-autogen marks this card as safe to refresh on a later run. Cards
    # without it have been written or edited by hand -- several of those have
    # much better copy than the repo's one-line GitHub description, so a
    # blanket description sync would actively downgrade the page.
    return (
        f'          <div class="project-card" data-category="{infer_category(repo)}" data-autogen="true">\n'
        f'            {thumb_html(name, title)}\n'
        f'            <h4>{title}</h4>\n'
        f'            <div class="project-date">{date}</div>\n'
        f'            <p>{description(repo)}</p>\n'
        f'            <div class="chip-row">{chips_html(repo)}</div>\n'
        f'            {app_link_html(repo)}<a class="repo-link" href="https://github.com/{USERNAME}/{name}" '
        f'target="_blank" rel="noopener">View on GitHub →</a>\n'
        f'          </div>\n'
    )


CARD_RE = re.compile(
    r'<div class="project-card"(?P<attrs>[^>]*)>(?P<body>.*?)\n          </div>\n',
    re.DOTALL,
)


def refresh_autogen_cards(html, repos_by_name):
    """Bring script-generated cards back in line with their repo metadata.

    Scoped to data-autogen cards on purpose: a description improved on GitHub
    should reach the site, but hand-curated copy must never be clobbered.
    """
    updated = []

    def replace(match):
        attrs, body = match.group("attrs"), match.group("body")
        if 'data-autogen="true"' not in attrs:
            return match.group(0)
        m = re.search(rf'github\.com/{USERNAME}/([\w.-]+)"', body)
        if not m:
            return match.group(0)
        repo = repos_by_name.get(m.group(1))
        if not repo:
            return match.group(0)

        new_body = body
        # Replacements are functions, not strings: re.sub reads "\\" in a string as an escape.
        new_body = re.sub(r"<p>.*?</p>", lambda _: f"<p>{description(repo)}</p>", new_body, count=1, flags=re.DOTALL)
        new_body = re.sub(
            r'<div class="chip-row">.*?</div>',
            lambda _: f'<div class="chip-row">{chips_html(repo)}</div>',
            new_body, count=1, flags=re.DOTALL,
        )
        new_body = re.sub(r"<h4>.*?</h4>", f"<h4>{title_case(repo['name'])}</h4>", new_body, count=1)
        # The app link follows the repo's "website" field: added, changed or removed.
        new_body = re.sub(r'<a class="repo-link" href="[^"]*"[^>]*>Open the app →</a>\n\s*', "", new_body)
        new_body = new_body.replace(
            f'<a class="repo-link" href="https://github.com/{USERNAME}/',
            f'{app_link_html(repo)}<a class="repo-link" href="https://github.com/{USERNAME}/', 1)
        # An image added to assets/thumbs after the card was generated.
        if EMPTY_THUMB in new_body:
            new_body = new_body.replace(
                EMPTY_THUMB, thumb_html(repo["name"], title_case(repo["name"])), 1)
        # Category can change as topics are added to a repo over time.
        new_attrs = re.sub(
            r'data-category="[^"]*"',
            f'data-category="{infer_category(repo)}"',
            attrs, count=1,
        )
        if new_body != body or new_attrs != attrs:
            updated.append(repo["name"])
        return f'<div class="project-card"{new_attrs}>{new_body}\n          </div>\n'

    return CARD_RE.sub(replace, html), updated


def sync_filter_counts(html):
    """Recompute every filter badge from the cards actually on the page.

    The old version only rewrote "Everything", so the other four badges drifted
    and had stopped adding up: they read 3/3/2/1 against a grid of 12 cards.
    The front-end recomputes these at runtime too; keeping the markup correct
    means the page is right before any JavaScript runs.
    """
    categories = re.findall(r'<div class="project-card"[^>]*data-category="([^"]+)"', html)
    total = html.count('<div class="project-card"')

    def repl(match):
        head, filt, label, _old = match.group(1), match.group(2), match.group(3), match.group(4)
        n = total if filt == "all" else categories.count(filt)
        return f'{head}data-filter="{filt}">{label}<span class="filter-count">{n}</span>'

    return re.sub(
        r'(<button class="filter-btn(?: active)?" (?:aria-pressed="[a-z]+" )?)data-filter="([^"]+)">([^<]*)<span class="filter-count">(\d+)</span>',
        repl,
        html,
    )


def main(dry_run=False):
    original = PROJECTS_FILE.read_text(encoding="utf-8")
    html = original
    known = existing_repo_names(html)

    repos = fetch_repos()
    repos_by_name = {r["name"]: r for r in repos}
    new_repos = [
        r for r in repos
        if not r["fork"] and not r.get("archived") and r["name"] not in SKIP_REPOS and r["name"] not in known
    ]

    if new_repos:
        cards = "".join(build_card(r) for r in new_repos)
        if GRID_CLOSE not in html:
            raise SystemExit("Could not find the project-grid closing anchor. "
                             "projects.html structure may have changed — update GRID_CLOSE.")
        html = html.replace(GRID_CLOSE, cards + GRID_CLOSE, 1)
        print(f"Added {len(new_repos)} project card(s): "
              + ", ".join(r["name"] for r in new_repos))
    else:
        print("No new repos to add.")

    html, refreshed = refresh_autogen_cards(html, repos_by_name)
    if refreshed:
        print(f"Refreshed {len(refreshed)} auto-generated card(s): " + ", ".join(refreshed))

    # Always run, even when nothing was added: the badges could already be
    # stale from an earlier version of this script, and a hand-added card
    # needs counting too.
    html = sync_filter_counts(html)

    if html == original:
        print("projects.html already up to date.")
        return

    if dry_run:
        print("Dry run: projects.html not changed.")
        return
    PROJECTS_FILE.write_text(html, encoding="utf-8")
    counts = re.findall(
        r'data-filter="([^"]+)">[^<]*<span class="filter-count">(\d+)</span>', html)
    print("Filter counts now: " + ", ".join(f"{f}={n}" for f, n in counts))


if __name__ == "__main__":
    main(dry_run="--dry-run" in sys.argv[1:])
