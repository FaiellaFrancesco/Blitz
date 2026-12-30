"""Prove sui calcoli di Mese e Anno. Avvio: python3 -m pytest test_stats.py"""
import pandas as pd

from finance import regole as reg
from finance import stats
from ui.screens import reopen_transfers


def movements(rows):
    mov = pd.DataFrame(rows, columns=["Data", "Tipo", "Categoria", "Importo"])
    return mov.assign(Data=pd.to_datetime(mov["Data"]))


MOV = movements([
    ("2025-11-05", "Spesa", "Svago", -100), ("2026-02-05", "Spesa", "Svago", -40),
    ("2026-11-05", "Spesa", "Svago", -60), ("2026-11-06", "Spesa", "Bonifici a persone", 10),
    ("2026-11-07", "Entrata", "Famiglia", 200), ("2026-11-08", "Investimento", "ETF e azioni", -50),
])


def test_month_totals_and_empty_months():
    table = stats.totals_by_month(MOV)
    assert len(table) == 13  # da novembre 2025 a novembre 2026
    assert table.loc["2026-05"].tolist() == [0, 0, 0, 0]
    assert table.loc["2026-11"].tolist() == [50, 200, 50, 100]


def test_year_summary_uses_only_months_with_data():
    summary = stats.year_summary(MOV, 2026)
    assert summary["average"] == 45 and summary["months"] == 2
    assert str(summary["top_month"]) == "2026-11"
    assert summary["common"] == 1 and summary["difference"] == -50


def test_first_year_has_no_comparison():
    assert stats.year_summary(MOV, 2025)["difference"] is None


def test_small_categories_are_grouped():
    mov = movements([("2026-01-01", "Spesa", c, -v) for c, v in
                     [("A", 50), ("B", 30), ("C", 5), ("D", 2)]])
    totals = stats.expenses_by_category(mov, limit=3)
    assert totals.to_dict() == {"A": 50, "B": 30, "Altre 2 categorie": 7}


def test_new_rule_rereads_transfers_but_not_manual_choices():
    mov = movements([("2026-01-01", "Spesa", "Bonifici a persone", -20),
                     ("2026-01-02", "Spesa", "Svago", -10)])
    mov = mov.assign(Genere="bonifico", Persona="mario rossi")
    result = reopen_transfers(mov, [], [("Mario Rossi", "Mio conto")])
    assert result["Categoria"].tolist() == [reg.DA_CONTROLLARE, "Svago"]


def trades(rows):
    return pd.DataFrame(rows, columns=["Data", "Nome", "ISIN", "Quote", "Importo", "Origine"])


def test_holdings_use_average_cost():
    # 2 quote a 10 e 2 a 20: costo medio 15. Ne vendo una a 18: guadagno 3
    owned, profit, complete = stats.holdings(trades([
        ("2026-03-01", "ETF", "A", -1, -18, "Vendita"),
        ("2026-01-01", "ETF", "A", 2, 20, "PAC"), ("2026-02-01", "ETF", "A", 2, 40, "PAC")]))
    assert owned[["Quote", "Prezzo medio", "Costo"]].values.tolist() == [[3, 15, 45]]
    assert profit == 3 and complete


def test_sold_out_title_disappears():
    owned, profit, _ = stats.holdings(trades([
        ("2026-01-01", "X", "B", 1, 9, "A mano"), ("2026-01-02", "X", "B", -1, -8.43, "Vendita")]))
    assert owned.empty and profit == -0.57


def test_sale_without_purchase_is_not_invented():
    _, profit, complete = stats.holdings(trades([("2026-01-01", "X", "B", -1, -8, "Vendita")]))
    assert profit == 0 and not complete



def test_invested_over_time_goes_down_when_you_sell():
    table = stats.invested_over_time(trades([
        ("2026-01-01", "ETF", "A", 2, 20, "PAC"), ("2026-01-03", "X", "B", 1, 5, "PAC"),
        ("2026-01-04", "ETF", "A", -1, -15, "Vendita")]), pd.Timestamp("2026-01-05"))
    assert table["Investito"].tolist() == [20, 20, 25, 15, 15]


def test_purchases_by_month_ignore_sales_and_show_empty_months():
    table = stats.purchases_by_month(trades([
        ("2026-01-01", "X", "B", 1, 10, "PAC"), ("2026-03-01", "X", "B", 1, 5, "PAC"),
        ("2026-03-02", "X", "B", -1, -7, "Vendita")]))
    assert table["Acquisti"].tolist() == [10, 0, 5]
