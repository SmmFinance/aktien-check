#!/usr/bin/env python3
"""
Analyse-Tool für Aktien und ETFs (Version 0.1)

Aufruf:
    python analyse.py SAP.DE                 # Aktie per Ticker
    python analyse.py "Rheinmetall"          # Suche per Name
    python analyse.py EXS3.DE                # ETF
    python analyse.py SAP.DE --frei 800      # mit verfügbarem Geld für die Positionsgröße
    python analyse.py SAP.DE --news 1        # Claudes Nachrichten-Einschätzung (-2 … +2) einrechnen
    python analyse.py hamster                # ETF-Hamster: was ist gerade dran?

Note       = Kennzahlen der Firma / des ETFs (0-100) -> Kaufkandidat / Beobachten / Finger weg
Markt-Ampel = Zinsen, Volatilität, Markttrend, Öl, Länder-/Sektorrisiken und optional
              Claudes Nachrichten-Einschätzung -> grün / gelb / rot, entscheidet über das Timing

Datenquelle: Yahoo Finance über yfinance (kostenlos, teils lückenhaft).
Keine Anlageberatung. Das Tool rechnet nur Regeln aus, es kennt die Zukunft nicht.
"""
import argparse
import datetime as dt
import math
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
import logging

logging.getLogger("yfinance").setLevel(logging.CRITICAL)

import numpy as np
import pandas as pd
import yfinance as yf

# ----------------------------------------------------------------------------
# Einstellungen (hier kannst du die Regeln anpassen)
# ----------------------------------------------------------------------------
AMPEL_GRUEN = 60               # Markt-Ampel ab hier grün
AMPEL_GELB = 40                # darunter rot
MIN_POSITION_EUR = 500         # kleinste sinnvolle Einzelposition
SCHWELLE_KAUF = 65             # ab dieser Gesamtnote: Kaufkandidat
SCHWELLE_BEOBACHTEN = 50       # darunter: eher Finger weg

HAMSTER = {
    "MDAX": {"monate": range(1, 8), "etf": "iShares MDAX UCITS ETF (DE)", "isin": "DE0005933923", "ticker": "EXS3.DE"},
    "GOLD": {"monate": range(8, 10), "etf": "Xetra-Gold (physisch hinterlegt)", "isin": "DE000A0S9GB0", "ticker": "4GLD.DE",
             "alt": ("Xtrackers II EUR Overnight Rate Swap 1C (Geldmarkt)", "LU0290358497", "XEON.DE")},
    "DAX": {"monate": range(10, 13), "etf": "iShares Core DAX UCITS ETF (DE)", "isin": "DE0005933931", "ticker": "EXS1.DE"},
}

REPORT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "berichte")


# ----------------------------------------------------------------------------
# Hilfsfunktionen
# ----------------------------------------------------------------------------
def info_mit_retry(t, versuche=4):
    """Yahoo blockt manchmal kurz (Fehler 401/429). Dann einfach nochmal probieren."""
    for i in range(versuche):
        try:
            info = t.info or {}
            voll = info.get("quoteType") == "ETF" or info.get("returnOnEquity") is not None or info.get("trailingPE") is not None
            if info.get("quoteType") and (voll or i == versuche - 1):
                return info
        except Exception:
            pass
        time.sleep(2 + 2 * i)
    return {}


def kurse(ticker, periode="5y"):
    for i in range(3):
        try:
            h = yf.Ticker(ticker).history(period=periode, auto_adjust=True)
            if len(h):
                return h["Close"].dropna()
        except Exception:
            pass
        time.sleep(2)
    return pd.Series(dtype=float)


def skala(wert, schlecht, gut):
    """Wert linear auf 0..100 abbilden. schlecht -> 0, gut -> 100 (funktioniert in beide Richtungen)."""
    if wert is None or (isinstance(wert, float) and math.isnan(wert)):
        return None
    x = (wert - schlecht) / (gut - schlecht)
    return float(max(0.0, min(1.0, x)) * 100)


def mittel(werte):
    w = [v for v in werte if v is not None]
    return sum(w) / len(w) if w else None


def fmt(x, art="zahl", nk=1):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    if art == "pct":
        return f"{x * 100:.{nk}f} %".replace(".", ",")
    if art == "eur":
        return f"{x:,.0f} €".replace(",", ".")
    return f"{x:,.{nk}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def balken(score):
    if score is None:
        return "keine Daten"
    n = int(round(score / 10))
    return "█" * n + "░" * (10 - n) + f" {score:.0f}/100"


def ticker_finden(eingabe):
    eingabe = eingabe.strip()
    if "." in eingabe or eingabe.isupper() or eingabe.startswith("^"):
        return eingabe
    try:
        q = yf.Search(eingabe, max_results=8).quotes
        # deutsche Börsenplätze bevorzugen, weil du über einen deutschen Broker kaufst
        for pref in ("GER", "FRA"):
            for x in q:
                if x.get("exchange") == pref and x.get("quoteType") in ("EQUITY", "ETF"):
                    return x["symbol"]
        if q:
            return q[0]["symbol"]
    except Exception:
        pass
    return eingabe


def preis_kennzahlen(c):
    """Trend- und Risiko-Kennzahlen aus der Kurshistorie."""
    if len(c) < 60:
        return {}
    r = c.pct_change().dropna()
    d = {
        "kurs": float(c.iloc[-1]),
        "rend_1j": float(c.iloc[-1] / c.iloc[-min(len(c), 252)] - 1),
        "rend_3j_pa": float((c.iloc[-1] / c.iloc[-min(len(c), 756)]) ** (252 / min(len(c), 756)) - 1),
        "vola": float(r[-252:].std() * np.sqrt(252)),
        "abstand_200t": float(c.iloc[-1] / c[-200:].mean() - 1) if len(c) >= 200 else None,
        "linie_200": float(c[-200:].mean()) if len(c) >= 200 else None,
        "vom_hoch": float(c.iloc[-1] / c[-252:].max() - 1),
        "max_dd_3j": float((c[-756:] / c[-756:].cummax() - 1).min()),
    }
    if len(c) >= 260:
        ma = c.rolling(200).mean()
        ueber = (c > ma)[ma.notna()]
        wechsel = ueber.ne(ueber.shift()).iloc[1:]
        d["ueber_200"] = bool(ueber.iloc[-1])
        anders = ueber.ne(ueber.iloc[-1]).to_numpy().nonzero()[0]
        d["signal_seit"] = ueber.index[anders[-1] + 1] if len(anders) else None
        d["kreuzungen_1j"] = int(wechsel[-252:].sum())
    return d


def signal_200(p):
    """200-Tage-Regel: Schlusskurs über der Linie = investieren, darunter = draußen bleiben."""
    if p.get("ueber_200") is None:
        return None
    seit = p.get("signal_seit")
    seit_txt = f" seit {pd.Timestamp(seit).strftime('%d.%m.%Y')}" if seit is not None else ""
    linie = fmt(p["linie_200"], nk=2)
    if p["ueber_200"]:
        text = f"KAUFSIGNAL{seit_txt}: Der Kurs liegt {fmt(p['abstand_200t'], 'pct')} über der 200-Tage-Linie ({linie})."
    else:
        text = (f"KEIN KAUF{seit_txt}: Der Kurs liegt {fmt(abs(p['abstand_200t']), 'pct')} unter der 200-Tage-Linie ({linie}). "
                f"Erst kaufen, wenn ein Schlusskurs wieder über {linie} liegt. Wer die Aktie schon hat, bekommt hier ein Verkaufssignal.")
    hin = None
    if p.get("kreuzungen_1j", 0) >= 4:
        hin = (f"Der Kurs ist im letzten Jahr {p['kreuzungen_1j']}-mal über oder unter die Linie gekreuzt. "
               "Bei so einem Hin und Her besser nur einmal pro Woche (Freitagsschluss) prüfen, sonst gibt es viele Fehlsignale.")
    return dict(ueber=p["ueber_200"], text=text, hinweis=hin, linie=p["linie_200"])


# ----------------------------------------------------------------------------
# Teil 1: Kennzahlen (ergeben die Note)
# ----------------------------------------------------------------------------
def kennzahlen_aktie(info, p):
    """Jede Kennzahl bekommt 0..100 Punkte. Schwellen sind grobe Faustregeln."""
    de = info.get("debtToEquity")
    de = de / 100 if de is not None else None  # Yahoo liefert Prozent
    upside = None
    if info.get("targetMeanPrice") and info.get("currentPrice"):
        upside = info["targetMeanPrice"] / info["currentPrice"] - 1
    fcf_rendite = None
    if info.get("freeCashflow") and info.get("marketCap"):
        fcf_rendite = info["freeCashflow"] / info["marketCap"]

    gruppen = {
        "Bewertung": (0.25, [
            ("KGV (erwartet)", info.get("forwardPE"), "zahl", (None if info.get("forwardPE") is None else skala(info.get("forwardPE"), 40, 10) if info.get("forwardPE") > 0 else 0)),
            ("PEG-Ratio", info.get("trailingPegRatio"), "zahl", skala(info.get("trailingPegRatio"), 3, 1) if (info.get("trailingPegRatio") or 0) > 0 else None),
            ("EV/EBITDA", info.get("enterpriseToEbitda"), "zahl", skala(info.get("enterpriseToEbitda"), 25, 8) if (info.get("enterpriseToEbitda") or 0) > 0 else None),
            ("Free-Cashflow-Rendite", fcf_rendite, "pct", skala(fcf_rendite, 0, 0.07)),
        ]),
        "Profitabilität": (0.15, [
            ("Eigenkapitalrendite", info.get("returnOnEquity"), "pct", skala(info.get("returnOnEquity"), 0, 0.25)),
            ("Operative Marge", info.get("operatingMargins"), "pct", skala(info.get("operatingMargins"), 0, 0.25)),
            ("Nettomarge", info.get("profitMargins"), "pct", skala(info.get("profitMargins"), 0, 0.20)),
        ]),
        "Wachstum": (0.30, [
            ("Umsatzwachstum (J/J)", info.get("revenueGrowth"), "pct", skala(info.get("revenueGrowth"), -0.05, 0.20)),
            ("Gewinnwachstum (J/J)", info.get("earningsGrowth"), "pct", skala(info.get("earningsGrowth"), -0.10, 0.25)),
        ]),
        "Bilanz": (0.05, [
            ("Verschuldung (Schulden/EK)", de, "zahl", skala(de, 2.0, 0.3)),
            ("Liquidität (Current Ratio)", info.get("currentRatio"), "zahl", skala(info.get("currentRatio"), 0.8, 2.0)),
        ]),
        "Kurstrend": (0.20, [
            ("Rendite 12 Monate", p.get("rend_1j"), "pct", skala(p.get("rend_1j"), -0.20, 0.30)),
        ]),
        "Analysten": (0.05, [
            ("Kursziel-Potenzial", upside, "pct", skala(upside, -0.05, 0.25)),
            ("Konsens (1=Kauf, 5=Verkauf)", info.get("recommendationMean"), "zahl", skala(info.get("recommendationMean"), 3.5, 1.5)),
        ]),
    }
    return gruppen


# Klassische ETFs: breit gestreut über die Welt oder einen großen Leitindex. Alles andere (Schwellenländer, Branchen,
# Themen, einzelne Länder, Nebenwerte) gilt als Themen-ETF und wird stärker nach dem Kurstrend beurteilt.
ETF_KLASSISCH = ("MSCI WORLD", "MSCI ACWI", "ALL-WORLD", "ALL WORLD", "ALL COUNTRY", "FTSE DEVELOPED", "MSCI DEVELOPED", "GLOBAL ALL CAP",
                 "S&P 500", "S&P500", "CORE DAX", "DAX UCITS", "DAX (DE)", "EURO STOXX 50", "EUROSTOXX 50", "STOXX EUROPE 600", "STOXX 600",
                 "MSCI EUROPE", "FTSE 100", "MSCI USA", "TOTAL WORLD", "WORLD UCITS")
ETF_THEMA = ("EMERGING", "SCHWELLEN", "SMALL", "MID CAP", "SEMICONDUCTOR", "TECHNOLOGY", "ROBOTIC", "CLEAN", "WATER", "HEALTH", "DEFENCE",
             "DEFENSE", "AI ", "ARTIFICIAL", "CYBER", "CHINA", "INDIA", "JAPAN", "KOREA", "BRAZIL", "NASDAQ", "MDAX", "DIVIDEND", "GOLD MINER",
             "BIOTECH", "ENERGY", "BANKS", "FINANCIAL", "INFORMATION TECH", "SECTOR", "MOMENTUM", "QUALITY", "VALUE")


def etf_art(info, ticker=""):
    """'klassisch' oder 'thema' anhand von Name und Kategorie."""
    text = " ".join(str(info.get(k) or "") for k in ("longName", "shortName", "category")).upper() + " "
    if any(w in text for w in ETF_THEMA):
        return "thema"
    if any(w in text for w in ETF_KLASSISCH) or "LARGE BLEND" in text or "LARGE-CAP BLEND" in text:
        return "klassisch"
    return "thema"


def kennzahlen_etf(info, p, art="klassisch"):
    groesse = info.get("totalAssets")
    if art == "thema":   # Themen-ETF: Kurstrend 55 %, die übrigen 45 % im bisherigen Verhältnis
        return {
            "Kurstrend": (0.55, [
                ("Abstand zum 1-Jahres-Hoch", p.get("vom_hoch"), "pct", skala(p.get("vom_hoch"), -0.25, 0.0)),
                ("Abstand zur 200-Tage-Linie", p.get("abstand_200t"), "pct", skala(p.get("abstand_200t"), -0.10, 0.10)),
            ]),
            "Rendite": (0.20, [
                ("Rendite 12 Monate", p.get("rend_1j"), "pct", skala(p.get("rend_1j"), -0.10, 0.20)),
                ("Rendite p.a. 3 Jahre", p.get("rend_3j_pa"), "pct", skala(p.get("rend_3j_pa"), 0.0, 0.12)),
            ]),
            "Risiko": (0.17, [
                ("Schwankung (Vola p.a.)", p.get("vola"), "pct", skala(p.get("vola"), 0.35, 0.12)),
                ("Max. Verlust 3 Jahre", p.get("max_dd_3j"), "pct", skala(p.get("max_dd_3j"), -0.45, -0.10)),
            ]),
            "Fondsgröße": (0.08, [
                ("Fondsvolumen", groesse, "eur", skala(math.log10(groesse) if groesse else None, 7.7, 9.0)),
            ]),
        }
    gruppen = {
        "Rendite": (0.35, [
            ("Rendite 12 Monate", p.get("rend_1j"), "pct", skala(p.get("rend_1j"), -0.10, 0.20)),
            ("Rendite p.a. 3 Jahre", p.get("rend_3j_pa"), "pct", skala(p.get("rend_3j_pa"), 0.0, 0.12)),
        ]),
        "Risiko": (0.30, [
            ("Schwankung (Vola p.a.)", p.get("vola"), "pct", skala(p.get("vola"), 0.35, 0.12)),
            ("Max. Verlust 3 Jahre", p.get("max_dd_3j"), "pct", skala(p.get("max_dd_3j"), -0.45, -0.10)),
        ]),
        "Kurstrend": (0.20, [
            ("Abstand zum 1-Jahres-Hoch", p.get("vom_hoch"), "pct", skala(p.get("vom_hoch"), -0.25, 0.0)),
        ]),
        "Fondsgröße": (0.15, [
            ("Fondsvolumen", groesse, "eur", skala(math.log10(groesse) if groesse else None, 7.7, 9.0)),  # 50 Mio … 1 Mrd
        ]),
    }
    return gruppen


