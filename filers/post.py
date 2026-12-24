"""The post's figures: what a $5,000 gift saves two filers in state income tax, 2026.

Reads results/filers-<version>.csv (filers/run.py) and filers/renter-rules.csv, and writes:
  results/filers-by-state-2026.csv       both filers at $100,000 of wages, one row per state
  results/filers-table-2026.md           the post's table
  results/post-charts/filers-map.json    state tile map with a view per filer
  results/post-charts/filers-by-income.json  line chart with a view per state
  results/post-charts/filers-cover.html  the cover image, from the map's homeowner view

The saving is the tax without the gift minus the tax with it, over $5,000: cents per $1 given.
The two chart specs follow the website's chart blocks (policyengine-app-v2,
website/src/components/blog/BlogStateMap.tsx and BlogLineChart.tsx).

Run: python -I filers/post.py
"""

import csv
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from post_cover import TILES, bin_index, shade  # noqa: E402

VERSION = "2.239.23"
GIFT = 5_000
FEATURED = 100_000
FILERS = {"homeowner": "Homeowner", "renter": "Renter"}
SOURCE = f"Source: PolicyEngine US {VERSION}"
BINS = [{"below": 0.05, "label": "Nothing"}, {"below": 2, "label": "Under 2¢"}, {"below": 4, "label": "2¢ to 3.9¢"},
        {"below": 5, "label": "4¢ to 4.9¢"}, {"below": 6, "label": "5¢ to 5.9¢"}, {"label": "6¢ and up"}]
CENTS = {"decimals": 1, "suffix": "¢"}
NAMES = json.loads((ROOT / "filers" / "state-names.json").read_text())


def load():
    """{(state, wages, filer): row} with each tax's saving in dollars."""
    out = {}
    with (ROOT / "results" / f"filers-{VERSION}.csv").open() as f:
        for r in csv.DictReader(f):
            saved = {t: float(r[f"{t}_income_tax_without_gift"]) - float(r[f"{t}_income_tax_with_gift"])
                     for t in ("state", "local")}
            saved["federal"] = float(r["income_tax_without_gift"]) - float(r["income_tax_with_gift"])
            out[r["state"], int(r["wages"]), r["filer"]] = saved
    return out


def cents(dollars, digits=1):
    """Cents per $1 given, rounded half up from the saving to the cent."""
    exact = Decimal(f"{dollars:.2f}") * 100 / GIFT
    return float(exact.quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP)) + 0.0  # + 0.0 turns -0.0 into 0.0


def by_state(savings):
    rows = []
    for state in sorted(NAMES, key=NAMES.get):
        row = {"state": state}
        for filer in FILERS:
            s = savings[state, FEATURED, filer]
            row[f"{filer}_state_saved"] = f"{s['state']:.2f}"
            row[f"{filer}_state_cents"] = f"{cents(s['state'], 2):.2f}"
            row[f"{filer}_federal_cents"] = f"{cents(s['federal'], 2):.2f}"
        rows.append(row)
    return rows


def map_spec(savings):
    return {
        "type": "stateMap",
        "title": "State income tax saved per $1 given, 2026",
        "subtitle": "Single filer earning $100,000 who gives $5,000 in cash",
        "stateKey": "state",
        "select": {"label": "Filer", "default": "homeowner"},
        "views": [{"key": k, "name": n} for k, n in FILERS.items()],
        "bins": BINS,
        "data": [{"state": s, **{f: cents(savings[s, FEATURED, f]["state"]) for f in FILERS}}
                 for s in sorted(NAMES, key=NAMES.get)],
        "format": CENTS,
        "source": SOURCE,
    }


def saves_somewhere(savings):
    """States where the gift changes either filer's tax by 0.05 cents per $1 or more at some income."""
    return [s for s in sorted(NAMES, key=NAMES.get)
            if any(abs(cents(v["state"])) > 0 for (st, _, _), v in savings.items() if st == s)]


