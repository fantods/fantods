#!/usr/bin/env python3
"""Build the profile README cards (assets/*-{dark,light}.svg) and README.md from readme/content.json and the GitHub API."""
import datetime as dt
import json
import os
import pathlib
import subprocess
import urllib.request
from html import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CONTENT = json.loads((ROOT / "readme" / "content.json").read_text())

SANS = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
W = 840
PAD = 32
THEMES = {
    "dark": dict(bg="#0b0d0e", tile="#151819", line="#23282b", text="#e8eaec", muted="#8a949c", ghost="#1d2123", accent="#7dd3e0", bar="#2a3135"),
    "light": dict(bg="#ffffff", tile="#f4f6f7", line="#e3e7ea", text="#111416", muted="#5d6973", ghost="#e9edef", accent="#0e7c8c", bar="#d5dce0"),
}
STYLE = (
    "<style>@media (prefers-reduced-motion:no-preference){"
    "@keyframes up{from{transform:scaleY(0)}}@keyframes grow{from{transform:scaleX(0)}}@keyframes fade{from{opacity:0}}"
    ".up{transform-box:fill-box;transform-origin:50% 100%;animation:up .6s cubic-bezier(.2,0,0,1) both}"
    ".grow{transform-box:fill-box;transform-origin:0 50%;animation:grow .7s cubic-bezier(.2,0,0,1) .2s both}"
    ".fade{animation:fade .6s ease-out .3s both}}</style>"
)


def token():
    return os.environ.get("GITHUB_TOKEN") or subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


