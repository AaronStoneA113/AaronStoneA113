#!/usr/bin/env python3
"""Generate a Cobalt Obsidian GitHub stats SVG using the GitHub GraphQL API."""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.request
from pathlib import Path

GRAPHQL_URL = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    publicRepos: repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
    }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100, orderBy: {field: STARGAZERS, direction: DESC}) {
      nodes {
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
    }
    pullRequests {
      totalCount
    }
    issues {
      totalCount
    }
    repositoriesContributedTo(contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) {
      totalCount
    }
  }
}
"""

LANG_PALETTE = ["#38bdf8", "#3b82f6", "#60a5fa", "#2563eb", "#1d4ed8"]


def fetch_stats(login: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "github-stats-svg-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "errors" in body:
        raise RuntimeError(f"GraphQL errors: {body['errors']}")
    user = body.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"GitHub user not found: {login}")
    return user


def render_svg(user: dict) -> str:
    login = html.escape(user["login"])
    repos = user["repositories"]["nodes"]
    stars = sum(r["stargazerCount"] for r in repos)
    contrib = user["contributionsCollection"]
    commits_year = (
        contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    )
    prs = user["pullRequests"]["totalCount"]
    issues = user["issues"]["totalCount"]
    contributed = user["repositoriesContributedTo"]["totalCount"]
    public_repos = user["publicRepos"]["totalCount"]

    lang_sizes: dict[str, int] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_sizes[name] = lang_sizes.get(name, 0) + edge["size"]

    top_langs = sorted(lang_sizes.items(), key=lambda kv: kv[1], reverse=True)[:5]
    total_bytes = sum(size for _, size in top_langs) or 1

    rows = [
        ("Public Repos", str(public_repos), "Total Stars", str(stars)),
        ("Commits (1y)", str(commits_year), "External Repos", str(contributed)),
        ("Pull Requests", str(prs), "Issues Opened", str(issues)),
    ]

    row_svg_parts: list[str] = []
    for idx, (label_l, val_l, label_r, val_r) in enumerate(rows):
        y = 58 + idx * 27
        row_svg_parts.append(
            f'<text x="24" y="{y}" class="label">{html.escape(label_l)}</text>'
            f'<text x="225" y="{y}" text-anchor="end" class="value">{html.escape(val_l)}</text>'
            f'<text x="268" y="{y}" class="label">{html.escape(label_r)}</text>'
            f'<text x="471" y="{y}" text-anchor="end" class="value">{html.escape(val_r)}</text>'
        )

    bar_x = 24.0
    bar_width = 447.0
    bar_parts: list[str] = []
    legend_parts: list[str] = []

    if top_langs:
        for i, (lang, size) in enumerate(top_langs):
            pct = size / total_bytes
            seg_w = max(pct * bar_width, 4.0)
            if i == len(top_langs) - 1:
                seg_w = max(0.0, (24.0 + bar_width) - bar_x)
            color = LANG_PALETTE[i % len(LANG_PALETTE)]
            bar_parts.append(
                f'<rect x="{bar_x:.1f}" y="148" width="{seg_w:.1f}" height="7" fill="{color}" />'
            )
            bar_x += seg_w

            col_x = 24 + i * 91
            display_lang = lang if len(lang) <= 10 else f"{lang[:9]}."
            short_lang = html.escape(display_lang)
            pct_label = f"{pct * 100:.0f}%"
            legend_parts.append(
                f'<circle cx="{col_x + 4}" cy="171" r="3.2" fill="{color}" />'
                f'<text x="{col_x + 12}" y="174.5" class="lang">{short_lang} '
                f'<tspan fill="#64748b">{pct_label}</tspan></text>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 495 195" width="100%" role="img" aria-label="{login} GitHub Stats">
  <defs>
    <clipPath id="langBarClip">
      <rect x="24" y="148" width="447" height="7" rx="3.5" />
    </clipPath>
    <style>
      .title {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        font-size: 16px;
        font-weight: 700;
        fill: #60a5fa;
      }}
      .sub {{
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 10px;
        font-weight: 500;
        fill: #64748b;
      }}
      .label {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        font-size: 12.5px;
        font-weight: 500;
        fill: #94a3b8;
      }}
      .value {{
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 13px;
        font-weight: 700;
        fill: #f0f6fc;
      }}
      .lang {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        font-size: 9.5px;
        font-weight: 500;
        fill: #cbd5e1;
      }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="494" height="194" rx="4.5" fill="#0d1117" stroke="#1e3a5f" stroke-width="1" />

  <text x="24" y="30" class="title">{login}&apos;s GitHub Stats</text>
  <text x="471" y="29" text-anchor="end" class="sub">LIVE // ACTIONS</text>
  <line x1="24" y1="39" x2="471" y2="39" stroke="#1e3a5f" stroke-opacity="0.55" stroke-width="1" />
  <line x1="247" y1="48" x2="247" y2="118" stroke="#1e3a5f" stroke-opacity="0.38" stroke-width="1" />

  {"".join(row_svg_parts)}

  <line x1="24" y1="130" x2="471" y2="130" stroke="#1e3a5f" stroke-opacity="0.4" stroke-width="1" />
  <text x="24" y="142" class="sub">TOP LANGUAGES</text>
  <rect x="24" y="148" width="447" height="7" rx="3.5" fill="#161b22" />
  <g clip-path="url(#langBarClip)">
    {"".join(bar_parts)}
  </g>
  {"".join(legend_parts)}
</svg>
"""


def main() -> int:
    out_path = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/github-stats.svg")
    if "--sample" in sys.argv:
        sample = {
            "login": "AaronStoneA113",
            "publicRepos": {"totalCount": 12},
            "repositories": {
                "nodes": [
                    {
                        "stargazerCount": 8,
                        "languages": {
                            "edges": [
                                {"size": 45000, "node": {"name": "JavaScript", "color": "#f1e05a"}},
                                {"size": 30000, "node": {"name": "Dart", "color": "#00B4AB"}},
                                {"size": 15000, "node": {"name": "HTML", "color": "#e34c26"}},
                                {"size": 10000, "node": {"name": "CSS", "color": "#563d7c"}},
                                {"size": 8000, "node": {"name": "TypeScript", "color": "#3178c6"}},
                            ]
                        },
                    }
                ]
            },
            "contributionsCollection": {
                "totalCommitContributions": 240,
                "restrictedContributionsCount": 15,
                "totalPullRequestContributions": 12,
                "totalIssueContributions": 6,
            },
            "pullRequests": {"totalCount": 12},
            "issues": {"totalCount": 6},
            "repositoriesContributedTo": {"totalCount": 10},
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_svg(sample), encoding="utf-8")
        return 0

    login = os.environ.get("GITHUB_REPOSITORY_OWNER") or os.environ.get("GITHUB_USER") or "AaronStoneA113"
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Missing GITHUB_TOKEN environment variable", file=sys.stderr)
        return 1

    user = fetch_stats(login, token)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_svg(user), encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
