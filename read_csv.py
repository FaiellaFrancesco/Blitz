"""Legge i file delle banche e li porta tutti alle stesse colonne.

Per aggiungere una banca: scrivi una funzione normalize_... e riconoscila
in detect_bank. Il resto del programma non cambia.
"""
import csv
import hashlib
import io
import re

import pandas as pd

COLONNE = ["Data", "Conto", "Descrizione", "Importo", "Genere", "Persona",
           "MCC", "Quando", "ID"]
# Genere e' il tipo di movimento, uguale per tutte le banche:
# acquisto, rimborso, bonifico, ricarica, risparmio, investimento,
# interessi, premio, commissione, altro


# ---------- 1. Lettura ----------

def read_file(nome, contenuto):
    """Legge un CSV o un Excel. Tiene tutto come testo: i numeri li
    convertiamo dopo, perche' ogni banca li scrive a modo suo."""
    if nome.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(io.BytesIO(contenuto), dtype=str).fillna("")
    if not nome.lower().endswith(".csv"):
        raise ValueError("Formato non supportato: serve un CSV o un Excel.")

    try:
        testo = contenuto.decode("utf-8-sig")
    except UnicodeDecodeError:
        testo = contenuto.decode("cp1252", errors="replace")
    prima_riga = testo.split("\n", 1)[0]
    separatore = max(",;\t", key=prima_riga.count)
    return pd.read_csv(io.StringIO(testo), sep=separatore, dtype=str,
                       keep_default_na=False, quoting=csv.QUOTE_MINIMAL)


def detect_bank(df):
    """Capisce la banca guardando i nomi delle colonne."""
    colonne = set(df.columns)
    if {"Type", "Product", "State", "Amount", "Started Date"} <= colonne:
        return "Revolut"
    if {"type", "category", "amount", "mcc_code", "transaction_id"} <= colonne:
        return "Trade Republic"
    return None


# ---------- 2. Piccoli aiuti ----------

def numero(testo):
    """Converte '1.234,56', '-12.50' o '€ 7' in un numero. Vuoto = 0."""
    t = re.sub(r"[^\d,.\-]", "", str(testo).replace("−", "-"))
    if not re.search(r"\d", t):
        return 0.0
    if "," in t and "." in t:
        migliaia = "." if t.rfind(",") > t.rfind(".") else ","
        t = t.replace(migliaia, "")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    return float(t.replace(",", "."))


def giorno(testo):
    """Converte una data italiana o ISO. Se non ci riesce restituisce NaT."""
    testo = str(testo).strip()[:10]
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        data = pd.to_datetime(testo, format=formato, errors="coerce")
        if pd.notna(data):
            return data
    return pd.NaT


def chiave_persona(nome):
    """'ROSSI MARIO' e 'Mario Rossi' diventano la stessa chiave."""
    return " ".join(sorted(re.findall(r"[^\W\d_]+", str(nome).lower())))


def crea_id(conto, parti):
    """Un'impronta per ogni riga: serve a non importarla due volte.
    Due righe identiche ricevono un numero diverso (0, 1, 2...)."""
    testo = parti.astype(str).agg("|".join, axis=1)
    copia = testo.groupby(testo).cumcount().astype(str)
    return [hashlib.sha256(f"{conto}|{t}|{c}".encode()).hexdigest()[:16]
            for t, c in zip(testo, copia)]


# ---------- 3. Una funzione per ogni banca ----------

def normalize_revolut(df):
    avvisi = []
    df = df[df["State"] == "COMPLETED"]
    altre_valute = df["Currency"] != "EUR"
    if altre_valute.any():
        avvisi.append(f"Revolut: {altre_valute.sum()} righe non in euro saltate.")
    df = df[~altre_valute]

    # Il salvadanaio e' un conto a parte: ogni versamento compare due volte,
    # una per conto. Teniamo solo il conto principale.
    salvadanaio = df[df["Product"] != "Current"]
    specchio = set(zip(salvadanaio["Started Date"], salvadanaio["Description"]))
    df = df[df["Product"] == "Current"].reset_index(drop=True)

    generi = {"Card Payment": "acquisto", "Rev Payment": "acquisto",
              "Card Refund": "rimborso", "Rev Payment Refund": "rimborso",
              "Transfer": "bonifico", "Topup": "ricarica",
              "Interest": "interessi", "Reward": "premio",
              "Charge": "commissione", "Fee": "commissione"}

    def genere(riga):
        testo = riga["Description"].lower()
        if (riga["Started Date"], riga["Description"]) in specchio \
                or "investment account" in testo:
            return "risparmio"
        if testo.startswith("payment from"):
            return "bonifico"
        return generi.get(riga["Type"], "altro")

    fuori = pd.DataFrame({
        "Data": pd.to_datetime(df["Started Date"]).dt.normalize(),
        "Conto": "Revolut",
        "Descrizione": df["Description"],
        "Importo": (df["Amount"].map(numero) - df["Fee"].map(numero)).round(2),
        "Genere": [genere(r) for _, r in df.iterrows()],
        "MCC": "",  # Revolut non fornisce questo codice
        "Quando": pd.to_datetime(df["Started Date"]),
        "ID": crea_id("Revolut", df[["Started Date", "Type", "Description",
                                     "Amount", "Fee"]]),
    })
    nomi = df["Description"].str.replace(
        r"^(transfer to|transfer from|payment from|to|from)\s+", "",
        case=False, regex=True)
    fuori["Persona"] = nomi.map(chiave_persona).where(fuori["Genere"] == "bonifico", "")
    return fuori[COLONNE], avvisi


