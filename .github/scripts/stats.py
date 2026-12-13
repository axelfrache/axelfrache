#!/usr/bin/env python3
"""Generate github-metrics.svg (dark card) from the GitHub GraphQL API.

Needs GITHUB_TOKEN (a classic PAT with repo + read:user + read:org to include
private contributions). Usage: GITHUB_TOKEN=... python stats.py out.svg
"""
import json
import os
import sys
import urllib.request
from html import escape

QUERY = """
query($after: String) {
  viewer {
    login
    followers { totalCount }
    organizations { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

EXCLUDE = {"Jupyter Notebook", "TeX", "Makefile", "Dockerfile"}
FALLBACK = "#8b949e"


def gql(token, after):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"after": after}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]["viewer"]


def fetch(token):
    viewer, after, repos = None, None, []
    while True:
        v = gql(token, after)
        viewer = viewer or v
        repos += v["repositories"]["nodes"]
        page = v["repositories"]["pageInfo"]
        if not page["hasNextPage"]:
            return viewer, repos
        after = page["endCursor"]


def render(viewer, repos):
    cc = viewer["contributionsCollection"]
    stars = sum(r["stargazerCount"] for r in repos)
    langs = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]
            if n["name"] in EXCLUDE:
                continue
            size, color = langs.get(n["name"], (0, n["color"] or FALLBACK))
            langs[n["name"]] = (size + e["size"], color)
    top = sorted(langs.items(), key=lambda kv: -kv[1][0])[:6]
    total = sum(s for _, (s, _) in top) or 1

    stats = [
        (f"{cc['contributionCalendar']['totalContributions']:,}", "contributions"),
        (f"{cc['totalCommitContributions']:,}", "commits"),
        (f"{cc['totalPullRequestContributions']:,}", "pull requests"),
        (f"{cc['totalPullRequestReviewContributions']:,}", "reviews"),
        (f"{cc['totalIssueContributions']:,}", "issues"),
        (f"{stars:,}", "stars earned"),
    ]

    W, pad = 840, 32
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="268" viewBox="0 0 {W} 268" '
        'font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',Helvetica,Arial,sans-serif">',
        f'<rect x="0.5" y="0.5" width="{W-1}" height="267" rx="12" fill="#0d1117" stroke="#30363d"/>',
        f'<text x="{pad}" y="44" font-size="18" font-weight="600" fill="#e6edf3">GitHub, last 12 months</text>',
        f'<text x="{W-pad}" y="44" font-size="13" fill="#9198a1" text-anchor="end">'
        f'{viewer["organizations"]["totalCount"]} organizations · {viewer["followers"]["totalCount"]} followers'
        "</text>",
    ]
    colw = (W - 2 * pad) / 6
    for i, (num, label) in enumerate(stats):
        x = pad + i * colw
        out.append(f'<text x="{x:.0f}" y="102" font-size="28" font-weight="700" fill="#3fb950">{num}</text>')
        out.append(f'<text x="{x:.0f}" y="124" font-size="13" fill="#9198a1">{label}</text>')

    out.append(f'<text x="{pad}" y="170" font-size="14" font-weight="600" fill="#e6edf3">Most used languages</text>')
    bar_w, x = W - 2 * pad, float(pad)
    out.append(f'<clipPath id="c"><rect x="{pad}" y="182" width="{bar_w}" height="10" rx="5"/></clipPath><g clip-path="url(#c)">')
    for name, (size, color) in top:
        w = bar_w * size / total
        out.append(f'<rect x="{x:.1f}" y="182" width="{w:.1f}" height="10" fill="{escape(color)}"/>')
        x += w
    out.append("</g>")
    lx = pad
    for name, (size, color) in top:
        label = f"{name} {100 * size / total:.0f}%"
        out.append(f'<circle cx="{lx + 5}" cy="224" r="5" fill="{escape(color)}"/>')
        out.append(f'<text x="{lx + 16}" y="228" font-size="13" fill="#c9d1d9">{escape(label)}</text>')
        lx += 16 + 7.2 * len(label) + 22
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    token = os.environ["GITHUB_TOKEN"]
    viewer, repos = fetch(token)
    with open(sys.argv[1], "w") as f:
        f.write(render(viewer, repos))
