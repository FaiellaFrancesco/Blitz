"""Le sei schermate di Blitz, una funzione per ognuna."""
import pandas as pd
import streamlit as st

from finance import read_csv as banche
from finance import regole as reg
from finance import stats
from ui import style
from storage.archive import go_to, read_archive, save_archive
from ui.style import euro, month_name

DATE = st.column_config.DateColumn(format="DD/MM/YYYY")
MONEY = st.column_config.NumberColumn(format="euro")


# ---------- Pezzi usati da piu' schermate ----------

def title_with_arrows(title, label, name, previous, following):
    """Titolo a sinistra, frecce a destra. previous e following: None = freccia spenta."""
    left, back, center, forward = st.columns([6, 0.6, 2, 0.6], vertical_alignment="center")
    left.header(title)
    back.button("", icon=":material/chevron_left:", key=f"{name}-back", width="stretch",
                disabled=previous is None, on_click=go_to,
                args=(st.session_state.screen,), kwargs={name: previous})
    center.markdown(f"**{label}**", text_alignment="center")
    forward.button("", icon=":material/chevron_right:", key=f"{name}-forward", width="stretch",
                   disabled=following is None, on_click=go_to,
                   args=(st.session_state.screen,), kwargs={name: following})


def neighbours(options, current):
    """Quello prima e quello dopo in una lista, o None se non c'e'."""
    position = options.index(current)
    return (options[position - 1] if position > 0 else None,
            options[position + 1] if position + 1 < len(options) else None)


def show_totals(totals):
    for box, name in zip(st.columns(4), ["Spese", "Entrate", "Investito", "Resta"]):
        box.metric(name, euro(totals[name]), border=True)


def open_clicked_month(chart_key):
    """Clic su una colonna del grafico: apre quel mese."""
    clicked = st.session_state[chart_key].selection.get("pick")
    if clicked:
        month = pd.Period(clicked[0]["key"], freq="M")
        if month in stats.totals_by_month(read_archive()[0]).index:
            go_to("Mese", month=month)
        else:
            st.session_state.message = f"Nessun movimento in {month_name(month)}"


def clickable_months(chart, key):
    st.altair_chart(chart, key=key, theme=None, width="stretch", selection_mode="pick",
                    on_select=lambda: open_clicked_month(key))


def category_card(mov, limit, height):
    with st.container(border=True, key="card-categories"):
        st.markdown("**Spese per categoria**")
        totals = stats.expenses_by_category(mov, limit)
        if totals.empty:
            st.caption("Nessuna spesa.")
        else:
            st.altair_chart(style.category_chart(totals, height), theme=None, width="stretch")


def stop_if_empty(mov, title):
    if mov.empty:
        st.header(title)
        st.info("Ancora nessun movimento. Parti caricando un estratto conto.")
        st.button("Importa un file", type="primary", on_click=go_to, args=("Importa",))
        st.stop()


# ---------- Mese ----------

def show_month():
    mov = read_archive()[0]
    stop_if_empty(mov, "Mese")
    table = stats.totals_by_month(mov)
    months = list(table.index)
    month = st.session_state.get("month")
    if month not in months:
        month = months[-1]  # all'apertura: il mese piu' recente
    title_with_arrows("Mese", month_name(month), "month", *neighbours(months, month))

    show_totals(table.loc[month])
    this_month = mov[stats.months_of(mov) == month]
    left, right = st.columns(2)
    with left.container(border=True, key="card-months"):
        st.markdown("**Spese degli ultimi 6 mesi**")
        last_six = table.loc[month - 5:month]
        # Il mese e' nella chiave: cosi' ogni mese riparte senza clic precedenti
        clickable_months(style.month_chart(last_six, ["Spese"], 190, selected=month,
                                           with_year=True), key=f"chart-{month}")
    with right:
        category_card(this_month, limit=6, height=190)

    with st.container(border=True, key="card-latest"):
        st.markdown("**Ultimi movimenti**")
        latest = this_month.sort_values("Quando", ascending=False).head(5)
        st.dataframe(latest[["Data", "Descrizione", "Categoria", "Conto", "Importo"]],
                     hide_index=True, column_config={"Data": DATE, "Importo": MONEY})