def income_spec(savings):
    wages = sorted({w for _, w, _ in savings})
    return {
        "type": "line",
        "title": "State income tax saved per $1 given, by earnings, 2026",
        "subtitle": "Single filer who gives $5,000 in cash. Neither filer saves anything in the 20 states not listed.",
        "xKey": "wages",
        "xLabel": "Earnings",
        "select": {"label": "State", "default": "CA"},
        "series": [{"key": "homeowner", "name": "Homeowner", "color": "primary"},
                   {"key": "renter", "name": "Renter", "color": "quinary"}],
        "views": [{"key": s, "name": NAMES[s],
                   "data": [{"wages": w, **{f: cents(savings[s, w, f]["state"]) for f in FILERS}} for w in wages]}
                  for s in saves_somewhere(savings)],
        "yLabel": "Cents per $1 given",
        "format": CENTS,
        "xFormat": {"prefix": "$", "decimals": 0, "separator": True},
        "source": SOURCE,
    }


def rules():
    with (ROOT / "filers" / "renter-rules.csv").open() as f:
        return {r["state"]: r for r in csv.DictReader(f)}


def table(savings):
    """One row per state with a saving, largest homeowner saving first; the rest share two rows."""
    rule = rules()
    assert set(rule) == set(NAMES), set(rule) ^ set(NAMES)
    lines = ["| State | Homeowner saves per $1 | Renter saves per $1 | What the renter can claim |", "| --- | --- | --- | --- |"]
    shown = [s for s in NAMES if rule[s]["group"] == "saves"]
    for s in sorted(shown, key=lambda s: (-cents(savings[s, FEATURED, "homeowner"]["state"], 2), NAMES[s])):
        home, rent = (cents(savings[s, FEATURED, f]["state"]) for f in FILERS)
        lines.append(f"| {NAMES[s]}{rule[s]['mark']} | {home:.1f}¢ | {rent:.1f}¢ | {rule[s]['renter']} |")
    for group, label in (("no provision", "No general deduction or credit for gifts"),
                         ("no tax", "No income tax on wages")):
        states = [s for s in sorted(NAMES, key=NAMES.get) if rule[s]["group"] == group]
        assert all(cents(savings[s, FEATURED, f]["state"]) == 0 for s in states for f in FILERS), group
        lines.append(f"| {', '.join(NAMES[s] for s in states)} | 0.0¢ | 0.0¢ | {label} |")
    return "\n".join(lines) + "\n"


def cover(spec):
    size, gap, n = 60, 6, len(spec["bins"])
    values = {r["state"]: r["homeowner"] for r in spec["data"]}
    assert set(values) == set(TILES)
    tiles = []
    for state, (col, row) in TILES.items():
        fill, text = shade(bin_index(values[state], spec["bins"]), n)
        tiles.append(f'<div class="t" style="left:{col * (size + gap)}px;top:{row * (size + gap)}px;'
                     f'background:{fill};color:{text}"><b>{state}</b><span>{values[state]:.1f}</span></div>')
    legend = "".join(f'<li><i style="background:{shade(i, n)[0]}"></i>{b["label"]}</li>'
                     for i, b in enumerate(spec["bins"]))
    width, height = 11 * (size + gap) - gap, 8 * (size + gap) - gap
    return f"""<!doctype html><html><head><meta charset="utf-8">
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
<p>Cents, for a single homeowner who earns $100,000 and gives $5,000</p><ul>{legend}</ul></div>
<div class="map">{"".join(tiles)}</div>
</body></html>
"""


def main():
    savings = load()
    charts = ROOT / "results" / "post-charts"
    rows = by_state(savings)
    with (ROOT / "results" / "filers-by-state-2026.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    spec = map_spec(savings)
    for name, s in (("filers-map", spec), ("filers-by-income", income_spec(savings))):
        (charts / f"{name}.json").write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":")) + "\n")
    (charts / "filers-cover.html").write_text(cover(spec))
    (ROOT / "results" / "filers-table-2026.md").write_text(table(savings))


if __name__ == "__main__":
    main()
