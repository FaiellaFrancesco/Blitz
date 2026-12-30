"""Crea l'Excel di Blitz e lo rilegge la volta dopo.

L'Excel e' anche la memoria del programma: contiene movimenti, categorie
scelte e regole sulle persone. Non serve nessun altro file.
"""
import io
from datetime import date

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from finance.regole import CATEGORIE, DA_CONTROLLARE, REGOLE_PERSONE, TIPI

MOVIMENTI = ["Data", "Conto", "Tipo", "Categoria", "Descrizione", "Importo",
             "Genere", "Persona", "MCC", "Quando", "ID"]
NASCOSTE = "GHIJK"  # servono al programma, non a chi legge
INVESTIMENTI = ["Data", "Nome", "ISIN", "Quote", "Importo", "Commissione",
                "Origine", "ID"]
# Per le banche sconosciute: quali colonne ha scelto l'utente
BANCHE = ["Colonne del file", "Conto", "data", "descrizione", "importo",
          "entrate", "uscite"]
MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio",
        "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]
EURO, GIORNO = '#,##0.00 "€"', "dd/mm/yyyy"
TITOLO = Font(bold=True, color="FFFFFF")
SFONDO = PatternFill("solid", fgColor="1F4E78")
GIALLO = PatternFill("solid", fgColor="FFF2CC")


# ---------- Lettura ----------

def leggi_excel(contenuto):
    """Restituisce movimenti, investimenti, regole e banche salvati."""
    libro = load_workbook(io.BytesIO(contenuto), data_only=True)
    if not {"Movimenti", "Investimenti", "Regole", "Banche"} <= set(libro.sheetnames):
        raise ValueError("Questo Excel non e' stato creato da Blitz.")

    def tabella(nome, colonne):
        righe = list(libro[nome].iter_rows(values_only=True))
        if not righe or list(righe[0][:len(colonne)]) != colonne:
            raise ValueError(f"Il foglio {nome} ha colonne diverse da quelle attese.")
        dati = [r[:len(colonne)] for r in righe[1:] if r[len(colonne) - 1]]
        return pd.DataFrame(dati, columns=colonne)

    mov = tabella("Movimenti", MOVIMENTI)
    mov[["Persona", "MCC", "Descrizione"]] = mov[["Persona", "MCC", "Descrizione"]].fillna("")
    mov["Categoria"] = mov["Categoria"].fillna(DA_CONTROLLARE)
    for colonna in ("Data", "Quando"):
        mov[colonna] = pd.to_datetime(mov[colonna])
    regole = [(r[0], r[1]) for r in libro["Regole"].iter_rows(min_row=2, values_only=True)
              if r[0] and r[1]]
    banche = {}
    for firma, *scelte in libro["Banche"].iter_rows(min_row=2, max_col=len(BANCHE),
                                                    values_only=True):
        if firma:
            banche[firma] = {k: v for k, v in zip(["conto"] + BANCHE[2:], scelte) if v}
    return mov, tabella("Investimenti", INVESTIMENTI), regole, banche


# ---------- Scrittura ----------

def scrivi_tabella(foglio, dati, larghezze):
    foglio.append(list(dati.columns))
    for numero, riga in enumerate(dati.itertuples(index=False), 2):
        foglio.append([None if pd.isna(v) else
                       v.to_pydatetime() if isinstance(v, pd.Timestamp) else v
                       for v in riga])
        # Sicurezza: un testo che inizia con "=" resta testo. Altrimenti chi ti
        # manda un bonifico con una formula nel nome la farebbe eseguire a Excel.
        for colonna in range(1, len(riga) + 1):
            cella = foglio.cell(numero, colonna)
            if cella.data_type == "f":
                cella.data_type = "s"
    for cella in foglio[1]:
        cella.font, cella.fill = TITOLO, SFONDO
    for lettera, larghezza in larghezze.items():
        foglio.column_dimensions[lettera].width = larghezza
    foglio.freeze_panes = "A2"
    foglio.auto_filter.ref = foglio.dimensions


def formato(foglio, colonna, formato_numero):
    for cella in foglio[colonna][1:]:
        cella.number_format = formato_numero


def tendina(foglio, intervallo, scelte):
    """scelte: riferimento a celle del foglio Liste."""
    regola = DataValidation(type="list", formula1=scelte, allow_blank=True)
    foglio.add_data_validation(regola)
    regola.add(intervallo)


