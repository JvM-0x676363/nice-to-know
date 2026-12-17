"""SVG cards for the README, in the same style as the JvM-0x676363 profile."""
import re
from html import escape

BG = "#0b0d10"
LINE = "#676363"  # the hex hidden in the handle
TEXT = "#e8e4dc"
MUTED = "#a8a3a3"
ACCENT = "#ffb000"  # amber: the prompt and growth figures only
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
W = 880


def t(s: str) -> str:
    """Escapes third-party or dynamic text for SVG."""
    return escape(s or "", quote=True)


def clip(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def corners(w: int, h: int, s: int = 12, p: int = 7) -> str:
    d = (f"M{p} {p + s}V{p}H{p + s} M{w - p - s} {p}H{w - p}V{p + s} "
         f"M{w - p} {h - p - s}V{h - p}H{w - p - s} M{p + s} {h - p}H{p}V{h - p - s}")
    return f'<path d="{d}" fill="none" stroke="{TEXT}" stroke-width="1.5" opacity=".7"/>'


def delay(i: int, base: float = 0.2, step: float = 0.08) -> str:
    return f'style="animation-delay:{base + i * step:.2f}s"'


def svg(w: int, h: int, body: str, title: str, extra_css: str = "") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{t(title)}">
<title>{t(title)}</title>
<style>
text{{font-family:{MONO};fill:{TEXT}}}
.m{{fill:{MUTED}}} .a{{fill:{ACCENT}}} .b{{font-weight:700}}
.r{{opacity:0;animation:in .35s ease-out forwards}}
@keyframes in{{from{{opacity:0;transform:translateX(-6px)}}to{{opacity:1;transform:none}}}}
{extra_css}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important;opacity:1!important;transform:none!important;clip-path:none!important}}}}
</style>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="6" fill="{BG}" stroke="{LINE}"/>
{corners(w, h)}
{body}
</svg>
"""


def header(repos: int, categories: int, active: int, today: str) -> str:
    h = 196
    typing = (".type{clip-path:inset(0 100% 0 0);animation:type .8s steps(14,end) .15s forwards}"
              "@keyframes type{to{clip-path:inset(0 0 0 0)}}")
    stats = [(str(repos), "REPOSITORIES"), (str(categories), "CATEGORIES"), (str(active), "PUSHED THIS MONTH")]
    cols = "".join(
        f'<text class="r b" x="{34 + i * 210}" y="150" font-size="30" {delay(i, 0.9, 0.12)}>{t(n)}</text>'
        f'<text class="r m" x="{34 + i * 210}" y="170" font-size="11" letter-spacing="1" {delay(i, 0.9, 0.12)}>{t(label)}</text>'
        for i, (n, label) in enumerate(stats))
    body = f"""
<text x="34" y="38" font-size="11" class="m" letter-spacing="1">CURATED STARS // JvM-0x676363</text>
<text x="{W - 34}" y="38" font-size="11" class="m" text-anchor="end">sync {t(today)} UTC</text>
<line x1="34" y1="50" x2="{W - 34}" y2="50" stroke="{LINE}"/>
<g class="type"><text x="34" y="96" font-size="36" class="b"><tspan class="a">&gt; </tspan>nice-to-know</text></g>
<line x1="34" y1="118" x2="{W - 34}" y2="118" stroke="{LINE}" opacity=".5"/>
{cols}
"""
    return svg(W, h, body, f"nice-to-know: {repos} repositories in {categories} categories", typing)


def trending(rows: list[tuple[str, str, str, str]], since: str) -> str:
    """rows: (full_name, growth, stars, language)."""
    h = 88 + 24 * len(rows)
    lines = "".join(
        f'<text class="r" x="34" y="{82 + i * 24}" font-size="13" {delay(i)}>'
        f'<tspan class="m">{i + 1:02d}</tspan>'
        f'<tspan x="74">{t(clip(name, 44))}</tspan>'
        f'<tspan x="540" class="a">{t(growth)}</tspan>'
        f'<tspan x="640" class="m">★ {t(stars)}</tspan>'
        f'<tspan x="{W - 34}" text-anchor="end" class="m">{t(clip(lang, 12))}</tspan></text>'
        for i, (name, growth, stars, lang) in enumerate(rows))
    body = f"""
<text x="34" y="38" font-size="11" class="m" letter-spacing="1">TRENDING // FASTEST-GROWING STARS</text>
<text x="{W - 34}" y="38" font-size="11" class="m" text-anchor="end">stars gained since {t(since)}</text>
<line x1="34" y1="50" x2="{W - 34}" y2="50" stroke="{LINE}"/>
{lines}
"""
    label = "Trending: " + ", ".join(f"{n} {g}" for n, g, _, _ in rows)
    return svg(W, h, body, label)
