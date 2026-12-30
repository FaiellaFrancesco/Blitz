"""L'aspetto di Blitz: scrittura dei numeri, grafici e CSS."""
import altair as alt
import pandas as pd
import streamlit as st

from finance.excel import MESI

EXPENSE_COLOR, INCOME_COLOR, INVEST_COLOR = "#C98500", "#3987E5", "#199E70"
TEXT_COLOR, GRID_COLOR = "#B4BDCC", "#2A3448"

# I nomi "st..." sono etichette che Streamlit mette nella pagina. Se un
# aggiornamento le cambia, Blitz funziona lo stesso ma perde qualche ritocco.
CSS = """
<style>
/* Via le parti da sito: barra in alto e pulsante che chiude il menu */
[data-testid="stHeader"], [data-testid="stSidebarHeader"],
[data-testid="stStatusWidget"] { display: none; }
[data-testid="stMainBlockContainer"] { padding: 1.2rem 1.8rem 1rem; max-width: none; }
html, body { overscroll-behavior: none; }

/* Menu a sinistra */
[data-testid="stSidebar"] { width: 200px !important; min-width: 200px !important;
    border-right: 1px solid #2A3448; user-select: none; }
[data-testid="stSidebarContent"], [data-testid="stSidebarUserContent"] { padding: 0; }
[data-testid="stSidebarUserContent"] { padding: 1.2rem 0.7rem; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.3rem; }
[data-testid="stSidebar"] h2 { margin: 0 0 0.8rem 0.5rem !important; }
[data-testid="stSidebar"] button p { white-space: nowrap; }
[data-testid="stSidebar"] button { justify-content: flex-start; border: none;
    background: transparent; color: #B4BDCC; padding: 0.45rem 0.7rem; }
[data-testid="stSidebar"] button > div { justify-content: flex-start; }
[data-testid="stSidebar"] button:hover { background: #151C2B; color: #F2F4F8; }
[data-testid="stSidebar"] button[kind="primary"] { background: #1A2233; color: #FFC93C; }
.st-key-lock { position: fixed; bottom: 1rem; width: 176px; }

/* Pagine compatte */
[data-testid="stMain"] h2, [data-testid="stSidebar"] h2 { font-size: 1.35rem !important;
    padding: 0 !important; }
[data-testid="stMain"] button[kind^="primary"], [role="dialog"] button[kind^="primary"] {
    color: #0F1420; }
[data-testid="InputInstructions"] { display: none; }
[data-testid="stElementContainer"]:has([data-testid="stVegaLiteChart"])
    [data-testid="stElementToolbar"] { display: none; }
[data-testid="stMetric"] { background: #1A2233; padding: 0.6rem 0.9rem; }
[data-testid="stMetricValue"] { font-size: 1.5rem; }
[class*="st-key-card"] { background: #1A2233; }
</style>
"""


def apply_css():
    st.html(CSS)


def euro(value):
    """1234.5 diventa '1.234,50 €'."""
    text = f"{abs(value):,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return f"{'-' if round(value, 2) < 0 else ''}{text} €"


def month_name(month):
    return f"{MESI[month.month - 1]} {month.year}"


# ---------- Grafici ----------

def _finish(chart, height):
    return (chart.properties(height=height, background="transparent")
            .configure_view(strokeWidth=0)
            .configure_axis(labelColor=TEXT_COLOR, gridColor=GRID_COLOR,
                            domainColor=GRID_COLOR, ticks=False, title=None)
            .configure_legend(labelColor=TEXT_COLOR, title=None, orient="top"))


