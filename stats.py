"""I numeri delle schermate Mese e Anno. Qui non c'e' grafica: solo calcoli."""
import pandas as pd

COLUMNS = {"Spesa": "Spese", "Entrata": "Entrate", "Investimento": "Investito"}


def months_of(mov):
    """Il mese di ogni movimento, per esempio 2026-12."""
    return mov["Data"].dt.to_period("M")


def totals_by_month(mov):
    """Una riga per ogni mese, dal primo all'ultimo. I mesi vuoti valgono 0."""
    months = months_of(mov)
    table = mov.groupby([months, "Tipo"])["Importo"].sum().unstack(fill_value=0)
    table = table.reindex(columns=list(COLUMNS), fill_value=0).rename(columns=COLUMNS)
    # Spese e investimenti hanno il segno meno: lo giriamo per leggerli meglio
    table[["Spese", "Investito"]] *= -1
    table["Resta"] = table["Entrate"] - table["Spese"] - table["Investito"]
    all_months = pd.period_range(months.min(), months.max(), freq="M")
    # + 0.0 trasforma "-0.0" in "0.0"
    return table.reindex(all_months, fill_value=0).round(2) + 0.0


def expenses_by_category(mov, limit):
    """Le categorie piu' costose. Quelle oltre il limite diventano una riga sola."""
    expenses = mov[mov["Tipo"] == "Spesa"]
    totals = (-expenses.groupby("Categoria")["Importo"].sum()).round(2)
    return group_small(totals[totals != 0], limit, "Altre {} categorie")


def group_small(totals, limit, label="Altri {}"):
    """Dal piu' grande al piu' piccolo; quelli oltre il limite in una riga sola."""
    totals = totals.groupby(level=0).sum().sort_values(ascending=False)
    if len(totals) > limit:
        rest = totals.iloc[limit - 1:]
        totals = totals.iloc[:limit - 1].copy()
        totals[label.format(len(rest))] = round(rest.sum(), 2)
    return totals


def year_summary(mov, year):
    """Media al mese, mese piu' caro e confronto con l'anno prima."""
    table = totals_by_month(mov)
    with_data = set(months_of(mov))
    months = [m for m in table.index if m.year == year and m in with_data]
    expenses = table.loc[months, "Spese"]
    # Confronto onesto: solo i mesi che hanno movimenti in tutti e due gli anni
    common = [m for m in months if m - 12 in with_data]
    before = table.loc[[m - 12 for m in common], "Spese"].sum()
    return {
        "average": expenses.mean(),  # diviso per i mesi con movimenti, non per 12
        "months": len(months),
        "top_month": expenses.idxmax(),
        "top_value": expenses.max(),
        "common": len(common),
        "difference": table.loc[common, "Spese"].sum() - before if common else None,
    }


# ---------- Investimenti ----------

def follow_trades(investments):
    """Ripercorre acquisti e vendite in ordine di data.

    Usa il costo medio: se vendi meta' delle quote, esce meta' di quanto le hai
    pagate. Le commissioni restano a parte. Restituisce (storia, guadagno_vendite,
    storia_completa); la storia dice, dopo ogni operazione, quote e costo del titolo.
    """
    steps, owned, profit, complete = [], {}, 0.0, True
    ordered = investments.assign(sale=investments["Importo"] < 0,
                                 Data=pd.to_datetime(investments["Data"]))
    # Nello stesso giorno contiamo prima gli acquisti
    for row in ordered.sort_values(["Data", "sale"]).itertuples():
        shares, cost = owned.get(row.ISIN, (0.0, 0.0))
        amount = abs(row.Quote)
        if not row.sale:
            shares, cost = shares + amount, cost + row.Importo
        elif amount > shares + 1e-6:
            # Hai venduto quote comprate prima dei CSV caricati: costo sconosciuto
            complete = False
            shares, cost = 0.0, 0.0
        else:
            sold_cost = cost * amount / shares
            profit += -row.Importo - sold_cost
            shares, cost = shares - amount, cost - sold_cost
        if shares < 1e-6:
            shares, cost = 0.0, 0.0
        owned[row.ISIN] = (shares, cost)
        steps.append([row.Data, row.ISIN, row.Nome, shares, cost])
    steps = pd.DataFrame(steps, columns=["Data", "ISIN", "Nome", "Quote", "Costo"])
    return steps, round(profit, 2) + 0.0, complete


def holdings(investments):
    """Quello che possiedi adesso, titolo per titolo, e il risultato delle vendite."""
    steps, profit, complete = follow_trades(investments)
    table = steps.drop_duplicates("ISIN", keep="last")
    table = table[table["Quote"] > 0]
    table = table.assign(Costo=table["Costo"].round(2), **{
        "Prezzo medio": table["Costo"] / table["Quote"]})
    table = table[["Nome", "ISIN", "Quote", "Prezzo medio", "Costo"]]
    return table.sort_values("Costo", ascending=False), profit, complete


def invested_over_time(investments, today):
    """Il costo di quello che possedevi, giorno per giorno. Se vendi, scende."""
    steps = follow_trades(investments)[0]
    days = pd.date_range(steps["Data"].min().normalize(), max(steps["Data"].max(), today))
    # Una colonna per titolo: il costo resta uguale fino all'operazione dopo
    costs = steps.pivot_table(index="Data", columns="ISIN", values="Costo", aggfunc="last")
    return costs.reindex(days).ffill().fillna(0.0).sum(axis=1).round(2).to_frame("Investito")


def purchases_by_month(investments, months=12):
    """Quanto hai comprato ogni mese (vendite escluse), negli ultimi mesi."""
    buys = investments[investments["Importo"] > 0]
    if buys.empty:
        return pd.DataFrame(columns=["Acquisti"])
    by_month = buys.groupby(pd.to_datetime(buys["Data"]).dt.to_period("M"))["Importo"].sum()
    all_months = pd.period_range(by_month.index.min(), by_month.index.max(), freq="M")
    return by_month.reindex(all_months, fill_value=0.0).tail(months).to_frame("Acquisti")