# ---------- Anno ----------

def show_year():
    mov = read_archive()[0]
    stop_if_empty(mov, "Anno")
    years = sorted(mov["Data"].dt.year.unique().tolist())  # solo anni con movimenti
    year = st.session_state.get("year")
    if year not in years:
        year = years[-1]
    title_with_arrows("Anno", str(year), "year", *neighbours(years, year))

    # Tutti e 12 i mesi: quelli vuoti si vedono, cosi' noti se manca un CSV
    all_months = pd.period_range(f"{year}-01", f"{year}-12", freq="M")
    table = stats.totals_by_month(mov).reindex(all_months, fill_value=0.0)
    show_totals(table.sum())
    with st.container(border=True, key="card-year"):
        st.markdown("**Entrate e spese** · clicca un mese per aprirlo")
        clickable_months(style.month_chart(table, ["Entrate", "Spese"], 190), key=f"chart-{year}")

    left, right = st.columns([3, 2])
    with left:
        category_card(mov[mov["Data"].dt.year == year], limit=8, height=210)
    with right.container(border=True, key="card-summary", height="stretch"):
        summary = stats.year_summary(mov, year)
        st.markdown("**In breve**")
        st.metric(f"Spesa media al mese ({summary['months']} mesi con movimenti)",
                  euro(summary["average"]))
        st.metric(f"Mese più caro: {month_name(summary['top_month'])}",
                  euro(summary["top_value"]))
        if summary["common"]:
            sign = "+" if summary["difference"] > 0 else ""
            st.metric(f"Spese rispetto al {year - 1} ({summary['common']} mesi in comune)",
                      sign + euro(summary["difference"]))


# ---------- Investimenti ----------

def show_investments():
    investments = read_archive()[1]
    st.header("Investimenti")
    owned, profit, complete = stats.holdings(investments)
    has_sales = (investments["Importo"] < 0).any()

    # Solo i riquadri che servono: chi non ha mai venduto non vede le vendite
    boxes = st.columns(3 + int(has_sales))
    boxes[0].metric("Costo di ciò che possiedi", euro(owned["Costo"].sum()), border=True)
    boxes[1].metric("Titoli diversi", len(owned), border=True)
    boxes[2].metric("Commissioni pagate", euro(investments["Commissione"].sum()), border=True)
    if has_sales:
        boxes[3].metric("Risultato delle vendite",
                        euro(profit) if complete else "Non calcolabile", border=True)
    if not complete:
        st.warning("Hai venduto quote comprate prima dei CSV caricati. "
                   "Per avere i conti giusti, importa anche gli estratti conto più vecchi.")

    left, right = st.columns(2)
    with left.container(border=True, key="card-trend"):
        st.markdown("**Quanto hai investito nel tempo**")
        table = stats.invested_over_time(investments, pd.Timestamp.today().normalize())
        st.altair_chart(style.trend_chart(table, 180), theme=None, width="stretch")
    with right.container(border=True, key="card-split"):
        st.markdown("**Come è diviso**")
        if owned.empty:
            st.caption("Hai venduto tutto.")
        else:
            split = stats.group_small(owned.set_index("Nome")["Costo"], 6)
            st.altair_chart(style.category_chart(split, 180, style.INVEST_COLOR, "Titolo"),
                            theme=None, width="stretch")

    left, right = st.columns(2)
    purchases = stats.purchases_by_month(investments)
    if not purchases.empty:
        with left.container(border=True, key="card-purchases"):
            st.markdown("**Acquisti al mese** · clicca un mese per aprirlo")
            clickable_months(style.month_chart(purchases, ["Acquisti"], 180, with_year=True),
                             key="chart-investments")
    with right.container(border=True, key="card-owned", height="stretch"):
        st.markdown("**Cosa possiedi**")
        st.dataframe(owned[["Nome", "Quote", "Prezzo medio", "Costo"]], hide_index=True,
                     height=180, column_config={
                         "Quote": st.column_config.NumberColumn(format="%.4f"),
                         "Prezzo medio": MONEY, "Costo": MONEY})
    st.caption("Sono i prezzi che hai pagato, non il valore di oggi: quello non è nei CSV.")

    with st.expander(f"Tutte le operazioni ({len(investments)})"):
        st.dataframe(investments.sort_values("Data", ascending=False)[
                         ["Data", "Nome", "Origine", "Quote", "Importo", "Commissione"]],
                     hide_index=True, column_config={
                         "Data": DATE, "Importo": MONEY, "Commissione": MONEY,
                         "Quote": st.column_config.NumberColumn(format="%.4f")})