def month_chart(table, series, height, selected=None, with_year=False):
    """Colonne per mese. Il clic su un mese si chiama 'pick'."""
    months = pd.DataFrame({
        "key": [str(m) for m in table.index],
        "name": [month_name(m) for m in table.index],
        "label": [MESI[m.month - 1][:3] + (f" {m.year % 100}" if with_year else "")
                  for m in table.index],
        "strong": [selected is None or m == selected for m in table.index]})
    x = alt.X("label:N", sort=list(months["label"]), axis=alt.Axis(labelAngle=0, grid=False))
    several = len(series) > 1

    # Una riga per ogni colonna da disegnare: mese, voce (Entrate o Spese), valore
    data = months.assign(**table[series].reset_index(drop=True)).melt(
        id_vars=list(months.columns), var_name="series", value_name="value")
    colors = {"Entrate": INCOME_COLOR, "Spese": EXPENSE_COLOR, "Acquisti": INVEST_COLOR}
    bars = alt.Chart(data).mark_bar(size=14 if several else 20, cornerRadiusEnd=4).encode(
        x=x,
        # Il punto per le migliaia, come si scrive in italiano
        y=alt.Y("value:Q", axis=alt.Axis(
            tickCount=4, labelExpr="replace(format(datum.value, ',.0f'), /,/g, '.')")),
        color=alt.Color("series:N", legend=alt.Legend() if several else None,
                        scale=alt.Scale(domain=series, range=[colors[s] for s in series])),
        opacity=alt.condition("datum.strong", alt.value(1), alt.value(0.45)))
    if several:
        bars = bars.encode(xOffset=alt.XOffset("series:N", sort=series))

    # Una fascia invisibile per mese: si clicca li', non solo sulla colonna sottile
    texts = months.assign(**{s: table[s].map(euro).values for s in series})
    pick = alt.selection_point(name="pick", fields=["key"])
    bands = alt.Chart(texts).mark_rect(opacity=0, cursor="pointer").encode(
        x=x, tooltip=[alt.Tooltip("name:N", title="Mese")]
        + [alt.Tooltip(f"{s}:N") for s in series]).add_params(pick)
    return _finish(bars + bands, height)


def trend_chart(table, height):
    """Linea a gradini. Passando il mouse leggi giorno e cifra."""
    data = table.rename_axis("day").reset_index()
    data["text"] = data["Investito"].map(euro)
    x = alt.X("day:T", axis=alt.Axis(format="%d/%m/%y", grid=False, tickCount=5,
                                     labelFlush=True))
    y = alt.Y("Investito:Q", axis=alt.Axis(
        tickCount=4, labelExpr="replace(format(datum.value, ',.0f'), /,/g, '.')"))
    area = alt.Chart(data).mark_area(interpolate="step-after", color=INVEST_COLOR,
                                     opacity=0.12).encode(x=x, y=y)
    line = alt.Chart(data).mark_line(interpolate="step-after", color=INVEST_COLOR,
                                     strokeWidth=2).encode(x=x, y=y)
    near = alt.selection_point(name="near", nearest=True, on="pointermove",
                               fields=["day"], empty=False, clear="pointerout")
    rule = alt.Chart(data).mark_rule(color=TEXT_COLOR).encode(
        x=x, opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
        tooltip=[alt.Tooltip("day:T", title="Giorno", format="%d/%m/%Y"),
                 alt.Tooltip("text:N", title="Investito")]).add_params(near)
    return _finish(area + line + rule, height)


def category_chart(totals, height, color=EXPENSE_COLOR, label="Categoria"):
    """Barre orizzontali con la cifra accanto."""
    data = pd.DataFrame({"name": totals.index, "value": totals.values})
    data["text"] = data["value"].map(euro)
    base = alt.Chart(data).encode(
        y=alt.Y("name:N", sort=list(data["name"]),
                axis=alt.Axis(labelLimit=150, grid=False, domain=False)),
        x=alt.X("value:Q", axis=None,
                # Spazio a destra per le cifre
                scale=alt.Scale(domain=[min(0, data["value"].min() * 1.6),
                                        max(1, data["value"].max() * 1.4)])),
        tooltip=[alt.Tooltip("name:N", title=label), alt.Tooltip("text:N", title="Totale")])
    bars = base.mark_bar(size=14, cornerRadiusEnd=4, color=color)
    left = base.transform_filter("datum.value < 0").mark_text(
        align="right", dx=-6, color=TEXT_COLOR).encode(text="text:N")
    right = base.transform_filter("datum.value >= 0").mark_text(
        align="left", dx=6, color=TEXT_COLOR).encode(text="text:N")
    return _finish(bars + left + right, height)
