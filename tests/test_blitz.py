"""Prove automatiche. Avvio: python -m pytest"""
import io
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from finance import excel
from finance import read_csv as banche
from finance import regole as reg

VUOTO = pd.DataFrame(columns=excel.MOVIMENTI)
NESSUN_INVESTIMENTO = pd.DataFrame(columns=excel.INVESTIMENTI)


BANCA = {"Giorno | Testo | Euro": {"conto": "Banca X", "data": "Giorno",
                                   "descrizione": "Testo", "importo": "Euro"}}


def leggi(nome):
    return banche.read_file(nome, Path("esempi", nome).read_bytes())


def revolut():
    return banche.normalize_revolut(leggi("revolut_esempio.csv"))[0]


def trade():
    return banche.normalize_trade(leggi("trade_esempio.csv"))[0]


def movimento(conto, importo, genere, persona="", quando="2026-11-10", id=""):
    data = pd.Timestamp(quando)
    return {"Data": data, "Conto": conto, "Descrizione": persona or "x",
            "Importo": importo, "Genere": genere, "Persona": persona, "MCC": "",
            "Quando": data, "ID": id or f"{conto}{importo}{quando}"}


def test_solo_revolut():
    mov, _ = reg.elabora(VUOTO, revolut(), [])
    # 44,80 di acquisti meno 9,50 di rimborso del cinema
    assert reg.totali(mov)["Spese"] == 35.30


def test_solo_trade():
    mov, _ = reg.elabora(VUOTO, trade(), [])
    assert reg.totali(mov) == {"Spese": 41.00, "Entrate": 303.20, "Investito": 70.20}
    # Senza il file Revolut, la ricarica finisce tra le righe da controllare
    ricarica = mov[mov["Descrizione"].str.startswith("Revolut")].iloc[0]
    assert (ricarica["Tipo"], ricarica["Categoria"]) == ("Trasferimento", reg.DA_CONTROLLARE)


def test_altra_banca():
    df = leggi("altra_banca_esempio.csv")
    assert banche.detect_bank(df) is None
    mov, _ = banche.normalize_other(df, "Banca X", "Data operazione", "Causale",
                                    entrate="Entrate", uscite="Uscite")
    mov, _ = reg.elabora(VUOTO, mov, [])
    assert reg.totali(mov) == {"Spese": 37.40, "Entrate": 1250.00, "Investito": 0}


def test_ricarica_tra_due_conti_caricati():
    righe = pd.DataFrame([movimento("A", -40, "ricarica"), movimento("B", 40, "ricarica")])
    mov, _ = reg.elabora(VUOTO, righe, [])
    assert set(mov["Categoria"]) == {reg.MIEI_CONTI}


def test_secondo_conto_caricato_dopo():
    primo, _ = reg.elabora(VUOTO, pd.DataFrame([movimento("A", -40, "ricarica")]), [])
    mov, _ = reg.elabora(primo, pd.DataFrame([movimento("B", 40, "ricarica")]), [])
    assert set(mov["Categoria"]) == {reg.MIEI_CONTI}


def test_andata_e_ritorno():
    righe = pd.DataFrame([movimento("A", -15, "bonifico", "mario rossi"),
                          movimento("A", 15, "bonifico", "mario rossi")])
    mov, _ = reg.elabora(VUOTO, righe, [])
    assert reg.totali(mov) == {"Spese": 0, "Entrate": 0, "Investito": 0}


def test_chi_divide_le_spese():
    righe = pd.DataFrame([movimento("A", -50, "acquisto"),
                          movimento("A", 25, "bonifico", "mario rossi")])
    mov, _ = reg.elabora(VUOTO, righe, [("Rossi Mario", "Divide le spese con me")])
    assert reg.totali(mov)["Spese"] == 25


def test_origine_investimenti():
    origini = banche.get_investments(leggi("trade_esempio.csv"))["Origine"]
    assert list(origini) == ["PAC", "Saveback", "A mano"]


def test_excel_senza_doppioni_e_con_memoria():
    mov, _ = reg.elabora(VUOTO, revolut(), [])
    mov.loc[mov["Descrizione"] == "Carrefour", "Categoria"] = "Altro"
    contenuto = excel.crea_excel(mov, NESSUN_INVESTIMENTO, [("Mario", "Famiglia")], BANCA)
    vecchi, _, regole, note = excel.leggi_excel(contenuto)
    di_nuovo, aggiunti = reg.elabora(vecchi, revolut(), regole)
    assert aggiunti == 0 and regole == [("Mario", "Famiglia")] and note == BANCA
    assert reg.totali(di_nuovo) == reg.totali(mov)
    assert reg.impara(di_nuovo)["carrefour"] == "Altro"


def test_formula_nel_nome_resta_testo():
    riga = movimento("A", -5, "acquisto")
    riga["Descrizione"] = '=HYPERLINK("http://esempio.it","clicca")'
    mov, _ = reg.elabora(VUOTO, pd.DataFrame([riga]), [])
    foglio = load_workbook(io.BytesIO(
        excel.crea_excel(mov, NESSUN_INVESTIMENTO, [], {})))["Movimenti"]
    assert foglio["E2"].data_type == "s"


@pytest.mark.parametrize("testo, atteso", [
    ("1.234,56", 1234.56), ("-12.50", -12.5), ("€ 7", 7), ("1.250", 1250),
    ("1,234.56", 1234.56), ("", 0)])
def test_numeri(testo, atteso):
    assert banche.numero(testo) == atteso
