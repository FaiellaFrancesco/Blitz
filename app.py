"""La pagina di Blitz. Avvio: streamlit run app.py

Qui c'e' solo l'interfaccia: i calcoli stanno negli altri file.
I movimenti si salvano solo cifrati, nell'archivio vault.blitz.
"""
import pandas as pd
import streamlit as st

import backup
import encryption as crypt
import excel
import read_csv as banche
import regole as reg

st.set_page_config(page_title="Blitz", page_icon="⚡", layout="wide")
st.title("⚡ Blitz")
st.caption("Tutto resta su questo computer: nessun file viene inviato online.")


def chiedi_colonne(df, nome):
    """Banca sconosciuta: chiediamo quali colonne usare (solo la prima volta)."""
    st.info(f"Non conosco la banca di **{nome}**: dimmi quali colonne usare.")
    st.dataframe(df.head(3), hide_index=True)
    colonne = list(df.columns)
    conto = st.text_input("Nome del conto", key=f"conto-{nome}")
    a, b, c = st.columns(3)
    data = a.selectbox("Data", colonne, index=None, key=f"data-{nome}")
    descrizione = b.selectbox("Descrizione", colonne, index=None, key=f"desc-{nome}")
    due = c.checkbox("Entrate e uscite in due colonne", key=f"due-{nome}")
    if due:
        entrate = a.selectbox("Entrate", colonne, index=None, key=f"ent-{nome}")
        uscite = b.selectbox("Uscite", colonne, index=None, key=f"usc-{nome}")
        scelte = {"entrate": entrate, "uscite": uscite}
    else:
        scelte = {"importo": c.selectbox("Importo", colonne, index=None, key=f"imp-{nome}")}
    if not (conto.strip() and data and descrizione and all(scelte.values())):
        return None
    return {"conto": conto.strip(), "data": data, "descrizione": descrizione, **scelte}


# ---------- 0. Password ----------

def unlock():
    """Mostra la schermata della password finche' l'archivio non e' aperto."""
    if "data_key" in st.session_state:
        return
    first_time = not crypt.vault_exists()
    with st.form("login"):
        password = st.text_input("Password", type="password")
        repeated = st.text_input("Ripeti la password", type="password") if first_time else password
        submitted = st.form_submit_button("Crea archivio" if first_time else "Apri")
    if not submitted:
        st.stop()
    if first_time and (len(password) < 12 or password != repeated):
        st.error("Servono almeno 12 caratteri e le due password devono essere uguali.")
        st.stop()
    try:
        if first_time:
            data = excel.crea_excel(pd.DataFrame(columns=excel.MOVIMENTI),
                                    pd.DataFrame(columns=excel.INVESTIMENTI), [], {})
            data_key = crypt.create_vault(password, data)
        else:
            data, data_key = crypt.open_vault(password)
    except (crypt.WrongPassword, crypt.DamagedVault) as error:
        st.error(str(error))
        st.stop()
    st.session_state.data = data
    st.session_state.data_key = data_key
    st.session_state.round = 0
    st.rerun()


def read_archive():
    """Rilegge l'Excel solo quando cambia, non a ogni clic."""
    if st.session_state.get("parsed_round") != st.session_state.round:
        st.session_state.parsed = excel.leggi_excel(st.session_state.data)
        st.session_state.parsed_round = st.session_state.round
    movements, investments, rules, banks = st.session_state.parsed
    return movements.copy(), investments.copy(), list(rules), dict(banks)


unlock()
current_round = st.session_state.round

tab_home, tab_movements, tab_import = st.tabs(["📊 Riepilogo", "📋 Movimenti", "📥 Importa"])

# ---------- 1. File ----------

