"""L'archivio aperto e il passaggio da una schermata all'altra.

st.session_state e' la memoria di Streamlit: a ogni clic il programma riparte
da capo, e resta solo quello che c'e' li' dentro.
"""
import streamlit as st

from storage import backup
from finance import excel

LOCK = "Blocca"


def read_archive():
    """Rilegge l'Excel solo quando cambia, non a ogni clic."""
    state = st.session_state
    if state.get("parsed_round") != state.round:
        state.parsed = excel.leggi_excel(state.data)
        state.parsed_round = state.round
    movements, investments, rules, banks = state.parsed
    return movements.copy(), investments.copy(), list(rules), dict(banks)


def save_archive(movements, investments, rules, banks, message):
    """Backup, poi salvataggio cifrato."""
    state = st.session_state
    new_excel = excel.crea_excel(movements, investments, rules, banks)
    backup.save_with_backup(new_excel, state.data_key)
    state.data = new_excel
    state.round += 1  # svuota i file caricati e le tabelle modificate
    state.message = message


# ---------- Cambio di schermata ----------

def has_unsaved_changes():
    """Ci sono file caricati o celle modificate e non ancora salvate?"""
    state = st.session_state
    if state.get(f"files-{state.round}"):
        return True
    tables = [state.get(f"{name}-{state.round}") for name in ("review", "rules")]
    return any(any(table.values()) for table in tables if table)


def leave(destination):
    if destination == LOCK:
        st.session_state.clear()  # via dati e chiave: serve di nuovo la password
        return
    st.session_state.round += 1
    st.session_state.screen = destination


def go_to(destination, **values):
    """La chiamano i pulsanti. Per esempio: go_to("Mese", month=...)."""
    state = st.session_state
    if destination == state.screen:
        state.update(values)
    elif has_unsaved_changes():
        state.leaving_to = destination  # app.py chiede conferma
    elif destination == LOCK:
        leave(LOCK)
    else:
        state.update(values)
        state.screen = destination
