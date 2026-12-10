"""Charts and the state table for the 2026 state charitable-deduction post.

Reads only the aggregate tables in microcosm/results/<version>/ (no record-level
data) and writes:
  figures/state-subsidy-map.html      tile map of each state's giving subsidy
  figures/subsidy-by-income.html      federal and state subsidy by income, 2025 and 2026
  figures/state-subsidy-by-income.html  one state's subsidy by income (dropdown)
  figures/gifts-by-income.html        Microcosm's gifts by income, 2026
  results/subsidy-by-state-2026.csv   the table behind the map

The giving subsidy is the income tax a tax unit saves on what it gives,
summed over all units and divided by all their gifts (aggregate.py's
average_<tax>): cents of tax saved per dollar given, at the gifts Microcosm
imputes. State figures place every US tax unit in each state in turn
(states-population-constant.csv), so states differ only by their rules.

Run: .venv-2191/bin/python -I scripts/post_figures.py [version, default 2.191.0]
"""

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parent.parent
VERSION = sys.argv[1] if len(sys.argv) > 1 else "2.191.0"
RES = ROOT / "microcosm" / "results" / VERSION
OUT = ROOT / "figures"
MIN_GIVER_RECORDS = 30  # income bands with fewer giving records are left off the charts

FONT = "Roboto, Arial, sans-serif"
BG = "#F2F2F2"
TEAL, BLUE, GRAY, DARK = "#319795", "#2C6496", "#BDBDBD", "#616161"
SOURCE = f"Source: PolicyEngine US {VERSION}, Microcosm"

NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}
# Square tile grid (column, row from the top).
TILES = {
    "AK": (0, 0), "ME": (11, 0), "VT": (10, 1), "NH": (11, 1),
    "WA": (1, 2), "ID": (2, 2), "MT": (3, 2), "ND": (4, 2), "MN": (5, 2), "IL": (6, 2),
    "WI": (7, 2), "MI": (8, 2), "NY": (9, 2), "RI": (10, 2), "MA": (11, 2),
    "OR": (1, 3), "NV": (2, 3), "WY": (3, 3), "SD": (4, 3), "IA": (5, 3), "IN": (6, 3),
    "OH": (7, 3), "PA": (8, 3), "NJ": (9, 3), "CT": (10, 3),
    "CA": (1, 4), "UT": (2, 4), "CO": (3, 4), "NE": (4, 4), "MO": (5, 4), "KY": (6, 4),
    "WV": (7, 4), "VA": (8, 4), "MD": (9, 4), "DE": (10, 4),
    "AZ": (2, 5), "NM": (3, 5), "KS": (4, 5), "AR": (5, 5), "TN": (6, 5), "NC": (7, 5),
    "SC": (8, 5), "DC": (9, 5),
    "OK": (4, 6), "LA": (5, 6), "MS": (6, 6), "AL": (7, 6), "GA": (8, 6),
    "HI": (0, 7), "TX": (4, 7), "FL": (9, 7),
}


def base_layout(title, height):
    return dict(
        title=dict(text=title, font=dict(size=15, family=FONT, color="#000000"), x=0.02),
        font=dict(family=FONT, color="#000000", size=12),
        plot_bgcolor=BG, paper_bgcolor=BG, height=height, autosize=True,
        margin=dict(t=80, b=90, l=60, r=30),
        images=[dict(source="/assets/logos/policyengine/teal.png", xref="paper", yref="paper",
                     x=1, y=-0.12, sizex=0.12, sizey=0.12, xanchor="right", yanchor="top")],
        annotations=[dict(text=SOURCE, xref="paper", yref="paper", x=0, y=-0.12,
                          xanchor="left", yanchor="top", showarrow=False,
                          font=dict(size=10, color=DARK, family=FONT))],
    )


def write(fig, name):
    OUT.mkdir(exist_ok=True)
    fig.write_html(OUT / name, include_plotlyjs="cdn", full_html=True,
                   config={"responsive": True, "displayModeBar": False})


def cents(x):
    return round(100 * x, 1)