def graphql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token()}", "Content-Type": "application/json"},
    )
    body = json.load(urllib.request.urlopen(req))
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        name description url stargazerCount
        primaryLanguage { name }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } }
      }
    }
  }
}
"""


def text(x, y, s, size, fill, font=SANS, weight=400, anchor="start", extra=""):
    return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" {extra}>{escape(str(s))}</text>'


def rule(y, t, x1=PAD, x2=W - PAD):
    return f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{t["line"]}" stroke-width="1"/>'


def svg(w, h, label, t, body, bg=None):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">'
        f'{STYLE}<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="{bg or t["bg"]}" stroke="{t["line"]}"/>{body}</svg>'
    )


def wrap(s, size, width):
    per_line = int(width / (size * 0.55))
    lines, cur = [], ""
    for word in s.split(" "):
        if cur and len(cur) + 1 + len(word) > per_line:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur]


def hero(t):
    c = CONTENT
    focus = "  /  ".join(c["focus"])
    body = (
        text(PAD, 52, f"@{c['login']}", 14, t["muted"], MONO)
        + text(W - PAD, 52, c["site"], 14, t["muted"], MONO, anchor="end")
        + text(PAD, 150, c["name"], 60, t["text"], weight=600, extra='letter-spacing="-1.5"')
        + text(PAD, 192, c["role"], 22, t["muted"])
        + f'<rect class="grow" x="{PAD}" y="218" width="56" height="3" rx="1.5" fill="{t["accent"]}"/>'
        + f'<g class="fade">{text(PAD, 262, focus, 14, t["text"], MONO)}'
        + text(W - PAD, 262, c["location"], 14, t["muted"], MONO, anchor="end") + "</g>"
    )
    return svg(W, 300, f"{c['name']} — {c['role']} — {focus}", t, body)


def github(t, user):
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    repos = user["repositories"]
    weeks = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in cal["weeks"]]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    langs = {}
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            if e["node"]["name"] in CONTENT["ignore_languages"]:
                continue
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    total_bytes = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:6]

    out = [text(PAD, 64, "GitHub", 30, t["text"], weight=600), text(W - PAD, 64, f"@{CONTENT['login']}", 15, t["muted"], MONO, anchor="end"), rule(92, t)]
    out += [text(PAD, 132, "Contributions in the last year", 17, t["muted"]), text(W - PAD, 132, f"{cal['totalContributions']:,}", 17, t["text"], MONO, anchor="end")]

    base, height = 270, 110
    peak = max(weeks) or 1
    step = (W - 2 * PAD) / len(weeks)
    for i, n in enumerate(weeks):
        h = max(2, round(height * n / peak))
        fill = t["accent"] if n == peak else t["bar"] if n == 0 else t["muted"]
        out.append(f'<rect class="up" style="animation-delay:{i * 0.008:.3f}s" x="{PAD + i * step + 1:.1f}" y="{base - h}" width="{step - 2:.1f}" height="{h}" rx="1.5" fill="{fill}"/>')
    seen = set()
    for i, w in enumerate(cal["weeks"]):
        d = dt.date.fromisoformat(w["contributionDays"][0]["date"])
        if d.day <= 7 and d.month not in seen and i < len(weeks) - 2:
            seen.add(d.month)
            out.append(text(f"{PAD + i * step:.1f}", base + 26, d.strftime("%b"), 12, t["muted"], MONO))
    out.append(rule(base + 46, t))

    y = base + 88
    out.append(text(PAD, y, "Top languages", 17, t["muted"]))
    col_w = (W - 2 * PAD - 40) / 2
    for i, (name, size) in enumerate(top):
        x = PAD + (i % 2) * (col_w + 40)
        ry = y + 44 + (i // 2) * 40
        pct = 100 * size / total_bytes
        out += [
            f'<rect x="{x}" y="{ry - 11}" width="11" height="11" rx="2" fill="{t["accent"] if i == 0 else t["muted"]}"/>',
            text(x + 22, ry, name, 17, t["text"]),
            text(f"{x + col_w:.0f}", ry, f"{pct:.1f}%", 16, t["muted"], MONO, anchor="end"),
            f'<rect class="grow" x="{x + 22}" y="{ry + 12}" width="{(col_w - 22) * pct / 100:.1f}" height="2" fill="{t["accent"] if i == 0 else t["bar"]}"/>',
        ]
    y += 44 + ((len(top) + 1) // 2) * 40 + 8
    out.append(rule(y, t))

    stats = [("Commits", cc["totalCommitContributions"]), ("Pull requests", cc["totalPullRequestContributions"]), ("Repositories", repos["totalCount"])] + ([("Stars", stars)] if stars else [])
    cw = (W - 2 * PAD) / len(stats)
    for i, (label, n) in enumerate(stats):
        x = PAD + i * cw
        out += [text(f"{x:.0f}", y + 44, label, 15, t["muted"]), text(f"{x:.0f}", y + 88, f"{n:,}", 34, t["text"], MONO)]
    h = y + 124
    label = f"GitHub — {cal['totalContributions']:,} contributions in the last year; top languages: " + ", ".join(f"{n} {100 * s / total_bytes:.1f}%" for n, s in top) + "; " + "; ".join(f"{l} {n:,}" for l, n in stats)
    return svg(W, h, label, t, "".join(out)), label


def header(t, title, note=""):
    body = text(PAD, 54, title, 26, t["text"], weight=600) + (text(W - PAD, 54, note, 14, t["muted"], MONO, anchor="end") if note else "")
    return svg(W, 84, title, t, body)


def tile(t, p, repo):
    w, h = 420, 220
    lang = (repo.get("primaryLanguage") or {}).get("name", "")
    body = (
        f'<clipPath id="c"><rect x="4" y="4" width="{w - 8}" height="{h - 8}" rx="12"/></clipPath>'
        f'<g clip-path="url(#c)"><rect x="4" y="4" width="{w - 8}" height="{h - 8}" fill="{t["tile"]}"/>'
        + text(w - 20, 120, p["name"], min(110, round((w - 40) / (len(p["name"]) * 0.56))), t["ghost"], weight=600, anchor="end", extra='letter-spacing="-3"')
        + "</g>"
        + f'<rect x="4.5" y="4.5" width="{w - 9}" height="{h - 9}" rx="12" fill="none" stroke="{t["line"]}"/>'
        + text(28, 42, lang, 13, t["muted"], MONO)
        + (text(w - 28, 42, f"★ {repo['stargazerCount']}", 13, t["muted"], MONO, anchor="end") if repo["stargazerCount"] else "")
        + text(28, 158, p["category"], 15, t["muted"])
        + text(28, 194, p["name"], 32, t["text"], weight=600, extra='letter-spacing="-0.5"')
    )
    label = f"{p['name']} — {p['category']}" + (f", {lang}" if lang else "")
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">{body}</svg>', label


def skills(t):
    out = [text(PAD, 60, "Skills", 26, t["text"], weight=600), rule(88, t)]
    y = 88
    label_w = 220
    for name, value in CONTENT["skills"]:
        lines = wrap(value, 17, W - 2 * PAD - label_w)
        out.append(text(PAD, y + 36, name, 17, t["muted"]))
        for j, line in enumerate(lines):
            out.append(text(PAD + label_w, y + 36 + j * 26, line, 17, t["text"]))
        y += 36 + (len(lines) - 1) * 26 + 22
        out.append(rule(y, t))
    label = "Skills — " + " / ".join(f"{n}: {v}" for n, v in CONTENT["skills"])
    return svg(W, y + 18, label, t, "".join(out)), label


def picture(name, alt, width="100%", href=None):
    img = f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg"><img src="assets/{name}-light.svg" width="{width}" alt="{escape(alt)}"></picture>'
    return f'<a href="{href}">{img}</a>' if href else img


def main():
    user = graphql(QUERY, login=CONTENT["login"])["user"]
    repos = {r["name"]: r for r in user["repositories"]["nodes"]}
    missing = [p["name"] for p in CONTENT["projects"] if p["name"] not in repos]
    if missing:
        raise SystemExit(f"content.json names repos that are not public on {CONTENT['login']}: {missing}")

    ASSETS.mkdir(exist_ok=True)
    labels = {}
    for mode, t in THEMES.items():
        files = {"hero": hero(t), "projects": header(t, "Projects", f"{len(CONTENT['projects'])} repos")}
        files["github"], labels["github"] = github(t, user)
        files["skills"], labels["skills"] = skills(t)
        for p in CONTENT["projects"]:
            files[f"tile-{p['name']}"], labels[p["name"]] = tile(t, p, repos[p["name"]])
        for name, body in files.items():
            (ASSETS / f"{name}-{mode}.svg").write_text(body)

    c = CONTENT
    tiles = CONTENT["projects"]
    rows = ["".join(picture(f"tile-{p['name']}", labels[p["name"]], "50%", repos[p["name"]]["url"]) for p in tiles[i:i + 2]) for i in range(0, len(tiles), 2)]
    readme = "\n\n".join([
        picture("hero", f"{c['name']} — {c['role']} — " + " / ".join(c["focus"]), href=f"https://{c['site']}"),
        picture("github", labels["github"]),
        picture("projects", "Projects") + "\n" + "\n".join(rows),
        picture("skills", labels["skills"]),
        f'<p align="center"><a href="https://{c["site"]}">{c["site"]}</a> &nbsp;·&nbsp; <a href="mailto:{c["email"]}">{c["email"]}</a> &nbsp;·&nbsp; {c["location"]}</p>',
    ]) + "\n"
    (ROOT / "README.md").write_text(readme)


if __name__ == "__main__":
    main()