def _gross(x, waehrung=""):
    """Große Beträge lesbar: 219 Mrd. EUR."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    w = f" {waehrung}" if waehrung else ""
    a = abs(x)
    if a >= 1e12:
        return fmt(x / 1e12, nk=2) + " Bio." + w
    if a >= 1e9:
        return fmt(x / 1e9, nk=1) + " Mrd." + w
    if a >= 1e6:
        return fmt(x / 1e6, nk=0) + " Mio." + w
    return fmt(x, nk=0) + w


EMPFEHLUNG = {"strong_buy": "Stark kaufen", "buy": "Kaufen", "hold": "Halten", "underperform": "Untergewichten", "sell": "Verkaufen",
              "strong_sell": "Stark verkaufen", "none": "–"}


def steckbrief(info, p, ist_etf, ist_index=False):
    """Die wichtigsten Rohwerte auf einen Blick, nach Bereichen. Liefert [(Bereich, [(Kennzahl, Wert, Erklärung)])]."""
    w = info.get("currency", "")
    fw = info.get("financialCurrency") or w
    p = p or {}

    def datum_(ts):
        try:
            return dt.datetime.fromtimestamp(int(ts), dt.timezone.utc).strftime("%d.%m.%Y") if ts else "–"
        except Exception:
            return "–"

    def pct_roh(x, nk=1):   # Yahoo liefert manche Werte schon in Prozent
        return "–" if x is None else fmt(x / 100, "pct", nk)

    if ist_index:
        return [
            ("Index", [("Name", info.get("longName") or info.get("shortName") or "–", ""), ("Währung", w or "–", ""),
                       ("Hinweis", "Index direkt nicht kaufbar", "dafür gibt es ETFs, z. B. über die Suche „<Name> ETF“")]),
            ("Wertentwicklung", [("Rendite 12 Monate", fmt(p.get("rend_1j"), "pct"), ""),
                                 ("Rendite p.a. 3 Jahre", fmt(p.get("rend_3j_pa"), "pct"), ""),
                                 ("Abstand zum 1-Jahres-Hoch", fmt(p.get("vom_hoch"), "pct"), ""),
                                 ("Abstand zur 200-Tage-Linie", fmt(p.get("abstand_200t"), "pct"), f'Linie bei {fmt(p.get("linie_200"), nk=2)}')]),
            ("Risiko", [("Schwankung p.a.", fmt(p.get("vola"), "pct"), "wie stark der Kurs normal hin und her geht"),
                        ("Größter Verlust (3 J.)", fmt(p.get("max_dd_3j"), "pct"), "vom Hoch bis zum Tief")]),
        ]
    if ist_etf:
        return [
            ("Fonds", [("Laufende Kosten (TER)", pct_roh(info.get("netExpenseRatio") or info.get("annualReportExpenseRatio"), 2), "pro Jahr, steckt im Kurs"),
                       ("Fondsvolumen", _gross(info.get("totalAssets"), w), "größer heißt meist günstiger und sicherer"),
                       ("Anbieter", info.get("fundFamily") or "–", ""),
                       ("Aufgelegt", datum_(info.get("fundInceptionDate")), ""),
                       ("Ausschüttung (Rendite)", pct_roh(info.get("dividendYield") if info.get("dividendYield") is not None else
                                                          (info.get("yield") * 100 if info.get("yield") is not None else None), 2),
                        "0 % heißt meist thesaurierend")]),
            ("Wertentwicklung", [("Rendite 12 Monate", fmt(p.get("rend_1j"), "pct"), ""),
                                 ("Rendite p.a. 3 Jahre", fmt(p.get("rend_3j_pa"), "pct"), ""),
                                 ("Abstand zum 1-Jahres-Hoch", fmt(p.get("vom_hoch"), "pct"), ""),
                                 ("Abstand zur 200-Tage-Linie", fmt(p.get("abstand_200t"), "pct"), f'Linie bei {fmt(p.get("linie_200"), nk=2)} {w}')]),
            ("Risiko", [("Schwankung p.a.", fmt(p.get("vola"), "pct"), "wie stark der Kurs normal hin und her geht"),
                        ("Größter Verlust (3 J.)", fmt(p.get("max_dd_3j"), "pct"), "vom Hoch bis zum Tief")]),
        ]

    eps_t, eps_f = info.get("trailingEps"), info.get("forwardEps")
    eps_wachstum = eps_f / eps_t - 1 if eps_t and eps_f and eps_t > 0 else None
    schulden, cash = info.get("totalDebt"), info.get("totalCash")
    netto = schulden - cash if schulden is not None and cash is not None else None
    de = info.get("debtToEquity")
    kurs = info.get("currentPrice") or p.get("kurs")
    ziel = info.get("targetMeanPrice")
    return [
        ("Bewertung", [("KGV (aktuell)", fmt(info.get("trailingPE")), "Kurs geteilt durch Gewinn der letzten 12 Monate"),
                       ("KGV (erwartet)", fmt(info.get("forwardPE")), "mit dem erwarteten Gewinn, unter 15 gilt als günstig"),
                       ("KUV", fmt(info.get("priceToSalesTrailing12Months")), "Kurs geteilt durch Umsatz"),
                       ("KBV", fmt(info.get("priceToBook")), "Kurs geteilt durch Buchwert"),
                       ("PEG-Ratio", fmt(info.get("trailingPegRatio"), nk=2), "KGV im Verhältnis zum Wachstum, unter 1 gilt als günstig"),
                       ("Börsenwert", _gross(info.get("marketCap"), w), "")]),
        ("Wachstum", [("Umsatzwachstum (J/J)", fmt(info.get("revenueGrowth"), "pct"), "letztes Quartal gegen Vorjahr"),
                      ("Gewinnwachstum (J/J)", fmt(info.get("earningsGrowth"), "pct"), "letztes Quartal gegen Vorjahr"),
                      ("Gewinn je Aktie", f'{fmt(eps_t, nk=2)} → {fmt(eps_f, nk=2)} {fw}'.strip(), "letzte 12 Monate → erwartet"),
                      ("Erwartetes Gewinnplus", fmt(eps_wachstum, "pct"), "laut Analystenschätzung"),
                      ("Umsatz (12 Monate)", _gross(info.get("totalRevenue"), fw), "")]),
        ("Margen", [("Bruttomarge", fmt(info.get("grossMargins"), "pct"), "vom Umsatz nach Herstellkosten"),
                    ("Operative Marge", fmt(info.get("operatingMargins"), "pct"), "vom Umsatz nach allen Betriebskosten"),
                    ("Nettomarge", fmt(info.get("profitMargins"), "pct"), "vom Umsatz bleibt als Gewinn"),
                    ("Eigenkapitalrendite", fmt(info.get("returnOnEquity"), "pct"), "Gewinn im Verhältnis zum Eigenkapital")]),
        ("Verschuldung", [("Schulden / Eigenkapital", fmt(de / 100 if de is not None else None, nk=2), "unter 1 gilt als solide"),
                          ("Schulden", _gross(schulden, fw), ""), ("Bargeld", _gross(cash, fw), ""),
                          ("Nettoverschuldung", _gross(netto, fw), "Schulden minus Bargeld, negativ heißt mehr Geld als Schulden"),
                          ("Liquidität (Current Ratio)", fmt(info.get("currentRatio"), nk=2), "über 1,5 gilt als bequem")]),
        ("Dividende", [("Dividendenrendite", pct_roh(info.get("dividendYield"), 2), "Dividende geteilt durch Kurs"),
                       ("Dividende je Aktie", f'{fmt(info.get("dividendRate"), nk=2)} {w}' if info.get("dividendRate") else "–", "pro Jahr"),
                       ("Ausschüttungsquote", fmt(info.get("payoutRatio"), "pct", 0), "Anteil des Gewinns, der ausgezahlt wird"),
                       ("Letzter Ex-Tag", datum_(info.get("exDividendDate")), "")]),
        ("Analysten", [("Empfehlung", EMPFEHLUNG.get(info.get("recommendationKey") or "none", info.get("recommendationKey") or "–")
                        + (f' ({fmt(info.get("recommendationMean"), nk=1)})' if info.get("recommendationMean") else ""), "Skala 1 = Kaufen bis 5 = Verkaufen"),
                       ("Anzahl Analysten", fmt(info.get("numberOfAnalystOpinions"), nk=0), ""),
                       ("Kursziel Mittel", f'{fmt(ziel, nk=2)} {w}' if ziel else "–",
                        f'{fmt(ziel / kurs - 1, "pct")} zum aktuellen Kurs' if ziel and kurs else ""),
                       ("Kursziel Spanne", f'{fmt(info.get("targetLowPrice"), nk=2)} bis {fmt(info.get("targetHighPrice"), nk=2)} {w}'
                        if info.get("targetLowPrice") else "–", "niedrigstes bis höchstes Ziel")]),
        ("Kurs und Risiko", [("52-Wochen-Spanne", f'{fmt(info.get("fiftyTwoWeekLow"), nk=2)} bis {fmt(info.get("fiftyTwoWeekHigh"), nk=2)} {w}'
                              if info.get("fiftyTwoWeekLow") else "–", ""),
                             ("Abstand zur 200-Tage-Linie", fmt(p.get("abstand_200t"), "pct"), f'Linie bei {fmt(p.get("linie_200"), nk=2)} {w}'),
                             ("Schwankung p.a.", fmt(p.get("vola"), "pct"), ""),
                             ("Beta", fmt(info.get("beta"), nk=2), "1 = schwankt wie der Markt, darüber stärker")]),
    ]


def urteil_bestimmen(gesamt, abdeckung, sig):
    """Urteil und Erklärung aus Note, Datenabdeckung und 200-Tage-Signal."""
    if abdeckung < 0.5:
        return ("ZU WENIG DATEN", "Yahoo hat nur einen Teil der Kennzahlen geliefert. Bitte später nochmal laufen lassen, "
                                  "die Note wäre sonst nicht aussagekräftig.")
    if gesamt >= SCHWELLE_KAUF:
        if sig and not sig["ueber"]:
            return ("WARTEN AUF TREND", "Die Zahlen sind stark, aber der Kurs liegt unter der 200-Tage-Linie. "
                                        "Nach der Regel wird erst gekauft, wenn er wieder darüber schließt.")
        return "KAUFKANDIDAT", "Die Zahlen sind überwiegend stark."
    if gesamt >= SCHWELLE_BEOBACHTEN:
        return "BEOBACHTEN", "Gemischte Zahlen. Auf die Watchlist setzen und auf bessere Zahlen oder einen günstigeren Kurs warten."
    return "FINGER WEG", "Zu viele Schwächen bei den Zahlen."


def note_mit_gewichten(teil, gewichte):
    """Note aus den Gruppen-Punkten mit eigenen Gewichten (werden auf 100 % umgerechnet).
    Gruppen ohne Daten zählen nicht mit, wie bei der Standard-Note."""
    summe, gew = 0.0, 0.0
    for g, s_ in teil.items():
        w = float(gewichte.get(g, 0) or 0)
        if s_ is not None and w > 0:
            summe += w * s_
            gew += w
    return summe / gew if gew else None


GEWICHTE_DATEI = os.path.join(REPORT_DIR, "gewichte.json")


def gewichte_laden():
    import json
    try:
        with open(GEWICHTE_DATEI, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def gewichte_speichern(ticker, gewichte):
    """Eigene Gewichte für einen Wert speichern (None = zurück auf Standard)."""
    import json
    alle = gewichte_laden()
    if gewichte is None:
        alle.pop(ticker, None)
    else:
        alle[ticker] = {g: float(w) for g, w in gewichte.items()}
    os.makedirs(REPORT_DIR, exist_ok=True)
    tmp = GEWICHTE_DATEI + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(alle, f, ensure_ascii=False, indent=1)
    os.replace(tmp, GEWICHTE_DATEI)


def gruppen_score(gruppen):
    gesamt, gew, abdeckung, anzahl = 0.0, 0.0, 0, 0
    ergebnis = {}
    for name, (g, zeilen) in gruppen.items():
        s = mittel([z[3] for z in zeilen])
        ergebnis[name] = s
        anzahl += len(zeilen)
        abdeckung += sum(1 for z in zeilen if z[3] is not None)
        if s is not None:
            gesamt += g * s
            gew += g
    score = gesamt / gew if gew else None
    return score, ergebnis, abdeckung / anzahl if anzahl else 0


# ----------------------------------------------------------------------------
# Teil 2: Marktumfeld (Markt-Ampel)
# ----------------------------------------------------------------------------
SEKTOR_RISIKEN = {
    # Sektor (Yahoo): (China/Handelskrieg, Russland/Energie, Zinsen) jeweils 0 = gering, 1 = mittel, 2 = hoch
    "Technology": (2, 0, 1),
    "Consumer Cyclical": (2, 1, 1),
    "Industrials": (1, 1, 1),
    "Basic Materials": (2, 2, 1),
    "Energy": (1, 2, 0),
    "Utilities": (0, 2, 2),
    "Real Estate": (0, 1, 2),
    "Financial Services": (0, 1, 0),
    "Healthcare": (1, 0, 1),
    "Consumer Defensive": (1, 1, 1),
    "Communication Services": (1, 0, 1),
}


INDEX_NAMEN = {"^GDAXI": "DAX", "^STOXX50E": "Euro Stoxx 50", "^GSPC": "S&P 500"}


import functools


@functools.lru_cache(maxsize=8)
def makro_lage(heimat):
    """Holt Marktindikatoren und bewertet jeden auf 0..100 (100 = Rückenwind)."""
    tnx = kurse("^TNX", "1y")
    vix = kurse("^VIX", "1y")
    brent = kurse("BZ=F", "1y")
    idx = kurse(heimat, "2y")
    eurusd = kurse("EURUSD=X", "1y")

    z = []
    if len(tnx) > 70:
        lvl, chg = tnx.iloc[-1], tnx.iloc[-1] - tnx.iloc[-63]
        z.append(("US-Zinsen 10 J.", f"{fmt(lvl, nk=2)} % ({'+' if chg >= 0 else ''}{fmt(chg, nk=2)} Pkt. in 3 Mon.)",
                  mittel([skala(lvl, 5.5, 3.0), skala(chg, 0.6, -0.4)]),
                  "Steigende Zinsen machen Anleihen attraktiver und drücken die Bewertung von Aktien, besonders bei Wachstumswerten."))
    if len(vix):
        v = vix.iloc[-1]
        z.append(("Angstbarometer VIX", fmt(v), skala(v, 35, 13),
                  "Über 25 ist der Markt nervös, über 30 herrscht Stress. Dann sind Rückschläge häufiger, aber Einstiegskurse oft günstiger."))
    if len(idx) > 200:
        a = idx.iloc[-1] / idx[-200:].mean() - 1
        z.append((f"Markttrend {INDEX_NAMEN.get(heimat, heimat)}", f"{fmt(a, 'pct')} zur 200-Tage-Linie", skala(a, -0.08, 0.06),
                  "Liegt der Gesamtmarkt unter seiner 200-Tage-Linie, fallen auch gute Einzelwerte öfter mit."))
    if len(brent) > 70:
        ch = brent.iloc[-1] / brent.iloc[-63] - 1
        z.append(("Ölpreis Brent", f"{fmt(brent.iloc[-1])} $ ({fmt(ch, 'pct')} in 3 Mon.)", skala(ch, 0.25, -0.05),
                  "Ein schnell steigender Ölpreis ist oft ein Zeichen für geopolitischen Stress (z.B. Russland, Nahost) und treibt die Inflation."))
    score = mittel([x[2] for x in z])
    fx = float(eurusd.iloc[-1]) if len(eurusd) else None
    return score, z, fx


def sektor_risiko(info):
    sektor = info.get("sector")
    land = info.get("country")
    hinweise = []
    abzug = 0
    china, russ, zins = SEKTOR_RISIKEN.get(sektor, (1, 1, 1))
    if land in ("China", "Hong Kong", "Taiwan"):
        china = 2
        hinweise.append(f"Firmensitz {land}: politisches Risiko (Regulierung, Sanktionen, Taiwan-Konflikt) ist direkt im Kurs.")
    if land == "Russia":
        hinweise.append("Russische Aktien sind für deutsche Anleger praktisch nicht handelbar (Sanktionen).")
        abzug += 50
    namen = {0: "gering", 1: "mittel", 2: "hoch"}
    hinweise.append(f"Handelskonflikt USA/EU–China (Zölle, Exportverbote): {namen[china]} für Sektor {sektor or 'unbekannt'}.")
    hinweise.append(f"Russland/Energiepreise: {namen[russ]}.")
    hinweise.append(f"Zinsempfindlichkeit: {namen[zins]}.")
    abzug += 6 * china + 5 * russ + 4 * zins
    return abzug, hinweise


# ----------------------------------------------------------------------------
# Bericht
# ----------------------------------------------------------------------------
def berechne(eingabe, news=None):
    """Rechnet alles aus und gibt ein dict zurück (wird von Text-Bericht und App genutzt)."""
    ticker = ticker_finden(eingabe)
    t = yf.Ticker(ticker)
    info = info_mit_retry(t)
    c = kurse(ticker)
    if not info and not len(c):
        raise ValueError(f"Keine Daten für '{eingabe}' gefunden. Probier den Ticker mit Börsenkürzel, z.B. SAP.DE, RHM.DE, AAPL.")
    p = preis_kennzahlen(c)
    ist_index = info.get("quoteType") == "INDEX" or ticker.startswith("^")
    ist_etf = info.get("quoteType") == "ETF" or ist_index
    name = info.get("longName") or info.get("shortName") or ticker
    waehrung = info.get("currency", "")

    etf_typ = etf_art(info, ticker) if ist_etf else None
    if ist_index:   # breite Leitindizes gelten als klassisch, alles andere wie ein Themen-ETF
        etf_typ = "klassisch" if ticker in ("^GDAXI", "^GSPC", "^STOXX50E", "^STOXX", "^DJI", "^FTSE", "^SSMI", "^FCHI", "^N225") else "thema"
    gruppen = kennzahlen_etf(info, p, etf_typ) if ist_etf else kennzahlen_aktie(info, p)
    if ist_index:
        gruppen.pop("Fondsgröße", None)
    k_score, k_teil, abdeckung = gruppen_score(gruppen)

    heimat = "^GDAXI" if ticker.endswith((".DE", ".F")) else "^STOXX50E" if ticker.endswith((".PA", ".AS", ".MI", ".MC")) else "^GSPC"
    m_quant, m_zeilen, eurusd = makro_lage(heimat)
    if ist_etf:
        abzug, risiko_hinweise = 0, ["Bei ETFs hängt das Länder- und Sektorrisiko vom Inhalt ab. Claude ordnet das im Text ein."]
    else:
        abzug, risiko_hinweise = sektor_risiko(info)
    m_score = max(0.0, (m_quant if m_quant is not None else 50) - abzug)
    if news is not None:
        news_score = 50 + 25 * max(-2, min(2, news))
        m_score = 0.5 * m_score + 0.5 * news_score

    if k_score is None:
        k_score = 50
    if m_score >= AMPEL_GRUEN:
        ampel, timing = "GRÜN", "Das Marktumfeld unterstützt einen Einstieg."
    elif m_score >= AMPEL_GELB:
        ampel, timing = "GELB", "Unruhiges Umfeld. Wenn kaufen, dann mit Limit leicht unter dem aktuellen Kurs."
    else:
        ampel, timing = "ROT", "Ungünstiges Umfeld. Mit dem Kauf eher warten, bis sich die Lage beruhigt."
    sig = signal_200(p)
    gesamt = k_score
    urteil, erkl = urteil_bestimmen(k_score, abdeckung, sig)
    return dict(signal200=sig, ticker=ticker, info=info, kurse=c, p=p, ist_etf=ist_etf, etf_typ=etf_typ, name=name, waehrung=waehrung,
                gruppen=gruppen, k_score=k_score, k_teil=k_teil, abdeckung=abdeckung, heimat=heimat,
                m_zeilen=m_zeilen, eurusd=eurusd, abzug=abzug, risiko_hinweise=risiko_hinweise,
                steckbrief=steckbrief(info, p, ist_etf, ist_index), ist_index=ist_index,
                m_score=m_score, news=news, gesamt=gesamt, urteil=urteil, erkl=erkl, ampel=ampel, timing=timing)


def depot_text(frei, urteil):
    if not frei:
        return None
    if frei < MIN_POSITION_EUR:
        return (f"Verfügbar {fmt(frei, 'eur')}, Mindestgröße pro Position {fmt(MIN_POSITION_EUR, 'eur')}. "
                f"Es fehlen noch {fmt(MIN_POSITION_EUR - frei, 'eur')}, bis dahin auf die Watchlist.")
    if urteil == "KAUFKANDIDAT":
        return f"Verfügbar {fmt(frei, 'eur')}: reicht für {int(frei // MIN_POSITION_EUR)} Position(en) ab {fmt(MIN_POSITION_EUR, 'eur')}."
    return f"Verfügbar {fmt(frei, 'eur')}: Geld wäre da, aber die Zahlen sprechen derzeit nicht für einen Kauf."


def analyse(eingabe, frei=None, news=None):
    try:
        r = berechne(eingabe, news)
    except ValueError as e:
        sys.exit(str(e))
    ticker, info, p, ist_etf, name, waehrung = r["ticker"], r["info"], r["p"], r["ist_etf"], r["name"], r["waehrung"]
    gruppen, k_score, k_teil, abdeckung = r["gruppen"], r["k_score"], r["k_teil"], r["abdeckung"]
    m_zeilen, eurusd, abzug, risiko_hinweise, m_score = r["m_zeilen"], r["eurusd"], r["abzug"], r["risiko_hinweise"], r["m_score"]
    gesamt, urteil, erkl, ampel, timing = r["gesamt"], r["urteil"], r["erkl"], r["ampel"], r["timing"]
    heute = dt.date.today()
    L = []
    L.append(f"# Analyse: {name} ({ticker})")
    L.append(f"Stand {heute:%d.%m.%Y} · Typ: {'ETF' if ist_etf else 'Aktie'}"
             + (f" · Sektor: {info.get('sector')}" if info.get("sector") else "")
             + (f" · Land: {info.get('country')}" if info.get("country") else ""))
    if p:
        L.append(f"Kurs: {fmt(p['kurs'], nk=2)} {waehrung}" + (f" (EUR/USD {fmt(eurusd, nk=3)})" if waehrung == "USD" and eurusd else ""))
    L.append("")
    L.append(f"## Ergebnis: {urteil}  ({gesamt:.0f}/100) · Markt-Ampel: {ampel}")
    L.append(erkl + " " + timing)
    L.append("")
    L.append(f"- Kennzahlen: {balken(k_score)}  · Datenabdeckung {abdeckung * 100:.0f} %")
    if r["signal200"]:
        L.append(f"- 200-Tage-Linie: {r['signal200']['text']}")
        if r["signal200"]["hinweis"]:
            L.append(f"  {r['signal200']['hinweis']}")
    L.append(f"- Marktumfeld: {balken(m_score)}" + ("" if news is not None else "  · ohne Nachrichtenlage"))
    L.append("")
    L.append("## Kennzahlen im Detail")
    for gname, (g, zeilen) in gruppen.items():
        L.append(f"**{gname}** (Gewicht {g * 100:.0f} %): {balken(k_teil[gname])}")
        for label, wert, art, s in zeilen:
            L.append(f"  - {label}: {fmt(wert, art)}" + ("" if s is None else f"  →  {s:.0f} Pkt."))
    if p and not ist_etf:
        L.append(f"**Risiko:** Schwankung {fmt(p.get('vola'), 'pct')} p.a., größter Verlust in 3 Jahren {fmt(p.get('max_dd_3j'), 'pct')}, "
                 f"aktuell {fmt(p.get('vom_hoch'), 'pct')} unter dem 1-Jahres-Hoch.")
    if info.get("dividendYield"):
        L.append(f"**Dividende:** {fmt(info.get('dividendYield'), nk=2)} %")
    L.append("")
    L.append("## Markteinschätzung")
    for label, wert, s, warum in m_zeilen:
        L.append(f"- {label}: {wert}  →  {fmt(s, nk=0)} Pkt.  _{warum}_")
    L.append("")
    L.append("**Politische und geopolitische Risiken (Regelwerk nach Sektor/Land):**")
    for h in risiko_hinweise:
        L.append(f"- {h}")
    if abzug:
        L.append(f"- Abzug in der Markteinschätzung dafür: −{abzug} Pkt.")
    if news is not None:
        L.append(f"- Nachrichtenlage laut Claude: {news:+d} (Skala −2 bis +2), zu 50 % eingerechnet.")
    L.append("")
    L.append("## Passt das in dein Depot?")
    if frei:
        L.append(depot_text(frei, urteil))
    else:
        L.append(f"Mit `--frei <Betrag>` prüfe ich, ob dein verfügbares Geld für eine Position ab {fmt(MIN_POSITION_EUR, 'eur')} reicht.")
    L.append("")
    L.append("## Grenzen dieser Analyse")
    L.append(f"- Daten von Yahoo Finance, kostenlos und teils lückenhaft (hier {abdeckung * 100:.0f} % der Kennzahlen vorhanden).")
    L.append("- Die Schwellen sind Faustregeln. Banken, Versicherer und junge Wachstumsfirmen passen schlecht in dieses Raster.")
    L.append("- Politik und Nachrichten erfasst das Skript nur grob über Sektor und Land. Die aktuelle Nachrichtenlage ergänzt Claude.")
    L.append("- Keine Anlageberatung. Das Tool rechnet Regeln aus, es sagt keine Kurse voraus.")
    text = "\n".join(L)

    os.makedirs(REPORT_DIR, exist_ok=True)
    pfad = os.path.join(REPORT_DIR, f"{heute:%Y-%m-%d}_{ticker.replace('^', '')}.md")
    with open(pfad, "w") as f:
        f.write(text + "\n")
    print(text)
    print(f"\n(gespeichert: berichte/{os.path.basename(pfad)})")


# ----------------------------------------------------------------------------
# ETF-Hamster
# ----------------------------------------------------------------------------
def naechster_handelstag(d):
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


STEUER_HINWEISE = [
    "MDAX/DAX-ETF: Der Broker zieht 26,4 % auf den Gewinn ab, 30 % des Gewinns sind steuerfrei (Teilfreistellung). Freistellungsauftrag nicht vergessen.",
    "Xetra-Gold nach 2 Monaten: Gewinn ist privates Veräußerungsgeschäft, nicht Abgeltungsteuer. Bis 1.000 € Gewinn im Jahr steuerfrei, darüber persönlicher Steuersatz. In die Anlage SO eintragen, der Broker zieht nichts ab.",
    "Geldmarkt-ETF: normale Abgeltungsteuer, keine Teilfreistellung.",
]



LAUFBAND = [("DAX", "^GDAXI"), ("MDAX", "^MDAXI"), ("EURO STOXX 50", "^STOXX50E"), ("S&P 500", "^GSPC"),
            ("NASDAQ 100", "^NDX"), ("GOLD", "GC=F"), ("BRENT", "BZ=F"), ("EUR/USD", "EURUSD=X")]


def laufband():
    """Letzter Stand und Tagesveränderung der wichtigsten Märkte für das Kurs-Laufband."""
    try:
        d = yf.download([t for _, t in LAUFBAND], period="10d", progress=False, auto_adjust=True)["Close"]
    except Exception:
        return []
    out = []
    for name, t in LAUFBAND:
        try:
            c = d[t].dropna()
            if len(c) >= 2:
                out.append(dict(name=name, kurs=float(c.iloc[-1]), veraenderung=float(c.iloc[-1] / c.iloc[-2] - 1)))
        except Exception:
            pass
    return out


def hamster_status(heute=None):
    heute = heute or dt.date.today()
    phase = next(k for k, v in HAMSTER.items() if heute.month in v["monate"])
    reihenfolge = ["MDAX", "GOLD", "DAX"]
    naechste = reihenfolge[(reihenfolge.index(phase) + 1) % 3]
    start_monat = HAMSTER[naechste]["monate"][0]
    jahr = heute.year + (1 if start_monat < heute.month or (naechste == "MDAX" and heute.month > 1) else 0)
    wechsel = naechster_handelstag(dt.date(jahr, start_monat, 1))
    if wechsel.month == 1 and wechsel.day == 1:
        wechsel = naechster_handelstag(dt.date(jahr, 1, 2))
    tage = (wechsel - heute).days
    seit = {"MDAX": dt.date(heute.year, 1, 1), "GOLD": dt.date(heute.year, 8, 1), "DAX": dt.date(heute.year, 10, 1)}[phase]
    c = kurse(HAMSTER[phase]["ticker"], "1y")
    if len(c):
        c.index = pd.Index(c.index.date)
    ab = c[[d >= seit for d in c.index]] if len(c) else c
    perf = float(ab.iloc[-1] / ab.iloc[0] - 1) if len(ab) > 1 else None
    return dict(heute=heute, phase=phase, naechste=naechste, wechsel=wechsel, tage=tage, seit=seit, kurse=c, perf=perf)


def hamster(heute=None):
    st = hamster_status(heute)
    heute, phase, naechste, wechsel, tage, c, perf = st["heute"], st["phase"], st["naechste"], st["wechsel"], st["tage"], st["kurse"], st["perf"]
    h = HAMSTER[phase]
    n = HAMSTER[naechste]
    L = [f"# ETF-Hamster 2.0: Stand {heute:%d.%m.%Y}", ""]
    L.append(f"**Jetzt dran: {phase}** → {h['etf']} (ISIN {h['isin']})")
    if perf is not None:
        L.append(f"Kurs {fmt(c.iloc[-1], nk=2)} €, seit Phasenbeginn {fmt(perf, 'pct')}.")
    if phase == "GOLD":
        a = h["alt"]
        L.append(f"Alternative statt Gold: {a[0]} (ISIN {a[1]}).")
    L.append("")
    L.append(f"**Nächster Wechsel: {wechsel:%d.%m.%Y}** (in {tage} Tagen) → verkaufen und {naechste} kaufen: {n['etf']} (ISIN {n['isin']}).")
    L.append("")
    L.append("**Ablauf:** Jan–Jul MDAX · Aug–Sep Gold oder Geldmarkt · Okt–Dez DAX. Gewechselt wird am ersten Handelstag des Monats.")
    L.append("")
    L.append("**Steuern beim Wechsel (deutscher Broker):**")
    L += [f"- {x}" for x in STEUER_HINWEISE]
    L.append("")
    L.append("Keine Anlage- oder Steuerberatung.")
    text = "\n".join(L)
    print(text)


# ----------------------------------------------------------------------------
# Screener: viele Titel auf einmal durchrechnen
# ----------------------------------------------------------------------------
UNIVERSUM = {
    "DAX": ["ADS.DE", "AIR.DE", "ALV.DE", "BAS.DE", "BAYN.DE", "BEI.DE", "BMW.DE", "BNR.DE", "CBK.DE", "CON.DE", "1COV.DE",
            "DTG.DE", "DBK.DE", "DB1.DE", "DHL.DE", "DTE.DE", "EOAN.DE", "FRE.DE", "HNR1.DE", "HEI.DE", "HEN3.DE", "IFX.DE",
            "MBG.DE", "MRK.DE", "MTX.DE", "MUV2.DE", "P911.DE", "PAH3.DE", "QIA.DE", "RHM.DE", "RWE.DE", "SAP.DE", "SRT3.DE",
            "SIE.DE", "ENR.DE", "SHL.DE", "SY1.DE", "VOW3.DE", "VNA.DE", "ZAL.DE"],
    "MDAX": ["AIXA.DE", "BOSS.DE", "CTS.DE", "DUE.DE", "EVK.DE", "FNTN.DE", "FRA.DE", "G1A.DE", "GXI.DE", "HAG.DE", "HLE.DE",
             "HOT.DE", "JUN3.DE", "KGX.DE", "KRN.DE", "LEG.DE", "LHA.DE", "NEM.DE", "PUM.DE", "R3NK.DE", "RAA.DE", "SAX.DE",
             "TLX.DE", "TMV.DE", "UTDI.DE", "WAF.DE", "TKA.DE", "8TRA.DE", "OHB.DE", "EVD.DE"],
    "Europa": ["ASML.AS", "MC.PA", "OR.PA", "SU.PA", "AI.PA", "NOVO-B.CO", "NESN.SW", "ROG.SW", "SAN.PA", "TTE.PA",
               "AZN.L", "ULVR.L", "ITX.MC", "IBE.MC", "ENEL.MI"],
    "USA": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "JPM", "V", "MA", "UNH", "JNJ", "LLY", "PG", "KO",
            "PEP", "COST", "WMT", "HD", "XOM", "ADBE", "CRM", "ORCL", "NFLX", "MCD"],
}


def screener(gruppen=None, pause=0.3, fortschritt=None):
    """Rechnet alle Titel durch und gibt eine Tabelle zurück, beste zuerst."""
    zeilen = []
    titel = [(g, t) for g, liste in UNIVERSUM.items() if not gruppen or g in gruppen for t in liste]
    for n, (g, t) in enumerate(titel, 1):
        if fortschritt:
            fortschritt(n, len(titel), t)
        try:
            r = berechne(t)
        except Exception:
            continue
        sig = r.get("signal200") or {}
        zeilen.append(dict(gruppe=g, ticker=r["ticker"], name=r["name"], sektor=r["info"].get("sector"), urteil=r["urteil"],
                           note=round(r["k_score"]), markt=round(r["m_score"]), ampel=r["ampel"],
                           ueber_200=sig.get("ueber"), abstand_200=r["p"].get("abstand_200t"), abdeckung=r["abdeckung"],
                           kurs=r["p"].get("kurs"), waehrung=r["waehrung"],
                           teil={k: (None if v is None else round(v)) for k, v in r["k_teil"].items()}))
        time.sleep(pause)
    df = pd.DataFrame(zeilen)
    if len(df):
        rang = {"KAUFKANDIDAT": 0, "WARTEN AUF TREND": 1, "BEOBACHTEN": 2, "FINGER WEG": 3, "ZU WENIG DATEN": 4}
        df["rang"] = df.urteil.map(rang)
        df = df.sort_values(["rang", "note"], ascending=[True, False]).drop(columns="rang").reset_index(drop=True)
    return df


# ---------------------------------------------------------------- Labor: Strategien vergleichen
# Jede Strategie als Wertentwicklung pro Handelstag (Start = 100). Vereinfacht: keine Kosten, keine Steuern,
# kein Zins auf Bargeld. Gold in Euro (Goldpreis / EUR-USD). Daten ab 2004 (EUR-USD bei Yahoo erst ab Ende 2003).
# Jede Regel lässt sich mit jedem Index rechnen (z. B. ETF-Hamster mit Nasdaq 100 statt MDAX).
LABOR_START = "2004-01-01"
LABOR_INDIZES = {"DAX": "^GDAXI", "MDAX": "^MDAXI", "SDAX": "^SDAXI", "TecDAX": "^TECDAX", "Euro Stoxx 50": "^STOXX50E",
                 "S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "Dow Jones": "^DJI", "Russell 2000": "^RUT", "Nikkei 225": "^N225",
                 "FTSE 100": "^FTSE", "SMI": "^SSMI", "CAC 40": "^FCHI"}
# Beliebte ETFs an Xetra (in Euro) als weitere Bausteine, auch auf der iPad-Seite
LABOR_ETFS = {"MSCI World ETF": "EUNL.DE", "All-World ETF": "VGWL.DE", "Schwellenländer ETF": "IS3N.DE", "Europa 600 ETF": "EXSA.DE",
              "Welt Nebenwerte ETF": "IUSN.DE", "Welt Technologie ETF": "XDWT.DE", "Halbleiter ETF": "VVSM.DE",
              "KI & Big Data ETF": "XAIX.DE", "Cyber Security ETF": "USPY.DE", "Robotik ETF": "2B76.DE", "Wasser ETF": "IQQQ.DE",
              "Saubere Energie ETF": "IQQH.DE", "Gesundheit ETF": "XDWH.DE", "Banken Europa ETF": "EXV1.DE",
              "Immobilien ETF": "IQQ6.DE", "Indien ETF": "QDV5.DE", "Rüstung ETF": "ASWC.DE"}
LABOR_MIT_DIVIDENDEN = ("DAX", "MDAX", "SDAX", "TecDAX")   # deutsche Performance-Indizes, alle anderen sind Kursindizes
LABOR_WAEHRUNG = {"S&P 500": "Dollar", "Nasdaq 100": "Dollar", "Dow Jones": "Dollar", "Russell 2000": "Dollar", "Nikkei 225": "Yen",
                  "FTSE 100": "Pfund", "SMI": "Franken"}

# Regel -> (Gruppe, [(Feld, Standard-Index)], Text mit {0}/{1} für die gewählten Indizes)
LABOR_REGELN = {
    "ETF-Hamster 2.0": ("Saisonal", [("Jan–Jul", "MDAX"), ("Okt–Dez", "DAX")],
                        "Jan–Jul {0}, Aug–Sep Gold, Okt–Dez {1}. Gewechselt wird zum Monatsanfang."),
    "Rotation mit Gold": ("Saisonal", [("Jan–Jun", "MDAX"), ("Sep–Dez", "DAX")],
                          "Jan–Jun {0}, Jul–Aug Gold, Sep–Dez {1}. Variante des Hamsters mit früherem Wechsel."),
    "Sell in May": ("Saisonal", [("Index", "DAX")], "Nov–Apr im {0}, Mai–Okt in bar. Die bekannte Börsenregel."),
    "200-Tage-Linie": ("Trend", [("Index", "DAX")], "Im {0}, solange er am Vortag über seiner 200-Tage-Linie schloss, sonst in bar."),
    "Mad Monday": ("Wochentag", [("Index", "S&P 500")], "Nur von Montag- bis Donnerstagabend im {0}, sonst in bar."),
    "Hexensabbat": ("Kalender", [("Index", "DAX")], "Nur in der Woche vor dem großen Verfall (Mär, Jun, Sep, Dez) von Mo- bis Do-Abend im {0}."),
    "Kaufen & halten": ("Vergleich", [("Index", "DAX")], "Einmal kaufen und liegen lassen: {0}."),
}
# Die Tabelle „Alle Strategien“ zeigt diese Varianten
LABOR_STANDARD = [("ETF-Hamster 2.0", ("MDAX", "DAX")), ("Rotation mit Gold", ("MDAX", "DAX")), ("Sell in May", ("DAX",)),
                  ("200-Tage-Linie", ("DAX",)), ("200-Tage-Linie", ("S&P 500",)), ("Mad Monday", ("S&P 500",)), ("Hexensabbat", ("DAX",)),
                  ("Kaufen & halten", ("DAX",)), ("Kaufen & halten", ("MDAX",)), ("Kaufen & halten", ("S&P 500",)),
                  ("Kaufen & halten", ("Nasdaq 100",)), ("Kaufen & halten", ("Dow Jones",)), ("Kaufen & halten", ("Gold",))]


def labor_name(regel, idx):
    if regel == "Kaufen & halten":
        return f"{idx[0]} kaufen & halten"
    return f"{regel} ({'/'.join(idx)})"


def labor_text(regel, idx):
    return LABOR_REGELN[regel][2].format(*[i + (" (in Euro)" if i == "Gold" else "") for i in idx])


def labor_kurse(start=LABOR_START):
    """Schlusskurse aller Labor-Indizes plus Gold in Euro. Ein Index fehlt vor seinem ersten Kurs (NaN)."""
    tick = dict(LABOR_INDIZES, **LABOR_ETFS, GOLD_USD="GC=F", EURUSD="EURUSD=X")
    d = yf.download(list(tick.values()), start=start, progress=False, auto_adjust=True)["Close"]
    d = d.rename(columns={v: k for k, v in tick.items()})
    d.index = pd.to_datetime(d.index).tz_localize(None)
    d = d[d.index.weekday < 5]
    d = d[d.index >= max(d["DAX"].first_valid_index(), d["EURUSD"].first_valid_index())]
    d = d.ffill()
    d["Gold"] = d["GOLD_USD"] / d["EURUSD"]
    return d[[c for c in LABOR_INDIZES if c in d.columns] + ["Gold"] + [c for c in LABOR_ETFS if c in d.columns]]


def labor_wert(ticker, start=LABOR_START):
    """Schlusskurse eines beliebigen Werts (Index, ETF, Aktie) für das Labor, in seiner Währung."""
    d = yf.download(ticker, start=start, progress=False, auto_adjust=True)["Close"]
    if isinstance(d, pd.DataFrame):
        d = d.iloc[:, 0]
    d = d.dropna()
    d.index = pd.to_datetime(d.index).tz_localize(None)
    d = d[d.index.weekday < 5]
    if len(d) < 60:
        raise ValueError("zu wenig Kurse")
    return d


def _labor_dritter_freitag(j, m):
    d = pd.Timestamp(j, m, 1)
    return d + pd.Timedelta(days=(4 - d.weekday()) % 7 + 14)


def labor_rendite(k, regel, idx):
    """Tägliche Renditen einer Regel mit den gewählten Indizes, ab dem ersten Tag, an dem alle Kurse da sind."""
    idx = tuple(idx)
    spalten = list(dict.fromkeys(idx + (("Gold",) if regel in ("ETF-Hamster 2.0", "Rotation mit Gold") else ())))
    sub = k[spalten]
    ab = max(sub[c].first_valid_index() for c in spalten)
    sub = sub[sub.index >= ab]
    r = sub.pct_change().fillna(0.0)
    monat = r.index.month
    a = idx[0]
    if regel in ("ETF-Hamster 2.0", "Rotation mit Gold"):
        g1, g2 = (7, 9) if regel == "ETF-Hamster 2.0" else (6, 8)
        wahl = np.where(monat <= g1, idx[0], np.where(monat <= g2, "Gold", idx[1]))
        spalte = {c: i for i, c in enumerate(r.columns)}
        out = r.values[np.arange(len(r)), [spalte[w] for w in wahl]]
        return pd.Series(out, index=r.index)
    if regel == "Sell in May":
        return r[a].where((monat >= 11) | (monat <= 4), 0.0)
    if regel == "200-Tage-Linie":
        drin = (sub[a] > sub[a].rolling(200).mean()).shift(1).fillna(False).astype(bool)
        return r[a].where(drin, 0.0)
    if regel == "Mad Monday":      # Renditen von Di, Mi, Do (= Montagabend bis Donnerstagabend)
        return r[a].where(r.index.weekday.isin([1, 2, 3]), 0.0)
    if regel == "Hexensabbat":     # Di, Mi, Do der Woche des dritten Freitags im Quartalsendmonat
        tage = pd.Series(False, index=r.index)
        for j in range(r.index[0].year, r.index[-1].year + 1):
            for m in (3, 6, 9, 12):
                fr = _labor_dritter_freitag(j, m)
                tage[(r.index > fr - pd.Timedelta(days=4)) & (r.index <= fr - pd.Timedelta(days=1))] = True
        return r[a].where(tage, 0.0)
    return r[a]


def labor_kurve(k, regel, idx):
    """Wertentwicklung (Start = 100) auf dem Datumsraster von k, NaN vor dem Start."""
    return ((1 + labor_rendite(k, regel, idx)).cumprod() * 100).reindex(k.index)


def labor_kurven(start=LABOR_START):
    """Wertentwicklung der Standard-Varianten (Start = 100), täglich."""
    k = labor_kurse(start)
    return pd.DataFrame({labor_name(r, i): labor_kurve(k, r, i) for r, i in LABOR_STANDARD})


def labor_kennzahlen(kurve):
    """Rendite p.a., Schwankung p.a., größter Verlust, Endwert aus 1.000 €."""
    k = kurve.dropna()
    if len(k) < 3:
        return dict(rendite=None, vola=None, maxdd=None, endwert=None, jahre=0)
    jahre = (k.index[-1] - k.index[0]).days / 365.25
    r = k.pct_change().dropna()
    return dict(rendite=float((k.iloc[-1] / k.iloc[0]) ** (1 / max(jahre, 0.01)) - 1),
                vola=float(r.std() * np.sqrt(252)),
                maxdd=float((k / k.cummax() - 1).min()),
                endwert=float(1000 * k.iloc[-1] / k.iloc[0]), jahre=jahre)


def labor_web(k):
    """Wöchentliche Werte der Standard-Varianten als kompaktes JSON (Ersatz, falls die Tageskurse fehlen)."""
    w = k.resample("W-FRI").last().dropna(how="all")
    w.index = [min(d, k.index[-1]) for d in w.index]  # letzte Woche: echtes Datum statt kommendem Freitag
    namen = {labor_name(r, i): (r, i) for r, i in LABOR_STANDARD}
    return dict(dates=[d.strftime("%Y-%m-%d") for d in w.index],
                werte={n: [None if pd.isna(v) else round(float(v), 2) for v in w[n]] for n in w.columns},
                info={n: dict(text=labor_text(*namen[n]), gruppe=LABOR_REGELN[namen[n][0]][0]) for n in w.columns if n in namen},
                stand=dt.date.today().strftime("%d.%m.%Y"))


def labor_tageskurse_web(k):
    """Tägliche Indexkurse für das iPad, das die Regeln selbst rechnet (6 gültige Stellen reichen)."""
    return dict(dates=[d.strftime("%Y-%m-%d") for d in k.index],
                kurse={c: [None if pd.isna(v) else float(f"{v:.6g}") for v in k[c]] for c in k.columns},
                regeln={n: dict(gruppe=g, felder=[list(f) for f in fe], text=t) for n, (g, fe, t) in LABOR_REGELN.items()},
                standard=[[r, list(i)] for r, i in LABOR_STANDARD], mit_div=list(LABOR_MIT_DIVIDENDEN), etfs=list(LABOR_ETFS), waehrung=LABOR_WAEHRUNG,
                stand=dt.date.today().strftime("%d.%m.%Y"))



# ---------------------------------------------------------------- Suche: Name, WKN oder ISIN
import json as _json
import re as _re
import urllib.request as _url

ISIN_MUSTER = _re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
WKN_MUSTER = _re.compile(r"^[A-Z0-9]{6}$")
SUCH_ARTEN = {"EQUITY": "Aktie", "ETF": "ETF", "INDEX": "Index", "MUTUALFUND": "Fonds / ETC", "CRYPTOCURRENCY": "Krypto",
              "FUTURE": "Rohstoff", "CURRENCY": "Währung"}
BOERSEN = {"GER": "Xetra", "FRA": "Frankfurt", "STU": "Stuttgart", "MUN": "München", "DUS": "Düsseldorf", "HAM": "Hamburg",
           "BER": "Berlin", "HAN": "Hannover", "NMS": "Nasdaq", "NGM": "Nasdaq", "NCM": "Nasdaq", "NYQ": "NYSE", "ASE": "NYSE",
           "PCX": "NYSE Arca", "BTS": "Cboe USA", "LSE": "London", "AMS": "Amsterdam", "PAR": "Paris", "MIL": "Mailand",
           "MCE": "Madrid", "EBS": "Zürich", "VIE": "Wien", "CPH": "Kopenhagen", "STO": "Stockholm", "OSL": "Oslo",
           "HEL": "Helsinki", "BRU": "Brüssel", "LIS": "Lissabon", "CCC": "Krypto", "CMX": "COMEX", "NYM": "NYMEX",
           "CBT": "CBOT", "NYB": "ICE", "CXE": "Cboe Europa", "DXE": "Cboe Europa", "PNK": "USA (OTC)", "OQX": "USA (OTC)",
           "OQB": "USA (OTC)", "DJI": "Index", "SNP": "Index", "NIM": "Index", "TOR": "Toronto", "HKG": "Hongkong",
           "JPX": "Tokio", "TLV": "Tel Aviv"}
_BOERSE_RANG = {"GER": 0, "FRA": 1, "STU": 2, "MUN": 3, "DUS": 3, "HAM": 3, "BER": 3, "HAN": 3}
_ART_RANG = {"EQUITY": 0, "ETF": 0, "INDEX": 1, "MUTUALFUND": 2, "CRYPTOCURRENCY": 2, "FUTURE": 2, "CURRENCY": 3}

# WKN bekannter ausländischer Titel (deutsche WKN stecken direkt in der ISIN und brauchen keine Tabelle)
WKN_BEKANNT = {"865985": "AAPL", "870747": "MSFT", "906866": "AMZN", "918422": "NVDA", "A1CX3T": "TSLA",
               "A0RPWH": "EUNL.DE", "A1JX52": "VGWL.DE", "A0YEDG": "SXR8.DE", "A2PKXG": "VWCE.DE", "A0S9GB": "4GLD.DE"}


def isin_pruefziffer(rumpf):
    """Prüfziffer einer ISIN (Luhn-Verfahren auf den in Zahlen umgewandelten Buchstaben)."""
    ziffern = "".join(str(int(c, 36)) for c in rumpf)
    summe = 0
    for i, ch in enumerate(reversed(ziffern)):
        n = int(ch) * (2 if i % 2 == 0 else 1)
        summe += n // 10 + n % 10
    return str((10 - summe % 10) % 10)


def isin_gueltig(isin):
    return bool(ISIN_MUSTER.match(isin)) and isin_pruefziffer(isin[:11]) == isin[11]


def wkn_zu_isin(wkn):
    """Deutsche Wertpapiere: ISIN = DE000 + WKN + Prüfziffer."""
    rumpf = "DE000" + wkn.upper()
    return rumpf + isin_pruefziffer(rumpf)


def _openfigi(wkn):
    """WKN -> Ticker über OpenFIGI (kostenlos, ohne Schlüssel). Liefert Suchbegriffe für Yahoo."""
    try:
        req = _url.Request("https://api.openfigi.com/v3/mapping", data=_json.dumps([{"idType": "ID_WERTPAPIER", "idValue": wkn}]).encode(),
                           headers={"Content-Type": "application/json"})
        daten = _json.loads(_url.urlopen(req, timeout=6).read())[0].get("data", [])
    except Exception:
        return []
    out = []
    for d in daten:
        if d.get("exchCode") in ("GY", "GR", "GF") and d.get("ticker"):
            out.append(d["ticker"].replace("/", "-") + ".DE")
        elif d.get("exchCode") == "US" and d.get("ticker"):
            out.append(d["ticker"].replace("/", "-"))
    if not out and daten and daten[0].get("name"):
        out.append(daten[0]["name"])
    return list(dict.fromkeys(out))[:3]


def _treffer(q):
    try:
        return yf.Search(q, max_results=10, news_count=0).quotes
    except Exception:
        return []


# Bekannte Indizes per Name (Yahoo findet sonst zuerst Futures)
INDEX_NAMEN = {"DAX": "^GDAXI", "MDAX": "^MDAXI", "SDAX": "^SDAXI", "TECDAX": "^TECDAX", "EURO STOXX 50": "^STOXX50E", "EUROSTOXX": "^STOXX50E",
               "STOXX 600": "^STOXX", "S&P 500": "^GSPC", "S&P500": "^GSPC", "SP500": "^GSPC", "NASDAQ 100": "^NDX", "NASDAQ100": "^NDX",
               "NASDAQ": "^IXIC", "DOW JONES": "^DJI", "DOW": "^DJI", "RUSSELL 2000": "^RUT", "NIKKEI": "^N225", "FTSE 100": "^FTSE",
               "SMI": "^SSMI", "CAC 40": "^FCHI", "CAC": "^FCHI", "HANG SENG": "^HSI", "ATX": "^ATX", "IBEX": "^IBEX", "FTSE MIB": "FTSEMIB.MI",
               "AEX": "^AEX", "KOSPI": "^KS11", "SENSEX": "^BSESN", "NIFTY": "^NSEI", "MSCI WORLD": "URTH", "VIX": "^VIX"}
# Deutsche Suchwörter für Themen -> englisch, wie die ETFs heißen
SUCH_DEUTSCH = {"SCHWELLENLÄNDER": "Emerging Markets", "SCHWELLENLAENDER": "Emerging Markets", "WASSER": "Water", "RÜSTUNG": "Defence",
                "RUESTUNG": "Defence", "VERTEIDIGUNG": "Defence", "HALBLEITER": "Semiconductor", "CHIPS": "Semiconductor",
                "GESUNDHEIT": "Healthcare", "SAUBERE ENERGIE": "Clean Energy", "ERNEUERBARE": "Clean Energy", "KI": "Artificial Intelligence",
                "KÜNSTLICHE INTELLIGENZ": "Artificial Intelligence", "ROBOTIK": "Robotics", "DIVIDENDE": "Dividend", "IMMOBILIEN": "Real Estate",
                "BANKEN": "Banks", "INDIEN": "India", "EUROPA": "Europe", "WELT": "World", "NEBENWERTE": "Small Cap", "ROHSTOFFE": "Commodity",
                "INFRASTRUKTUR": "Infrastructure", "CYBERSICHERHEIT": "Cyber Security", "ENERGIE": "Energy", "KONSUM": "Consumer",
                "TECHNOLOGIE": "Technology", "BIOTECHNOLOGIE": "Biotech", "GOLDMINEN": "Gold Miners", "UMWELT": "Clean Energy",
                "NACHHALTIG": "ESG", "ANLEIHEN": "Bond", "STAATSANLEIHEN": "Government Bond", "GELDMARKT": "Money Market"}


def _such_varianten(t):
    """Suchanfrage plus Übersetzung ins Englische. Bei „ETF“ zuerst europäische ETFs (UCITS), die man in Deutschland kaufen kann."""
    import re
    uebersetzt = t
    for de, en in sorted(SUCH_DEUTSCH.items(), key=lambda x: -len(x[0])):
        uebersetzt = re.sub(r"(?<![\wÄÖÜäöü])" + re.escape(de) + r"(?![\wÄÖÜäöü])", en, uebersetzt, flags=re.IGNORECASE)
    var = [uebersetzt] if uebersetzt != t else [t]   # deutsches Wort nicht zusätzlich suchen, das bringt Zufallstreffer
    if "ETF" in t.upper() and "UCITS" not in t.upper():
        kern = " ".join(w for w in uebersetzt.split() if w.upper() != "ETF")
        var = [f"{kern} UCITS ETF"] + var
    return list(dict.fromkeys(var))


def suche(text, n=10):
    """Sucht Aktien, ETFs, ETCs, Indizes nach Name, Ticker, WKN oder ISIN.
    Liefert eine Liste von dicts: symbol, name, art, boerse, quelle."""
    t = (text or "").strip()
    if not t:
        return []
    T = t.upper().replace(" ", "")
    abfragen, quelle = [], "Name"
    if ISIN_MUSTER.match(T):
        abfragen, quelle = [T], "ISIN"
        if T.startswith("DE000") and T[5:11] in WKN_BEKANNT:
            abfragen.append(WKN_BEKANNT[T[5:11]])
    elif WKN_MUSTER.match(T) and any(c.isdigit() for c in T) and not any(c in t for c in ".^=-"):
        quelle = "WKN"
        if T in WKN_BEKANNT:
            abfragen.append(WKN_BEKANNT[T])
        abfragen.append(wkn_zu_isin(T))
    else:
        abfragen = _such_varianten(t)
    roh = []
    idx_sym = INDEX_NAMEN.get(" ".join(t.upper().replace("INDEX", "").split()))
    if quelle == "Name" and idx_sym:
        roh.append({"symbol": idx_sym, "shortname": t.strip(), "quoteType": "INDEX" if idx_sym.startswith("^") else "ETF", "exchange": ""})
    for q in abfragen:
        treffer = _treffer(q)
        if q in WKN_BEKANNT.values():          # bekannter Ticker: nur genau diesen, keine ähnlich klingenden Hebel-ETFs
            treffer = [x for x in treffer if x.get("symbol") == q]
        roh += treffer
    if not roh and quelle == "WKN":
        for q in _openfigi(T):
            roh += _treffer(q)
    if not roh and quelle == "Name" and (any(c in t for c in ".^=") or t.isupper()):
        roh = [{"symbol": t.upper(), "shortname": t.upper(), "quoteType": "", "exchange": ""}]
    gesehen, out = set(), []
    for x in roh:
        sym = x.get("symbol")
        if not sym or sym in gesehen or x.get("quoteType") in ("OPTION",):
            continue
        gesehen.add(sym)
        name = " ".join(str(x.get("longname") or x.get("shortname") or sym).split())
        if x.get("quoteType") == "FUTURE" and any(w in name for w in ("Single Stock", "Micro")):
            continue
        art = SUCH_ARTEN.get(x.get("quoteType"), x.get("quoteType") or "?")
        if any(w in name.upper() for w in ("XETRA-GOLD", " ETC", "ETC ", "EUWAX GOLD", "GOLD BULLION SEC")):
            art = "ETC"
        out.append(dict(symbol=sym, name=name, art=art,
                        boerse=BOERSEN.get(x.get("exchange"), x.get("exchDisp") or x.get("exchange") or ""), quelle=quelle,
                        _r=(_ART_RANG.get(x.get("quoteType"), 3), _BOERSE_RANG.get(x.get("exchange"), 5))))
    # bei WKN/ISIN: deutsche Börse zuerst; bei Namen: Yahoos Reihenfolge, aber deutsche Börse vor dem gleichen Titel woanders
    if quelle != "Name":
        out.sort(key=lambda d: d["_r"])
    else:   # Yahoos Reihenfolge, Futures ans Ende, gleicher Titel nur einmal (deutscher Börsenplatz bevorzugt)
        out.sort(key=lambda d: d["art"] == "Rohstoff" and "=F" in d["symbol"])
        besten = {}
        for i, d in enumerate(out):
            k = (d["name"].upper(), d["art"])
            if k not in besten or d["_r"][1] < out[besten[k]]["_r"][1]:
                besten[k] = i
        erste = {}
        for i, d in enumerate(out):
            erste.setdefault((d["name"].upper(), d["art"]), i)
        out = [out[besten[k]] for k, _ in sorted(erste.items(), key=lambda x: x[1])]
    for d in out:
        d.pop("_r")
    return out[:n]


# ---------------------------------------------------------------- Hebelchinese: Hebel-Simulation
# Name -> (Ticker, Art). Für die iPad-Seite werden genau diese Werte täglich mitgeliefert.
HEBEL_WERTE = {
    "DAX": ("^GDAXI", "Index"), "MDAX": ("^MDAXI", "Index"), "Euro Stoxx 50": ("^STOXX50E", "Index"),
    "S&P 500": ("^GSPC", "Index"), "Nasdaq 100": ("^NDX", "Index"),
    "MSCI World (iShares ETF)": ("EUNL.DE", "ETF"), "S&P 500 (iShares ETF)": ("SXR8.DE", "ETF"),
    "DAX (iShares ETF)": ("EXS1.DE", "ETF"), "MDAX (iShares ETF)": ("EXS3.DE", "ETF"),
    "Gold (Xetra-Gold ETC)": ("4GLD.DE", "ETC"), "Gold (Unze in Dollar)": ("GC=F", "Rohstoff"),
    "Silber (Unze in Dollar)": ("SI=F", "Rohstoff"), "Öl Brent (Dollar)": ("BZ=F", "Rohstoff"), "Bitcoin (Euro)": ("BTC-EUR", "Krypto"),
    "SAP": ("SAP.DE", "Aktie"), "Siemens": ("SIE.DE", "Aktie"), "Allianz": ("ALV.DE", "Aktie"), "Rheinmetall": ("RHM.DE", "Aktie"),
    "Deutsche Telekom": ("DTE.DE", "Aktie"), "Apple": ("AAPL", "Aktie"), "Microsoft": ("MSFT", "Aktie"),
    "NVIDIA": ("NVDA", "Aktie"), "Amazon": ("AMZN", "Aktie"), "Tesla": ("TSLA", "Aktie"),
}
HEBEL_STUFEN = [1, 2, 3, 5, 10]
HEBEL_ARTEN = {
    "faktor": ("Faktor-Zertifikat", "Der Hebel wird jeden Tag neu eingestellt. So wirkt er auf jede Tagesbewegung, "
                                   "aber Auf und Ab zehrt am Wert (Volatilitätsverlust)."),
    "ko": ("Knock-out / Kredit", "Der Hebel gilt nur beim Kauf. Danach wächst oder schrumpft er mit dem Kurs. "
                                 "Ist das eingesetzte Geld aufgebraucht, ist die Position weg (Knock-out)."),
}


def hebel_kurse(ticker, start=None):
    """Tägliche Schlusskurse (mit Dividenden, wo Yahoo sie liefert)."""
    c = kurse(ticker, "max") if start is None else None
    if c is None:
        c = yf.Ticker(ticker).history(start=start, auto_adjust=True)["Close"]
    c = c.dropna()
    c.index = pd.to_datetime(c.index).tz_localize(None).normalize()
    return c[~c.index.duplicated(keep="last")]


# EZB-Einlagensatz (vereinfacht, Stand der Änderungen). Grundlage für die Finanzierungskosten von Hebelprodukten.
EZB_EINLAGE = [("1999-01-01", 2.00), ("1999-04-09", 1.50), ("1999-11-05", 2.00), ("2000-02-04", 2.25), ("2000-03-17", 2.50),
               ("2000-04-28", 2.75), ("2000-06-09", 3.25), ("2000-09-01", 3.50), ("2000-10-06", 3.75), ("2001-05-11", 3.50),
               ("2001-08-31", 3.25), ("2001-09-18", 2.75), ("2001-11-09", 2.25), ("2002-12-06", 1.75), ("2003-03-07", 1.50),
               ("2003-06-06", 1.00), ("2005-12-06", 1.25), ("2006-03-08", 1.50), ("2006-06-15", 1.75), ("2006-08-09", 2.00),
               ("2006-10-11", 2.25), ("2006-12-13", 2.50), ("2007-03-14", 2.75), ("2007-06-13", 3.00), ("2008-07-09", 3.25),
               ("2008-10-08", 2.75), ("2008-11-12", 2.25), ("2008-12-10", 2.00), ("2009-01-21", 1.00), ("2009-03-11", 0.50),
               ("2009-04-08", 0.25), ("2011-04-13", 0.50), ("2011-07-13", 0.75), ("2011-11-09", 0.50), ("2011-12-14", 0.25),
               ("2012-07-11", 0.00), ("2014-06-11", -0.10), ("2014-09-10", -0.20), ("2015-12-09", -0.30), ("2016-03-16", -0.40),
               ("2019-09-18", -0.50), ("2022-07-27", 0.00), ("2022-09-14", 0.75), ("2022-11-02", 1.50), ("2022-12-21", 2.00),
               ("2023-02-08", 2.50), ("2023-03-22", 3.00), ("2023-05-10", 3.25), ("2023-06-21", 3.50), ("2023-08-02", 3.75),
               ("2023-09-20", 4.00), ("2024-06-12", 3.75), ("2024-09-18", 3.50), ("2024-10-23", 3.25), ("2024-12-18", 3.00),
               ("2025-02-05", 2.75), ("2025-03-12", 2.50), ("2025-04-23", 2.25), ("2025-06-11", 2.00)]


def ezb_zins(index):
    """EZB-Einlagensatz (als Dezimalzahl) für jeden Tag des Index."""
    s = pd.Series([z / 100 for _, z in EZB_EINLAGE], index=pd.to_datetime([d for d, _ in EZB_EINLAGE]))
    return s.reindex(s.index.union(index)).ffill().bfill().reindex(index)


def finanzierung(index, aufschlag=0.02):
    """Finanzierungszins p.a.: EZB-Einlagensatz plus Aufschlag des Emittenten, nicht unter 0."""
    return (ezb_zins(index) + aufschlag).clip(lower=0.0)


RESET_ANTEIL = 0.7   # Reset, sobald ein Faktor-Zertifikat an einem Tag rund 70 % verloren hätte (Schwelle = 0,7 / Hebel)


def _faktor_tag(r, hebel):
    """Wertfaktor eines Faktor-Zertifikats an einem Tag mit Kursänderung r, inklusive Resets an der Schwelle.
    Vereinfachung: der Reset wird genau an der Schwelle ausgeführt (in Wahrheit kann ein Kurssprung schlechter treffen)."""
    s = RESET_ANTEIL / hebel
    wert, rest = 1.0, 1.0 + r
    while rest < 1.0 - s:
        wert *= 1.0 - hebel * s
        rest /= 1.0 - s
    return wert * (1.0 + hebel * (rest - 1.0))


def _faktor_tagesfaktoren(c, hebel, zins, tage, gebuehr):
    """Wertfaktor jedes Tages (1,02 = +2 %) eines Faktor-Zertifikats, nach Zinsen und Kosten, nie unter 0."""
    r = c.pct_change().fillna(0.0).values
    brutto = hebel * r
    if hebel > 1:   # Reset-Schwelle: fällt der Basiswert stark, stellt der Emittent den Hebel innerhalb des Tages neu ein
        for i in np.where(r < -RESET_ANTEIL / hebel)[0]:
            brutto[i] = _faktor_tag(r[i], hebel) - 1
    rl = brutto - (hebel - 1) * zins * tage - gebuehr * tage
    return 1 + np.maximum(rl, -1.0)


def hebel_kurve(c, hebel, art="faktor", zins=0.03, gebuehr=0.0):
    """Wertentwicklung (Start = 100) bei Hebel `hebel`.
    zins: Finanzierungskosten p.a. auf den geliehenen Teil (Zahl oder Zeitreihe), gebuehr: laufende Kosten p.a. des Produkts.
    Liefert (Kurve, Datum des Totalverlusts oder None)."""
    c = c.dropna()
    tage = c.index.to_series().diff().dt.days.fillna(0).values / 365.25   # Kosten nach Kalendertagen (auch Wochenende)
    if isinstance(zins, pd.Series):
        zins = zins.reindex(c.index).ffill().bfill().values
    if art == "faktor":
        wert = np.cumprod(_faktor_tagesfaktoren(c, hebel, zins, tage, gebuehr))
    else:
        kredit = (hebel - 1) * np.exp(np.cumsum(np.log1p(zins) * tage)) if hebel > 1 else np.zeros(len(c))
        kosten = np.exp(-gebuehr * np.cumsum(tage))
        wert = (hebel * c.values / c.values[0] - kredit) * kosten
    ko = None
    weg = np.where(wert <= 1e-9)[0]
    if len(weg):
        wert[weg[0]:] = 0.0
        ko = c.index[weg[0]]
    return pd.Series(wert * 100, index=c.index), ko


def hebel_tabelle(c, stufen=HEBEL_STUFEN, art="faktor", zins=0.03, gebuehr=0.0):
    """Alle Hebelstufen als DataFrame (Start = 100) plus Knock-out-Daten."""
    kurven, ko = {}, {}
    for h in stufen:
        kurven[h], ko[h] = hebel_kurve(c, h, art, zins, gebuehr if h > 1 else 0.0)   # 1× = Basiswert pur
    return pd.DataFrame(kurven), ko


def ko_rechner(kurs, basis, bv=0.1, schwelle=None, long=True, einsatz=1000.0, schein_preis=None, bewegungen=(-20, -10, -5, -2, 0, 2, 5, 10, 20)):
    """Knock-out-Schein (Turbo/Mini-Future) durchrechnen. Kurs, Basispreis und Schwelle in derselben Währung wie der Schein.
    Liefert dict(innerer_wert, preis, hebel, abstand_ko, stueck, zeilen=[dict(bewegung, kurs, wert, gewinn, gewinn_pct, ko)]) oder None."""
    if kurs <= 0 or basis <= 0 or bv <= 0:
        return None
    schwelle = basis if not schwelle else schwelle
    richtung = 1 if long else -1
    innen = (kurs - basis) * richtung * bv
    if innen <= 0:
        return None
    preis = schein_preis if schein_preis and schein_preis > 0 else innen
    ausgeknockt = (kurs <= schwelle) if long else (kurs >= schwelle)
    if ausgeknockt:
        return None
    stueck = einsatz / preis
    aufgeld = preis - innen
    zeilen = []
    for b in bewegungen:
        k = kurs * (1 + b / 100)
        ko = (k <= schwelle) if long else (k >= schwelle)
        # nach dem Knock-out bleibt höchstens ein kleiner Restwert, hier vorsichtig 0
        wert = 0.0 if ko else max((k - basis) * richtung * bv + aufgeld, 0.0) * stueck
        zeilen.append(dict(bewegung=b, kurs=k, wert=wert, gewinn=wert - einsatz, gewinn_pct=wert / einsatz - 1, ko=ko))
    return dict(innerer_wert=innen, preis=preis, hebel=kurs * bv / preis, abstand_ko=abs(1 - schwelle / kurs),
                stueck=stueck, zeilen=zeilen, schwelle=schwelle)


def letzte_kreuzung(c, tage=10):
    """Hat der Schlusskurs in den letzten `tage` Handelstagen die 200-Tage-Linie gekreuzt?
    Liefert dict(datum, nach_oben, abstand) für die jüngste Kreuzung oder None."""
    c = c.dropna()
    if len(c) < 200 + tage + 1:
        return None
    ma = c.rolling(200).mean()
    ueber = (c >= ma)[ma.notna()]
    wechsel = ueber.ne(ueber.shift(1))
    wechsel.iloc[0] = False
    tage_mit = wechsel[wechsel].index
    tage_mit = [d for d in tage_mit if d >= ueber.index[-tage]]
    if not tage_mit:
        return None
    d = tage_mit[-1]
    return dict(datum=d, nach_oben=bool(ueber.loc[d]), abstand=float(c.iloc[-1] / ma.iloc[-1] - 1), jetzt_ueber=bool(ueber.iloc[-1]))


def hebel_haltedauer(c, stufen, art="faktor", zins=0.03, gebuehr=0.0, tage=252, schritt=5):
    """Alle Kaufzeitpunkte (alle `schritt` Handelstage) mit fester Haltedauer `tage` durchrechnen.
    Liefert {hebel: dict(n, verlust_anteil, totalverlust_anteil, median, schlechteste, beste)} oder {} bei zu wenig Daten."""
    c = c.dropna()
    if len(c) <= tage + 10:
        return {}
    if isinstance(zins, pd.Series):
        zins = zins.reindex(c.index).ffill().bfill()
    else:
        zins = pd.Series(float(zins), index=c.index)
    starts = range(0, len(c) - tage, schritt)
    jahre = c.index.to_series().diff().dt.days.fillna(0).values / 365.25
    out = {}
    for h in stufen:
        geb = gebuehr if h > 1 else 0.0
        if art == "faktor":   # täglicher Hebel: jeder Tag wirkt gleich, egal wann gekauft wurde
            f = _faktor_tagesfaktoren(c, h, zins.values, jahre, geb)
            null = np.concatenate([[0], np.cumsum(f <= 1e-12)])
            lg = np.concatenate([[0.0], np.cumsum(np.log(np.maximum(f, 1e-300)))])
            # Wert nach dem Kauf am Tag i (Schlusskurs) bis Tag i+tage: Faktoren der Tage i+1 … i+tage
            r = np.array([-1.0 if null[i + tage + 1] - null[i + 1] > 0 else np.exp(lg[i + tage + 1] - lg[i + 1]) - 1 for i in starts])
        else:
            r = np.array([hebel_kurve(c.iloc[i:i + tage + 1], h, art, zins.iloc[i:i + tage + 1], geb)[0].iloc[-1] / 100 - 1
                          for i in starts])
        r = r[~np.isnan(r)]
        if len(r):
            out[h] = dict(n=len(r), verlust_anteil=float((r < 0).mean()), totalverlust_anteil=float((r <= -0.999).mean()),
                          median=float(np.median(r)), schlechteste=float(r.min()), beste=float(r.max()))
    return out


def hebel_web(c, stand=None):
    """Kurse für die iPad-Seite: täglich, auf 4 signifikante Stellen gerundet."""
    return dict(d=[x.strftime("%Y-%m-%d") for x in c.index], k=[float(f"{v:.5g}") for v in c.values])


# ---------------------------------------------------------------- Musterdepot: Depot mit Spielgeld
DEPOT_DATEI = os.path.join(REPORT_DIR, "musterdepot.json")
DEPOT_BENCHMARKS = {"MSCI World (ETF)": "EUNL.DE", "DAX (ETF)": "EXS1.DE", "S&P 500 (ETF)": "SXR8.DE", "Gold (ETC)": "4GLD.DE"}
_WAEHRUNG = {}


def depot_neu(startkapital=10000.0, start=None, gebuehr=1.0):
    return dict(name="Mein Musterdepot", start=(start or dt.date.today()).isoformat(), startkapital=float(startkapital),
                gebuehr=float(gebuehr), benchmark="EUNL.DE", buchungen=[], sparplaene=[], nummer=0)


def depot_laden():
    try:
        with open(DEPOT_DATEI, encoding="utf-8") as f:
            d = _json.load(f)
        d.setdefault("buchungen", []); d.setdefault("sparplaene", []); d.setdefault("nummer", 0)
        d.setdefault("benchmark", "EUNL.DE"); d.setdefault("gebuehr", 1.0)
        return d
    except Exception:
        return None


def depot_speichern(d):
    os.makedirs(REPORT_DIR, exist_ok=True)
    tmp = DEPOT_DATEI + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        _json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DEPOT_DATEI)


def waehrung(ticker):
    if ticker not in _WAEHRUNG:
        w = None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for weg in (lambda t: t.fast_info["currency"], lambda t: t.info.get("currency")):
                try:
                    w = weg(yf.Ticker(ticker))
                except Exception:
                    w = None
                if w:
                    break
        if not w:   # Notlösung: Währung aus dem Börsenkürzel raten
            endung = "." + ticker.rsplit(".", 1)[1] if "." in ticker else ""
            w = {".L": "GBp", ".SW": "CHF", ".TO": "CAD", ".T": "JPY", ".HK": "HKD", ".AX": "AUD", ".CO": "DKK", ".ST": "SEK",
                 ".OL": "NOK"}.get(endung)
            if not w:
                w = "EUR" if endung in (".DE", ".F", ".SG", ".MU", ".DU", ".HM", ".BE", ".PA", ".AS", ".MI", ".MC", ".VI", ".BR", ".LS", ".HE") \
                    or ticker.endswith("-EUR") else "USD"
        _WAEHRUNG[ticker] = w
    return _WAEHRUNG[ticker]


_DIVIDENDEN = {}


def dividenden_eur(ticker, start):
    """Dividenden je Stück in Euro, nach Ex-Tag (leer, wenn keine oder bei thesaurierenden ETFs)."""
    schluessel = (ticker, str(pd.Timestamp(start).date()))
    if schluessel in _DIVIDENDEN:
        return _DIVIDENDEN[schluessel]
    out = pd.Series(dtype=float)
    try:
        d = yf.Ticker(ticker).dividends
        if len(d):
            d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
            d = d[d.index >= pd.Timestamp(start)]
            w = waehrung(ticker)
            faktor = 0.01 if w in ("GBp", "GBX", "ZAc", "ILA") else 1.0
            w = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}.get(w, w)
            if len(d) and w != "EUR":
                fx = yf.Ticker(f"{w}EUR=X").history(start=(d.index[0] - pd.Timedelta(days=10)).strftime("%Y-%m-%d"), auto_adjust=False)["Close"]
                fx.index = pd.to_datetime(fx.index).tz_localize(None).normalize()
                fx = fx[~fx.index.duplicated(keep="last")]
                d = d * fx.reindex(fx.index.union(d.index)).ffill().reindex(d.index)
            out = (d * faktor).dropna()
    except Exception:
        pass
    _DIVIDENDEN[schluessel] = out
    return out


def kurse_eur(tickers, start):
    """Tägliche Schlusskurse in Euro ab `start` (ein paar Tage Puffer davor), Kalender aller Titel zusammen."""
    tickers = list(dict.fromkeys(tickers))
    if not tickers:
        return pd.DataFrame()
    ab = (pd.Timestamp(start) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
    roh = yf.download(tickers, start=ab, progress=False, auto_adjust=False, group_by="column")["Close"]
    if isinstance(roh, pd.Series):
        roh = roh.to_frame(tickers[0])
    roh.index = pd.to_datetime(roh.index).tz_localize(None).normalize()
    roh = roh[~roh.index.duplicated(keep="last")]
    wkurse = {}
    for t in tickers:
        w = waehrung(t)
        faktor = 1.0
        if w in ("GBp", "GBX", "ZAc", "ILA"):
            w, faktor = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}[w], 0.01
        if w != "EUR":
            if w not in wkurse:
                fx = yf.Ticker(f"{w}EUR=X").history(start=ab, auto_adjust=False)["Close"]
                fx.index = pd.to_datetime(fx.index).tz_localize(None).normalize()
                wkurse[w] = fx[~fx.index.duplicated(keep="last")]
            fx = wkurse[w].reindex(roh.index.union(wkurse[w].index)).ffill().reindex(roh.index)
            roh[t] = roh[t] * fx * faktor
        elif faktor != 1.0:
            roh[t] = roh[t] * faktor
    # nur Tage, an denen mindestens ein Titel gehandelt wurde; Lücken mit dem letzten Kurs füllen
    roh = roh.dropna(how="all").ffill()
    return roh


def _naechster_index(index, datum):
    i = index.searchsorted(pd.Timestamp(datum))
    return index[min(i, len(index) - 1)]


def sparplan_buchungen(d, preise):
    """Sparpläne in einzelne Käufe umrechnen (am gewählten Tag des Monats bzw. am nächsten Handelstag)."""
    out = []
    if preise is None or not len(preise):
        return out
    ende = preise.index[-1]
    for sp in d.get("sparplaene", []):
        if not sp.get("aktiv", True) or sp["ticker"] not in preise:
            continue
        ab = pd.Timestamp(sp["ab"])
        bis = pd.Timestamp(sp["bis"]) if sp.get("bis") else ende
        monat = pd.Timestamp(ab.year, ab.month, 1)
        while monat <= min(bis, ende):
            tag = min(int(sp.get("tag", 1)), monat.days_in_month)
            ziel = pd.Timestamp(monat.year, monat.month, tag)
            if ab <= ziel <= min(bis, ende):
                i = preise.index.searchsorted(ziel)
                if i < len(preise.index):
                    t = preise.index[i]
                    kurs = float(preise[sp["ticker"]].loc[t])
                    if kurs > 0 and not math.isnan(kurs):
                        geb = float(sp.get("gebuehr", 0.0))
                        out.append(dict(id=f'sp{sp["id"]}-{t:%Y%m}', datum=t.strftime("%Y-%m-%d"), typ="sparplan", ticker=sp["ticker"],
                                        name=sp["name"], stueck=(sp["betrag"] - geb) / kurs, kurs=kurs, gebuehr=geb, betrag=float(sp["betrag"])))
            monat = monat + pd.DateOffset(months=1)
    return out


_TYP_RANG = {"einzahlung": 0, "dividende": 1, "sparplan": 1, "kauf": 2, "verkauf": 2, "auszahlung": 3}


def buchung_reihenfolge(b):
    """Sortierschlüssel: Datum, dann Geld rein vor Geld raus, dann in der Reihenfolge, in der gebucht wurde."""
    i = str(b.get("id", ""))
    return (b["datum"], _TYP_RANG.get(b["typ"], 2), int(i) if i.isdigit() else 0, i)


def depot_pruefen(startkapital, buchungen, neu=None, weg_id=None):
    """Prüft, ob nach einer neuen Buchung (oder dem Löschen einer Buchung) an jedem Tag genug Bargeld und Stücke da sind.
    buchungen: die berechneten Buchungen (inkl. Sparplan-Käufe und Dividenden). Liefert eine Fehlermeldung oder None."""
    liste = [b for b in buchungen if b.get("id") != weg_id] + ([neu] if neu else [])
    bar, stueck = float(startkapital), {}
    for b in sorted(liste, key=buchung_reihenfolge):
        typ, tag = b["typ"], dt.date.fromisoformat(b["datum"]).strftime("%d.%m.%Y")
        if typ == "einzahlung" or typ == "dividende":
            bar += float(b["betrag"])
        elif typ == "auszahlung":
            bar -= float(b["betrag"])
        elif typ in ("kauf", "sparplan"):
            bar -= (b["stueck"] * b["kurs"] + b["gebuehr"]) - (b["betrag"] if typ == "sparplan" else 0.0)
            stueck[b["ticker"]] = stueck.get(b["ticker"], 0.0) + b["stueck"]
        elif typ == "verkauf":
            da = stueck.get(b["ticker"], 0.0)
            if b["stueck"] > da + 1e-6:
                return f'Am {tag} wären nur {fmt(da, nk=4)} Stück von {b.get("name", b["ticker"])} im Depot gewesen.'
            stueck[b["ticker"]] = da - b["stueck"]
            bar += b["stueck"] * b["kurs"] - b["gebuehr"]
        if bar < -0.01:
            return f'Am {tag} hätte das Bargeld nicht gereicht (es fehlen {fmt(-bar, nk=2)} €).'
    return None


def steuer_schaetzen(basis):
    """Grobe Abgeltungsteuer (25 % + 5,5 % Soli = 26,375 %) je Jahr auf Gewinne und Dividenden über dem Sparerpauschbetrag.
    Verluste werden nur im selben Jahr verrechnet, keine Kirchensteuer, keine Teilfreistellung bei Aktien-ETFs."""
    summe = 0.0
    for jahr, betrag in basis.items():
        frei = 1000.0 if int(jahr) >= 2023 else 801.0
        summe += max(betrag - frei, 0.0) * 0.26375
    return summe


def depot_berechnen(d):
    """Bewertet das Musterdepot Tag für Tag.
    Liefert dict mit verlauf (DataFrame: wert, bar, einzahlungen, depot, rendite_kurve, benchmark_kurve),
    positionen (Liste), buchungen (inkl. Sparplan-Käufe), kennzahlen."""
    start = pd.Timestamp(d["start"])
    tickers = [b["ticker"] for b in d["buchungen"] if b.get("ticker")] + [s["ticker"] for s in d["sparplaene"]]
    bm = d.get("benchmark") or "EUNL.DE"
    preise = kurse_eur(tickers + [bm], start)
    if not len(preise):
        raise ValueError("Keine Kursdaten")
    preise = preise[preise.index >= start - pd.Timedelta(days=5)]
    alle = sorted([dict(b) for b in d["buchungen"]] + sparplan_buchungen(d, preise), key=buchung_reihenfolge)
    idx = preise.index[preise.index >= _naechster_index(preise.index, start)]
    preise = preise.loc[idx]

    # Zahlungsströme: Startkapital, Einzahlungen, Sparpläne (= Einzahlung + Kauf)
    zufluss = pd.Series(0.0, index=idx)
    zufluss.iloc[0] += d["startkapital"]
    bar = pd.Series(0.0, index=idx)
    bar.iloc[0] += d["startkapital"]
    stueck = pd.DataFrame(0.0, index=idx, columns=preise.columns)
    pos = {}       # ticker -> dict(stueck, kosten, name, realisiert)
    realisiert = 0.0
    gebuehren = 0.0
    steuer_basis = {}   # Jahr -> realisierte Gewinne und Dividenden (für die grobe Steuerschätzung)
    for b in alle:
        t = _naechster_index(idx, b["datum"])
        typ = b["typ"]
        if typ in ("einzahlung", "auszahlung"):
            betrag = b["betrag"] if typ == "einzahlung" else -b["betrag"]
            zufluss[t] += betrag
            bar[t] += betrag
            continue
        tk = b["ticker"]
        p = pos.setdefault(tk, dict(stueck=0.0, kosten=0.0, name=b.get("name", tk), realisiert=0.0))
        if typ in ("kauf", "sparplan"):
            if typ == "sparplan":
                zufluss[t] += b["betrag"]
                bar[t] += b["betrag"]
            bar[t] -= b["stueck"] * b["kurs"] + b["gebuehr"]
            p["stueck"] += b["stueck"]
            p["kosten"] += b["stueck"] * b["kurs"] + b["gebuehr"]
            stueck.loc[t, tk] += b["stueck"]
        elif typ == "verkauf":
            n = min(b["stueck"], p["stueck"])
            if n <= 0:
                continue
            anteil_kosten = p["kosten"] * n / p["stueck"]
            erloes = n * b["kurs"] - b["gebuehr"]
            p["realisiert"] += erloes - anteil_kosten
            realisiert += erloes - anteil_kosten
            steuer_basis[b["datum"][:4]] = steuer_basis.get(b["datum"][:4], 0.0) + erloes - anteil_kosten
            p["kosten"] -= anteil_kosten
            p["stueck"] -= n
            bar[t] += erloes
            stueck.loc[t, tk] -= n
        gebuehren += b.get("gebuehr", 0.0)
    bestand = stueck.cumsum()
    # Dividenden: Stückzahl am Tag vor dem Ex-Tag mal Dividende, als Bargeld gutgeschrieben (vor Steuern)
    dividenden = 0.0
    for tk in [t for t in bestand.columns if t in pos]:
        for ex, betrag in dividenden_eur(tk, idx[0]).items():
            i = idx.searchsorted(ex)
            if i == 0 or i >= len(idx):
                continue
            n = float(bestand[tk].iloc[i - 1])
            if n > 1e-9 and betrag > 0:
                bar.iloc[i] += n * betrag
                dividenden += n * betrag
                steuer_basis[str(idx[i].year)] = steuer_basis.get(str(idx[i].year), 0.0) + n * betrag
                pos[tk]["dividenden"] = pos[tk].get("dividenden", 0.0) + n * betrag
                alle.append(dict(id=f"div-{tk}-{idx[i]:%Y%m%d}", datum=idx[i].strftime("%Y-%m-%d"), typ="dividende", ticker=tk,
                                 name=pos[tk]["name"], stueck=n, kurs=float(betrag), gebuehr=0.0, betrag=n * betrag))
    alle.sort(key=buchung_reihenfolge)
    depotwert = (bestand * preise.fillna(0.0)).sum(axis=1)
    barwert = bar.cumsum()
    wert = depotwert + barwert
    einzahlungen = zufluss.cumsum()

    # Zeitgewichtete Rendite (Ein- und Auszahlungen herausgerechnet) -> vergleichbar mit der Benchmark
    vorher = wert.shift(1)
    tr = ((wert - zufluss) / vorher - 1).fillna(0.0)
    tr[vorher <= 0] = 0.0
    rendite_kurve = (1 + tr).cumprod() * 100
    bm_kurs = preise[bm].ffill().bfill()
    benchmark_kurve = bm_kurs / bm_kurs.iloc[0] * 100
    # Was wäre, wenn jede Einzahlung sofort in die Benchmark geflossen wäre?
    bm_anteile = (zufluss / bm_kurs).cumsum()
    benchmark_wert = bm_anteile * bm_kurs

    letzte = preise.iloc[-1]

    def _vorher(tk):   # letzter abweichender Kurs, damit Feiertage nicht als „0 %“ erscheinen
        s_ = preise[tk].dropna()
        anders = s_[(s_ - s_.iloc[-1]).abs() > 1e-9]
        return float(anders.iloc[-1]) if len(anders) else float(s_.iloc[-1])
    positionen = []
    for tk, p in pos.items():
        if p["stueck"] <= 1e-9:
            continue
        kurs = float(letzte[tk])
        w = p["stueck"] * kurs
        positionen.append(dict(ticker=tk, name=p["name"], stueck=p["stueck"], einstand=p["kosten"] / p["stueck"], kurs=kurs,
                               wert=w, gewinn=w - p["kosten"], gewinn_pct=(w / p["kosten"] - 1) if p["kosten"] else None,
                               heute_pct=(kurs / _vorher(tk) - 1) if _vorher(tk) else None,
                               anteil=w / float(wert.iloc[-1]) if float(wert.iloc[-1]) else 0.0))
    positionen.sort(key=lambda x: -x["wert"])
    jahre = max((idx[-1] - idx[0]).days / 365.25, 1 / 365.25)
    w_end, e_end = float(wert.iloc[-1]), float(einzahlungen.iloc[-1])
    jv = len(wert) - 2
    while jv > 0 and abs(float(wert.iloc[jv]) - w_end) < 0.005:
        jv -= 1
    jv = max(jv, 0)
    zu_seit = float(zufluss.iloc[jv + 1:].sum())
    kz = dict(wert=w_end, bar=float(barwert.iloc[-1]), investiert=float(depotwert.iloc[-1]), einzahlungen=e_end,
              gewinn=w_end - e_end, gewinn_pct=(w_end / e_end - 1) if e_end else None,
              heute=float(w_end - wert.iloc[jv] - zu_seit) if len(wert) > 1 else 0.0,
              heute_pct=float((w_end - zu_seit) / wert.iloc[jv] - 1) if len(wert) > 1 and wert.iloc[jv] > 0 else None,
              twr=float(rendite_kurve.iloc[-1] / 100 - 1),
              twr_pa=float((rendite_kurve.iloc[-1] / 100) ** (1 / jahre) - 1) if jahre >= 1 else None,
              benchmark=float(benchmark_kurve.iloc[-1] / 100 - 1), benchmark_wert=float(benchmark_wert.iloc[-1]),
              maxdd=float((rendite_kurve / rendite_kurve.cummax() - 1).min()), realisiert=realisiert, gebuehren=gebuehren, dividenden=dividenden,
              steuer=steuer_schaetzen(steuer_basis),
              stand=idx[-1])
    verlauf = pd.DataFrame(dict(wert=wert, bar=barwert, depot=depotwert, einzahlungen=einzahlungen, rendite_kurve=rendite_kurve,
                                benchmark_kurve=benchmark_kurve, benchmark_wert=benchmark_wert))
    return dict(verlauf=verlauf, positionen=positionen, buchungen=alle, kennzahlen=kz, preise=preise)


def letzter_kurs_eur(ticker, datum=None):
    """Schlusskurs in Euro am Tag `datum` (oder am letzten Handelstag davor). Ohne Datum: aktuellster Kurs."""
    ab = pd.Timestamp(datum) - pd.Timedelta(days=12) if datum else pd.Timestamp.today() - pd.Timedelta(days=12)
    p = kurse_eur([ticker], ab)
    if not len(p):
        return None, None
    s = p[ticker].dropna()
    if datum:
        s = s[s.index <= pd.Timestamp(datum)]
    if not len(s):
        return None, None
    return float(s.iloc[-1]), s.index[-1]



# ---------------------------------------------------------------- Steuersimulation (wie die Steuerübersicht einer deutschen Bank)
# Basiszins für die Vorabpauschale (BMF, jeweils zum ersten Arbeitstag des Jahres), negative Werte zählen als 0
BASISZINS = {2018: 0.0087, 2019: 0.0052, 2020: 0.0007, 2021: 0.0, 2022: 0.0, 2023: 0.0255, 2024: 0.0229, 2025: 0.0253, 2026: 0.0320}
# Quellensteuer auf Dividenden nach Börsenplatz (vereinfacht: Sitzland = Börsenland). Anrechenbar sind höchstens 15 %.
QUELLENSTEUER = {"": 0.15, ".SW": 0.35, ".PA": 0.25, ".AS": 0.15, ".MI": 0.26, ".MC": 0.19, ".L": 0.0, ".TO": 0.25, ".CO": 0.27,
                 ".HE": 0.35, ".ST": 0.30, ".OL": 0.25, ".BR": 0.30, ".VI": 0.275, ".LS": 0.25, ".IR": 0.25, ".T": 0.15315, ".HK": 0.0,
                 ".AX": 0.30, ".DE": 0.0, ".F": 0.0}
QST_LAENDER = {".SW": "Schweiz", ".PA": "Frankreich", ".MI": "Italien", ".MC": "Spanien", ".TO": "Kanada", ".CO": "Dänemark",
               ".HE": "Finnland", ".ST": "Schweden", ".OL": "Norwegen", ".BR": "Belgien", ".VI": "Österreich", ".LS": "Portugal",
               ".IR": "Irland", ".AX": "Australien", ".T": "Japan"}
_STEUERART = {}


def steuer_art(ticker, name=""):
    """Steuerliche Einordnung: kat = aktie | fonds | privat | sonst, tf = Teilfreistellung, thes = thesaurierend, qst = Quellensteuer."""
    if ticker in _STEUERART:
        return _STEUERART[ticker]
    t = ticker.upper()
    info = {}
    if not (t.endswith("-EUR") or t.endswith("-USD")):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                info = yf.Ticker(ticker).info or {}
            except Exception:
                info = {}
    n = " ".join(str(x or "") for x in (name, info.get("longName"), info.get("shortName"))).upper()
    qt = info.get("quoteType", "")
    if t.endswith("-EUR") or t.endswith("-USD") or qt == "CRYPTOCURRENCY":
        a = dict(kat="privat", tf=0.0, thes=False, qst=0.0, text="Krypto: privates Veräußerungsgeschäft, nach 1 Jahr steuerfrei")
    elif t.split(".")[0] in ("4GLD", "EWG2") or "XETRA-GOLD" in n or "EUWAX GOLD" in n:
        a = dict(kat="privat", tf=0.0, thes=False, qst=0.0, text="Gold mit Lieferanspruch: nach 1 Jahr steuerfrei")
    elif qt in ("ETF", "MUTUALFUND") or " ETF" in n or "UCITS" in n:
        rente = any(w in n for w in ("BOND", "TREASURY", "GOVT", "AGGREGATE", "MONEY MARKET", "GELDMARKT", "OVERNIGHT", "ANLEIHE", "RENTEN"))
        thes = any(w in n for w in ("ACC", " 1C", "(C)", "ACCUMULAT", "THESAUR", "CAPITALISATION"))
        a = dict(kat="fonds", tf=0.0 if rente else 0.30, thes=thes, qst=0.0,
                 text=("Rentenfonds" if rente else "Aktienfonds, 30 % steuerfrei (Teilfreistellung)") + (", thesaurierend" if thes else ", ausschüttend"))
    elif "ETC" in n or "ETN" in n:
        a = dict(kat="sonst", tf=0.0, thes=False, qst=0.0, text="ETC: normale Kapitalerträge")
    else:
        endung = "." + t.rsplit(".", 1)[1] if "." in t else ""
        a = dict(kat="aktie", tf=0.0, thes=False, qst=QUELLENSTEUER.get(endung, 0.15), land=QST_LAENDER.get(endung, "USA" if not endung else ""),
                 text="Aktie")
    _STEUERART[ticker] = a
    return a


def _kapest_saetze(kirche):
    """Abgeltungsteuer, Soli und Kirchensteuer je Euro Bemessungsgrundlage (§ 32d EStG)."""
    k = float(kirche or 0.0)
    kap = 1 / (4 + k)
    return kap, kap * 0.055, kap * k


def steuer_simulation(d, R, freistellung=None, kirche=None, extra=None, arten=None):
    """Spielt die Steuer des Musterdepots Buchung für Buchung durch, so wie eine deutsche Bank sie abführt:
    FIFO bei Verkäufen, Teilfreistellung bei Aktienfonds, Vorabpauschale bei thesaurierenden Fonds,
    Aktienverlusttopf und allgemeiner Verlusttopf, Freistellungsauftrag, Quellensteuer-Anrechnung, Erstattung bei späteren Verlusten.
    extra: zusätzliche (gedachte) Buchungen, z. B. ein Verkauf zum Durchrechnen.
    Liefert dict(jahre={jahr: {...}}, buchungen=[...], privat=[...], quellensteuer_zurueck=[...], lose={ticker: [...]})."""
    fsa_basis = float(d.get("freistellung", 1000.0) if freistellung is None else freistellung)
    kirche = float(d.get("kirche", 0.0) if kirche is None else kirche)
    kap_s, soli_s, kist_s = _kapest_saetze(kirche)
    preise = R.get("preise")
    arten = arten or {}

    def art(tk, name=""):
        if tk not in arten:
            arten[tk] = steuer_art(tk, name)
        return arten[tk]

    ereignisse = [dict(b) for b in R["buchungen"] if b["typ"] in ("kauf", "sparplan", "verkauf", "dividende")] + [dict(b) for b in (extra or [])]
    # Vorabpauschale: am ersten Handelstag jedes Jahres für das Vorjahr
    if preise is not None and len(preise):
        jahre_ = sorted(set(preise.index.year))
        for j in jahre_[1:] + [jahre_[-1] + 1]:
            vj = j - 1
            if BASISZINS.get(vj, 0) <= 0:
                continue
            ereignisse.append(dict(id=f"vp{vj}", datum=f"{j}-01-02", typ="vorabpauschale", jahr_fuer=vj, geschaetzt=j > dt.date.today().year
                                   or (j == dt.date.today().year and dt.date.today() < dt.date(j, 1, 2))))
    ereignisse.sort(key=lambda b: (b["datum"], {"vorabpauschale": -1}.get(b["typ"], _TYP_RANG.get(b["typ"], 2)),
                                   int(b["id"]) if str(b.get("id", "")).isdigit() else 0, str(b.get("id", ""))))

    lose = {}            # ticker -> Liste [stueck, kosten_je_stueck, datum, vp_je_stueck]
    topf_aktie, topf_sonst = 0.0, 0.0     # Verlusttöpfe (positive Zahlen), werden ins nächste Jahr übertragen
    jahre, buchungen, privat, qst_zurueck = {}, [], [], []
    ausschuettung_jahr = {}  # (ticker, jahr) -> Ausschüttung je Stück, mindert die Vorabpauschale

    def jahr_neu(j):
        if j not in jahre:
            jahre[j] = dict(aktien_gewinne=0.0, aktien_verluste=0.0, sonst_ertraege=0.0, sonst_verluste=0.0, dividenden=0.0,
                            vorabpauschale=0.0, fonds_gewinne=0.0, steuerfrei_tf=0.0, qst_anrechenbar=0.0, qst_gezahlt=0.0,
                            topf_aktie_start=topf_aktie, topf_sonst_start=topf_sonst, steuer=0.0, kapest=0.0, soli=0.0, kist=0.0,
                            erstattungen=0.0, gezahlt=0.0, fsa=fsa_basis if j >= 2023 else fsa_basis * 0.801, privat_gewinn=0.0)
        return jahre[j]

    def jahressteuer(J):
        """Steuer des Jahres aus den Summen (Verrechnungsreihenfolge wie bei der Bank)."""
        a = J["aktien_gewinne"] - J["aktien_verluste"] - J["topf_aktie_start"]
        s = J["sonst_ertraege"] - J["sonst_verluste"] - J["topf_sonst_start"]
        rest_a = max(-a, 0.0)
        a = max(a, 0.0)
        if s < 0:            # allgemeine Verluste dürfen auch Aktiengewinne mindern, Aktienverluste aber nur Aktiengewinne
            nutz = min(-s, a)
            a -= nutz
            s += nutz
        rest_s = max(-s, 0.0)
        s = max(s, 0.0)
        ertrag = a + s
        fsa_genutzt = min(ertrag, J["fsa"])
        bem = ertrag - fsa_genutzt
        kap = bem * kap_s
        anr = min(J["qst_anrechenbar"], kap)
        kap -= anr
        soli = kap * 0.055
        kist = kap * kirche
        return dict(steuer=kap + soli + kist, kapest=kap, soli=soli, kist=kist, fsa_genutzt=fsa_genutzt, bemessung=bem,
                    rest_aktie=rest_a, rest_sonst=rest_s, qst_angerechnet=anr, ertrag=ertrag)

    aktuelles_jahr = None
    for b in ereignisse:
        j = int(b["datum"][:4])
        if aktuelles_jahr is not None and j != aktuelles_jahr:
            # Jahreswechsel: Restverluste wandern in die Töpfe des neuen Jahres
            e_ = jahressteuer(jahre[aktuelles_jahr])
            topf_aktie, topf_sonst = e_["rest_aktie"], e_["rest_sonst"]
        aktuelles_jahr = j
        J = jahr_neu(j)
        vorher = J["steuer"]
        tk = b.get("ticker", "")
        anlass, ertrag_txt = "", 0.0
        if b["typ"] in ("kauf", "sparplan"):
            kosten = (b["stueck"] * b["kurs"] + b.get("gebuehr", 0.0)) / b["stueck"] if b["stueck"] else 0.0
            lose.setdefault(tk, []).append([b["stueck"], kosten, b["datum"], 0.0])
            continue
        a_ = art(tk, b.get("name", ""))
        if b["typ"] == "verkauf":
            rest = b["stueck"]
            erloes_je = b["kurs"] - (b.get("gebuehr", 0.0) / b["stueck"] if b["stueck"] else 0.0)
            gewinn, gewinn_privat_frei, gewinn_privat_pflicht = 0.0, 0.0, 0.0
            while rest > 1e-9 and lose.get(tk):
                los = lose[tk][0]
                n = min(rest, los[0])
                g = n * (erloes_je - los[1] - los[3])
                if a_["kat"] == "privat":
                    jahr_frei = (pd.Timestamp(b["datum"]) - pd.Timestamp(los[2])).days > 365
                    if jahr_frei:
                        gewinn_privat_frei += g
                    else:
                        gewinn_privat_pflicht += g
                else:
                    gewinn += g
                los[0] -= n
                rest -= n
                if los[0] <= 1e-9:
                    lose[tk].pop(0)
            if a_["kat"] == "privat":
                J["privat_gewinn"] += gewinn_privat_pflicht
                privat.append(dict(datum=b["datum"], ticker=tk, name=b.get("name", tk), steuerfrei=gewinn_privat_frei, pflichtig=gewinn_privat_pflicht,
                                   gedacht=b.get("gedacht", False)))
                continue
            if a_["kat"] == "aktie":
                if gewinn >= 0:
                    J["aktien_gewinne"] += gewinn
                else:
                    J["aktien_verluste"] += -gewinn
                anlass, ertrag_txt = "Verkauf (Aktie)", gewinn
            else:
                steuerpflichtig = gewinn * (1 - a_["tf"])
                J["steuerfrei_tf"] += gewinn * a_["tf"] if gewinn > 0 else 0.0
                if a_["kat"] == "fonds":
                    J["fonds_gewinne"] += steuerpflichtig
                if steuerpflichtig >= 0:
                    J["sonst_ertraege"] += steuerpflichtig
                else:
                    J["sonst_verluste"] += -steuerpflichtig
                anlass, ertrag_txt = "Verkauf (Fonds)" if a_["kat"] == "fonds" else "Verkauf", steuerpflichtig
        elif b["typ"] == "dividende":
            brutto = b["betrag"]
            if a_["kat"] == "fonds":
                steuerpflichtig = brutto * (1 - a_["tf"])
                J["steuerfrei_tf"] += brutto * a_["tf"]
                ausschuettung_jahr[(tk, j)] = ausschuettung_jahr.get((tk, j), 0.0) + b.get("kurs", 0.0)
            else:
                steuerpflichtig = brutto
                q = a_.get("qst", 0.0)
                if q > 0:
                    J["qst_gezahlt"] += brutto * q
                    J["qst_anrechenbar"] += brutto * min(q, 0.15)
                    if q > 0.15:
                        qst_zurueck.append(dict(datum=b["datum"], ticker=tk, name=b.get("name", tk), land=a_.get("land", ""),
                                                betrag=brutto * (q - 0.15), satz=q))
            J["sonst_ertraege"] += steuerpflichtig
            J["dividenden"] += steuerpflichtig
            anlass, ertrag_txt = "Dividende" if a_["kat"] != "fonds" else "Ausschüttung", steuerpflichtig
        elif b["typ"] == "vorabpauschale":
            vj, bz = b["jahr_fuer"], BASISZINS.get(b["jahr_fuer"], 0.0)
            summe, vp_namen = 0.0, []
            for tk2, ls in lose.items():
                a2 = art(tk2)
                if a2["kat"] != "fonds" or not a2["thes"] or preise is None or tk2 not in preise:
                    continue
                s_ = preise[tk2]
                s_vj = s_[s_.index.year == vj].dropna()
                s_vor = s_[s_.index.year < vj].dropna()
                if not len(s_vj):
                    continue
                p_start = float(s_vor.iloc[-1]) if len(s_vor) else float(s_vj.iloc[0])
                p_ende = float(s_vj.iloc[-1])
                aus = ausschuettung_jahr.get((tk2, vj), 0.0)
                for los in ls:
                    if los[0] <= 1e-9 or int(los[2][:4]) > vj:
                        continue
                    monate = 12 if int(los[2][:4]) < vj else 13 - int(los[2][5:7])
                    basisertrag = p_start * bz * 0.7 * monate / 12
                    vp = max(min(basisertrag, max(p_ende - p_start + aus, 0.0)) - aus, 0.0)
                    los[3] += vp           # schon versteuerte Vorabpauschale mindert später den Verkaufsgewinn
                    summe += vp * los[0] * (1 - a2["tf"])
                    if vp > 0 and tk2 not in vp_namen:
                        vp_namen.append(tk2)
            if summe <= 0.005:
                continue
            J["sonst_ertraege"] += summe
            J["vorabpauschale"] += summe
            anlass, ertrag_txt = f"Vorabpauschale {vj}" + (" (geschätzt)" if b.get("geschaetzt") else ""), summe
            namen_ = {x.get("ticker"): x.get("name") for x in R.get("buchungen", []) if x.get("ticker")}
            b = dict(b, name=", ".join(namen_.get(t_) or t_ for t_ in vp_namen))
        else:
            continue
        e_ = jahressteuer(J)
        for k_ in ("steuer", "kapest", "soli", "kist"):
            J[k_] = e_[k_]
        delta = J["steuer"] - vorher
        if delta > 0.005:
            J["gezahlt"] += delta
        elif delta < -0.005:
            J["erstattungen"] += -delta
        buchungen.append(dict(datum=b["datum"], anlass=anlass, ticker=tk, name=b.get("name", tk), ertrag=ertrag_txt, steuer=delta,
                              gedacht=b.get("gedacht", False)))
    for j, J in jahre.items():
        e_ = jahressteuer(J)
        J.update(fsa_genutzt=e_["fsa_genutzt"], bemessung=e_["bemessung"], topf_aktie_ende=e_["rest_aktie"] + 0.0, topf_sonst_ende=e_["rest_sonst"] + 0.0,
                 qst_angerechnet=e_["qst_angerechnet"], ertrag=e_["ertrag"])
    return dict(jahre=jahre, buchungen=buchungen, privat=privat, quellensteuer_zurueck=qst_zurueck, lose=lose,
                saetze=dict(kapest=kap_s, soli=soli_s, kist=kist_s, gesamt=(kap_s + soli_s + kist_s)))


def steuer_verkauf_vorab(d, R, ticker, stueck, kurs, datum=None, arten=None):
    """Wie die Steuersimulation in der Ordermaske: Was kostet dieser Verkauf heute an Steuern?"""
    datum = datum or dt.date.today().isoformat()
    name = next((p["name"] for p in R["positionen"] if p["ticker"] == ticker), ticker)
    ohne = steuer_simulation(d, R, arten=arten)
    mit = steuer_simulation(d, R, extra=[dict(id="999999998", datum=datum, typ="verkauf", ticker=ticker, name=name, stueck=float(stueck),
                                              kurs=float(kurs), gebuehr=float(d.get("gebuehr", 0.0)), gedacht=True)], arten=arten)
    b = next((x for x in mit["buchungen"] if x.get("gedacht")), None)
    p = next((x for x in mit["privat"] if x.get("gedacht")), None)
    j = int(datum[:4])
    J0, J1 = ohne["jahre"].get(j, {}), mit["jahre"].get(j, {})
    erloes = float(stueck) * float(kurs) - float(d.get("gebuehr", 0.0))
    steuer = (b["steuer"] if b else 0.0)
    return dict(erloes=erloes, ertrag=(b["ertrag"] if b else None), steuer=steuer, netto=erloes - steuer,
                privat=p, fsa_vorher=J0.get("fsa", 0) - J0.get("fsa_genutzt", 0), fsa_nachher=J1.get("fsa", 0) - J1.get("fsa_genutzt", 0),
                topf_aktie_nachher=J1.get("topf_aktie_ende", 0.0), topf_sonst_nachher=J1.get("topf_sonst_ende", 0.0), art=steuer_art(ticker, name))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Analyse-Tool für Aktien und ETFs")
    ap.add_argument("ziel", help="Ticker (z.B. SAP.DE), Firmenname oder 'hamster'")
    ap.add_argument("--frei", type=float, help="verfügbares Geld in Euro für Einzelkäufe")
    ap.add_argument("--news", type=int, choices=range(-2, 3), help="Nachrichtenlage von -2 (sehr negativ) bis +2 (sehr positiv)")
    a = ap.parse_args()
    if a.ziel.lower() == "hamster":
        hamster()
    elif a.ziel.lower() == "screener":
        df = screener(fortschritt=lambda n, g, t: print(f"[{n}/{g}] {t}", file=sys.stderr))
        os.makedirs(REPORT_DIR, exist_ok=True)
        df.to_json(os.path.join(REPORT_DIR, f"screener_{dt.date.today():%Y-%m-%d}.json"), orient="records", force_ascii=False)
        print(df[["ticker", "name", "urteil", "note", "ampel", "ueber_200"]].head(25).to_string())
    else:
        analyse(a.ziel, a.frei, a.news)


# ================================================================ Vorschau-Add-ons (27.12.)
# Notenverlauf, Terminkalender, Direktvergleich, ETF-Überschneidung, Wochenbericht, echtes Depot per CSV

# ---------------------------------------------------------------- Notenverlauf
STANDARD_GEWICHTE_AKTIE = {"Bewertung": 25, "Profitabilität": 15, "Wachstum": 30, "Bilanz": 5, "Kurstrend": 20, "Analysten": 5}
GEWICHTE_GEAENDERT = "2026-12-27"   # ab hier gelten die neuen Standard-Gewichte


def screener_dateien():
    import glob
    return sorted(glob.glob(os.path.join(REPORT_DIR, "screener_*.json")))


_VERLAUF_CACHE = {}


def screener_verlauf():
    """Alle gespeicherten Tages-Ranglisten als eine Tabelle (eine Zeile je Titel und Tag).
    Die Note wird aus den gespeicherten Teilnoten mit den heutigen Standard-Gewichten neu gerechnet,
    damit alte und neue Tage vergleichbar sind."""
    dateien = screener_dateien()
    key = tuple((d, os.path.getmtime(d)) for d in dateien)
    if _VERLAUF_CACHE.get("key") == key:
        return _VERLAUF_CACHE["df"]
    zeilen = []
    for d in dateien:
        datum = os.path.basename(d)[9:19]
        try:
            with open(d, encoding="utf-8") as f:
                liste = _json.load(f)
        except Exception:
            continue
        for x in liste:
            teil = x.get("teil") or {}
            neu = note_mit_gewichten(teil, STANDARD_GEWICHTE_AKTIE) if set(teil) <= set(STANDARD_GEWICHTE_AKTIE) else None
            note = round(neu) if neu is not None else x.get("note")
            if note is None:
                continue
            sig = {"ueber": bool(x.get("ueber_200"))} if x.get("ueber_200") is not None else None
            urteil, _ = urteil_bestimmen(note, x.get("abdeckung") or 0, sig)
            zeilen.append(dict(datum=datum, ticker=x["ticker"], name=x.get("name"), note=note, note_damals=x.get("note"),
                               urteil=urteil, urteil_damals=x.get("urteil"), kurs=x.get("kurs"), ueber_200=x.get("ueber_200"),
                               abstand_200=x.get("abstand_200"), ampel=x.get("ampel"), **{f"t_{k}": v for k, v in teil.items()}))
    df = pd.DataFrame(zeilen)
    if len(df):
        df["datum"] = pd.to_datetime(df["datum"])
    _VERLAUF_CACHE.update(key=key, df=df)
    return df


def notenverlauf(ticker):
    """Verlauf der Note eines Titels aus den Tages-Ranglisten (leer, wenn er nicht in der Rangliste ist)."""
    df = screener_verlauf()
    if not len(df):
        return df
    return df[df.ticker == ticker].sort_values("datum").reset_index(drop=True)


def notenverlauf_text(v):
    """Ein Satz, was sich getan hat."""
    if len(v) < 2:
        return "Noch zu wenig Tage gespeichert."
    a, b = v.iloc[0], v.iloc[-1]
    d = int(b.note - a.note)
    satz = (f"Seit {a.datum:%d.%m.} ist die Note von {a.note:.0f} auf {b.note:.0f} "
            + ("gestiegen" if d > 0 else "gefallen" if d < 0 else "gleich geblieben") + ".")
    wechsel = v[v.urteil != v.urteil.shift()].iloc[1:]
    if len(wechsel):
        w = wechsel.iloc[-1]
        satz += f" Letzter Wechsel des Ergebnisses am {w.datum:%d.%m.}: jetzt {URTEIL_TEXT.get(w.urteil, w.urteil)}."
    # Welche Teilnote hat sich am stärksten bewegt?
    teile = [c for c in v.columns if c.startswith("t_")]
    bew = {c[2:]: (b[c] - a[c]) for c in teile if pd.notna(a.get(c)) and pd.notna(b.get(c))}
    if bew:
        g, x = max(bew.items(), key=lambda kv: abs(kv[1]))
        if abs(x) >= 5:
            satz += f" Am meisten bewegt hat sich {g} ({x:+.0f} Punkte)."
    return satz


URTEIL_TEXT = {"KAUFKANDIDAT": "Kaufkandidat", "BEOBACHTEN": "Beobachten", "FINGER WEG": "Finger weg",
               "ZU WENIG DATEN": "Zu wenig Daten", "WARTEN AUF TREND": "Warten auf Trend"}


def urteil_wechsel(tage=7):
    """Titel, deren Ergebnis sich in den letzten `tage` Kalendertagen geändert hat."""
    df = screener_verlauf()
    if not len(df):
        return []
    ende = df.datum.max()
    jetzt = df[df.datum == ende].set_index("ticker")
    frueher = df[df.datum <= ende - pd.Timedelta(days=tage)]
    if not len(frueher):
        frueher = df[df.datum == df.datum.min()]
    vorher = frueher[frueher.datum == frueher.datum.max()].set_index("ticker")
    out = []
    for t, z in jetzt.iterrows():
        if t in vorher.index and vorher.loc[t, "urteil"] != z.urteil:
            out.append(dict(ticker=t, name=z["name"], von=vorher.loc[t, "urteil"], nach=z.urteil,
                            note_von=int(vorher.loc[t, "note"]), note_nach=int(z.note), seit=vorher.loc[t, "datum"].date().isoformat()))
    rang = {"KAUFKANDIDAT": 0, "WARTEN AUF TREND": 1, "BEOBACHTEN": 2, "FINGER WEG": 3, "ZU WENIG DATEN": 4}
    return sorted(out, key=lambda x: (rang.get(x["nach"], 9), -x["note_nach"]))


def notenverlauf_web():
    """Kompakter Verlauf für die iPad-Seite: Datumsliste und je Titel die Noten (None, wo er fehlt)."""
    df = screener_verlauf()
    if not len(df):
        return {}
    daten = sorted(df.datum.unique())
    piv = df.pivot_table(index="ticker", columns="datum", values="note", aggfunc="last").reindex(columns=daten)
    return dict(d=[pd.Timestamp(x).strftime("%Y-%m-%d") for x in daten],
                n={t: [None if pd.isna(v) else int(v) for v in row] for t, row in piv.iterrows()},
                wechsel=urteil_wechsel(7), geaendert=GEWICHTE_GEAENDERT)


# ---------------------------------------------------------------- Terminkalender
_TERMINE = {}


def termine(ticker):
    """Nächste Termine eines Werts von Yahoo: Quartalszahlen, Ex-Dividende, Dividendenzahlung."""
    if ticker in _TERMINE and time.time() - _TERMINE[ticker][0] < 6 * 3600:
        return _TERMINE[ticker][1]
    out = []
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            c = yf.Ticker(ticker).calendar or {}
    except Exception:
        c = {}

    def _datum(x):
        if isinstance(x, (list, tuple)):
            x = x[0] if x else None
        try:
            return pd.Timestamp(x).date() if x is not None else None
        except Exception:
            return None
    e_ = _datum(c.get("Earnings Date"))
    if e_:
        out.append(dict(datum=e_.isoformat(), art="zahlen", text="Quartalszahlen", geschaetzt=bool(c.get("Is Earnings Date Estimate")),
                        info=(f"Erwarteter Gewinn je Aktie {c['Earnings Average']:.2f}".replace(".", ",") if isinstance(c.get("Earnings Average"), (int, float)) else "")))
    x_ = _datum(c.get("Ex-Dividend Date"))
    if x_:
        out.append(dict(datum=x_.isoformat(), art="exdiv", text="Ex-Dividende", geschaetzt=False,
                        info="Wer am Vortag hält, bekommt die Dividende"))
    z_ = _datum(c.get("Dividend Date"))
    if z_:
        out.append(dict(datum=z_.isoformat(), art="zahltag", text="Dividende wird gezahlt", geschaetzt=False, info=""))
    _TERMINE[ticker] = (time.time(), out)
    return out


def terminkalender(werte, tage_zurueck=7, tage_vor=120):
    """Termine für eine Liste von (ticker, name, quelle). Sortiert, nur im Fenster.
    Liegt ein Ex-Tag in der Vergangenheit, schätzt die Funktion den nächsten aus dem Abstand der letzten Dividenden nicht,
    sondern lässt ihn weg (Yahoo liefert oft nur den letzten)."""
    heute = dt.date.today()
    alle = []
    for t, name, quelle in werte:
        for x in termine(t):
            d = dt.date.fromisoformat(x["datum"])
            if heute - dt.timedelta(days=tage_zurueck) <= d <= heute + dt.timedelta(days=tage_vor):
                alle.append(dict(x, ticker=t, name=name, quelle=quelle, tage=(d - heute).days))
    return sorted(alle, key=lambda x: (x["datum"], x["name"] or ""))


# ---------------------------------------------------------------- ETF-Überschneidung
_FONDS = {}
SEKTOR_DE = {"technology": "Technologie", "financial_services": "Finanzen", "healthcare": "Gesundheit", "consumer_cyclical": "Konsum (zyklisch)",
             "communication_services": "Kommunikation", "industrials": "Industrie", "consumer_defensive": "Basiskonsum", "energy": "Energie",
             "basic_materials": "Rohstoffe", "realestate": "Immobilien", "utilities": "Versorger"}


def fonds_daten(ticker):
    """Top-10-Positionen und Branchen eines ETFs von Yahoo (Anteile 0..1)."""
    if ticker in _FONDS:
        return _FONDS[ticker]
    out = None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fd = yf.Ticker(ticker).funds_data
            th = fd.top_holdings
            top = {str(s): dict(name=str(r["Name"]), anteil=float(r["Holding Percent"])) for s, r in th.iterrows()} if th is not None and len(th) else {}
            sek = {k: float(v) for k, v in (fd.sector_weightings or {}).items() if v is not None}
        if top or sek:
            out = dict(top=top, sektoren=sek)
    except Exception:
        out = None
    _FONDS[ticker] = out
    return out


def etf_ueberschneidung(t1, t2):
    """Wie ähnlich sind zwei ETFs? Auf Basis der Top 10 und der Branchenverteilung (mehr gibt Yahoo nicht her)."""
    a, b = fonds_daten(t1), fonds_daten(t2)
    if not a or not b:
        return None
    gemeinsam = []
    for s in set(a["top"]) & set(b["top"]):
        gemeinsam.append(dict(symbol=s, name=a["top"][s]["name"], a=a["top"][s]["anteil"], b=b["top"][s]["anteil"],
                              beide=min(a["top"][s]["anteil"], b["top"][s]["anteil"])))
    gemeinsam.sort(key=lambda x: -x["beide"])
    nur_a = sorted([dict(symbol=s, **v) for s, v in a["top"].items() if s not in b["top"]], key=lambda x: -x["anteil"])
    nur_b = sorted([dict(symbol=s, **v) for s, v in b["top"].items() if s not in a["top"]], key=lambda x: -x["anteil"])
    sek = sorted(set(a["sektoren"]) | set(b["sektoren"]), key=lambda k: -(a["sektoren"].get(k, 0) + b["sektoren"].get(k, 0)))
    sektoren = [dict(name=SEKTOR_DE.get(k, k), a=a["sektoren"].get(k, 0.0), b=b["sektoren"].get(k, 0.0)) for k in sek]
    branchen_gleich = sum(min(x["a"], x["b"]) for x in sektoren)
    top_gleich = sum(x["beide"] for x in gemeinsam)
    if branchen_gleich >= .85 and len(gemeinsam) >= 7:
        urteil = "Sehr ähnlich. Beide zusammen bringen kaum mehr Streuung als einer allein."
    elif branchen_gleich >= .7 or len(gemeinsam) >= 5:
        urteil = "Deutliche Überschneidung. Die größten Positionen und Branchen sind ähnlich."
    elif len(gemeinsam) >= 2:
        urteil = "Teilweise Überschneidung. Die beiden ergänzen sich etwas."
    else:
        urteil = "Kaum Überschneidung bei den großen Positionen. Die beiden ergänzen sich gut."
    return dict(gemeinsam=gemeinsam, nur_a=nur_a, nur_b=nur_b, sektoren=sektoren, branchen_gleich=branchen_gleich,
                top_gleich=top_gleich, top_a=sum(v["anteil"] for v in a["top"].values()), top_b=sum(v["anteil"] for v in b["top"].values()),
                anzahl_gemeinsam=len(gemeinsam), urteil=urteil)


# ---------------------------------------------------------------- Wochenbericht
def wochenbericht(depot=None, merkliste=None, tage=7):
    """Kurzer Wochenrückblick als Dict (App und Datei nutzen dasselbe)."""
    heute = dt.date.today()
    out = dict(datum=heute.isoformat(), von=(heute - dt.timedelta(days=tage)).isoformat())
    # Depot
    if depot:
        try:
            R = depot_berechnen(depot)
            v = R["verlauf"]
            ende, e_ende = float(v["wert"].iloc[-1]), float(v["einzahlungen"].iloc[-1])
            vor = v[v.index <= pd.Timestamp(heute - dt.timedelta(days=tage))]
            a_ = vor.iloc[-1] if len(vor) else v.iloc[0]
            anfang, e_anf = float(a_["wert"]), float(a_["einzahlungen"])
            aend = (ende - anfang) - (e_ende - e_anf)   # Ein- und Auszahlungen zählen nicht als Gewinn
            pos = [dict(name=p_["name"], ticker=p_["ticker"], wert=p_["wert"], gewinn_pct=p_["gewinn_pct"] or 0.0) for p_ in R["positionen"]]
            out["depot"] = dict(wert=ende, anfang=anfang, aenderung=aend, aenderung_pct=aend / anfang if anfang else None,
                                einzahlungen_woche=e_ende - e_anf, positionen=pos, name=depot.get("name"))
        except Exception as err:
            out["depot"] = dict(fehler=str(err)[:200])
    # Signale aus den Ranglisten: 200-Tage-Linie gekreuzt
    df = screener_verlauf()
    sig = []
    if len(df):
        ende = df.datum.max()
        jetzt = df[df.datum == ende].set_index("ticker")
        alt = df[df.datum <= ende - pd.Timedelta(days=tage)]
        if len(alt):
            alt = alt[alt.datum == alt.datum.max()].set_index("ticker")
            for t, z in jetzt.iterrows():
                if t in alt.index and pd.notna(z.ueber_200) and pd.notna(alt.loc[t, "ueber_200"]) and bool(z.ueber_200) != bool(alt.loc[t, "ueber_200"]):
                    sig.append(dict(ticker=t, name=z["name"], richtung="über" if z.ueber_200 else "unter", note=int(z.note)))
        out["stand_rangliste"] = ende.date().isoformat()
        top = jetzt.sort_values("note", ascending=False).head(5)
        out["top5"] = [dict(ticker=t, name=z["name"], note=int(z.note), urteil=z.urteil) for t, z in top.iterrows()]
    out["signale_200"] = sorted(sig, key=lambda x: (x["richtung"] != "über", -x["note"]))
    out["wechsel"] = urteil_wechsel(tage)
    # Termine der nächsten 14 Tage für Depot und Merkliste
    werte = []
    if depot:
        try:
            for p_ in depot_berechnen(depot)["positionen"]:
                werte.append((p_["ticker"], p_["name"], "Depot"))
        except Exception:
            pass
    for m in merkliste or []:
        if not any(w[0] == m["ticker"] for w in werte):
            werte.append((m["ticker"], m.get("name") or m["ticker"], "Merkliste"))
    out["termine"] = terminkalender(werte, tage_zurueck=0, tage_vor=14)
    return out


def wochenbericht_text(b):
    """Der Bericht als Markdown-Text (zum Lesen, Speichern oder später zum Versenden)."""
    z = [f"# Wochenbericht vom {dt.date.fromisoformat(b['datum']):%d.%m.%Y}", ""]
    d = b.get("depot")
    if d and "fehler" not in d:
        z.append("## Dein Depot")
        if d.get("aenderung") is not None:
            z.append(f"Wert {fmt_eur(d['wert'])}, in der Woche {fmt_eur(d['aenderung'], True)} ({pct_de(d['aenderung_pct'])})"
                     + (f", dazu {fmt_eur(d['einzahlungen_woche'])} eingezahlt." if abs(d.get('einzahlungen_woche') or 0) > 0.005 else "."))
        else:
            z.append(f"Wert {fmt_eur(d['wert'])}.")
        for p_ in sorted(d["positionen"], key=lambda x: -x["wert"]):
            z.append(f"- {p_['name']}: {fmt_eur(p_['wert'])} ({pct_de(p_['gewinn_pct'])} seit Kauf)")
        z.append("")
    z.append("## Neue Signale an der 200-Tage-Linie")
    if b["signale_200"]:
        for s in b["signale_200"]:
            z.append(f"- {s['name']} ist {s['richtung']} die 200-Tage-Linie gegangen (Note {s['note']}).")
    else:
        z.append("- Keine neuen Signale diese Woche.")
    z.append("")
    z.append("## Ergebnis geändert")
    if b["wechsel"]:
        for w in b["wechsel"][:12]:
            z.append(f"- {w['name']}: {URTEIL_TEXT.get(w['von'], w['von'])} → {URTEIL_TEXT.get(w['nach'], w['nach'])} (Note {w['note_von']} → {w['note_nach']})")
        if len(b["wechsel"]) > 12:
            z.append(f"- und {len(b['wechsel']) - 12} weitere")
    else:
        z.append("- Keine Änderungen.")
    z.append("")
    if b.get("top5"):
        z.append(f"## Die 5 besten Noten (Stand {dt.date.fromisoformat(b['stand_rangliste']):%d.%m.})")
        for i, t in enumerate(b["top5"], 1):
            z.append(f"{i}. {t['name']}: Note {t['note']}, {URTEIL_TEXT.get(t['urteil'], t['urteil'])}")
        z.append("")
    z.append("## Termine der nächsten 14 Tage")
    if b["termine"]:
        for t in b["termine"]:
            z.append(f"- {dt.date.fromisoformat(t['datum']):%a %d.%m.}: {t['name']} ({t['quelle']}), {t['text']}" + (" (geschätzt)" if t.get("geschaetzt") else ""))
    else:
        z.append("- Keine Termine bei Depot und Merkliste.")
    z += ["", "_Automatisch erstellt vom Aktien-Check. Keine Anlageberatung._"]
    wt = {"Mon": "Mo", "Tue": "Di", "Wed": "Mi", "Thu": "Do", "Fri": "Fr", "Sat": "Sa", "Sun": "So"}
    txt = "\n".join(z)
    for en, de in wt.items():
        txt = txt.replace(en + " ", de + " ")
    return txt


def pct_de(x):
    return f"{x * 100:+.1f} %".replace(".", ",").replace("-", "−") if x is not None else "–"


def fmt_eur(x, vorzeichen=False):
    s = f"{abs(x):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return (("+" if x >= 0 else "−") if vorzeichen else ("−" if x < 0 else "")) + s + " €"


# ---------------------------------------------------------------- Echtes Depot per CSV
ECHTES_DEPOT_DATEI = os.path.join(REPORT_DIR, "echtes_depot.json")


def _zahl_de(x):
    """'1.234,56' / '1234.56' / '1,5' / '-12,30 €' -> float."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return None if (isinstance(x, float) and math.isnan(x)) else float(x)
    s = str(x).strip().replace("€", "").replace("EUR", "").replace("Stk.", "").replace("Stück", "").replace("\u00a0", "").replace(" ", "")
    s = s.replace("−", "-")
    if not s or s in ("-", "--"):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _datum_de(x):
    s = str(x or "").strip().split(" ")[0].split("T")[0]
    for f in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