def state_table():
    s = pd.read_csv(RES / "states-population-constant.csv")
    a = s[s.table == "all"].set_index("placed_in")
    t = pd.DataFrame({
        "state": a.index,
        "name": [NAMES[c] for c in a.index],
        "state_cents": [cents(v) for v in a.average_state],
        "federal_cents": [cents(v) for v in a.average_federal],
        "federal_state_cents": [cents(f + s_) for f, s_ in zip(a.average_federal, a.average_state)],
        "state_marginal_cents": [cents(v) for v in a.last_dollar_state_gift_weighted],
        "itemizes_share": a.itemizes_at_zero_share.round(3).values,
    }).sort_values(["state_cents", "federal_state_cents"], ascending=False)
    return t


def tile_map(t):
    v = t.set_index("state").state_cents
    vmax = float(v.max())
    import plotly.colors as pc
    scale = [[0.0, "rgb(232, 241, 245)"], [0.5, "rgb(95, 168, 200)"], [1.0, "rgb(31, 78, 121)"]]

    def color(x):
        if x <= 0.05:
            return "#D9D9D9"
        return pc.sample_colorscale(scale, [x / vmax])[0]

    fig = go.Figure()
    shapes, ann = [], []
    for st, (col, row) in TILES.items():
        x, y = col, -row
        shapes.append(dict(type="rect", x0=x - 0.46, x1=x + 0.46, y0=y - 0.46, y1=y + 0.46,
                           fillcolor=color(v[st]), line=dict(width=0), layer="below"))
        dark = v[st] > 0.55 * vmax
        ann.append(dict(x=x, y=y + 0.17, text=f"<b>{st}</b>", showarrow=False,
                        font=dict(size=9, color="white" if dark else "#000000")))
        ann.append(dict(x=x, y=y - 0.2, text=f"{v[st]:.1f}" if v[st] > 0.05 else "0",
                        showarrow=False, font=dict(size=9, color="white" if dark else "#333333")))
    xs = [TILES[s][0] for s in v.index]
    ys = [-TILES[s][1] for s in v.index]
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="markers",
        marker=dict(size=1, color=list(v.values), colorscale=scale, cmin=0, cmax=vmax,
                    colorbar=dict(title=dict(text="Cents per $1 given", side="top"), orientation="h",
                                  thickness=10, len=0.5, x=0.5, xanchor="center", y=-0.02,
                                  yanchor="top", ticksuffix="¢")),
        text=[f"{NAMES[s]}: {v[s]:.1f} cents of state income tax per $1 given" for s in v.index],
        hoverinfo="text", showlegend=False))
    lay = base_layout("State income tax saved per $1 given, 2026", 520)
    lay["annotations"] = lay["annotations"] + ann
    lay.update(shapes=shapes,
               xaxis=dict(visible=False, range=[-0.6, 11.6]),
               yaxis=dict(visible=False, range=[-7.6, 0.6], scaleanchor="x", scaleratio=1),
               margin=dict(t=50, b=110, l=10, r=10))
    lay["images"][0].update(y=-0.2)
    lay["annotations"][0].update(y=-0.2)
    fig.update_layout(**lay)
    write(fig, "state-subsidy-map.html")


def by_income():
    n = pd.read_csv(RES / "national.csv")
    f = n[(n.table == "fine agi band") & (n.group != "under $0") & (n.giver_records >= MIN_GIVER_RECORDS)]
    fig = go.Figure()
    styles = {("federal", 2026): (BLUE, "solid"), ("federal", 2025): (BLUE, "dot"),
              ("state", 2026): (TEAL, "solid"), ("state", 2025): (TEAL, "dot")}
    for (tax, year), (colr, dash) in styles.items():
        d = f[f.year == year]
        fig.add_trace(go.Scatter(
            x=d.group, y=100 * d[f"average_{tax}"], mode="lines+markers",
            name=f"{'Federal' if tax == 'federal' else 'State'} income tax, {year}",
            line=dict(color=colr, dash=dash, width=2.5), marker=dict(size=5),
            hovertemplate="%{x}: %{y:.1f} cents<extra>" + f"{tax.title()} {year}</extra>"))
    lay = base_layout("Income tax saved per $1 given, by income", 520)
    lay.update(xaxis=dict(title="Adjusted gross income", tickangle=-45, gridcolor="#FFFFFF", tickfont=dict(size=10)),
               yaxis=dict(title="Cents per $1 given", gridcolor="#FFFFFF", rangemode="tozero"),
               legend=dict(x=0.01, y=0.99, bgcolor="rgba(255,255,255,0.6)"),
               hovermode="x unified", margin=dict(t=70, b=140, l=60, r=20))
    lay["images"][0].update(y=-0.33)
    lay["annotations"][0].update(y=-0.33)
    fig.update_layout(**lay)
    write(fig, "subsidy-by-income.html")


