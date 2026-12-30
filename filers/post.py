"""The post's figures: what a $5,000 gift saves two filers in state income tax, 2026.

Reads results/filers-<version>.csv (filers/run.py), filers/renter-rules.csv, filers/homeowner-rules.csv and
filers/earnings-notes.json, and writes:
  results/filers-by-state-2026.csv       both filers at $100,000 of wages, one row per state
  results/filers-table-2026.md           both filers' savings and rules in one table, which the post links to
  results/post-charts/filers-map.json    state tile map with a view per filer
  results/post-charts/filers-by-income.json  line chart with a view per state
  results/post-charts/filers-cover.svg   a picture of the map for the homeowner

The saving is the tax without the gift minus the tax with it, over $5,000: cents per $1 given.
The two chart specs follow the website's chart blocks (policyengine-app-v2,
website/src/components/blog/BlogStateMap.tsx and BlogLineChart.tsx).

Run: python -I filers/post.py
To draw the map picture, with Inter Medium and Bold in FONTS:
  resvg --skip-system-fonts --use-fonts-dir FONTS results/post-charts/filers-cover.svg cover.png
  cwebp -q 90 cover.png -o cover.webp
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
MEASURES = {"state": "State", "total": "State + federal"}
STATE_ONLY = "This note describes savings on state income tax only. The lines above also include federal income tax."
SOURCE = f"Source: PolicyEngine US {VERSION}"
BINS = [{"below": 0.05, "label": "Taxed, saves 0¢"}, {"below": 2, "label": "Under 2¢"},
        {"below": 4, "label": "2¢ to 3.9¢"}, {"below": 5, "label": "4¢ to 4.9¢"}, {"below": 6, "label": "5¢ to 5.9¢"}, {"label": "6¢ and up"}]
CENTS = {"decimals": 1, "suffix": "¢"}
# States where the post's note gives the homeowner another figure under another reading of the 2026 rules.
OPEN_HOMEOWNER = {"KS", "KY", "MA", "MS", "VT"}
# The map shades states that don't tax wages gray, apart from states that do but save the filer nothing.
NO_WAGE_TAX = "No income tax on wages"
NO_PROVISION = "No general deduction or credit for gifts"
GRAY = "rgb(217,217,217)"  # the website's SET_APART: 15 percent black in white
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
        "subtitle": "Average over a $5,000 cash gift from a single filer earning $100,000. Hover over or tap a state to see what they can claim, and their savings with federal tax included.",
        "stateKey": "state",
        "select": {"label": "Filer", "default": "homeowner"},
        "views": [{"key": k, "name": n, "detailKey": f"{k}Rule",
                   "tooltip": [{"key": k, "label": MEASURES["state"]}, {"key": f"{k}Total", "label": MEASURES["total"]}]}
                  for k, n in FILERS.items()],
        "bins": BINS,
        "setApart": {"label": NO_WAGE_TAX, "states": [s for s, r in sorted(rules().items()) if r["group"] == "no tax"]},
        "data": [{"state": s, **{f: cents(savings[s, FEATURED, f]["state"]) for f in FILERS},
                  **{f"{f}Total": by_measure(savings, s, FEATURED)[f"{f}_total"] for f in FILERS}, **claims(s)}
                 for s in sorted(NAMES, key=NAMES.get)],
        "format": CENTS,
        "source": SOURCE,
    }


def claims(state):
    """What each filer can claim, for the map's tooltips. The map's gray label covers states that don't tax wages."""
    rule = rules()[state]
    if rule["group"] == "no tax":
        return {}
    if rule["group"] == "no provision":
        return {f"{f}Rule": NO_PROVISION for f in FILERS}
    return {"homeownerRule": homeowner_claim(homeowner_rules()[state]), "renterRule": rule["renter"]}


def saves_somewhere(savings):
    """States where the gift changes either filer's tax by 0.05 cents per $1 or more at some income."""
    return [s for s in sorted(NAMES, key=NAMES.get)
            if any(abs(cents(v["state"])) > 0 for (st, _, _), v in savings.items() if st == s)]