SPALTEN = {
    "isin": ["isin"],
    "wkn": ["wkn"],
    "name": ["bezeichnung", "wertpapiername", "wertpapier", "name", "titel", "produkt", "instrument"],
    "stueck": ["stück/nom", "stück", "stueck", "anzahl", "nominale", "nominal", "menge", "bestand", "quantity", "shares"],
    "einstand_stk": ["einstandskurs", "kaufkurs", "durchschn", "ø-kaufkurs", "kaufpreis", "einstandspreis", "avg"],
    "einstand_ges": ["einstandswert", "kaufwert", "einstand gesamt", "investiert", "kaufsumme"],
    "kurs": ["kurs", "preis", "price", "ausführungskurs"],
    "betrag": ["betrag", "summe", "amount", "gesamt", "wert"],
    "datum": ["datum", "handelstag", "ausführungstag", "valuta", "date", "buchungstag", "schlusstag"],
    "typ": ["transaktionsart", "buchungsart", "geschäftsart", "art", "typ", "type", "transaktion", "richtung", "vorgang"],
    "gebuehr": ["gebühr", "gebuehr", "provision", "entgelt", "kosten", "fee"],
}


def _spalten_finden(kopf):
    """Ordnet Spaltenüberschriften den Feldern zu (Teilwort, Groß/klein egal). Jede Spalte nur einmal."""
    norm = [str(k).strip().lower() for k in kopf]
    out, belegt = {}, set()
    for feld in ["isin", "wkn", "einstand_ges", "einstand_stk", "stueck", "datum", "typ", "gebuehr", "name", "kurs", "betrag"]:
        for wort in SPALTEN[feld]:
            for i, k in enumerate(norm):
                if i not in belegt and (k == wort or wort in k):
                    out[feld] = i
                    belegt.add(i)
                    break
            if feld in out:
                break
    return out