def state_by_income(default="OR"):
    s = pd.read_csv(RES / "states-population-constant.csv")
    f = s[(s.table == "fine agi band") & (s.group != "under $0") & (s.giver_records >= MIN_GIVER_RECORDS)]
    order = sorted(NAMES, key=lambda c: NAMES[c])
    fig = go.Figure()
    for st in order:
        d = f[f.placed_in == st]
        vis = st == default
        fig.add_trace(go.Scatter(x=d.group, y=100 * (d.average_federal + d.average_state), visible=vis,
                                 name="Federal and state", mode="lines+markers",
                                 line=dict(color=DARK, width=2.5), marker=dict(size=5),
                                 hovertemplate="%{x}: %{y:.1f} cents<extra>Federal and state</extra>"))
        fig.add_trace(go.Scatter(x=d.group, y=100 * d.average_federal, visible=vis, name="Federal",
                                 mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=4),
                                 hovertemplate="%{x}: %{y:.1f} cents<extra>Federal</extra>"))
        fig.add_trace(go.Scatter(x=d.group, y=100 * d.average_state, visible=vis, name="State",
                                 mode="lines+markers", line=dict(color=TEAL, width=2), marker=dict(size=4),
                                 hovertemplate="%{x}: %{y:.1f} cents<extra>State</extra>"))
    buttons = []
    for i, st in enumerate(order):
        mask = [False] * (3 * len(order))
        mask[3 * i: 3 * i + 3] = [True] * 3
        buttons.append(dict(label=NAMES[st], method="update", args=[{"visible": mask}]))
    lay = base_layout("Income tax saved per $1 given, 2026", 560)
    lay.update(xaxis=dict(title="Adjusted gross income", tickangle=-45, gridcolor="#FFFFFF", tickfont=dict(size=10)),
               yaxis=dict(title="Cents per $1 given", gridcolor="#FFFFFF", rangemode="tozero"),
               legend=dict(x=0.01, y=0.88, bgcolor="rgba(255,255,255,0.6)"),
               hovermode="x unified", margin=dict(t=110, b=140, l=60, r=20),
               updatemenus=[dict(buttons=buttons, active=order.index(default), x=0.01, xanchor="left",
                                 y=1.13, yanchor="top", direction="down", showactive=True,
                                 bgcolor="white")])
    lay["images"][0].update(y=-0.33)
    lay["annotations"][0].update(y=-0.33)
    fig.update_layout(**lay)
    write(fig, "state-subsidy-by-income.html")


def gifts_by_income():
    n = pd.read_csv(RES / "national.csv")
    d = n[(n.config == "actual-2026-core") & (n.table == "fine agi band") & (n.group != "under $0")]
    share = d.gifts_b / n[(n.config == "actual-2026-core") & (n.table == "all")].gifts_b.iloc[0]
    fig = go.Figure(go.Bar(
        x=d.group, y=d.gifts_b, marker_color=TEAL,
        text=[f"{100 * s:.0f}%" for s in share], textposition="outside",
        customdata=d.tax_units_m,
        hovertemplate="%{x}: $%{y:.0f} billion given by %{customdata:.1f} million tax units<extra></extra>"))
    lay = base_layout("Gifts to charity by income, 2026", 520)
    lay.update(xaxis=dict(title="Adjusted gross income", tickangle=-45, tickfont=dict(size=10)),
               yaxis=dict(title="Gifts ($ billions; labels: share of all)", gridcolor="#FFFFFF", tickprefix="$"),
               showlegend=False, margin=dict(t=70, b=140, l=60, r=20))
    lay["images"][0].update(y=-0.33)
    lay["annotations"][0].update(y=-0.33)
    fig.update_layout(**lay)
    write(fig, "gifts-by-income.html")


def main():
    t = state_table()
    t.to_csv(ROOT / "results" / "subsidy-by-state-2026.csv", index=False)
    tile_map(t)
    by_income()
    state_by_income()
    gifts_by_income()
    print(t.to_string(index=False))


if __name__ == "__main__":
    main()