def riepilogo(foglio, anno):
    foglio["A1"], foglio["A1"].font = "Riepilogo Blitz", Font(bold=True, size=14)
    foglio["A2"], foglio["B2"] = "Anno (puoi cambiarlo)", anno
    foglio["B2"].fill = GIALLO
    foglio["A3"] = "Righe da controllare"
    foglio["B3"] = f'=COUNTIF(Movimenti!$D:$D,"{DA_CONTROLLARE}")'

    # Colonne intere ($F:$F): il foglio non smette di contare dopo N righe
    def somma(tipo, inizio, fine, extra=""):
        return (f'SUMIFS(Movimenti!$F:$F,Movimenti!$C:$C,"{tipo}",'
                f'Movimenti!$A:$A,">="&{inizio},Movimenti!$A:$A,"<"&{fine}{extra})')

    foglio.append([])
    foglio.append(["Mese", "Entrate", "Spese", "Investito", "Resta"])
    for n, mese in enumerate(MESI, 1):
        r = foglio.max_row + 1
        da, a = f"DATE($B$2,{n},1)", f"DATE($B$2,{n + 1},1)"
        foglio.append([mese, "=" + somma("Entrata", da, a), "=-" + somma("Spesa", da, a),
                       "=-" + somma("Investimento", da, a), f"=B{r}-C{r}-D{r}"])
    foglio.append(["Totale"] + [f"=SUM({c}6:{c}17)" for c in "BCDE"])
    foglio.append([])
    foglio.append(["Categoria", "Spese"])
    da, a = "DATE($B$2,1,1)", "DATE($B$2+1,1,1)"
    for categoria in CATEGORIE:
        r = foglio.max_row + 1
        foglio.append([categoria, "=-" + somma("Spesa", da, a,
                                               f",Movimenti!$D:$D,$A{r}")])
    for riga in (5, 20):
        for cella in foglio[riga]:
            if cella.value:
                cella.font, cella.fill = TITOLO, SFONDO
    for cella in foglio[18]:
        cella.font = Font(bold=True)
    for riga in foglio.iter_rows(min_row=6, min_col=2, max_col=5):
        for cella in riga:
            cella.number_format = EURO
    foglio.column_dimensions["A"].width = 26
    for lettera in "BCDE":
        foglio.column_dimensions[lettera].width = 15

    grafico = BarChart()
    grafico.title, grafico.legend = "Spese per mese", None
    grafico.add_data(Reference(foglio, min_col=3, min_row=6, max_row=17))
    grafico.set_categories(Reference(foglio, min_col=1, min_row=6, max_row=17))
    grafico.x_axis.delete = grafico.y_axis.delete = False
    grafico.width, grafico.height = 20, 9
    foglio.add_chart(grafico, "G5")


def crea_excel(mov, investimenti, regole, banche):
    """Restituisce il contenuto del file, pronto da scaricare."""
    libro = Workbook()
    anno = date.today().year if mov.empty else int(mov["Data"].max().year)
    riepilogo(libro.active, anno)
    libro.active.title = "Riepilogo"

    foglio = libro.create_sheet("Movimenti")
    scrivi_tabella(foglio, mov[MOVIMENTI], {"A": 12, "B": 16, "C": 15, "D": 24,
                                            "E": 45, "F": 13})
    formato(foglio, "A", GIORNO)
    formato(foglio, "F", EURO)
    formato(foglio, "J", "yyyy-mm-dd hh:mm:ss")
    for lettera in NASCOSTE:
        foglio.column_dimensions[lettera].hidden = True
    ultima = max(2, foglio.max_row)
    tendina(foglio, f"C2:C{ultima}", f"Liste!$A$1:$A${len(TIPI)}")
    tendina(foglio, f"D2:D{ultima}", f"Liste!$B$1:$B${len(CATEGORIE)}")
    for cella in foglio["D"][1:]:
        if cella.value == DA_CONTROLLARE:
            cella.fill = GIALLO

    foglio = libro.create_sheet("Investimenti")
    scrivi_tabella(foglio, investimenti[INVESTIMENTI].sort_values("Data"),
                   {"A": 12, "B": 32, "C": 16, "D": 12, "E": 12, "F": 14, "G": 12})
    formato(foglio, "A", GIORNO)
    formato(foglio, "E", EURO)
    formato(foglio, "F", EURO)
    foglio.column_dimensions["H"].hidden = True

    foglio = libro.create_sheet("Regole")
    scrivi_tabella(foglio, pd.DataFrame(regole, columns=["Nome", "Regola"]),
                   {"A": 32, "B": 26})
    tendina(foglio, "B2:B200", f"Liste!$C$1:$C${len(REGOLE_PERSONE)}")

    foglio = libro.create_sheet("Banche")
    righe = [[firma, s["conto"]] + [s.get(k) for k in BANCHE[2:]]
             for firma, s in banche.items()]
    scrivi_tabella(foglio, pd.DataFrame(righe, columns=BANCHE), {"A": 50, "B": 20})

    foglio = libro.create_sheet("Liste")
    for colonna, valori in enumerate((TIPI, CATEGORIE, REGOLE_PERSONE), 1):
        for n, valore in enumerate(valori, 1):
            foglio.cell(n, colonna, valore)
    foglio.sheet_state = "hidden"

    uscita = io.BytesIO()
    libro.save(uscita)
    return uscita.getvalue()