def csv_lesen(roh):
    """Liest eine Bank-CSV (Text). Erkennt Trennzeichen, Kopfzeile, deutsches Zahlenformat
    und ob es eine Bestandsliste (Positionen) oder eine Umsatzliste (Käufe/Verkäufe) ist."""
    import csv
    import io
    if isinstance(roh, bytes):
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                roh = roh.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    zeilen_roh = [z for z in roh.splitlines() if z.strip()]
    if not zeilen_roh:
        raise ValueError("Die Datei ist leer.")
    probe = "\n".join(zeilen_roh[:30])
    trenner = max([";", "\t", ","], key=lambda t: probe.count(t))
    alle = list(csv.reader(io.StringIO("\n".join(zeilen_roh)), delimiter=trenner))
    # Kopfzeile: erste Zeile mit ISIN/WKN/Bezeichnung und mindestens 3 Spalten
    kopf_i = None
    for i, z in enumerate(alle[:40]):
        t = ";".join(z).lower()
        if len(z) >= 3 and any(w in t for w in ("isin", "wkn", "bezeichnung", "wertpapier")):
            kopf_i = i
            break
    if kopf_i is None:
        raise ValueError("Keine Kopfzeile mit ISIN, WKN oder Bezeichnung gefunden.")
    kopf = alle[kopf_i]
    sp = _spalten_finden(kopf)
    if "isin" not in sp and "wkn" not in sp and "name" not in sp:
        raise ValueError("Keine Spalte für ISIN, WKN oder Name gefunden.")
    if "stueck" not in sp:
        raise ValueError("Keine Spalte für die Stückzahl gefunden.")
    art = "umsaetze" if ("datum" in sp and "typ" in sp) else "bestand"
    eintraege = []
    for z in alle[kopf_i + 1:]:
        if len(z) < len(kopf) - 2:
            continue

        def feld(f):
            return z[sp[f]].strip() if f in sp and sp[f] < len(z) else None
        stk = _zahl_de(feld("stueck"))
        isin = (feld("isin") or "").upper() or None
        wkn = (feld("wkn") or "").upper() or None
        if not stk or not (isin or wkn or feld("name")):
            continue
        e = dict(isin=isin if isin and re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", isin) else None,
                 wkn=wkn if wkn and re.fullmatch(r"[A-Z0-9]{6}", wkn) else None, name=feld("name"), stueck=abs(stk))
        kurs = _zahl_de(feld("einstand_stk")) or _zahl_de(feld("kurs"))
        ges = _zahl_de(feld("einstand_ges")) or (_zahl_de(feld("betrag")) if art == "umsaetze" else None)
        if not kurs and ges:
            kurs = abs(ges) / abs(stk)
        e["kurs"] = kurs
        e["gebuehr"] = abs(_zahl_de(feld("gebuehr")) or 0.0)
        if art == "umsaetze":
            typ = (feld("typ") or "").lower()
            if any(w in typ for w in ("verkauf", "sell", "abgang")) or (stk < 0):
                e["typ"] = "verkauf"
            elif any(w in typ for w in ("kauf", "buy", "sparplan", "zugang", "einbuchung")):
                e["typ"] = "kauf"
            else:
                continue   # Dividenden, Gebühren usw. überspringen
            e["datum"] = _datum_de(feld("datum"))
            if not e["datum"]:
                continue
        eintraege.append(e)
    if not eintraege:
        raise ValueError("Keine Wertpapier-Zeilen erkannt.")
    return dict(art=art, spalten={f: kopf[i] for f, i in sp.items()}, eintraege=eintraege, trenner=trenner)