def normalize_trade(df):
    df = df.reset_index(drop=True)

    def genere(riga):
        tipo, nome = riga["type"], riga["name"].lower()
        if tipo.startswith("CARD_"):
            # 6012, 6051 e 4829: soldi spostati verso un'altra carta o conto
            if riga["mcc_code"] in ("6012", "6051", "4829") or nome.startswith("revolut"):
                return "ricarica"
            return "acquisto" if numero(riga["amount"]) < 0 else "rimborso"
        if tipo in ("BUY", "SELL"):
            return "investimento"
        if tipo == "CUSTOMER_INPAYMENT":
            return "ricarica"
        if "TRANSFER" in tipo:
            return "bonifico"
        if tipo.startswith("BENEFITS_"):
            return "premio"
        if tipo.startswith(("INTEREST", "DIVIDEND")):
            return "interessi"
        if tipo.startswith("TAX"):
            return "commissione"
        return "altro"

    # Nel CSV commissioni (fee) e tasse (tax) sono gia' negative
    totale = sum(df[c].map(numero) for c in ("amount", "fee", "tax"))
    fuori = pd.DataFrame({
        "Data": pd.to_datetime(df["date"]),
        "Conto": "Trade Republic",
        "Descrizione": df["name"].where(df["name"] != "", df["description"]),
        "Importo": totale.round(2),
        "Genere": [genere(r) for _, r in df.iterrows()],
        "MCC": df["mcc_code"],
        "Quando": pd.to_datetime(df["datetime"], utc=True, format="ISO8601")
                    .dt.tz_localize(None).dt.floor("s"),
        "ID": df["transaction_id"],
    })
    fuori["Persona"] = df["counterparty_name"].map(chiave_persona).where(
        fuori["Genere"] == "bonifico", "")
    return fuori[COLONNE], []


def normalize_other(df, conto, data, descrizione, importo=None,
                    entrate=None, uscite=None):
    """Qualsiasi altra banca: e' l'utente a dire quali colonne usare.
    Serve 'importo' (con il segno) oppure 'entrate' e 'uscite' separate."""
    if importo:
        soldi = df[importo].map(numero)
    else:
        soldi = df[entrate].map(numero).abs() - df[uscite].map(numero).abs()
    date = df[data].map(giorno)
    valide = date.notna() & (soldi != 0)
    avvisi = []
    if (~valide).any():
        avvisi.append(f"{conto}: {(~valide).sum()} righe senza data o importo saltate.")
    df, soldi, date = df[valide], soldi[valide], pd.to_datetime(date[valide])

    def genere(testo, euro):
        testo = testo.lower()
        if re.search(r"\b(ricarica|top.?up)", testo):
            return "ricarica"
        if re.search(r"\b(bonifico|giroconto|transfer)", testo):
            return "bonifico"
        return "acquisto" if euro < 0 else "altro"

    testi = df[descrizione]
    fuori = pd.DataFrame({
        "Data": date, "Conto": conto, "Descrizione": testi,
        "Importo": soldi.round(2),
        "Genere": [genere(t, e) for t, e in zip(testi, soldi)],
        "Persona": "", "MCC": "", "Quando": date,
    }, index=df.index)
    fuori["ID"] = crea_id(conto, fuori[["Data", "Descrizione", "Importo"]])
    return fuori[COLONNE].reset_index(drop=True), avvisi


# ---------- 4. Investimenti (solo Trade Republic) ----------

def get_investments(df):
    """Acquisti e vendite, divisi in PAC, Saveback e fatti a mano."""
    premi = [(pd.Timestamp(r["date"]), numero(r["amount"]))
             for _, r in df[df["type"] == "BENEFITS_SAVEBACK"].iterrows()]
    righe = []
    for _, r in df[df["type"].isin(["BUY", "SELL"])].iterrows():
        data, soldi = pd.Timestamp(r["date"]), -numero(r["amount"])
        origine = "A mano"
        if r["type"] == "SELL":
            origine = "Vendita"
        elif r["description"].startswith("Savings plan execution"):
            origine = "PAC"
            # Il Saveback ha la stessa descrizione del PAC, ma pochi giorni
            # prima c'e' un premio dello stesso importo
            for premio in premi:
                if 0 <= (data - premio[0]).days <= 3 and abs(premio[1] - soldi) < 0.005:
                    origine = "Saveback"
                    premi.remove(premio)
                    break
        righe.append([data, r["name"], r["symbol"], float(r["shares"]),
                      round(soldi, 2), abs(numero(r["fee"])), origine,
                      r["transaction_id"]])
    return pd.DataFrame(righe, columns=["Data", "Nome", "ISIN", "Quote",
                                        "Importo", "Commissione", "Origine", "ID"])