def earnings_notes():
    """{state: why its lines on the earnings chart rise and fall}."""
    return json.loads((ROOT / "filers" / "earnings-notes.json").read_text())


def by_measure(savings, state, wages):
    """Both filers' savings in cents, for the earnings chart's switch between state tax and both taxes together."""
    out = {}
    for f in FILERS:
        s = savings[state, wages, f]
        out |= {f"{f}_state": cents(s["state"]), f"{f}_total": cents(s["state"] + s["federal"])}
    return out


def income_spec(savings):
    notes = earnings_notes()
    wages = sorted({w for _, w, _ in savings})
    return {
        "type": "line",
        "title": "Income tax saved per $1 given, by earnings, 2026",
        "subtitle": "Average over a $5,000 cash gift from a single filer. Neither filer saves state tax in the 20 states not listed.",
        "xKey": "wages",
        "xLabel": "Earnings",
        "select": {"label": "State", "default": "CA"},
        "series": [{"key": "homeowner", "name": "Homeowner", "color": "primary"},
                   {"key": "renter", "name": "Renter", "color": "quinary"}],
        "measureSelect": {"label": "Tax", "default": "state"},
        "measures": [{"key": k, "name": n, "yLabel": "Cents per $1 given", "format": CENTS,
                      **({"note": STATE_ONLY} if k == "total" else {})} for k, n in MEASURES.items()],
        "views": [{"key": s, "name": NAMES[s],
                   "data": [{"wages": w, **by_measure(savings, s, w)} for w in wages],
                   "note": notes[s]}
                  for s in saves_somewhere(savings)],
        "xFormat": {"prefix": "$", "decimals": 0, "separator": True},
        "source": SOURCE,
    }


def rules():
    with (ROOT / "filers" / "renter-rules.csv").open() as f:
        return {r["state"]: r for r in csv.DictReader(f)}


def homeowner_rules():
    """How much of the gift counts for the homeowner at $100,000, and the state's rate on it."""
    with (ROOT / "filers" / "homeowner-rules.csv").open() as f:
        return {r["state"]: r for r in csv.DictReader(f)}


def homeowner_claim(rule):
    """The table's words for a row of homeowner-rules.csv, such as "$4,500 deduction at 5.75%"."""
    rate = " and ".join(f"{r}%" for r in rule["rate"].split(" and "))
    amount = f"${int(rule['amount']):,}"
    if rule["kind"] == "credit":
        return f"{rate} credit on {amount}"
    return f"{amount} deduction at {rate}" + (", partly offset by a smaller deduction for federal income tax" if rule["also_deducts"] else "")


def table(savings):
    """One row per state with a saving, largest homeowner saving first; the rest share two rows."""
    rule, home_rule = rules(), homeowner_rules()
    assert set(rule) == set(NAMES), set(rule) ^ set(NAMES)
    lines = ["# What a $5,000 gift saves two filers in state income tax, 2026", "",
             "Two single filers who each earn $100,000 and give $5,000 in cash. The homeowner itemizes on the federal return, "
             "and the renter takes the standard deduction. Cents saved per $1 given, from PolicyEngine US " + VERSION + ".", "",
             "| State | Homeowner saves per $1 | What the homeowner can claim | Renter saves per $1 | What the renter can claim |",
             "| --- | --- | --- | --- | --- |"]
    shown = [s for s in NAMES if rule[s]["group"] == "saves"]
    for s in sorted(shown, key=lambda s: (-cents(savings[s, FEATURED, "homeowner"]["state"], 2), NAMES[s])):
        home, rent = (cents(savings[s, FEATURED, f]["state"]) for f in FILERS)
        lines.append(f"| {NAMES[s]}{'*' if rule[s]['mark'] else ''} | {home:.1f}¢ | {homeowner_claim(home_rule[s])} | "
                     f"{rent:.1f}¢ | {rule[s]['renter']} |")
    for group, label in (("no provision", NO_PROVISION),
                         ("no tax", NO_WAGE_TAX)):
        states = [s for s in sorted(NAMES, key=NAMES.get) if rule[s]["group"] == group]
        assert all(cents(savings[s, FEATURED, f]["state"]) == 0 for s in states for f in FILERS), group
        lines.append(f"| {', '.join(NAMES[s] for s in states)} | 0.0¢ | {label} | 0.0¢ | {label} |")
    lines += ["", "\\* The state hasn't settled some of its rules or amounts for 2026. [Other readings]"
              "(filers-other-readings-2026.md) gives each filer's savings under the alternatives. Arkansas hasn't published "
              "its final tax brackets, so we estimate them."]
    return "\n".join(lines) + "\n"