import re  # noqa: E402  (für csv_lesen)
_ISIN_TICKER = {}


def ticker_zu_kennung(kennung, name=None):
    """ISIN/WKN/Name -> Yahoo-Kürzel. Deutsche Börse zuerst (wie bei der Suche)."""
    k = (kennung or name or "").strip()
    if not k:
        return None, None
    if k in _ISIN_TICKER:
        return _ISIN_TICKER[k]
    treffer = []
    for q in [x for x in (kennung, name) if x]:
        try:
            treffer += suche(q)
        except Exception:
            pass
        if any(x["symbol"].endswith(".DE") for x in treffer):
            break
    t = None
    if treffer:
        rang = lambda x: (0 if x["symbol"].endswith(".DE") else 1 if "." not in x["symbol"] else
                          2 if x["symbol"].endswith(".F") else 3)   # Xetra, Heimatbörse USA, Frankfurt, Rest
        # Bei Namenssuche nur Treffer nehmen, die zur ersten Fundstelle passen (gleicher Name)
        erster = treffer[0]
        passend = [x for x in treffer if x is erster or (x.get("name") or "").split(" ")[0].lower() == (erster.get("name") or "").split(" ")[0].lower()]
        best = min(passend, key=rang)
        t = (best["symbol"], best.get("name") or name)
    _ISIN_TICKER[k] = t or (None, None)
    return _ISIN_TICKER[k]