# ---------- Movimenti ----------

def show_movements():
    mov = read_archive()[0]
    stop_if_empty(mov, "Movimenti")
    st.header("Movimenti")
    left, center, right = st.columns([2, 1, 1])
    search = left.text_input("Cerca", placeholder="Per esempio: Amazon")
    category = center.selectbox("Categoria", sorted(mov["Categoria"].unique()),
                                index=None, placeholder="Tutte")
    months = stats.months_of(mov)
    month = right.selectbox("Mese", sorted(months.unique(), reverse=True), index=None,
                            placeholder="Tutti", format_func=month_name)
    if search:
        mov = mov[mov["Descrizione"].str.contains(search, case=False, regex=False, na=False)]
    if category:
        mov = mov[mov["Categoria"] == category]
    if month:
        mov = mov[stats.months_of(mov) == month]
    st.caption(f"{len(mov)} movimenti")
    st.dataframe(mov.sort_values("Quando", ascending=False)[
                     ["Data", "Conto", "Descrizione", "Categoria", "Importo"]],
                 hide_index=True, height=570,
                 column_config={"Data": DATE, "Importo": MONEY})


# ---------- Importa ----------

def ask_columns(df, name):
    """Banca sconosciuta: chiediamo quali colonne usare (solo la prima volta)."""
    st.info(f"Non conosco la banca di **{name}**: dimmi quali colonne usare.")
    st.dataframe(df.head(3), hide_index=True)
    columns = list(df.columns)
    account = st.text_input("Nome del conto", key=f"account-{name}")
    a, b, c = st.columns(3)
    date = a.selectbox("Data", columns, index=None, key=f"date-{name}")
    description = b.selectbox("Descrizione", columns, index=None, key=f"text-{name}")
    if c.checkbox("Entrate e uscite in due colonne", key=f"two-{name}"):
        amounts = {"entrate": a.selectbox("Entrate", columns, index=None, key=f"in-{name}"),
                   "uscite": b.selectbox("Uscite", columns, index=None, key=f"out-{name}")}
    else:
        amounts = {"importo": c.selectbox("Importo", columns, index=None, key=f"amount-{name}")}
    if not (account.strip() and date and description and all(amounts.values())):
        return None
    return {"conto": account.strip(), "data": date, "descrizione": description, **amounts}


def read_files(files, investments, banks):
    """Legge i file caricati. Restituisce (movimenti, investimenti, tutto_ok)."""
    found, complete = [], True
    for file in files:
        try:
            df = banche.read_file(file.name, file.getvalue())
            bank = banche.detect_bank(df)
            if bank == "Revolut":
                rows, warnings = banche.normalize_revolut(df)
            elif bank == "Trade Republic":
                rows, warnings = banche.normalize_trade(df)
                new = banche.get_investments(df)
                new = new[~new["ID"].isin(investments["ID"])]
                investments = pd.concat([d for d in (investments, new) if len(d)]
                                        or [investments], ignore_index=True)
            else:
                # Stesse colonne = stessa banca: la scelta fatta resta nell'archivio
                signature = " | ".join(df.columns)
                choices = banks.get(signature) or ask_columns(df, file.name)
                if choices is None:
                    complete = False
                    continue
                banks[signature] = choices
                rows, warnings = banche.normalize_other(df, **choices)
        except Exception as error:
            st.error(f"Non riesco a leggere {file.name}: {error}")
            complete = False
            continue
        found.append(rows)
        for warning in warnings:
            st.warning(warning)
    rows = pd.concat(found, ignore_index=True) if found else \
        pd.DataFrame(columns=banche.COLONNE)
    return rows, investments, complete