def cover(spec):
    """The article's 1200x630 preview image as SVG: the map's homeowner view, readable on its own.

    The website's research cards crop it to about the middle 860 pixels, so the words and the
    wordmark sit in the map's empty corners, inside that width.
    """
    size, pitch, n = 64, 70, len(spec["bins"])
    values = {r["state"]: r["homeowner"] for r in spec["data"]}
    assert set(values) == set(TILES) and OPEN_HOMEOWNER < set(values)
    gray = set(spec["setApart"]["states"])
    left, top = (1200 - (11 * pitch - 6)) // 2, (630 - (8 * pitch - 6)) // 2
    out = []

    def text(x, y, words, px, weight=500, fill="#000", anchor="start"):
        out.append(f'<text x="{x}" y="{y}" font-size="{px}" font-weight="{weight}" fill="{fill}" '
                   f'text-anchor="{anchor}">{words}</text>')

    for i, line in enumerate(("State income tax a homeowner saves", "per $1 given to charity, 2026")):
        text(left + pitch + 10, top + 23 + 34 * i, line, 30, 700)
    for i, line in enumerate(("Cents, for a single homeowner who", "earns $100,000, itemizes and gives", "$5,000 in cash")):
        text(left, top + pitch + 18 + 21 * i, line, 17, 500, "#333")
    out.append(f'<rect x="{left + 6 * pitch + 8}" y="{top + pitch + 4}" width="17" height="17" rx="3" fill="{GRAY}"/>')
    for i, line in enumerate(("No income tax", "on wages")):
        text(left + 6 * pitch + 33, top + pitch + 18 + 21 * i, line, 17, 500, "#333")
    for i, line in enumerate(("* If these five states read", "their 2026 rules another way,", "their figures would move",
                              "by up to 0.6 cents.")):
        text(left, top + 6 * pitch + 11 + 17 * i, line, 13.5, 500, "#333")
    text(left + 8 * pitch, top + 7 * pitch + 2, spec["source"].removeprefix("Source: "), 13.5, 500, "#333")
    wordmark = (ROOT / "filers" / "policyengine-wordmark.svg").read_text()
    inner = wordmark[wordmark.index(">", wordmark.index("<svg")) + 1:wordmark.rindex("</svg>")]
    out.append(f'<g transform="translate({left + 8 * pitch},{top + 7 * pitch + 22}) scale({204 / 996:.5f})" '
               f'fill="none">{inner.strip()}</g>')
    for state, (col, row) in TILES.items():
        fill, ink = (GRAY, "#000") if state in gray else shade(bin_index(values[state], spec["bins"]), n)
        x, y = left + col * pitch, top + row * pitch
        out.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="4" fill="{fill}"/>')
        text(x + size // 2, y + 28, state + "*" * (state in OPEN_HOMEOWNER), 18, 700, ink, "middle")
        text(x + size // 2, y + 50, f"{values[state]:.1f}", 18, 500, ink, "middle")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" '
            'font-family="Inter">\n<rect width="1200" height="630" fill="#fff"/>\n' + "\n".join(out) + "\n</svg>\n")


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
    (charts / "filers-cover.svg").write_text(cover(spec))
    (ROOT / "results" / "filers-table-2026.md").write_text(table(savings))


if __name__ == "__main__":
    main()
