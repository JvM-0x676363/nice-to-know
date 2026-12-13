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
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "stars.json"
GITHUB_USER = "JvM-0x676363"
JQ = "[.[] | {full_name, description, language, topics, stargazers_count, html_url, archived}]"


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


def md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ").strip()


def anchor(title: str) -> str:
    slug = title.strip().lower()
    # GitHub keeps the emoji variation selector (U+FE0F) in heading ids
    slug = re.sub(r"[^\w\- ️]", "", slug, flags=re.UNICODE)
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


def row(repo: dict, tags: list[str]) -> str:
    name = f"[{repo['full_name']}]({repo['html_url']})"
    if repo.get("archived"):
        name += " 🗄️"
    desc = md_escape(repo.get("description") or "—")
    lang = repo.get("language") or "—"
    tag_str = " ".join(f"`{t}`" for t in tags)
    stars = f"{repo['stargazers_count']:,}"
    return f"| {name} | {desc} | {lang} | {stars} | {tag_str} |"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="use data/stars.json instead of the API")
    args = parser.parse_args()

    if args.offline:
        stars = json.loads(DATA.read_text(encoding="utf-8"))
    else:
        stars = fetch_stars()
        DATA.parent.mkdir(exist_ok=True)
        DATA.write_text(json.dumps(stars, ensure_ascii=False, indent=2), encoding="utf-8")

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

    lines = [
        "# ⭐ Awesome Stars",
        "",
        f"Repositories I starred on GitHub, organized by topic. "
        f"**{len(stars)} repositories** in **{sum(1 for _, r in sections if r)} categories**.",
        "",
        f"Updated {date.today():%Y-%m-%d} · tag index in [TAGS.md](TAGS.md) · "
        "to refresh, run `python generate.py`.",
        "",
        "## Contents",
        "",
    ]
    for cat, repos in sections:
        if repos:
            lines.append(f"- [{cat['title']}](#{anchor(cat['title'])}) ({len(repos)})")
    lines.append("")

    for cat, repos in sections:
        if not repos:
            continue
        lines += [f"## {cat['title']}", "", f"_{cat['description']}_", "",
                  "| Repository | Description | Language | Stars | Tags |",
                  "|---|---|---|---:|---|"]
        for repo in repos:
            tags = compute_tags(repo, rules)
            for t in tags:
                tag_index[t].append(repo)
            lines.append(row(repo, tags))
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
            tag_lines.append(f"- [{repo['full_name']}]({repo['html_url']})" + (f": {desc}" if desc else ""))
        tag_lines.append("")
    (ROOT / "TAGS.md").write_text("\n".join(tag_lines), encoding="utf-8")

    print(f"{len(stars)} repos, {len(unsorted)} unsorted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
