"""
Builds carousel.svg for the GitHub profile README.

Three cards rotate (Garage, Terminal, Clean), then a longer "Track Day" finale where a
snake eats your REAL contribution graph, then it loops. Runs daily from a GitHub Action.

The "Building" section shows the repo you committed to most recently (or says it's private),
and the same info is written into README.md between the BUILDING markers.

Usage:  python3 scripts/gen_carousel.py --out dist/carousel.svg --readme README.md
Env:    GITHUB_TOKEN and GH_USER (set by the workflow). Without them, sample data is used.
"""
import argparse, datetime, html, json, os, random, re, urllib.request

NAME = "Dray McFarlane"
TITLE = "Full Stack Developer"

W, H = 900, 320
T = 32.0  # one full loop, in seconds
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
LB, DB, RED = "#81C4FF", "#16588E", "#E7222E"
# Expo icon for the README toolbox (the icon service has no Expo icon), published next to the carousel.
EXPO_SVG = """<svg width="344" height="256" viewBox="-44 0 344 256" fill="none" xmlns="http://www.w3.org/2000/svg">
<path d="M196 0H60C26.8629 0 0 26.8629 0 60V196C0 229.137 26.8629 256 60 256H196C229.137 256 256 229.137 256 196V60C256 26.8629 229.137 0 196 0Z" fill="#242938"/>
<path d="M122.961 103.86C124.607 101.455 126.401 101.152 127.857 101.152C129.313 101.152 131.731 101.455 133.378 103.86C146.291 121.484 167.611 156.602 183.341 182.518C193.603 199.404 201.481 212.383 203.101 214.033C209.168 220.231 217.488 216.368 222.324 209.336C227.082 202.416 228.399 197.554 228.399 192.371C228.399 188.838 159.43 61.3888 152.488 50.7796C145.815 40.5785 143.631 38 132.208 38H123.645C112.249 38 110.602 40.5785 103.92 50.7796C96.978 61.3888 28 188.838 28 192.363C28 197.554 29.326 202.416 34.0927 209.336C38.9287 216.368 47.2487 220.231 53.3153 214.024C54.9273 212.374 62.8053 199.404 73.0667 182.509C88.7967 156.602 110.047 121.484 122.969 103.852L122.961 103.86Z" fill="#F2F2F2"/>
</svg>"""

LEVEL_COLORS = {
    "FIRST_QUARTILE": "#16588E",
    "SECOND_QUARTILE": "#0066B1",
    "THIRD_QUARTILE": "#4fa3e8",
    "FOURTH_QUARTILE": "#81C4FF",
}


# ---------------------------------------------------------------- data
QUERY = """query($login:String!){user(login:$login){contributionsCollection{
  contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionLevel contributionCount}}}
  commitContributionsByRepository(maxRepositories:100){
    repository{nameWithOwner name url description isPrivate pushedAt}
    contributions(first:1,orderBy:{field:OCCURRED_AT,direction:DESC}){nodes{occurredAt}}}}}}"""


