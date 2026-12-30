"""Decide cosa e' ogni movimento: spesa, entrata, investimento o
trasferimento, e in quale categoria va."""
import re

import pandas as pd

from finance.read_csv import chiave_persona

DA_CONTROLLARE = "Da controllare"
MIEI_CONTI = "Tra i miei conti"
TIPI = ["Spesa", "Entrata", "Investimento", "Trasferimento"]
CATEGORIE = [
    "Spesa alimentare", "Cibo fuori", "Casa e bollette", "Trasporti e viaggi",
    "Shopping", "Svago", "Abbonamenti e telefono", "Salute e cura", "Studio",
    "Tasse", "Bonifici a persone", "Commissioni", "Stipendio", "Famiglia",
    "Interessi e premi", "ETF e azioni", MIEI_CONTI, "Altro", DA_CONTROLLARE,
]
REGOLE_PERSONE = ["Mio conto", "Divide le spese con me", "Famiglia", "Stipendio"]

# Codice MCC: dice che tipo di negozio e'. Lo fornisce Trade Republic.
MCC = {
    "Spesa alimentare": "5411 5422 5441 5451 5462 5499",
    "Cibo fuori": "5811 5812 5813 5814",
    "Casa e bollette": "4900 5200 5211 5251 5712 5722 6513",
    "Trasporti e viaggi": "4111 4112 4121 4131 4411 4511 4722 4784 4789 "
                          "5541 5542 7011 7512 7523",
    "Shopping": "5311 5331 5399 5611 5621 5631 5641 5651 5655 5661 5691 5699 "
                "5732 5734 5941 5945 5947 5999",
    "Svago": "5816 7832 7922 7929 7932 7933 7941 7991 7994 7996 7999",
    "Abbonamenti e telefono": "4814 4899 5815 5817 5818 5968",
    "Salute e cura": "5912 5977 7230 7298 8011 8021 8042 8043 8062 8099",
    "Studio": "5942 5943 8211 8220 8241 8299",
    "Tasse": "9311 9399",
}
CATEGORIA_DA_MCC = {codice: cat for cat, codici in MCC.items()
                    for codice in codici.split()}

# Parole nel nome del negozio. L'ordine conta: vince la prima trovata.
PAROLE = {
    "Trasporti e viaggi": r"trenitalia|italo|flix|uber|ubr|taxi|atm\b|autolinee|"
        r"easypark|parking|parcheggi|lime\b|dott\b|blablacar|ryanair|easyjet|"
        r"booking|airbnb|eni\b|q8|esso\b|autostrad|hotel|mobility|bus\b",
    "Abbonamenti e telefono": r"spotify|netflix|disney|dazn|icloud|itunes|"
        r"apple\.com|google|openai|chatgpt|claude|canva|vodafone|iliad|tim\b|"
        r"windtre|ho\.? ?mobile|fastweb|prime video",
    "Spesa alimentare": r"esselunga|carrefour|lidl|conad|coop\b|eurospin|md\b|"
        r"pam\b|penny|aldi\b|despar|tigre|supermerc|market|alimentari|"
        r"panificio|caseificio|macelleria|frutta|too good to go",
    "Cibo fuori": r"mc ?donald|burger|kfc|deliveroo|glovo|just ?eat|pizz|"
        r"ristorante|restaurant|trattoria|osteria|sushi|ramen|kebab|kepap|"
        r"gelat|bar\b|caff|cafe|pub\b|bistro|panin|rosticceria|autogrill|"
        r"selecta|gruppo argenta|poke",
    "Salute e cura": r"farmaci|farma\b|dentist|medic|ottica|parrucchier|barbier|caddy",
    "Studio": r"libreria|universit|copisteria|cartoleria",
    "Svago": r"cinema|multisala|ticketone|vivaticket|museo|steam|valve|riot|"
        r"playstation|nintendo|bowling|teatro|acquario|palestra",
    "Shopping": r"zara|h&m|hm\b|primark|decathlon|ikea|vinted|humana|zalando|"
        r"jd sports|media ?world|unieuro|muji|miniso|shein|temu",
    "Casa e bollette": r"bollett",
    "Commissioni": r"canone",
}


def chiave_negozio(nome):
    """'CARREFOUR 1698' e 'Carrefour' diventano la stessa chiave."""
    return re.sub(r"[\W\d_]+", "", str(nome).lower())


# ---------- 1. Categoria ----------

def impara(mov):
    """Memoria: negozio -> categoria, da tutto cio' che e' gia' deciso."""
    decisi = mov[(mov["Tipo"] == "Spesa") & (mov["Categoria"] != DA_CONTROLLARE)
                 & mov["Genere"].isin(["acquisto", "rimborso", "altro"])]
    decisi = decisi.sort_values("Data")  # vince la scelta piu' recente
    return {chiave_negozio(d): c
            for d, c in zip(decisi["Descrizione"], decisi["Categoria"])}


def trova_categoria(descrizione, mcc, memoria):
    chiave = chiave_negozio(descrizione)
    if chiave and chiave in memoria:
        return memoria[chiave]
    if mcc in CATEGORIA_DA_MCC:
        return CATEGORIA_DA_MCC[mcc]
    for categoria, parole in PAROLE.items():
        if re.search(rf"\b({parole})", descrizione.lower()):
            return categoria
    return DA_CONTROLLARE


def completa_con_memoria(mov, memoria):
    """Riempie le spese rimaste senza categoria se il negozio e' gia' noto."""
    for i in mov.index[(mov["Categoria"] == DA_CONTROLLARE) & (mov["Tipo"] == "Spesa")]:
        mov.loc[i, "Categoria"] = memoria.get(
            chiave_negozio(mov.loc[i, "Descrizione"]), DA_CONTROLLARE)


