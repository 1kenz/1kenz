#!/usr/bin/env python3
"""Generate assets/github-stats.svg and assets/top-langs.svg for the profile README.

Standard library only. With GITHUB_TOKEN (set automatically in GitHub Actions) it reads contribution
totals and exact language bytes; without a token it falls back to public REST data only.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from html import escape

USER = os.environ.get("GH_USER", "1kenz")
NAME = os.environ.get("GH_NAME", "Kenan")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = os.environ.get("OUT_DIR", "assets")
API = "https://api.github.com"

BG, TITLE, TEXT, MUTED, ACCENT = "#0D1117", "#00F0FF", "#C9D1D9", "#8B949E", "#00F0FF"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
LANG_COLORS = {
    "Swift": "#F05138", "TypeScript": "#3178C6", "JavaScript": "#F1E05A", "Python": "#3572A5",
    "Shell": "#89E051", "HTML": "#E34C26", "CSS": "#563D7C", "Java": "#B07219", "Go": "#00ADD8",
    "PHP": "#4F5D95", "C#": "#178600", "Dockerfile": "#384D54", "SCSS": "#C6538C", "Kotlin": "#A97BFF",
    "Jupyter Notebook": "#DA5B0B", "PowerShell": "#012456", "Rust": "#DEA584", "C": "#555555",
}


def request(url, data=None):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def rest(path):
    return request(API + path)


def graphql(query):
    return request(API + "/graphql", json.dumps({"query": query}).encode())["data"]


def owned_repos():
    repos, page = [], 1
    while True:
        chunk = rest(f"/users/{USER}/repos?per_page=100&type=owner&page={page}")
        repos += chunk
        if len(chunk) < 100:
            return [r for r in repos if not r["fork"]]
        page += 1


def collect():
    user = rest(f"/users/{USER}")
    repos = owned_repos()
    stats = {
        "Stars earned": sum(r["stargazers_count"] for r in repos),
        "Public repositories": user["public_repos"],
        "Followers": user["followers"],
    }
    langs = {}
    for r in repos:
        if TOKEN:
            try:
                for lang, size in rest(f"/repos/{r['full_name']}/languages").items():
                    langs[lang] = langs.get(lang, 0) + size
            except urllib.error.HTTPError:
                continue
        elif r.get("language"):
            langs[r["language"]] = langs.get(r["language"], 0) + max(r.get("size", 0), 1) * 1024
    if TOKEN:
        c = graphql(
            'query { user(login: "%s") { contributionsCollection { totalCommitContributions '
            "totalPullRequestContributions totalIssueContributions "
            "contributionCalendar { totalContributions } } } }" % USER
        )["user"]["contributionsCollection"]
        stats["Contributions, last year"] = c["contributionCalendar"]["totalContributions"]
        stats["Commits, last year"] = c["totalCommitContributions"]
        stats["Pull requests, last year"] = c["totalPullRequestContributions"]
        stats["Issues, last year"] = c["totalIssueContributions"]
    return stats, langs


def svg_stats(stats):
    rows = list(stats.items())
    height = 70 + 26 * len(rows)
    body = []
    for i, (label, value) in enumerate(rows):
        y = 78 + 26 * i
        body.append(f'<text x="25" y="{y}" fill="{TEXT}" font-size="14">{escape(label)}</text>')
        body.append(f'<text x="330" y="{y}" fill="{ACCENT}" font-size="14" font-weight="700" text-anchor="end">{value:,}</text>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="355" height="{height}" viewBox="0 0 355 {height}" '
        f'role="img" aria-label="GitHub stats of {escape(USER)}" font-family="{FONT}">'
        f'<rect x="0.5" y="0.5" width="354" height="{height - 1}" rx="8" fill="{BG}" stroke="#30363D"/>'
        f'<text x="25" y="38" fill="{TITLE}" font-size="18" font-weight="700">{escape(NAME)}\'s GitHub Stats</text>'
        + "".join(body) + "</svg>\n"
    )


def svg_langs(langs):
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: kv[1], reverse=True)[:8]
    shown = sum(v for _, v in top) or 1
    rows = (len(top) + 1) // 2
    height = 100 + 24 * rows
    width = 400
    bar, x = [], 25.0
    for lang, size in top:
        w = 350.0 * size / shown
        color = LANG_COLORS.get(lang, "#8B949E")
        bar.append(f'<rect x="{x:.1f}" y="56" width="{max(w, 1):.1f}" height="10" fill="{color}"/>')
        x += w
    legend = []
    for i, (lang, size) in enumerate(top):
        cx, cy = 25 + (i % 2) * 180, 98 + (i // 2) * 24
        color = LANG_COLORS.get(lang, "#8B949E")
        legend.append(f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{color}"/>')
        legend.append(
            f'<text x="{cx + 18}" y="{cy}" fill="{TEXT}" font-size="13">{escape(lang)} '
            f'<tspan fill="{MUTED}">{100.0 * size / total:.1f}%</tspan></text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="Top languages of {escape(USER)}" font-family="{FONT}">'
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8" fill="{BG}" stroke="#30363D"/>'
        f'<text x="25" y="38" fill="{TITLE}" font-size="18" font-weight="700">Top Languages</text>'
        f'<clipPath id="bar"><rect x="25" y="56" width="350" height="10" rx="5"/></clipPath>'
        f'<g clip-path="url(#bar)">' + "".join(bar) + "</g>" + "".join(legend) + "</svg>\n"
    )


def main():
    try:
        stats, langs = collect()
    except (urllib.error.URLError, KeyError) as err:
        sys.exit(f"Could not read GitHub data: {err}")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "github-stats.svg"), "w", encoding="utf-8") as f:
        f.write(svg_stats(stats))
    with open(os.path.join(OUT, "top-langs.svg"), "w", encoding="utf-8") as f:
        f.write(svg_langs(langs))
    print("Wrote", os.path.join(OUT, "github-stats.svg"), "and", os.path.join(OUT, "top-langs.svg"))


if __name__ == "__main__":
    main()
