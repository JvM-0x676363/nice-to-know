"""Builds README.md and TAGS.md from GitHub stars and categories.json.

Usage:
    python generate.py            # fetch stars with the gh CLI and build the files
    python generate.py --offline  # use the saved data/stars.json
"""
import argparse
import json
import re
import subprocess
import sys

import svg_cards
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "stars.json"
HISTORY = ROOT / "data" / "history.json"
ASSETS = ROOT / "assets"
DESC_MAX = 140
GITHUB_USER = "JvM-0x676363"
JQ = ("[.[] | {full_name, description, language, topics, stargazers_count, html_url, archived, pushed_at}]")
GROWTH_WINDOW_DAYS = 7
HISTORY_KEEP_DAYS = 30
TRENDING_COUNT = 10


def fetch_stars() -> list[dict]:
    out = subprocess.run(
        ["gh", "api", f"users/{GITHUB_USER}/starred?per_page=100", "--paginate", "--jq", JQ],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout
    stars = []
    # --paginate with --jq prints one JSON array per page
    decoder = json.JSONDecoder()
    pos = 0
    while pos < len(out):
        while pos < len(out) and out[pos].isspace():
            pos += 1
        if pos >= len(out):
            break
        page, pos = decoder.raw_decode(out, pos)
        stars.extend(page)
    return stars


def update_history(stars: list[dict], today: str) -> dict:
    """Stores today's star counts and drops snapshots older than HISTORY_KEEP_DAYS."""
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    history[today] = {r["full_name"]: r["stargazers_count"] for r in stars}
    cutoff = (datetime.fromisoformat(today) - timedelta(days=HISTORY_KEEP_DAYS)).date().isoformat()
    history = {d: snap for d, snap in sorted(history.items()) if d >= cutoff}
    HISTORY.write_text(json.dumps(history, indent=1, sort_keys=True), encoding="utf-8")
    return history


def baseline(history: dict, today: str) -> tuple[str | None, dict]:
    """Picks the snapshot closest to GROWTH_WINDOW_DAYS ago, or the oldest one available."""
    target = (datetime.fromisoformat(today) - timedelta(days=GROWTH_WINDOW_DAYS)).date().isoformat()
    older = [d for d in sorted(history) if d < today]
    if not older:
        return None, {}
    candidates = [d for d in older if d >= target]
    day = candidates[0] if candidates else older[-1]
    return day, history[day]


def compact(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k".replace(".0k", "k")
    return str(n)


def growth_str(delta: int | None) -> str:
    if delta is None:
        return "new"
    if delta == 0:
        return "—"
    return f"+{compact(delta)}" if delta > 0 else f"-{compact(-delta)}"


def activity(repo: dict, now: datetime) -> str:
    if repo.get("archived"):
        return "🗄️ archived"
    pushed = repo.get("pushed_at")
    if not pushed:
        return "—"
    days = (now - datetime.fromisoformat(pushed.replace("Z", "+00:00"))).days
    dot = "🟢" if days <= 30 else "🟡" if days <= 180 else "🔴"
    if days < 1:
        ago = "today"
    elif days < 30:
        ago = f"{days}d ago"
    elif days < 365:
        ago = f"{days // 30}mo ago"
    else:
        ago = f"{days // 365}y ago"
    return f"{dot}&nbsp;{ago}".replace(" ", "&nbsp;")


MD_SPECIAL = re.compile(r"([\\`*_\[\]()#!|~])")


def clip_text(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def md_escape(text: str) -> str:
    """Neutralizes third-party text: no HTML, links, images or table breaks."""
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return MD_SPECIAL.sub(r"\\\1", text)


def safe_url(repo: dict) -> str:
    url = repo.get("html_url") or ""
    return url if url.startswith("https://github.com/") else f"https://github.com/{repo['full_name']}"


def anchor(title: str) -> str:
    slug = title.strip().lower()
    # GitHub keeps the emoji variation selector (U+FE0F) in heading ids
    slug = re.sub(r"[^\w\- \ufe0f]", "", slug, flags=re.UNICODE)
    return slug.replace(" ", "-")


def compute_tags(repo: dict, rules: dict) -> list[str]:
    haystack = " ".join([
        repo["full_name"], repo.get("description") or "", " ".join(repo.get("topics") or []),
    ]).lower()
    tags = []
    for tag, keywords in rules.items():
        if any(re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", haystack) for k in keywords):
            tags.append(tag)
    return tags


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="use data/stars.json instead of the API")
    args = parser.parse_args()

    now = datetime.now(timezone.utc)
    today = now.date().isoformat()
    DATA.parent.mkdir(exist_ok=True)
    if args.offline:
        stars = json.loads(DATA.read_text(encoding="utf-8"))
        history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    else:
        stars = fetch_stars()
        DATA.write_text(json.dumps(stars, ensure_ascii=False, indent=2), encoding="utf-8")
        history = update_history(stars, today)

    base_day, base = baseline(history, today)

    def delta(repo: dict) -> int | None:
        if base_day is None:
            return 0
        old = base.get(repo["full_name"])
        return None if old is None else repo["stargazers_count"] - old

    config = json.loads((ROOT / "categories.json").read_text(encoding="utf-8"))
    rules = config["tag_rules"]
    by_name = {r["full_name"].lower(): r for r in stars}

    placed = set()
    sections = []
    tag_index = defaultdict(list)
    for cat in config["categories"]:
        repos = []
        for name in cat["repos"]:
            repo = by_name.get(name.lower())
            if repo is None:
                print(f"warning: {name} is in categories.json but is no longer starred", file=sys.stderr)
                continue
            placed.add(name.lower())
            repos.append(repo)
        repos.sort(key=lambda r: r["stargazers_count"], reverse=True)
        sections.append((cat, repos))

    unsorted = sorted((r for r in stars if r["full_name"].lower() not in placed),
                      key=lambda r: r["stargazers_count"], reverse=True)
    if unsorted:
        sections.append(({"id": "unsorted", "title": "📥 Unsorted",
                          "description": "New stars. Add them to a category in categories.json."},
                         unsorted))

    trending = sorted((r for r in stars if (delta(r) or 0) > 0), key=delta, reverse=True)[:TRENDING_COUNT]
    filled = [(cat, repos) for cat, repos in sections if repos]
    active = sum(1 for r in stars if not r.get("archived") and r.get("pushed_at")
                 and (now - datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00"))).days <= 30)

    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "header.svg").write_text(
        svg_cards.header(len(stars), len(filled), active, today), encoding="utf-8")
    if trending:
        (ASSETS / "trending.svg").write_text(svg_cards.trending(
            [(r["full_name"], growth_str(delta(r)), compact(r["stargazers_count"]), r.get("language") or "—")
             for r in trending], base_day), encoding="utf-8")
    else:
        (ASSETS / "trending.svg").unlink(missing_ok=True)

    lines = [
        f'<img src="assets/header.svg" width="100%" alt="nice-to-know: {len(stars)} repositories '
        f'in {len(filled)} categories">',
        "",
        "> [!NOTE]",
        "> My GitHub stars, sorted by topic and refreshed every day. "
        "This is a personal list: it does not accept issues or pull requests.",
        "",
    ]
    if trending:
        links = " · ".join(f"[{r['full_name'].split('/')[1]}]({safe_url(r)})" for r in trending)
        lines += ['<img src="assets/trending.svg" width="100%" alt="Fastest-growing starred repositories">',
                  "", f"<sub>Trending links: {links}</sub>", ""]

    lines += ["## Contents", "", "<table>"]
    per_row = 3
    for i in range(0, len(filled), per_row):
        cells = "".join(
            f'<td><a href="#{anchor(cat["title"])}">{cat["title"]}</a> <sub>{len(repos)}</sub></td>'
            for cat, repos in filled[i:i + per_row])
        lines.append(f"<tr>{cells}</tr>")
    lines += ["</table>", "",
              "<sub>Activity is the last push: 🟢 within 30 days · 🟡 within 6 months · 🔴 older · "
              "tags in [TAGS.md](TAGS.md)</sub>", ""]

    for cat, repos in filled:
        lines += [f"## {cat['title']}", "", f"_{cat['description']}_", "",
                  "| Repository | Stars | Activity |", "|---|---:|---|"]
        for repo in repos:
            for tag in compute_tags(repo, rules):
                tag_index[tag].append(repo)
            desc = md_escape(clip_text(repo.get("description") or "", DESC_MAX))
            meta = " · ".join(x for x in (desc, repo.get("language") or "") if x)
            lines.append(
                f"| **[{repo['full_name']}]({safe_url(repo)})**" + (f"<br><sub>{meta}</sub>" if meta else "")
                + f" | {compact(repo['stargazers_count'])} | {activity(repo, now)} |")
        lines += ["", "[↑ back to contents](#contents)", ""]

    (ROOT / "README.md").write_text("\n".join(lines), encoding="utf-8")

    tag_lines = ["# 🏷️ Tag index", "", "Tags are derived from `tag_rules` in categories.json.", ""]
    for tag in sorted(tag_index):
        tag_lines.append(f"- [`{tag}`](#{tag}) ({len(tag_index[tag])})")
    tag_lines.append("")
    for tag in sorted(tag_index):
        tag_lines += [f"## {tag}", ""]
        for repo in sorted(tag_index[tag], key=lambda r: r["full_name"].lower()):
            desc = md_escape(repo.get("description") or "")
            tag_lines.append(f"- [{repo['full_name']}]({safe_url(repo)})" + (f": {desc}" if desc else ""))
        tag_lines.append("")
    (ROOT / "TAGS.md").write_text("\n".join(tag_lines), encoding="utf-8")

    print(f"{len(stars)} repos, {len(unsorted)} unsorted, growth baseline: {base_day or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
