"""Cover image for the 2026 state charitable-deduction post.

Writes results/post-charts/cover.html, a 1200x630 tile map of the same data
and bins as state-subsidy-map.json, drawn with the website's tile layout and
shades. Render it to a PNG with headless Chrome, then convert to WebP:

    chrome --headless=new --hide-scrollbars --force-device-scale-factor=1 \
        --window-size=1200,630 --screenshot=cover.png results/post-charts/cover.html
"""

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHARTS = ROOT / "results" / "post-charts"
PRIMARY = (0x2C, 0x7A, 0x7B)  # the website's --primary

# Tile positions copied from the website's BlogStateMap.tsx (US_STATE_TILES).
TILES = {
    "AK": (0, 0), "AL": (6, 6), "AR": (4, 5), "AZ": (1, 5), "CA": (0, 4), "CO": (2, 4),
    "CT": (9, 3), "DC": (8, 5), "DE": (9, 4), "FL": (7, 7), "GA": (7, 6), "HI": (0, 7),
    "IA": (4, 3), "ID": (1, 2), "IL": (5, 2), "IN": (5, 3), "KS": (3, 5), "KY": (5, 4),
    "LA": (4, 6), "MA": (9, 2), "MD": (8, 4), "ME": (10, 0), "MI": (6, 2), "MN": (4, 2),
    "MO": (4, 4), "MS": (5, 6), "MT": (2, 2), "NC": (6, 5), "ND": (3, 2), "NE": (3, 4),
    "NH": (10, 1), "NJ": (8, 3), "NM": (2, 5), "NV": (1, 3), "NY": (8, 2), "OH": (6, 3),
    "OK": (3, 6), "OR": (0, 3), "PA": (7, 3), "RI": (10, 3), "SC": (7, 5), "SD": (3, 3),
    "TN": (5, 5), "TX": (3, 7), "UT": (1, 4), "VA": (7, 4), "VT": (9, 1), "WA": (0, 2),
    "WI": (5, 1), "WV": (6, 4), "WY": (2, 3),
}


def shade(i, n):
    """The website's binShade: primary mixed into white from 12 to 100 percent."""
    pct = round(12 + 88 * i / (n - 1))
    rgb = [round(c * pct / 100 + 255 * (1 - pct / 100)) for c in PRIMARY]
    return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})", "#fff" if pct >= 100 else "#000"


def bin_index(value, bins):
    for i, b in enumerate(bins):
        if "below" in b and value < b["below"]:
            return i
    return len(bins) - 1


def main():
    spec = json.loads((CHARTS / "state-subsidy-map.json").read_text())
    bins, n = spec["bins"], len(spec["bins"])
    values = {r[spec["stateKey"]]: r[spec["valueKey"]] for r in spec["data"]}
    assert set(values) == set(TILES), set(values) ^ set(TILES)
    size, gap = 60, 6
    tiles = []
    for state, (col, row) in TILES.items():
        fill, text = shade(bin_index(values[state], bins), n)
        tiles.append(
            f'<div class="t" style="left:{col * (size + gap)}px;top:{row * (size + gap)}px;'
            f'background:{fill};color:{text}"><b>{state}</b><span>{values[state]:.1f}</span></div>'
        )
    legend = "".join(
        f'<li><i style="background:{shade(i, n)[0]}"></i>{escape(b["label"])}</li>'
        for i, b in enumerate(bins)
    )
    width, height = 11 * (size + gap) - gap, 8 * (size + gap) - gap
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=block" rel="stylesheet">
<style>
html,body{{margin:0;width:1200px;height:630px;background:#fff;font-family:Inter,sans-serif;color:#000;overflow:hidden}}
.left{{position:absolute;left:56px;top:64px;width:330px}}
h1{{font-size:34px;line-height:1.2;font-weight:700;margin:0 0 16px}}
p{{font-size:18px;line-height:1.4;margin:0 0 24px;color:#333}}
ul{{list-style:none;margin:0;padding:0;font-size:16px}}
li{{display:flex;align-items:center;gap:10px;margin:0 0 8px}}
li i{{width:18px;height:18px;border-radius:3px;display:inline-block}}
.map{{position:absolute;right:56px;top:{(630 - height) // 2}px;width:{width}px;height:{height}px}}
.t{{position:absolute;width:{size}px;height:{size}px;border-radius:4px;display:flex;flex-direction:column;
align-items:center;justify-content:center;font-size:13px;line-height:1.25}}
.t b{{font-size:15px;font-weight:600}}
</style></head><body>
<div class="left"><h1>State income tax saved per $1 given to charity, 2026</h1>
<p>Cents, for every US household under each state's rules</p><ul>{legend}</ul></div>
<div class="map">{"".join(tiles)}</div>
</body></html>
"""
    (CHARTS / "cover.html").write_text(html)
    print("wrote", CHARTS / "cover.html")


if __name__ == "__main__":
    main()
