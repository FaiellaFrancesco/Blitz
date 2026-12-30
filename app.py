"""Blitz: password, menu e scelta della schermata.

Avvio: python3 desktop.py (finestra) oppure python3 -m streamlit run app.py
Le schermate sono in screens.py, i calcoli in stats.py, l'aspetto in style.py.
"""
import pandas as pd
import streamlit as st

from storage import archive
from storage import encryption as crypt
from finance import excel
from ui import screens
from ui import style

st.set_page_config(page_title="Blitz", page_icon="⚡", layout="wide",
                   initial_sidebar_state="expanded")
style.apply_css()

# Nome nel menu: (icona, funzione che disegna la schermata)
SCREENS = {
    "Mese": (":material/calendar_month:", screens.show_month),
    "Anno": (":material/bar_chart:", screens.show_year),
    "Investimenti": (":material/trending_up:", screens.show_investments),
    "Movimenti": (":material/receipt_long:", screens.show_movements),
    "Importa": (":material/upload_file:", screens.show_import),
    "Impostazioni": (":material/settings:", screens.show_settings),
}


def unlock():
    """Mostra la schermata della password finche' l'archivio non e' aperto."""
    if "data_key" in st.session_state:
        return
    first_time = not crypt.vault_exists()
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.space("large")
        st.header("⚡ Blitz")
        st.caption("Crea una password: servirà a ogni apertura." if first_time
                   else "Inserisci la password per aprire l'archivio.")
        with st.form("login"):
            password = st.text_input("Password", type="password")
            repeated = (st.text_input("Ripeti la password", type="password")
                        if first_time else password)
            submitted = st.form_submit_button("Crea archivio" if first_time else "Apri",
                                              type="primary", width="stretch")
        st.caption("Tutto resta su questo computer.")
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
    st.session_state.screen = "Mese"
    st.rerun()


def show_menu():
    has_investments = not archive.read_archive()[1].empty
    with st.sidebar:
        st.header("⚡ Blitz")
        for name, (icon, _) in SCREENS.items():
            if name == "Investimenti" and not has_investments:
                continue  # chi non investe non vede la voce
            current = name == st.session_state.screen
            st.button(name, icon=icon, key=f"menu-{name}", width="stretch",
                      type="primary" if current else "secondary",
                      on_click=archive.go_to, args=(name,))
        with st.container(key="lock"):
            st.button("Blocca", icon=":material/lock:", key="menu-lock", width="stretch",
                      on_click=archive.go_to, args=(archive.LOCK,))


@st.dialog("Modifiche non salvate")
def confirm_leave(destination):
    st.write("Se esci adesso, perdi quello che non hai salvato in questa schermata.")
    stay, leave = st.columns(2)
    if stay.button("Resta qui", type="primary", width="stretch"):
        st.rerun()
    if leave.button("Esci senza salvare", width="stretch"):
        archive.leave(destination)
        st.rerun()


unlock()
show_menu()
SCREENS[st.session_state.screen][1]()

message = st.session_state.pop("message", None)
if message:
    st.toast(message)
destination = st.session_state.pop("leaving_to", None)
if destination:
    confirm_leave(destination)