def depot_aus_csv(gelesen, kaufdatum=None, gebuehr=1.0):
    """Baut aus der gelesenen CSV ein Depot im gleichen Format wie das Musterdepot.
    Startkapital = was die Käufe gekostet haben, damit kein Spielgeld übrig bleibt.
    Bei einer Bestandsliste ohne Kaufdatum wird `kaufdatum` für alle Positionen benutzt."""
    buchungen, offen = [], []
    for e in gelesen["eintraege"]:
        t, n = ticker_zu_kennung(e.get("isin") or e.get("wkn"), e.get("name"))
        if not t:
            offen.append(e)
            continue
        datum = e.get("datum") or kaufdatum or (dt.date.today() - dt.timedelta(days=365))
        kurs = e.get("kurs")
        if not kurs:   # ohne Einstand: Schlusskurs am Kaufdatum
            try:
                k = kurse_eur([t], datum)
                k = k[t].dropna()
                k = k[k.index >= pd.Timestamp(datum)]
                kurs = float(k.iloc[0]) if len(k) else None
            except Exception:
                kurs = None
        if not kurs:
            offen.append(e)
            continue
        buchungen.append(dict(datum=datum.isoformat(), typ=e.get("typ", "kauf"), ticker=t, name=e.get("name") or n or t,
                              stueck=float(e["stueck"]), kurs=float(kurs), gebuehr=float(e.get("gebuehr") or 0.0), isin=e.get("isin")))
    if not buchungen:
        raise ValueError("Für keine Zeile wurde ein passendes Wertpapier gefunden.")
    buchungen.sort(key=lambda b: b["datum"])
    # Geldfluss nachrechnen: Startkapital so, dass das Konto nie unter 0 fällt
    stand, tief = 0.0, 0.0
    for b in buchungen:
        betrag = b["stueck"] * b["kurs"]
        stand += (-betrag - b["gebuehr"]) if b["typ"] == "kauf" else (betrag - b["gebuehr"])
        tief = min(tief, stand)
    for i, b in enumerate(buchungen, 1):
        b["id"] = str(i)
    d = dict(name="Mein echtes Depot", start=buchungen[0]["datum"], startkapital=round(-tief + 0.005, 2), gebuehr=float(gebuehr),
             benchmark="EUNL.DE", buchungen=buchungen, sparplaene=[], nummer=len(buchungen), echt=True,
             import_art=gelesen["art"], import_datum=dt.date.today().isoformat())
    return d, offen