def review(mov):
    """La lista da controllare: restituisce i movimenti con le tue scelte."""
    doubts = mov[mov["Categoria"] == reg.DA_CONTROLLARE]
    if doubts.empty:
        return mov
    st.markdown(f"**Da controllare: {len(doubts)}**")
    st.caption("Scegli la categoria. I trasferimenti in questa lista riguardano un conto che "
               "non hai caricato: non contano né come spese né come entrate.")
    fixed = st.data_editor(
        doubts[["Data", "Conto", "Descrizione", "Importo", "Tipo", "Categoria"]],
        hide_index=True, key=f"review-{st.session_state.round}", height=330,
        disabled=["Data", "Conto", "Descrizione", "Importo"],
        column_config={
            "Data": DATE, "Importo": MONEY,
            "Tipo": st.column_config.SelectboxColumn(options=reg.TIPI, required=True),
            "Categoria": st.column_config.SelectboxColumn(options=reg.CATEGORIE, required=True)})
    return reg.applica_correzioni(mov, fixed)


def show_import():
    st.header("Importa")
    old, investments, rules, banks = read_archive()
    files = st.file_uploader("Estratti conto (uno o più file, CSV o Excel)",
                             type=["csv", "xlsx", "xls"], accept_multiple_files=True,
                             key=f"files-{st.session_state.round}")
    rows, investments, complete = read_files(files, investments, banks)
    if not complete or (rows.empty and old.empty):
        return
    mov, added = reg.elabora(old, rows, rules)
    if files:
        st.success(f"{added} movimenti nuovi, {len(rows) - added} già presenti e saltati.")
    mov = review(mov)
    if st.button("Salva nell'archivio", type="primary", icon=":material/save:"):
        save_archive(mov, investments, rules, banks, "Archivio salvato")
        if added:  # apri il riepilogo sul mese piu' recente
            st.session_state.pop("month", None)
            st.session_state.pop("year", None)
            st.session_state.screen = "Mese"
        st.rerun()


# ---------- Impostazioni ----------

def reopen_transfers(mov, old_rules, new_rules):
    """Se cambi la regola di una persona, i suoi bonifici vanno riletti.
    Le categorie scelte da te a mano non si toccano."""
    old = {banche.chiave_persona(name): rule for name, rule in old_rules}
    new = {banche.chiave_persona(name): rule for name, rule in new_rules}
    changed = {person for person in old.keys() | new.keys()
               if person and old.get(person) != new.get(person)}
    automatic = ["Bonifici a persone", "Famiglia", "Stipendio"]
    rows = (mov["Genere"] == "bonifico") & mov["Persona"].isin(changed) \
        & mov["Categoria"].isin(automatic)
    mov.loc[rows, "Categoria"] = reg.DA_CONTROLLARE
    return mov


def show_settings():
    st.header("Impostazioni")
    mov, investments, rules, banks = read_archive()

    with st.container(border=True, key="card-rules"):
        st.markdown("**Regole sulle persone**")
        st.caption("Aggiungi il tuo nome come **Mio conto**: i bonifici a te stesso non sono "
                   "spese. Chi **divide le spese con te** abbassa le spese quando ti rimborsa.")
        table = st.data_editor(
            pd.DataFrame(rules, columns=["Nome", "Regola"], dtype="object"),
            num_rows="dynamic", hide_index=True, key=f"rules-{st.session_state.round}",
            column_config={
                "Nome": st.column_config.TextColumn(width="large"),
                "Regola": st.column_config.SelectboxColumn(options=reg.REGOLE_PERSONE)})
        if st.button("Salva le regole", type="primary", icon=":material/save:"):
            new_rules = [(name.strip(), rule) for name, rule
                         in table.dropna().itertuples(index=False) if name.strip() and rule]
            if not mov.empty:
                mov = reopen_transfers(mov, rules, new_rules)
                mov, _ = reg.elabora(mov, pd.DataFrame(columns=banche.COLONNE), new_rules)
            save_archive(mov, investments, new_rules, banks, "Regole salvate")
            st.rerun()

    with st.container(border=True, key="card-export"):
        st.markdown("**Esporta in Excel**")
        st.caption("Attenzione: la copia esportata **non è protetta** da password. "
                   "Chi apre il file vede tutti i tuoi movimenti.")
        st.download_button("Esporta una copia", st.session_state.data, file_name="Blitz.xlsx",
                           icon=":material/download:", on_click="ignore")