def classifica(riga, memoria, persone):
    """Restituisce (tipo, categoria) per un singolo movimento."""
    genere, entra = riga["Genere"], riga["Importo"] > 0
    if genere == "investimento":
        return "Investimento", "ETF e azioni"
    if genere == "risparmio":
        return "Trasferimento", MIEI_CONTI
    if genere == "ricarica":
        return "Trasferimento", DA_CONTROLLARE
    if genere in ("interessi", "premio"):
        return "Entrata", "Interessi e premi"
    if genere == "commissione":
        return "Spesa", "Commissioni"
    if genere in ("acquisto", "rimborso"):
        # Un rimborso e' una spesa con importo positivo: abbassa il totale
        return "Spesa", trova_categoria(riga["Descrizione"], riga["MCC"], memoria)
    if genere == "bonifico":
        regola = persone.get(riga["Persona"])
        if regola == "Mio conto":
            return "Trasferimento", DA_CONTROLLARE
        if entra and regola == "Divide le spese con me":
            return "Spesa", "Bonifici a persone"
        if entra and regola in ("Famiglia", "Stipendio"):
            return "Entrata", regola
        return ("Entrata", DA_CONTROLLARE) if entra else ("Spesa", "Bonifici a persone")
    if entra:
        if "stipendio" in riga["Descrizione"].lower():
            return "Entrata", "Stipendio"
        return "Entrata", DA_CONTROLLARE
    return "Spesa", trova_categoria(riga["Descrizione"], riga["MCC"], memoria)


# ---------- 2. Coppie che si annullano ----------

def cerca_coppie(mov, giorni, compatibili):
    """Trova un'uscita e un'entrata dello stesso importo, vicine nel tempo.
    Ogni riga puo' stare in una coppia sola; vincono le piu' vicine."""
    entrate = {}
    for i, r in mov[mov["Importo"] > 0].iterrows():
        entrate.setdefault(round(r["Importo"] * 100), []).append((i, r))
    possibili = []
    for i, uscita in mov[mov["Importo"] < 0].iterrows():
        for j, entrata in entrate.get(round(-uscita["Importo"] * 100), []):
            distanza = abs(entrata["Quando"] - uscita["Quando"])
            if distanza <= pd.Timedelta(days=giorni) and compatibili(uscita, entrata):
                possibili.append((distanza, i, j))
    usate = set()
    for _, i, j in sorted(possibili):
        if i not in usate and j not in usate:
            usate |= {i, j}
    return list(usate)


def tra_miei_conti(a, b):
    """Stessa cifra che esce da un conto ed entra in un altro."""
    return a["Conto"] != b["Conto"] and (
        a["Tipo"] == b["Tipo"] == "Trasferimento"
        or (a["Persona"] != "" and a["Persona"] == b["Persona"]))


def andata_e_ritorno(a, b):
    """Soldi mandati a una persona e tornati indietro (o viceversa)."""
    return (a["Conto"] == b["Conto"] and a["Persona"] != ""
            and a["Persona"] == b["Persona"])


# ---------- 3. Tutto insieme ----------

def elabora(vecchi, nuovi, regole):
    """Unisce i movimenti gia' nell'Excel con quelli nuovi.
    Le righe a cui hai gia' dato una categoria non vengono toccate."""
    nuovi = nuovi[~nuovi["ID"].isin(vecchi["ID"])].drop_duplicates("ID")
    nuovi = nuovi.assign(Tipo="", Categoria=DA_CONTROLLARE)
    mov = pd.concat([d for d in (vecchi, nuovi) if len(d)] or [nuovi],
                    ignore_index=True)
    if mov.empty:
        return mov, 0

    persone = {chiave_persona(n): r for n, r in regole if chiave_persona(n)}
    aperti = mov["Categoria"] == DA_CONTROLLARE
    memoria = impara(mov)
    for i in mov.index[aperti]:
        mov.loc[i, ["Tipo", "Categoria"]] = classifica(mov.loc[i], memoria, persone)
    # Un negozio riconosciuto dal codice MCC di un conto vale anche per l'altro
    completa_con_memoria(mov, impara(mov))

    for giorni, compatibili in ((3, tra_miei_conti), (1, andata_e_ritorno)):
        liberi = mov[aperti & (mov["Categoria"] != MIEI_CONTI)]
        coppie = cerca_coppie(liberi, giorni, compatibili)
        mov.loc[coppie, "Tipo"] = "Trasferimento"
        mov.loc[coppie, "Categoria"] = MIEI_CONTI

    mov = mov.sort_values("Quando", kind="stable").reset_index(drop=True)
    return mov, len(nuovi)


def applica_correzioni(mov, corrette):
    """Applica le scelte fatte nella lista finale. Se dai una categoria a
    un negozio, vale anche per le altre righe dello stesso negozio."""
    mov = mov.copy()
    fatte = corrette[corrette["Categoria"] != DA_CONTROLLARE]
    mov.loc[fatte.index, ["Tipo", "Categoria"]] = fatte[["Tipo", "Categoria"]]
    completa_con_memoria(mov, impara(mov.loc[fatte.index]))
    return mov


def totali(mov):
    """Le spese hanno segno meno: lo giriamo per leggerle meglio."""
    somma = mov.groupby("Tipo")["Importo"].sum()
    return {"Spese": round(float(-somma.get("Spesa", 0)), 2),
            "Entrate": round(float(somma.get("Entrata", 0)), 2),
            "Investito": round(float(-somma.get("Investimento", 0)), 2)}