with tab_import:
    estratti = st.file_uploader("Estratti conto (uno o più file)", type=["csv", "xlsx", "xls"],
                                accept_multiple_files=True, key=f"files-{current_round}")
    vecchi, investimenti, regole_salvate, banche_note = read_archive()

    nuovi, incompleti = [], False
    for file in estratti:
        try:
            df = banche.read_file(file.name, file.getvalue())
            banca = banche.detect_bank(df)
            if banca == "Revolut":
                risultato = banche.normalize_revolut(df)
            elif banca == "Trade Republic":
                risultato = banche.normalize_trade(df)
                trovati = banche.get_investments(df)
                trovati = trovati[~trovati["ID"].isin(investimenti["ID"])]
                investimenti = pd.concat([d for d in (investimenti, trovati) if len(d)]
                                         or [investimenti], ignore_index=True)
            else:
                # Stesse colonne = stessa banca: la scelta fatta resta nell'Excel
                firma = " | ".join(df.columns)
                scelte = banche_note.get(firma) or chiedi_colonne(df, file.name)
                if scelte is None:
                    incompleti = True
                    continue
                banche_note[firma] = scelte
                risultato = banche.normalize_other(df, **scelte)
        except Exception as errore:
            st.error(f"Non riesco a leggere {file.name}: {errore}")
            incompleti = True
            continue
        movimenti, avvisi = risultato
        nuovi.append(movimenti)
        for avviso in avvisi:
            st.warning(avviso)

    if incompleti:
        st.stop()
    if not nuovi and vecchi.empty:
        tab_home.info("Ancora nessun movimento: vai su **Importa** e carica un CSV.")
        st.stop()

    # ---------- 2. Regole sulle persone ----------

    with st.expander("Regole sulle persone (facoltative)", expanded=not regole_salvate):
        st.write("Aggiungi il tuo nome come **Mio conto**: i bonifici a te stesso non sono "
                 "spese. Chi **divide le spese con te** abbassa le spese quando ti rimborsa.")
        tabella = st.data_editor(
            pd.DataFrame(regole_salvate, columns=["Nome", "Regola"], dtype="object"),
            num_rows="dynamic", hide_index=True, key=f"regole-{current_round}",
            column_config={
                "Nome": st.column_config.TextColumn(width="large"),
                "Regola": st.column_config.SelectboxColumn(options=reg.REGOLE_PERSONE)})
    regole = [(n, r) for n, r in tabella.dropna().itertuples(index=False)
              if n.strip() and r]

    # ---------- 3. Calcoli e lista da controllare ----------

    tutti_nuovi = pd.concat(nuovi, ignore_index=True) if nuovi else \
        pd.DataFrame(columns=banche.COLONNE)
    mov, aggiunti = reg.elabora(vecchi, tutti_nuovi, regole)
    st.success(f"{aggiunti} movimenti nuovi, {len(tutti_nuovi) - aggiunti} già presenti e saltati.")

    dubbi = mov[mov["Categoria"] == reg.DA_CONTROLLARE]
    if len(dubbi):
        st.subheader(f"Da controllare: {len(dubbi)}")
        st.write("Scegli la categoria. "
                 "I trasferimenti qui sotto vanno o vengono da un conto che non hai caricato: "
                 "non contano come spese né come entrate.")
        corrette = st.data_editor(
            dubbi[["Data", "Conto", "Descrizione", "Importo", "Tipo", "Categoria"]],
            hide_index=True, key=f"dubbi-{current_round}",
            disabled=["Data", "Conto", "Descrizione", "Importo"],
            column_config={
                "Data": st.column_config.DateColumn(format="DD/MM/YYYY"),
                "Importo": st.column_config.NumberColumn(format="%.2f €"),
                "Tipo": st.column_config.SelectboxColumn(options=reg.TIPI, required=True),
                "Categoria": st.column_config.SelectboxColumn(options=reg.CATEGORIE, required=True)})
        mov = reg.applica_correzioni(mov, corrette)

    def build_excel():
        """Lento: si esegue solo quando salvi o esporti."""
        return excel.crea_excel(mov, investimenti, regole, banche_note)

    if st.button("Salva nell'archivio", type="primary"):
        new_excel = build_excel()
        backup.save_with_backup(new_excel, st.session_state.data_key)
        st.session_state.data = new_excel
        st.session_state.round += 1  # svuota i file caricati e le tabelle
        st.rerun()

    st.download_button("Esporta una copia dell'Excel", build_excel, file_name="Blitz.xlsx",
                       on_click="ignore")

with tab_home:
    for box, (name, value) in zip(st.columns(3), reg.totali(mov).items()):
        box.metric(name, f"{value:.2f} €", border=True)

    spese = mov[mov["Tipo"] == "Spesa"]
    if len(spese):
        left, right = st.columns(2)
        with left.container(border=True):
            st.write("**Spese per mese (€)**")
            st.bar_chart(-spese.groupby(spese["Data"].dt.strftime("%Y-%m"))["Importo"].sum())
        with right.container(border=True):
            st.write("**Spese per categoria (€)**")
            st.bar_chart(-spese.groupby("Categoria")["Importo"].sum(),
                         horizontal=True, sort="-Importo")

with tab_movements:
    search = st.text_input("Cerca", placeholder="Per esempio: Amazon")
    shown = mov[["Data", "Conto", "Descrizione", "Categoria", "Importo"]]
    if search:
        shown = shown[shown["Descrizione"].str.contains(search, case=False, regex=False, na=False)]
    st.dataframe(
        shown.sort_values("Data", ascending=False), hide_index=True,
        column_config={
            "Data": st.column_config.DateColumn(format="DD/MM/YYYY"),
            "Importo": st.column_config.NumberColumn(format="%.2f €")})
