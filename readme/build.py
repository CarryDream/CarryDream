#!/usr/bin/env python3
"""Build light/dark editorial SVG profile assets and sync README.md markers.

Usage:
    python3 readme/build.py [--snapshot FILE] [--save-snapshot FILE]

Standard library only. Uses official SIL OFL Geist / Geist Mono glyph outlines
from readme/glyphs.json so SVGs render identically on every platform without
external font loading or third-party card services.

All generated SVGs are validated for well-formed XML and size budget in a
temporary directory before atomically updating assets/ and README.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG_DIR = ROOT / "readme"
ASSETS_DIR = ROOT / "assets"
README_PATH = ROOT / "README.md"

CANVAS_W = 840
MAX_SVG_BYTES = 60_000
OSS_MIN_STARS = 100
NON_CODE_LANGS = {"HTML", "CSS", "SCSS", "Less", "Makefile", "Dockerfile", "Shell"}

GENERATED_PATTERN = re.compile(
    r"^(hero|footer|github|projects|skills|oss|oss-.+|tile-.+)-(dark|light)\.svg$"
)

PALETTES = {
    "dark": {
        "paper": "#090d0e",
        "card": "#141819",
        "muted": "#202526",
        "fg": "#ebeff0",
        "label": "#cdd2d3",
        "sub": "#b1b5b6",
        "subtle": "#95999a",
        "line": "#212526",
        "strong": "#2b3031",
        "accent": "#90d7e2",
        "ramps": ["#90d7e2", "#b1b5b6", "#8a8f90", "#686d6e", "#4b5051", "#353a3b"],
    },
    "light": {
        "paper": "#f4f7f7",
        "card": "#e9eeef",
        "muted": "#dfe5e6",
        "fg": "#151c1d",
        "label": "#464e4f",
        "sub": "#4d5455",
        "subtle": "#606667",
        "line": "#dadede",
        "strong": "#c5c9ca",
        "accent": "#176a76",
        "ramps": ["#176a76", "#464e4f", "#6e7576", "#939a9b", "#b3b9ba", "#cdd2d3"],
    },
}

CHAR_FALLBACK = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2026": "...",
    "\u00a0": " ",
}

GLYPHS = json.loads((CFG_DIR / "glyphs.json").read_text(encoding="utf-8"))
CONTENT = json.loads((CFG_DIR / "content.json").read_text(encoding="utf-8"))


class BuildAborted(Exception):
    """Raised on recoverable fetch or validation errors without modifying repo files."""


# ---------------------------------------------------------------------------
# Color & text helpers
# ---------------------------------------------------------------------------
def blend(hex_a: str, hex_b: str, ratio: float) -> str:
    ra, ga, ba = int(hex_a[1:3], 16), int(hex_a[3:5], 16), int(hex_a[5:7], 16)
    rb, gb, bb = int(hex_b[1:3], 16), int(hex_b[3:5], 16), int(hex_b[5:7], 16)
    return "#{:02x}{:02x}{:02x}".format(
        round(ra + (rb - ra) * ratio),
        round(ga + (gb - ga) * ratio),
        round(ba + (bb - ba) * ratio),
    )


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    word = singular if count == 1 else (plural_form or f"{singular}s")
    return f"{count:,} {word}"


def sanitize_text(text: str) -> tuple[str, bool]:
    """Keep only characters with outlines in glyphs.json."""
    out: list[str] = []
    dropped = False
    valid = GLYPHS["sans/400"]
    for ch in unicodedata.normalize("NFKC", text):
        if ch in valid:
            out.append(ch)
        elif ch in CHAR_FALLBACK:
            out.append(CHAR_FALLBACK[ch])
        elif unicodedata.category(ch) in ("So", "Sk", "Cf", "Mn", "Me", "Cs", "Co"):
            continue
        else:
            dropped = True
    cleaned = re.sub(r"\s+", " ", "".join(out)).strip()
    return cleaned, dropped


# ---------------------------------------------------------------------------
# GitHub public data fetching
# ---------------------------------------------------------------------------
def http_get(url: str, return_headers: bool = False) -> str | tuple[str, dict[str, str]]:
    headers = {"User-Agent": f"{CONTENT['user']}-profile-builder/1.0"}
    if url.startswith("https://api.github.com/"):
        headers["Accept"] = "application/vnd.github+json"
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"

    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=25) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                if return_headers:
                    return body, {k.lower(): v for k, v in resp.headers.items()}
                return body
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (404, 409, 422):
                raise
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
        except Exception as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise BuildAborted(f"Failed to fetch {url}: {last_err}")


def api_json(path: str):
    return json.loads(http_get(f"https://api.github.com/{path}"))


def fetch_contributions(user: str) -> dict[str, int]:
    page = http_get(f"https://github.com/users/{user}/contributions")
    id_to_date = {
        cid: date_str
        for date_str, cid in re.findall(
            r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-\d+-\d+)"',
            page,
        )
    }
    if not id_to_date:
        # Handle reversed attribute ordering if GitHub markup changes
        id_to_date = {
            cid: date_str
            for cid, date_str in re.findall(
                r'id="(contribution-day-component-\d+-\d+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"',
                page,
            )
        }
    days: dict[str, int] = {}
    for target, tip in re.findall(
        r'<tool-tip[^>]*for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]*)</tool-tip>',
        page,
    ):
        if target not in id_to_date:
            continue
        m = re.match(r"([\d,]+)\s+contributions?", tip.strip())
        days[id_to_date[target]] = int(m.group(1).replace(",", "")) if m else 0
    if not days:
        raise BuildAborted("Could not parse GitHub contribution calendar.")
    return dict(sorted(days.items()))


def fetch_repo_commit_count(owner: str, repo: str) -> int:
    try:
        body, headers = http_get(
            f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=1",
            return_headers=True,
        )
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 409):
            return 0
        raise BuildAborted(f"Error counting commits for {owner}/{repo}: {exc}") from exc
    link = headers.get("link", "")
    m = re.search(r"[?&]page=(\d+)>;\s*rel=\"last\"", link)
    if m:
        return int(m.group(1))
    items = json.loads(body)
    return len(items) if isinstance(items, list) else 0


def fetch_github_snapshot(user: str) -> dict:
    days = fetch_contributions(user)
    repos = api_json(f"users/{user}/repos?per_page=100&type=owner")
    public_repos = [r for r in repos if not r.get("private")]
    own_repos = [r for r in public_repos if not r.get("fork")]
    fork_repos = [r for r in public_repos if r.get("fork")]

    # Aggregate code languages across own non-fork public repositories
    lang_bytes: dict[str, int] = {}
    all_lang_bytes: dict[str, int] = {}
    releases_by_repo: list[list] = []
    latest_tags: dict[str, str] = {}
    commits_by_repo: list[list] = []

    for r in own_repos:
        name = r["name"]
        try:
            langs = api_json(f"repos/{user}/{name}/languages")
        except urllib.error.HTTPError:
            langs = {}
        for lang, size in langs.items():
            all_lang_bytes[lang] = all_lang_bytes.get(lang, 0) + size
            if lang not in NON_CODE_LANGS:
                lang_bytes[lang] = lang_bytes.get(lang, 0) + size

        # Releases (both total count and latest tag for project tiles)
        try:
            rels = api_json(f"repos/{user}/{name}/releases?per_page=100")
            if isinstance(rels, list) and rels:
                releases_by_repo.append([name, len(rels)])
                latest_tags[f"{user}/{name}"] = rels[0].get("tag_name", "")
        except urllib.error.HTTPError:
            pass

        # Project commit count (exclude the profile README repo to avoid bot-commit inflation)
        if name.lower() != user.lower():
            cnt = fetch_repo_commit_count(user, name)
            if cnt > 0:
                commits_by_repo.append([name, cnt])

    source_langs = lang_bytes if len(lang_bytes) >= 3 else all_lang_bytes
    top_langs = sorted(source_langs.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    if not top_langs:
        raise BuildAborted("No public repository languages found.")
    lang_total = sum(v for _, v in top_langs)
    languages = [
        {"name": k, "share": round(v / lang_total, 4), "bytes": v}
        for k, v in top_langs
    ]

    commits_by_repo.sort(key=lambda pair: (-pair[1], pair[0]))
    releases_by_repo.sort(key=lambda pair: (-pair[1], pair[0]))
    stars_by_repo = sorted(
        [[r["name"], r["stargazers_count"]] for r in own_repos if r["stargazers_count"] > 0],
        key=lambda pair: (-pair[1], pair[0]),
    )

    stats = {
        "repositories": {
            "total": len(public_repos),
            "parts": [["Original", len(own_repos)], ["Forked", len(fork_repos)]],
        },
        "commits": {
            "total": sum(v for _, v in commits_by_repo),
            "parts": commits_by_repo,
        },
        "releases": {
            "total": sum(v for _, v in releases_by_repo),
            "parts": releases_by_repo,
        },
        "stars": {
            "total": sum(v for _, v in stars_by_repo),
            "parts": stars_by_repo,
        },
    }

    # Merged OSS pull requests on external popular repositories
    q = urllib.parse.quote(f"author:{user} type:pr is:merged -user:{user}")
    oss_items: dict[str, dict] = {}
    try:
        res = api_json(f"search/issues?per_page=100&sort=created&q={q}")
        for it in res.get("items", []):
            full = it["repository_url"].split("/repos/")[1]
            if full not in oss_items:
                repo_info = api_json(f"repos/{full}")
                if repo_info.get("private"):
                    continue
                oss_items[full] = {
                    "repo": full,
                    "url": repo_info["html_url"],
                    "stars": repo_info["stargazers_count"],
                    "desc": repo_info.get("description") or "",
                    "prs": [],
                }
            oss_items[full]["prs"].append(
                {
                    "number": it["number"],
                    "title": it["title"],
                    "url": it["html_url"],
                    "merged": it["pull_request"]["merged_at"][:10],
                }
            )
    except urllib.error.HTTPError:
        pass

    oss = sorted(
        [v for v in oss_items.values() if v["stars"] >= OSS_MIN_STARS],
        key=lambda v: -v["stars"],
    )

    return {
        "user": user,
        "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "days": days,
        "totalContributions": sum(days.values()),
        "languages": languages,
        "stats": stats,
        "latestTags": latest_tags,
        "oss": oss,
    }


# ---------------------------------------------------------------------------
# SVG canvas builder using vector glyph paths
# ---------------------------------------------------------------------------
class Canvas:
    def __init__(self, height: int, theme: str, aria_label: str, width: int = CANVAS_W):
        self.w = width
        self.h = height
        self.theme = theme
        self.c = PALETTES[theme]
        self.label = aria_label
        self.defs: dict[tuple[str, str, int], tuple[str, str, int]] = {}
        self.extra_defs: list[str] = []
        self.nodes: list[str] = []
        self.css: list[str] = []
        self.motion: list[str] = []

    def _glyph(self, ch: str, family: str, weight: int) -> tuple[str, str, int]:
        key = (ch, family, weight)
        if key not in self.defs:
            entry = GLYPHS[f"{family}/{weight}"].get(ch)
            if entry is None:
                raise BuildAborted(f"Missing glyph outline for {ch!r} in {family}/{weight}")
            self.defs[key] = (f"g{len(self.defs)}", entry[0], entry[1])
        return self.defs[key]

    def measure(self, text: str, size: float, family: str = "sans", weight: int = 400, tracking: float = 0.0) -> float:
        if not text:
            return 0.0
        total_em = sum(self._glyph(ch, family, weight)[2] for ch in text) + tracking * 1000 * max(len(text) - 1, 0)
        return total_em * size / 1000.0

    def text(
        self,
        text: str,
        x: float,
        y: float,
        size: float,
        fill: str,
        family: str = "sans",
        weight: int = 400,
        tracking: float = 0.0,
        anchor: str = "start",
        cls: str = "",
    ) -> float:
        if not text:
            return x
        w = self.measure(text, size, family, weight, tracking)
        if anchor == "end":
            x -= w
        elif anchor == "middle":
            x -= w / 2.0
        uses: list[str] = []
        cx = 0.0
        for idx, ch in enumerate(text):
            gid, d, adv = self._glyph(ch, family, weight)
            if d:
                uses.append(f'<use href="#{gid}" x="{cx:.0f}"/>')
            cx += adv + (tracking * 1000 if idx < len(text) - 1 else 0)
        attr = f' class="{cls}"' if cls else ""
        self.nodes.append(
            f'<g{attr} fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({size / 1000.0:g})">'
            f'{"".join(uses)}</g>'
        )
        return x + w

    def add(self, *fragments: str) -> None:
        self.nodes.extend(fragments)

    def add_def(self, fragment: str) -> None:
        self.extra_defs.append(fragment)

    def wrap(self, text: str, size: float, max_w: float, sep: str = ", ", family: str = "sans", weight: int = 400) -> list[str]:
        parts = text.split(sep)
        lines: list[str] = []
        current = ""
        for part in parts:
            candidate = f"{current}{sep}{part}" if current else part
            if current and self.measure(candidate, size, family, weight) > max_w:
                lines.append(current + sep.rstrip())
                current = part
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines

    def render(self) -> str:
        glyph_defs = "".join(
            f'<path id="{gid}" d="{d}"/>' for gid, d, _ in self.defs.values() if d
        )
        all_defs = glyph_defs + "".join(self.extra_defs)
        style = "".join(self.css)
        if self.motion:
            style += "@media (prefers-reduced-motion:no-preference){" + "".join(self.motion) + "}"
        style_tag = f"<style>{style}</style>" if style else ""
        defs_tag = f"<defs>{all_defs}</defs>" if all_defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{html.escape(self.label)}">'
            f"{style_tag}{defs_tag}{''.join(self.nodes)}</svg>\n"
        )


def draw_panel(cv: Canvas, color: str | None = None) -> None:
    cv.add(f'<rect width="100%" height="100%" rx="2" fill="{color or cv.c["paper"]}"/>')


def draw_section_header(cv: Canvas, y: int, title: str, meta: str = "") -> int:
    cv.text(title, 32, y + 44, 44, cv.c["fg"], weight=500, tracking=-0.03)
    if meta:
        cv.text(meta, cv.w - 32, y + 44, 26, cv.c["subtle"], anchor="end")
    cv.add(f'<rect x="32" y="{y + 72}" width="{cv.w - 64}" height="1" fill="{cv.c["strong"]}"/>')
    return y + 72


def draw_subsection_header(cv: Canvas, y: int, title: str, value: str = "", rule: bool = True) -> None:
    if rule:
        cv.add(f'<rect x="32" y="{y - 44}" width="{cv.w - 64}" height="1" fill="{cv.c["line"]}"/>')
    cv.text(title, 32, y, 28, cv.c["label"])
    if value:
        cv.text(value, cv.w - 32, y, 28, cv.c["fg"], family="mono", weight=500, anchor="end")


def draw_arrow_link(cv: Canvas, label: str, y: float, color: str, size: float = 26) -> None:
    ax = cv.w - 32 - 12
    ay = y - 15
    cv.add(
        f'<path d="M{ax} {ay + 12}L{ax + 12} {ay}M{ax + 3} {ay}H{ax + 12}V{ay + 9}" '
        f'fill="none" stroke="{color}" stroke-width="2.2" stroke-linecap="square"/>'
    )
    cv.text(label, ax - 10, y, size, color, anchor="end")


# ---------------------------------------------------------------------------
# Custom architectural geometric stroke wordmark: CARRYDREAM
# Coordinate system: viewBox="0 0 1120 140", active letter band y in [10, 130]
# ---------------------------------------------------------------------------
def wordmark_paths() -> list[str]:
    """Return ordered SVG path data strings for the CARRYDREAM monoline wordmark."""
    paths: list[str] = []

    def add_c(x0: int) -> None:
        paths.append(
            f"M{x0 + 82} 18H{x0 + 44}C{x0 + 16} 18 {x0 + 8} 36 {x0 + 8} 70"
            f"C{x0 + 8} 104 {x0 + 16} 122 {x0 + 44} 122H{x0 + 82}"
        )

    def add_a(x0: int) -> None:
        paths.append(f"M{x0 + 5} 134L{x0 + 40} 18H{x0 + 52}L{x0 + 87} 134")
        paths.append(f"M{x0 + 23} 90H{x0 + 69}")

    def add_r(x0: int) -> None:
        paths.append(
            f"M{x0 + 8} 130V18H{x0 + 46}C{x0 + 70} 18 {x0 + 78} 29 {x0 + 78} 46"
            f"C{x0 + 78} 63 {x0 + 70} 74 {x0 + 46} 74H{x0 + 8}"
        )
        paths.append(f"M{x0 + 46} 74L{x0 + 80} 134")

    def add_y(x0: int) -> None:
        paths.append(f"M{x0 + 5} 6L{x0 + 44} 70L{x0 + 83} 6")
        paths.append(f"M{x0 + 44} 70V130")

    def add_d(x0: int) -> None:
        paths.append(
            f"M{x0 + 8} 18V122H{x0 + 42}C{x0 + 72} 122 {x0 + 82} 104 {x0 + 82} 70"
            f"C{x0 + 82} 36 {x0 + 72} 18 {x0 + 42} 18H{x0 + 8}"
        )

    def add_e(x0: int) -> None:
        paths.append(f"M{x0 + 76} 18H{x0 + 8}V122H{x0 + 76}")
        paths.append(f"M{x0 + 8} 70H{x0 + 64}")

    def add_m(x0: int) -> None:
        paths.append(
            f"M{x0 + 8} 130V18H{x0 + 20}L{x0 + 54} 88L{x0 + 88} 18H{x0 + 100}V130"
        )

    # Carefully balanced horizontal cadence across 1120 units (left margin 10, right margin 10)
    add_c(10)    # 10..92
    add_a(116)   # 116..208
    add_r(232)   # 232..314
    add_r(338)   # 338..420
    add_y(442)   # 442..530
    add_d(554)   # 554..642
    add_r(666)   # 666..748
    add_e(772)   # 772..848
    add_a(872)   # 872..964
    add_m(988)   # 988..1096
    return paths


def draw_wordmark(cv: Canvas, x: float, y: float, w: float, stroke_w: float, animated: bool = False) -> float:
    vb_w, vb_h = 1106, 140
    h = w * vb_h / vb_w
    clip_id = "wm-clip-hero" if animated else "wm-clip-foot"
    cls = ' class="wm"' if animated else ""
    paths_svg = "".join(f'<path pathLength="1" d="{d}"/>' for d in wordmark_paths())
    cv.add(
        f'<svg x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'viewBox="0 0 {vb_w} {vb_h}" overflow="hidden"{cls}>'
        f'<clipPath id="{clip_id}"><rect x="0" y="10" width="{vb_w}" height="120"/></clipPath>'
        f'<g clip-path="url(#{clip_id})" fill="none" stroke="{cv.c["fg"]}" '
        f'stroke-width="{stroke_w}" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="6">'
        f"{paths_svg}</g></svg>"
    )
    return h


# ---------------------------------------------------------------------------
# Bands & Cards
# ---------------------------------------------------------------------------
def build_hero(theme: str) -> Canvas:
    roles = CONTENT["roles"]
    interests = CONTENT["interests"]
    aria = f"{CONTENT['displayName']} — {' / '.join(roles)} — {' / '.join(interests)}"
    cv = Canvas(508, theme, aria)
    draw_panel(cv)

    # Geometric wordmark
    wm_h = draw_wordmark(cv, 32, 64, CANVAS_W - 64, stroke_w=16, animated=True)
    rule_y = round(64 + wm_h + 44)
    cv.add(f'<rect class="rule" x="32" y="{rule_y}" width="{CANVAS_W - 64}" height="1" fill="{cv.c["strong"]}"/>')

    # Role lines + right-aligned profile link
    r1_y = rule_y + 62
    r2_y = r1_y + 44
    cv.text(roles[0], 32, r1_y, 30, cv.c["fg"], weight=500, tracking=-0.015, cls="fade d1")
    if len(roles) > 1:
        cv.text(roles[1], 32, r2_y, 26, cv.c["sub"], cls="fade d2")

    cv.add('<g class="fade d2">')
    draw_arrow_link(cv, CONTENT["profileLabel"], r2_y, cv.c["subtle"], size=23)
    cv.add("</g>")

    # Bottom interest strip
    div2_y = r2_y + 44
    cv.add(f'<g class="fade d3"><rect x="32" y="{div2_y}" width="{CANVAS_W - 64}" height="1" fill="{cv.c["line"]}"/>')

    # Layout interests with "/" separators cleanly across lines
    x = 32.0
    iy = div2_y + 50
    sep = " / "
    sep_w = cv.measure(sep, 24)
    max_x = CANVAS_W - 32
    for idx, item in enumerate(interests):
        iw = cv.measure(item, 24)
        need = iw + (sep_w if idx > 0 and x > 32.0 else 0)
        if x > 32.0 and x + need > max_x:
            x = 32.0
            iy += 38
        elif idx > 0 and x > 32.0:
            x = cv.text(sep, x, iy, 24, cv.c["subtle"])
        x = cv.text(item, x, iy, 24, cv.c["label"])

    # Right-aligned location on the final interest line if it fits
    loc = CONTENT.get("location", "")
    if loc:
        loc_w = cv.measure(loc, 24, family="mono")
        if x + 28 + loc_w <= max_x:
            cv.text(loc, max_x, iy, 24, cv.c["subtle"], family="mono", anchor="end")
        else:
            iy += 38
            cv.text(loc, 32, iy, 24, cv.c["subtle"], family="mono")

    cv.add("</g>")
    cv.h = iy + 48

    # Subtle draw-in animations (respecting prefers-reduced-motion)
    delays = "".join(
        f".wm path:nth-child({i + 1}){{animation-delay:{i * 0.055:.3f}s}}"
        for i in range(len(wordmark_paths()))
    )
    cv.motion.append(
        "@keyframes draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}"
        "@keyframes rule{from{transform:scaleX(0)}}"
        "@keyframes fadeUp{from{opacity:0;transform:translateY(6px)}}"
        ".wm path{stroke-dasharray:1 1;animation:draw .85s cubic-bezier(.55,0,.2,1) both}"
        + delays
        + ".rule{transform-origin:32px 0;animation:rule .55s cubic-bezier(.2,0,0,1) .75s both}"
        ".fade{animation:fadeUp .45s cubic-bezier(.2,0,0,1) both}"
        ".d1{animation-delay:1.0s}.d2{animation-delay:1.15s}.d3{animation-delay:1.3s}"
    )
    return cv


def build_footer(theme: str) -> Canvas:
    year = dt.datetime.now(dt.timezone.utc).year
    aria = f"{CONTENT['displayName']} — {CONTENT['profileLabel']}"
    cv = Canvas(208, theme, aria)
    draw_panel(cv)

    draw_wordmark(cv, 32, 48, 340, stroke_w=10, animated=False)
    cv.add(f'<rect x="32" y="128" width="{CANVAS_W - 64}" height="1" fill="{cv.c["strong"]}"/>')
    cv.text(f"© {year} {CONTENT['displayName']}", 32, 174, 24, cv.c["subtle"])
    draw_arrow_link(cv, CONTENT["profileLabel"], 174, cv.c["subtle"], size=24)
    return cv


def fold_parts(parts: list[list], keep: int = 3) -> list[list]:
    if len(parts) <= keep + 1:
        return parts
    tail_sum = sum(v for _, v in parts[keep:])
    return parts[:keep] + [[f"{len(parts) - keep} others", tail_sum]]


def draw_stacked_bar(cv: Canvas, y: float, shares: list[float], tones: list[str], t0: float | None = None) -> None:
    x = 32.0
    total_w = CANVAS_W - 64
    for idx, (share, tone) in enumerate(zip(shares, tones)):
        seg_w = total_w * share
        if seg_w <= 0:
            continue
        anim = f' class="gx" style="animation-delay:{t0 + idx * 0.07:.2f}s"' if t0 is not None else ""
        cv.add(f'<rect{anim} x="{x:.1f}" y="{y:.1f}" width="{max(seg_w - 2, 2):.1f}" height="12" fill="{tone}"/>')
        x += seg_w


def github_alt_text(gh: dict) -> str:
    contrib = f"Contributions in the last year: {gh['totalContributions']:,}"
    langs = "Top languages: " + ", ".join(
        f"{item['name']} {item['share'] * 100:.1f}%" for item in gh["languages"]
    )
    rows = [
        ("Repositories", gh["stats"]["repositories"]),
        ("Commits", gh["stats"]["commits"]),
        ("Releases", gh["stats"]["releases"]),
        ("Stars", gh["stats"]["stars"]),
    ]
    st = "Stats: " + "; ".join(
        f"{label} {d['total']:,} ("
        + ", ".join(f"{name} {val:,}" for name, val in fold_parts(d["parts"]))
        + ")"
        for label, d in rows
        if d["total"] > 0
    )
    return f"GitHub — {contrib} / {langs} / {st}"


def build_github_band(theme: str, gh: dict) -> Canvas:
    cv = Canvas(2600, theme, github_alt_text(gh))
    draw_panel(cv)
    c = cv.c
    tones = c["ramps"]

    draw_section_header(cv, 40, "GitHub", f"@{gh['user']}")
    draw_subsection_header(
        cv, 176, "Contributions in the last year", f"{gh['totalContributions']:,}", rule=False
    )

    # Weekly contribution bar chart
    day_items = list(gh["days"].items())
    weeks = [day_items[i : i + 7] for i in range(0, len(day_items), 7)]
    weekly_sums = [sum(v for _, v in wk) for wk in weeks]
    max_wk = max(weekly_sums) or 1

    top = 204
    hmax = 120
    base = top + hmax
    pitch = (CANVAS_W - 64) / len(weeks)
    bw = 9
    cv.add(f'<rect x="32" y="{base}" width="{CANVAS_W - 64}" height="1" fill="{c["line"]}"/>')
    bar_fill = blend(c["muted"], c["accent"], 0.68)

    for idx, total in enumerate(weekly_sums):
        bx = 32 + idx * pitch + (pitch - bw) / 2
        if total > 0:
            bh = max(3.0, hmax * total / max_wk)
            cv.add(
                f'<rect class="gy" style="animation-delay:{idx * 0.011:.3f}s" '
                f'x="{bx:.1f}" y="{base - bh:.1f}" width="{bw}" height="{bh:.1f}" fill="{bar_fill}"/>'
            )
        else:
            cv.add(f'<rect x="{bx:.1f}" y="{base - 2:.1f}" width="{bw}" height="2" fill="{c["muted"]}"/>')

    prev_month = None
    for idx, wk in enumerate(weeks):
        month = int(wk[0][0][5:7])
        if prev_month is not None and month != prev_month:
            label = str(month)
            tx = 32 + idx * pitch + (pitch - cv.measure(label, 24, "mono")) / 2
            cv.text(label, tx, base + 38, 24, c["subtle"], family="mono")
        prev_month = month
    y = base + 38

    # Top languages stacked bar + 2-column legend
    draw_subsection_header(cv, y + 76, "Top languages")
    y_lang = y + 104
    langs = gh["languages"]
    draw_stacked_bar(cv, y_lang, [l["share"] for l in langs], tones, t0=0.7)
    rows_per_col = (len(langs) + 1) // 2
    for idx, (lang, tone) in enumerate(zip(langs, tones)):
        col = idx // rows_per_col
        row = idx % rows_per_col
        x0 = 32 + col * 408
        x1 = x0 + 368
        ry = y_lang + 40 + row * 48
        if row:
            cv.add(f'<rect x="{x0}" y="{ry}" width="368" height="1" fill="{c["line"]}"/>')
        cv.add(f'<rect x="{x0}" y="{ry + 16}" width="15" height="15" fill="{tone}"/>')
        cv.text(lang["name"], x0 + 28, ry + 34, 27, c["fg"])
        cv.text(f"{lang['share'] * 100:.1f}%", x1, ry + 34, 27, c["label"], family="mono", anchor="end")
    y = y_lang + 40 + rows_per_col * 48

    # Stats breakdown rows
    draw_subsection_header(cv, y + 76, "Stats")
    y += 92
    stat_rows = [
        ("Repositories", gh["stats"]["repositories"]),
        ("Commits", gh["stats"]["commits"]),
        ("Releases", gh["stats"]["releases"]),
        ("Stars", gh["stats"]["stars"]),
    ]
    visible_rows = [(lbl, d) for lbl, d in stat_rows if d["total"] > 0]
    for r_idx, (label, data) in enumerate(visible_rows):
        parts = fold_parts(data["parts"])
        if r_idx:
            cv.add(f'<rect x="32" y="{y}" width="{CANVAS_W - 64}" height="1" fill="{c["line"]}"/>')
        cv.text(label, 32, y + 52, 28, c["label"])
        cv.text(f"{data['total']:,}", CANVAS_W - 32, y + 56, 38, c["fg"], family="mono", anchor="end")
        draw_stacked_bar(
            cv,
            y + 80,
            [v / data["total"] for _, v in parts],
            tones,
            t0=1.1 + r_idx * 0.14,
        )
        lx, ly = 32.0, y + 132
        for (pname, val), tone in zip(parts, tones):
            val_str = f"{val:,}"
            name_w = cv.measure(pname, 25)
            val_w = cv.measure(val_str, 25, "mono")
            item_w = 22 + name_w + 10 + val_w
            if lx > 32.0 and lx + item_w > CANVAS_W - 32:
                lx = 32.0
                ly += 38
            cv.add(f'<rect x="{lx:.0f}" y="{ly - 17}" width="13" height="13" fill="{tone}"/>')
            cv.text(pname, lx + 22, ly, 25, c["label"])
            cv.text(val_str, lx + 22 + name_w + 10, ly, 25, c["fg"], family="mono")
            lx += item_w + 28
        y = ly + 34

    cv.h = y + 24
    cv.motion.append(
        "@keyframes gy{from{transform:scaleY(0)}}"
        "@keyframes gx{from{transform:scaleX(0)}}"
        ".gy{transform-box:fill-box;transform-origin:50% 100%;animation:gy .5s cubic-bezier(.2,0,0,1) both}"
        ".gx{transform-box:fill-box;transform-origin:0 50%;animation:gx .45s cubic-bezier(.2,0,0,1) both}"
    )
    return cv


def build_band_header(theme: str, title: str, meta: str = "") -> Canvas:
    cv = Canvas(132, theme, f"{title} — {meta}" if meta else title)
    draw_panel(cv)
    draw_section_header(cv, 40, title, meta)
    return cv


def resolve_project_label(item: dict, latest_tags: dict[str, str]) -> str:
    label = item.get("label", "")
    repo = item.get("repo", "")
    if item.get("autoRelease") and repo in latest_tags and latest_tags[repo]:
        tag = latest_tags[repo]
        if re.match(r"^V\d", tag):
            tag = "v" + tag[1:]
        if item.get("live") and label:
            return f"{label} · {tag}"
        return tag
    return label


def project_alt_text(item: dict, label: str) -> str:
    meta = ", ".join(x for x in (item.get("category", ""), label, item.get("lang", "")) if x)
    return f"{item['name']} — {meta}"


def build_project_tile(
    theme: str, item: dict, label: str, width: int, height: int, side: str | None = None
) -> Canvas:
    # Reserve an 8px top gap inside each tile so rows share the exact 8px gutter used between columns
    top_gap = 8
    total_h = height + top_gap
    cv = Canvas(total_h, theme, project_alt_text(item, label), width=width)
    c = cv.c
    x0, x1 = (0, width - 4) if side == "left" else (4, width) if side == "right" else (0, width)
    card_w = x1 - x0
    cv.add_def(f'<clipPath id="tile-clip"><rect x="{x0}" y="{top_gap}" width="{card_w}" height="{height}" rx="2"/></clipPath>')
    cv.add(f'<rect x="{x0}" y="{top_gap}" width="{card_w}" height="{height}" rx="2" fill="{c["card"]}"/>')

    # Subtle giant watermark title bleeding off the right edge
    wm_size = height * 0.60
    wm_text = item["name"]
    wm_w = cv.measure(wm_text, wm_size, weight=500, tracking=-0.04)
    wx = max(x0 + card_w * 0.28, x1 + wm_size * 0.26 - wm_w)
    cv.add('<g clip-path="url(#tile-clip)">')
    cv.text(wm_text, wx, top_gap + height * 0.58, wm_size, blend(c["card"], c["fg"], 0.065), weight=500, tracking=-0.04)
    cv.add("</g>")

    # Top-left status/release label
    lx = x0 + 28
    if item.get("live"):
        cv.add(f'<circle cx="{x0 + 33}" cy="{top_gap + 39}" r="5" fill="{c["accent"]}"/>')
        lx = x0 + 48
    if label:
        is_ver = bool(re.match(r"^[vV]\d", label))
        cv.text(label, lx, top_gap + 48, 25, c["label"], family="mono" if is_ver else "sans")

    # Top-right language stack
    if item.get("lang"):
        cv.text(item["lang"], x1 - 28, top_gap + 48, 25, c["subtle"], family="mono", anchor="end")

    # Bottom-left category & project title
    wide = card_w > 500
    cv.text(item["category"], x0 + 28, total_h - 28 - (60 if wide else 48), 25, c["label"])
    base_size = 54.0 if wide else 38.0
    unit_w = cv.measure(item["name"], 1000.0, weight=500, tracking=-0.02) / 1000.0
    title_size = min(base_size, (card_w - 56) / max(unit_w, 0.1))
    cv.text(item["name"], x0 + 28, total_h - 28, title_size, c["fg"], weight=500, tracking=-0.02)
    return cv


def layout_grid(items: list[dict]) -> list[tuple[dict, str | None]]:
    out: list[tuple[dict, str | None]] = []
    buf: list[dict] = []

    def flush() -> None:
        for i, it in enumerate(buf):
            if len(buf) % 2 == 1 and i == len(buf) - 1:
                out.append((it, None))
            else:
                out.append((it, "left" if i % 2 == 0 else "right"))
        buf.clear()

    for it in items:
        if it.get("wide"):
            flush()
            out.append((it, None))
        else:
            buf.append(it)
    flush()
    return out


def prepare_oss(gh: dict) -> list[dict]:
    cleaned: list[dict] = []
    for entry in gh.get("oss", []):
        desc, dropped = sanitize_text(entry.get("desc", ""))
        prs = [
            {**p, "title": sanitize_text(p.get("title", ""))[0]}
            for p in entry.get("prs", [])
        ]
        cleaned.append({**entry, "desc": "" if dropped else desc, "prs": prs})
    return cleaned


def oss_alt_text(entry: dict) -> str:
    prs = "; ".join(f"#{p['number']} {p['title']} ({p['merged']})" for p in entry["prs"])
    desc = f" {entry['desc']}" if entry["desc"] else ""
    label = "PR" if len(entry["prs"]) == 1 else "PRs"
    return f"{entry['repo']} ({plural(entry['stars'], 'star')}):{desc} Merged {label}: {prs}"


def build_oss_card(theme: str, entry: dict) -> Canvas:
    probe = Canvas(1, theme, "")
    desc_lines = probe.wrap(entry["desc"], 25, CANVAS_W - 56, " ") if entry["desc"] else []
    pr_rows = [
        (p, probe.wrap(p["title"], 27, CANVAS_W - 28 - 116 - 180, " ") if p["title"] else [])
        for p in entry["prs"]
    ]
    gap = 16 if desc_lines else 0
    h = 64 + gap + len(desc_lines) * 38 + 40 + sum(max(len(t), 1) * 40 + 32 for _, t in pr_rows) + 8
    cv = Canvas(h, theme, oss_alt_text(entry))
    c = cv.c
    cv.add(f'<rect width="{CANVAS_W}" height="{h}" rx="2" fill="{c["card"]}"/>')
    cv.text(entry["repo"], 28, 62, 34, c["fg"], weight=500, tracking=-0.02)
    stars_txt = f"{entry['stars']:,}"
    cv.text(stars_txt, CANVAS_W - 28, 62, 27, c["fg"], family="mono", anchor="end")
    cv.text("Stars", CANVAS_W - 28 - cv.measure(stars_txt, 27, "mono") - 10, 62, 25, c["subtle"], anchor="end")
    y = 62 + gap
    for line in desc_lines:
        y += 38
        cv.text(line, 28, y, 25, c["label"])
    y += 28
    for pr, lines in pr_rows:
        cv.add(f'<rect x="28" y="{y}" width="{CANVAS_W - 56}" height="1" fill="{c["line"]}"/>')
        cv.text(f"#{pr['number']}", 28, y + 44, 25, c["subtle"], family="mono")
        for idx, line in enumerate(lines):
            cv.text(line, 144, y + 44 + idx * 40, 27, c["fg"])
        cv.text(pr["merged"], CANVAS_W - 28, y + 44, 25, c["subtle"], family="mono", anchor="end")
        y += max(len(lines), 1) * 40 + 32
    return cv


def build_skills_band(theme: str) -> Canvas:
    skills = CONTENT["skills"]
    probe = Canvas(1, theme, "")
    rows = [(probe.wrap(k, 25, 240, " "), probe.wrap(v, 27, 500, ", ")) for k, v in skills]
    h = 112 + sum(max(len(a), len(b)) * 42 + 30 for a, b in rows) + 36
    aria = "Skills — " + " / ".join(f"{k}: {v}" for k, v in skills)
    cv = Canvas(h, theme, aria)
    draw_panel(cv)
    y = draw_section_header(cv, 40, "Skills")
    for idx, (lab_lines, val_lines) in enumerate(rows):
        if idx:
            cv.add(f'<rect x="32" y="{y}" width="{CANVAS_W - 64}" height="1" fill="{cv.c["line"]}"/>')
        for j, text in enumerate(lab_lines):
            cv.text(text, 32, y + 46 + j * 42, 25, cv.c["label"])
        for j, text in enumerate(val_lines):
            cv.text(text, 308, y + 46 + j * 42, 27, cv.c["fg"])
        y += max(len(lab_lines), len(val_lines)) * 42 + 30
    return cv


# ---------------------------------------------------------------------------
# Assembly & README synchronization
# ---------------------------------------------------------------------------
def picture_tag(base: str, alt: str, href: str | None = None, width: str = "100%") -> str:
    pic = (
        f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{base}-dark.svg">'
        f'<img src="assets/{base}-light.svg" width="{width}" alt="{html.escape(alt)}"></picture>'
    )
    return f'<a href="{href}">{pic}</a>' if href else pic


def generate_all(gh: dict) -> tuple[dict[str, str], dict[str, str]]:
    featured = CONTENT["featured"]
    projects = CONTENT["projects"]
    latest_tags = gh.get("latestTags", {})
    oss_entries = prepare_oss(gh)

    featured_label = resolve_project_label(featured, latest_tags)
    project_labels = {p["name"]: resolve_project_label(p, latest_tags) for p in projects}
    total_projects = 1 + len(projects)

    svgs: dict[str, str] = {}
    for theme in PALETTES:
        svgs[f"hero-{theme}.svg"] = build_hero(theme).render()
        svgs[f"github-{theme}.svg"] = build_github_band(theme, gh).render()
        svgs[f"projects-{theme}.svg"] = build_band_header(
            theme, "Projects", plural(total_projects, "project")
        ).render()
        svgs[f"tile-{slugify(featured['name'])}-{theme}.svg"] = build_project_tile(
            theme, featured, featured_label, CANVAS_W, 336
        ).render()
        for item, side in layout_grid(projects):
            tile_w = 420 if side else CANVAS_W
            tile_h = 256 if side else 296
            svgs[f"tile-{slugify(item['name'])}-{theme}.svg"] = build_project_tile(
                theme, item, project_labels[item["name"]], tile_w, tile_h, side
            ).render()
        if oss_entries:
            pr_total = sum(len(e["prs"]) for e in oss_entries)
            svgs[f"oss-{theme}.svg"] = build_band_header(
                theme, "OSS Contributions", plural(pr_total, "merged PR")
            ).render()
            for entry in oss_entries:
                svgs[f"oss-{slugify(entry['repo'])}-{theme}.svg"] = build_oss_card(theme, entry).render()
        svgs[f"skills-{theme}.svg"] = build_skills_band(theme).render()
        svgs[f"footer-{theme}.svg"] = build_footer(theme).render()

    # Build README replacement blocks
    tiles_html = "".join(
        picture_tag(
            f"tile-{slugify(item['name'])}",
            project_alt_text(item, project_labels[item["name"]]),
            item["url"],
            width="50%" if side else "100%",
        )
        for item, side in layout_grid(projects)
    )
    projects_block = "\n".join(
        [
            picture_tag("projects", f"Projects — {plural(total_projects, 'project')}"),
            picture_tag(
                f"tile-{slugify(featured['name'])}",
                project_alt_text(featured, featured_label),
                featured["url"],
            )
            + tiles_html,
        ]
    )

    if oss_entries:
        pr_total = sum(len(e["prs"]) for e in oss_entries)
        oss_cards = "\n".join(
            picture_tag(
                f"oss-{slugify(e['repo'])}",
                oss_alt_text(e),
                e["prs"][0]["url"]
                if len(e["prs"]) == 1
                else f"{e['url']}/pulls?q=is%3Apr+author%3A{gh['user']}+is%3Amerged",
            )
            for e in oss_entries
        )
        oss_block = picture_tag("oss", f"OSS Contributions — {plural(pr_total, 'merged PR')}") + "\n" + oss_cards
    else:
        oss_block = ""

    blocks = {
        "github": picture_tag("github", github_alt_text(gh)),
        "projects": projects_block,
        "oss": oss_block,
        "skills": picture_tag(
            "skills",
            "Skills — " + " / ".join(f"{k}: {v}" for k, v in CONTENT["skills"]),
        ),
    }
    return svgs, blocks


def patch_readme(readme: str, blocks: dict[str, str]) -> str:
    for name, body in blocks.items():
        pattern = re.compile(rf"(<!-- {name}:start -->\n).*?(\n?<!-- {name}:end -->)", re.S)
        matches = pattern.findall(readme)
        if len(matches) != 1:
            raise BuildAborted(f"README.md must contain exactly one <!-- {name}:start/end --> block.")
        replacement = (lambda m, b=body: f"{m.group(1)}{b}\n<!-- {name}:end -->" if b else f"{m.group(1)}<!-- {name}:end -->")
        readme = pattern.sub(replacement, readme)
    return readme


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate editorial profile SVGs and sync README.md")
    parser.add_argument("--snapshot", help="Read GitHub data snapshot JSON instead of querying GitHub")
    parser.add_argument("--save-snapshot", help="Write fetched GitHub data snapshot JSON to path")
    args = parser.parse_args()

    try:
        if args.snapshot:
            gh = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))
        else:
            gh = fetch_github_snapshot(CONTENT["user"])
            if args.save_snapshot:
                Path(args.save_snapshot).write_text(
                    json.dumps(gh, ensure_ascii=False, indent=2), encoding="utf-8"
                )

        svgs, blocks = generate_all(gh)
        readme_text = patch_readme(README_PATH.read_text(encoding="utf-8"), blocks)

        # Validate every SVG before touching disk
        for filename, content in svgs.items():
            size = len(content.encode("utf-8"))
            if size > MAX_SVG_BYTES:
                raise BuildAborted(f"{filename} exceeds {MAX_SVG_BYTES:,} bytes ({size:,} bytes)")
            ET.fromstring(content)
    except BuildAborted as exc:
        sys.exit(f"Aborted (nothing changed): {exc}")

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for filename, content in svgs.items():
            (tmp / filename).write_text(content, encoding="utf-8")
        for existing in ASSETS_DIR.iterdir():
            if GENERATED_PATTERN.match(existing.name) and existing.name not in svgs:
                existing.unlink()
        for filename in svgs:
            shutil.copyfile(tmp / filename, ASSETS_DIR / filename)

    README_PATH.write_text(readme_text, encoding="utf-8")
    max_sz = max(len(t.encode("utf-8")) for t in svgs.values())
    print(f"Built {len(svgs)} SVGs (largest: {max_sz:,} bytes) and updated README.md.")


if __name__ == "__main__":
    main()