def fetch_github(user, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if "errors" in res:
        raise SystemExit(f"GitHub API error: {res['errors']}")
    cc = res["data"]["user"]["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = [[(d["weekday"], d["contributionLevel"]) for d in w["contributionDays"]] for w in cal["weeks"]]
    active_days = [d["date"] for w in cal["weeks"] for d in w["contributionDays"] if d["contributionCount"] > 0]
    return weeks, cal["totalContributions"], latest_work(user, cc["commitContributionsByRepository"], active_days)


def latest_work(user, by_repo, active_days):
    """Most recently committed repo -> {"private": bool, "name", "url", "description", "date"}."""
    profile_repo = f"{user}/{user}".lower()
    entries = []
    for item in by_repo:
        nodes = item["contributions"]["nodes"]
        if nodes:
            repo = item["repository"]
            entries.append((nodes[0]["occurredAt"][:10], repo["pushedAt"] or "", repo))
    public = [e for e in entries if not e[2]["isPrivate"]]
    showable = [e for e in public if e[2]["nameWithOwner"].lower() != profile_repo]
    best = max(showable, key=lambda e: (e[0], e[1]), default=None)
    newest_public_day = max((e[0] for e in public), default="")
    newest_any_day = max(active_days, default="")
    newest_private = max((e for e in entries if e[2]["isPrivate"]), key=lambda e: (e[0], e[1]), default=None)

    # Activity newer than any public commit means the latest work happened in a private repo.
    if newest_any_day > newest_public_day or (newest_private and (not best or newest_private[:2] > best[:2])):
        return {"private": True}
    if best:
        r = best[2]
        return {"private": False, "name": r["name"], "url": r["url"],
                "description": r["description"] or "", "date": best[0]}
    return {"private": True}


def sample_data():
    random.seed(7)
    levels = ["NONE"] * 5 + list(LEVEL_COLORS)
    weeks = [[(d, random.choice(levels)) for d in range(7)] for _ in range(53)]
    work = {"private": False, "name": "resume-site", "url": "https://github.com/draymcfarlane/resume-site",
            "description": "My personal resume and portfolio website", "date": "2026-12-05"}
    return weeks, 1234, work


def clip(text, n):
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def update_readme(path, work):
    """Rewrite the part of README.md between <!--BUILDING:START--> and <!--BUILDING:END-->."""
    if not path or not os.path.exists(path):
        return
    if work["private"]:
        line = "🔒 Currently building something in a private repo"
    else:
        desc = f" — {html.escape(work['description'])}" if work["description"] else ""
        line = f'🔨 Currently building <a href="{work["url"]}"><b>{html.escape(work["name"])}</b></a>{desc}'
    block = f'<!--BUILDING:START-->\n<p align="center">{line}</p>\n<!--BUILDING:END-->'
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new = re.sub(r"<!--BUILDING:START-->.*?<!--BUILDING:END-->", lambda m: block, text, flags=re.S)
    if new != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)


# ---------------------------------------------------------------- helpers
css, body = [], []


def p(t):
    return f"{t / T * 100:.3f}%"


def card_vis(name, start, end):
    css.append(
        f"@keyframes {name}{{0%{{opacity:0}}{p(start)}{{opacity:0}}{p(start+.5)}{{opacity:1}}"
        f"{p(end-.5)}{{opacity:1}}{p(end)}{{opacity:0}}100%{{opacity:0}}}}"
        f".{name}{{opacity:0;animation:{name} {T}s linear infinite}}"
    )


def enter(name, t0, dur=.6, dx=0, dy=14):
    css.append(
        f"@keyframes {name}{{0%{{opacity:0;transform:translate({dx}px,{dy}px)}}"
        f"{p(t0)}{{opacity:0;transform:translate({dx}px,{dy}px)}}"
        f"{p(t0+dur)}{{opacity:1;transform:translate(0,0)}}100%{{opacity:1;transform:translate(0,0)}}}}"
        f".{name}{{animation:{name} {T}s cubic-bezier(.2,.8,.2,1) infinite}}"
    )


# ---------------------------------------------------------------- card 1: garage (0-6s)
def card_garage():
    card_vis("c1", 0, 6)
    enter("c1s", .2, .9, dx=-950, dy=0)
    enter("c1n", .8, .7)
    enter("c1t", 1.3, .7)
    chips, x = "", 60
    for i, (label, col) in enumerate([("REACT", DB), ("TYPESCRIPT", "#0066B1"), ("EXPO", RED)]):
        enter(f"c1p{i}", 1.9 + i * .35, .5, dy=10)
        w = len(label) * 10 + 34
        chips += (f'<g class="c1p{i}"><rect x="{x}" y="228" width="{w}" height="34" rx="17" fill="{col}"/>'
                  f'<text x="{x + w/2}" y="250" fill="#fff" font-size="14" font-weight="700" text-anchor="middle" '
                  f'font-family="{SANS}" letter-spacing="1">{label}</text></g>')
        x += w + 12
    body.append(f'''
<g class="c1">
  <rect width="{W}" height="{H}" fill="#0d1117"/>
  <g class="c1s">
    <polygon points="620,0 690,0 590,{H} 520,{H}" fill="{LB}"/>
    <polygon points="710,0 780,0 680,{H} 610,{H}" fill="{DB}"/>
    <polygon points="800,0 870,0 770,{H} 700,{H}" fill="{RED}"/>
  </g>
  <text x="60" y="58" fill="#8b949e" font-size="13" font-family="{MONO}" letter-spacing="3">01 / THE GARAGE</text>
  <text class="c1n" x="60" y="140" fill="#fff" font-size="54" font-weight="800" font-family="{SANS}">{NAME}</text>
  <text class="c1t" x="62" y="185" fill="{LB}" font-size="20" font-family="{SANS}">{TITLE} · Innovator · E46 owner</text>
  {chips}
</g>''')


# ---------------------------------------------------------------- card 2: terminal (6-12s)
def card_terminal():
    card_vis("c2", 6, 12)
    lines = [
        ("$ whoami", "#39FF14"),
        (f"{NAME} — {TITLE}", "#b5f5a0"),
        ("$ npm run dev", "#39FF14"),
        ("✔ ready on http://localhost:3000", "#b5f5a0"),
        ("$ npx expo start", "#39FF14"),
        ("› scan the QR code with Expo Go", "#b5f5a0"),
    ]
    term, t = "", 6.6
    for i, (txt, col) in enumerate(lines):
        y = 96 + i * 28
        typed = txt.startswith("$")
        dur = len(txt) * .028 if typed else .05
        ease = f"steps({len(txt)},end)" if typed else "linear"
        css.append(
            f"@keyframes c2l{i}{{0%{{transform:translateX(0)}}{p(t)}{{transform:translateX(0)}}"
            f"{p(t+dur)}{{transform:translateX(800px)}}100%{{transform:translateX(800px)}}}}"
            f".c2l{i}{{animation:c2l{i} {T}s {ease} infinite}}"
        )
        term += (f'<text x="60" y="{y}" fill="{col}" font-size="18" font-family="{MONO}" xml:space="preserve">{txt}</text>'
                 f'<rect class="c2l{i}" clip-path="url(#term)" x="56" y="{y-20}" width="770" height="28" fill="#050505"/>')
        t += dur + (.2 if typed else .3)
    css.append("@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}.cur{animation:blink 1s steps(1) infinite}")
    enter("c2c", t, .1, dy=0)
    body.append(f'''
<g class="c2">
  <rect width="{W}" height="{H}" fill="#050505"/>
  <clipPath id="term"><rect x="40" y="60" width="{W-80}" height="{H-90}"/></clipPath>
  <rect x="20" y="20" width="{W-40}" height="{H-40}" rx="12" fill="none" stroke="#1f3a1a"/>
  <circle cx="46" cy="44" r="6" fill="#ff5f57"/><circle cx="66" cy="44" r="6" fill="#febc2e"/><circle cx="86" cy="44" r="6" fill="#28c840"/>
  <text x="{W-46}" y="49" fill="#3d6b33" font-size="13" font-family="{MONO}" text-anchor="end" letter-spacing="3">02 / TERMINAL</text>
  {term}
  <g class="c2c"><text x="60" y="{96 + len(lines) * 28}" fill="#39FF14" font-size="18" font-family="{MONO}">$ <tspan class="cur">█</tspan></text></g>
</g>''')


# ---------------------------------------------------------------- card 3: clean (12-18s)
def building_lines(work):
    if work["private"]:
        top, bottom = "A private repo 🔒", "Heads down on something new."
    else:
        top = clip(work["name"], 32)
        d = datetime.date.fromisoformat(work["date"])
        when = f"{d:%b} {d.day}"
        bottom = clip(work["description"], 44) if work["description"] else f"Latest commit · {when}"
    return (f'<text x="60" y="188" fill="#1f2328" font-size="17" font-weight="700" font-family="{SANS}">{html.escape(top)}</text>'
            f'<text x="60" y="210" fill="#57606a" font-size="16" font-family="{SANS}">{html.escape(bottom)}</text>')


def card_clean(work):
    card_vis("c3", 12, 18)
    for name, t0 in [("c3a", 12.4), ("c3b", 12.9), ("c3c", 13.5), ("c3d", 14.0)]:
        enter(name, t0)
    skills, x = "", 60
    for s in ["HTML/CSS", "JavaScript", "TypeScript", "React", "Node.js", "Expo", "Git"]:
        w = len(s) * 8.4 + 26
        skills += (f'<rect x="{x}" y="262" width="{w}" height="28" rx="14" fill="#eef4ff" stroke="#cfe0ff"/>'
                   f'<text x="{x + w/2}" y="281" fill="#2F81F7" font-size="13" font-weight="600" '
                   f'text-anchor="middle" font-family="{SANS}">{s}</text>')
        x += w + 8
    body.append(f'''
<g class="c3">
  <rect width="{W}" height="{H}" fill="#ffffff"/>
  <rect x="0" y="0" width="6" height="{H}" fill="#2F81F7"/>
  <text x="60" y="58" fill="#8c959f" font-size="13" font-family="{MONO}" letter-spacing="3">03 / CLEAN</text>
  <text class="c3a" x="60" y="112" fill="#1f2328" font-size="42" font-weight="700" font-family="{SANS}">Hey, I'm {NAME} 👋</text>
  <g class="c3b">
    <text x="60" y="162" fill="#2F81F7" font-size="14" font-weight="700" font-family="{SANS}" letter-spacing="2">BUILDING</text>
    {building_lines(work)}
  </g>
  <g class="c3c">
    <text x="470" y="162" fill="#2F81F7" font-size="14" font-weight="700" font-family="{SANS}" letter-spacing="2">MODDING</text>
    <text x="470" y="188" fill="#57606a" font-size="16" font-family="{SANS}">CarPlay on my 2000 BMW E46 and</text>
    <text x="470" y="210" fill="#57606a" font-size="16" font-family="{SANS}">cutting the ads out of my Vizio TV.</text>
  </g>
  <g class="c3d">{skills}</g>
</g>''')


# ---------------------------------------------------------------- card 4: track day (18-32s)
def card_snake(weeks, total):
    card_vis("c4", 18, 32)
    CELL, GAP = 12, 3
    STEP = CELL + GAP
    cols = len(weeks)
    gx = (W - cols * STEP + GAP) / 2
    gy = 66
    start, dur = 18.8, 8.0

    # snake route: down week 1, up week 2, down week 3... (like the real graph's columns)
    order = []
    for c in range(cols):
        rows = range(7) if c % 2 == 0 else range(6, -1, -1)
        order += [(c, r) for r in rows]
    center = lambda c, r: (gx + c * STEP + CELL / 2, gy + r * STEP + CELL / 2)
    pts = [center(*cr) for cr in order]
    (x0, y0), (x1, y1) = pts[0], pts[1]
    (xa, ya), (xb, yb) = pts[-2], pts[-1]
    pts = [(2 * x0 - x1, 2 * y0 - y1)] + pts + [(2 * xb - xa, 2 * yb - ya)]  # enter & exit off-grid
    path_len = (len(pts) - 1) * STEP
    snake_len, head = 9 * STEP, 9
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    gap = path_len + snake_len + 100

    css.append(
        f"@keyframes snake{{0%{{stroke-dashoffset:{snake_len}}}{p(start)}{{stroke-dashoffset:{snake_len}}}"
        f"{p(start+dur)}{{stroke-dashoffset:{-path_len}}}100%{{stroke-dashoffset:{-path_len}}}}}"
        f".snake{{stroke-dasharray:{snake_len} {gap};animation:snake {T}s linear infinite}}"
        f"@keyframes head{{0%{{stroke-dashoffset:{head}}}{p(start)}{{stroke-dashoffset:{head}}}"
        f"{p(start+dur)}{{stroke-dashoffset:{-path_len-snake_len+head}}}100%{{stroke-dashoffset:{-path_len-snake_len+head}}}}}"
        f".head{{stroke-dasharray:{head} {gap};animation:head {T}s linear infinite}}"
        # each square disappears when the head reaches it (shared keyframe, per-square delay)
        f"@keyframes eat{{0%{{opacity:1}}.6%{{opacity:0}}50%{{opacity:0}}50.1%{{opacity:1}}100%{{opacity:1}}}}"
        f".e{{animation:eat {T}s linear infinite}}"
    )
    level = {(c, wd): lvl for c, week in enumerate(weeks) for wd, lvl in week}
    cells = ""
    for i, (c, r) in enumerate(order):
        if (c, r) not in level:
            continue
        x, y = gx + c * STEP, gy + r * STEP
        cells += f'<rect x="{x:.1f}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5" fill="#161b22"/>'
        col = LEVEL_COLORS.get(level[(c, r)])
        if col:
            t_eat = start + (i + 1) * STEP / (path_len + snake_len) * dur
            cells += (f'<rect class="e" style="animation-delay:-{T - t_eat:.3f}s" x="{x:.1f}" y="{y}" '
                      f'width="{CELL}" height="{CELL}" rx="2.5" fill="{col}"/>')

    end = start + dur
    css.append(
        f"@keyframes grid{{0%{{opacity:1}}{p(end-.3)}{{opacity:1}}{p(end+.5)}{{opacity:.12}}100%{{opacity:.12}}}}"
        f".grid{{animation:grid {T}s ease infinite}}"
        f"@keyframes sweep{{0%{{transform:scaleX(0)}}{p(end+.9)}{{transform:scaleX(0)}}{p(end+1.8)}{{transform:scaleX(1)}}100%{{transform:scaleX(1)}}}}"
        f".sweep{{transform-box:fill-box;transform-origin:left;animation:sweep {T}s cubic-bezier(.2,.8,.2,1) infinite}}"
    )
    enter("c4n", end + .3, .8, dy=24)
    enter("c4t", end + 1.8, .7)
    enter("c4u", end + 2.4, .7)
    body.append(f'''
<g class="c4">
  <rect width="{W}" height="{H}" fill="#0d1117"/>
  <text x="{gx}" y="44" fill="#8b949e" font-size="13" font-family="{MONO}" letter-spacing="3">04 / TRACK DAY</text>
  <text x="{W-gx}" y="44" fill="#8b949e" font-size="13" font-family="{MONO}" text-anchor="end">{total:,} contributions · last 12 months</text>
  <g class="grid">
    {cells}
    <path class="snake" d="{d}" fill="none" stroke="{RED}" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>
    <path class="head" d="{d}" fill="none" stroke="#ff9a9f" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <text class="c4n" x="{W/2}" y="170" fill="#fff" font-size="64" font-weight="800" text-anchor="middle" font-family="{SANS}">{NAME}</text>
  <g class="sweep">
    <rect x="{W/2-180}" y="190" width="120" height="8" fill="{LB}"/>
    <rect x="{W/2-60}" y="190" width="120" height="8" fill="{DB}"/>
    <rect x="{W/2+60}" y="190" width="120" height="8" fill="{RED}"/>
  </g>
  <text class="c4t" x="{W/2}" y="240" fill="#c9d1d9" font-size="20" text-anchor="middle" font-family="{SANS}">{TITLE}</text>
  <text class="c4u" x="{W/2}" y="272" fill="#8b949e" font-size="15" text-anchor="middle" font-family="{SANS}">Thanks for stopping by 🏁</text>
</g>''')


# ---------------------------------------------------------------- assemble
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="carousel.svg")
    ap.add_argument("--readme", default=None)
    args = ap.parse_args()
    out = args.out

    user, token = os.environ.get("GH_USER"), os.environ.get("GITHUB_TOKEN")
    weeks, total, work = fetch_github(user, token) if user and token else sample_data()

    card_garage()
    card_terminal()
    card_clean(work)
    card_snake(weeks, total)

    dots = ""
    for i, (s, e) in enumerate([(0, 6), (6, 12), (12, 18), (18, 32)]):
        css.append(f"@keyframes d{i}{{0%{{opacity:.25}}{p(s)}{{opacity:.25}}{p(s+.3)}{{opacity:1}}"
                   f"{p(e-.3)}{{opacity:1}}{p(e)}{{opacity:.25}}100%{{opacity:.25}}}}"
                   f".d{i}{{animation:d{i} {T}s linear infinite}}")
        dots += f'<circle class="d{i}" cx="{W/2 - 30 + i*20}" cy="{H-14}" r="4" fill="#8b949e"/>'

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
           f'<style>{"".join(css)}</style>'
           f'<clipPath id="r"><rect width="{W}" height="{H}" rx="14"/></clipPath>'
           f'<g clip-path="url(#r)"><rect width="{W}" height="{H}" fill="#0d1117"/>{"".join(body)}{dots}</g></svg>')
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg)
    with open(os.path.join(os.path.dirname(out) or ".", "expo.svg"), "w", encoding="utf-8") as f:
        f.write(EXPO_SVG)
    update_readme(args.readme, work)
    print(f"wrote {out} ({len(svg):,} bytes, {total:,} contributions) + expo.svg; building: {work}")


if __name__ == "__main__":
    main()
