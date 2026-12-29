#!/usr/bin/env python3
"""Rebuild the open source section of README.md from public pull requests.

Only the text between the OSS:START and OSS:END markers is replaced.
Run locally with: python3 .github/scripts/update_open_source.py
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

USER = "ibn3bbas-sd"
EXCLUDED_ORGS = ["WEDO-SOLUTIONS"]
README = "README.md"
START, END = "<!-- OSS:START -->", "<!-- OSS:END -->"
MAX_PER_GROUP = 10
# Headings for known projects. Any other project is listed under its repository name.
PROJECTS = {
    "kubernetes/website": "Kubernetes documentation, Arabic localization (SIG Docs)",
    "kubernetes-sigs/headlamp": "Headlamp, the Kubernetes web UI (Kubernetes SIGs)",
}


def fetch(url, token=None):
    headers = {"User-Agent": "profile-readme-updater", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return r.read().decode("utf-8")


def search():
    query = f"author:{USER} is:pr is:public -user:{USER} " + " ".join(
        f"-org:{org}" for org in EXCLUDED_ORGS
    )
    found, page = [], 1
    while True:
        params = urllib.parse.urlencode(
            {"q": query, "sort": "created", "order": "desc", "per_page": 100, "page": page}
        )
        data = json.loads(
            fetch(f"https://api.github.com/search/issues?{params}", os.environ.get("GITHUB_TOKEN"))
        )
        if data["incomplete_results"]:
            sys.exit("GitHub returned incomplete results; README left unchanged.")
        found += data["items"]
        if not data["items"] or len(found) >= min(data["total_count"], 1000):
            return found
        page += 1


def clean_title(repo, title):
    """Shorten a PR title. Arabic website PRs get the title of the page they translate."""
    match = re.match(r"\[ar\] Translate (content/en/\S+\.md) to Arabic$", title)
    if repo == "kubernetes/website" and match:
        try:
            page = fetch(f"https://raw.githubusercontent.com/{repo}/main/{match[1]}")
            name = re.search(r"^title:\s*(.+?)\s*$", page, re.M)
            if name:
                return name[1].strip("\"'")
        except (urllib.error.URLError, TimeoutError):
            pass
        return match[1].rsplit("/", 1)[-1].removesuffix(".md")
    # "frontend: i18n: Add ..." -> "Add ..."
    return re.sub(r"^(?:[\w./-]+: )+", "", title)


def escape(text):
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"([\\`*_\[\]|])", r"\\\1", text).replace("@", "@\u200b")


def render(items):
    projects = {}
    for item in items:
        merged = bool(item["pull_request"].get("merged_at"))
        if item["state"] == "closed" and not merged:
            continue
        repo = item["repository_url"].split("/repos/", 1)[1]
        projects.setdefault(repo, {"Merged": [], "In review": []})[
            "Merged" if merged else "In review"
        ].append(item)
    order = list(PROJECTS)
    lines = []
    for repo in sorted(projects, key=lambda r: (order.index(r) if r in order else len(order), r)):
        lines += [f"**[{PROJECTS.get(repo, repo)}](https://github.com/{repo})**", ""]
        for status, prs in projects[repo].items():
            if not prs:
                continue
            lines += [f"{'✅' if status == 'Merged' else '🔄'} {status}:", ""]
            for pr in prs[:MAX_PER_GROUP]:
                title = escape(clean_title(repo, pr["title"]))
                lines.append(f"- [#{pr['number']}]({pr['html_url']}): {title}")
            if len(prs) > MAX_PER_GROUP:
                link = f"https://github.com/{repo}/pulls?q=is%3Apr+author%3A{USER}"
                lines.append(f"- [and {len(prs) - MAX_PER_GROUP} more]({link})")
            lines.append("")
    return "\n".join(lines).strip()


def main():
    with open(README, encoding="utf-8", newline="") as f:
        old = f.read()
    if old.count(START) != 1 or old.count(END) != 1 or old.index(START) > old.index(END):
        sys.exit(f"{README} must contain {START} and {END} once each, in that order.")
    body = render(search())
    if not body:
        sys.exit("No pull requests found; README left unchanged.")
    new = f"{old[:old.index(START)]}{START}\n{body}\n{old[old.index(END):]}"
    if new == old:
        print("Already up to date.")
        return
    with open(README, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print("README updated.")


if __name__ == "__main__":
    main()
