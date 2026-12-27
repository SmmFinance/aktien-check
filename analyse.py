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
        "Profitabilität": (0.20, [
            ("Eigenkapitalrendite", info.get("returnOnEquity"), "pct", skala(info.get("returnOnEquity"), 0, 0.25)),
            ("Operative Marge", info.get("operatingMargins"), "pct", skala(info.get("operatingMargins"), 0, 0.25)),
            ("Nettomarge", info.get("profitMargins"), "pct", skala(info.get("profitMargins"), 0, 0.20)),
        ]),
        "Wachstum": (0.20, [
            ("Umsatzwachstum (J/J)", info.get("revenueGrowth"), "pct", skala(info.get("revenueGrowth"), -0.05, 0.20)),
            ("Gewinnwachstum (J/J)", info.get("earningsGrowth"), "pct", skala(info.get("earningsGrowth"), -0.10, 0.25)),
        ]),
        "Bilanz": (0.15, [
            ("Verschuldung (Schulden/EK)", de, "zahl", skala(de, 2.0, 0.3)),
            ("Liquidität (Current Ratio)", info.get("currentRatio"), "zahl", skala(info.get("currentRatio"), 0.8, 2.0)),
        ]),
        "Kurstrend": (0.10, [
            ("Rendite 12 Monate", p.get("rend_1j"), "pct", skala(p.get("rend_1j"), -0.20, 0.30)),
        ]),
        "Analysten": (0.10, [
            ("Kursziel-Potenzial", upside, "pct", skala(upside, -0.05, 0.25)),
            ("Konsens (1=Kauf, 5=Verkauf)", info.get("recommendationMean"), "zahl", skala(info.get("recommendationMean"), 3.5, 1.5)),
        ]),
    }
    return gruppen


def kennzahlen_etf(info, p):
    groesse = info.get("totalAssets")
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
    ist_etf = info.get("quoteType") == "ETF"
    name = info.get("longName") or info.get("shortName") or ticker
    waehrung = info.get("currency", "")

    gruppen = kennzahlen_etf(info, p) if ist_etf else kennzahlen_aktie(info, p)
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
    gesamt = k_score
    if abdeckung < 0.5:
        urteil = "ZU WENIG DATEN"
        erkl = "Yahoo hat nur einen Teil der Kennzahlen geliefert. Bitte später nochmal laufen lassen, die Note wäre sonst nicht aussagekräftig."
    elif gesamt >= SCHWELLE_KAUF:
        urteil = "KAUFKANDIDAT"
        erkl = "Die Zahlen sind überwiegend stark."
    elif gesamt >= SCHWELLE_BEOBACHTEN:
        urteil = "BEOBACHTEN"
        erkl = "Gemischte Zahlen. Auf die Watchlist setzen und auf bessere Zahlen oder einen günstigeren Kurs warten."
    else:
        urteil = "FINGER WEG"
        erkl = "Zu viele Schwächen bei den Zahlen."
    if m_score >= AMPEL_GRUEN:
        ampel, timing = "GRÜN", "Das Marktumfeld unterstützt einen Einstieg."
    elif m_score >= AMPEL_GELB:
        ampel, timing = "GELB", "Unruhiges Umfeld. Wenn kaufen, dann mit Limit leicht unter dem aktuellen Kurs."
    else:
        ampel, timing = "ROT", "Ungünstiges Umfeld. Mit dem Kauf eher warten, bis sich die Lage beruhigt."
    sig = signal_200(p)
    if sig and not sig["ueber"] and urteil == "KAUFKANDIDAT":
        urteil = "WARTEN AUF TREND"
        erkl = "Die Zahlen sind stark, aber der Kurs liegt unter der 200-Tage-Linie. Nach der Regel wird erst gekauft, wenn er wieder darüber schließt."
    return dict(signal200=sig, ticker=ticker, info=info, kurse=c, p=p, ist_etf=ist_etf, name=name, waehrung=waehrung,
                gruppen=gruppen, k_score=k_score, k_teil=k_teil, abdeckung=abdeckung, heimat=heimat,
                m_zeilen=m_zeilen, eurusd=eurusd, abzug=abzug, risiko_hinweise=risiko_hinweise,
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
LABOR_START = "2004-01-01"
LABOR_TICKER = {"DAX": "^GDAXI", "MDAX": "^MDAXI", "SP500": "^GSPC", "NDX": "^NDX", "GOLD_USD": "GC=F", "EURUSD": "EURUSD=X"}

# Name -> (Kurzbeschreibung, Gruppe)
LABOR_STRATEGIEN = {
    "ETF-Hamster 2.0": ("Jan–Jul MDAX, Aug–Sep Gold, Okt–Dez DAX. Gewechselt wird zum Monatsanfang.", "Saisonal"),
    "Rotation MDAX/Gold/DAX": ("Jan–Jun MDAX, Jul–Aug Gold, Sep–Dez DAX. Variante des Hamsters mit früherem Wechsel.", "Saisonal"),
    "Sell in May (DAX)": ("Nov–Apr im DAX, Mai–Okt in bar. Die bekannte Börsenregel.", "Saisonal"),
    "200-Tage-Linie (DAX)": ("Im DAX, solange er am Vortag über seiner 200-Tage-Linie schloss, sonst in bar.", "Trend"),
    "200-Tage-Linie (S&P 500)": ("Im S&P 500, solange er am Vortag über seiner 200-Tage-Linie schloss, sonst in bar.", "Trend"),
    "Mad Monday (S&P 500)": ("Nur von Montag- bis Donnerstagabend im S&P 500, sonst in bar.", "Wochentag"),
    "Hexensabbat (DAX)": ("Nur in der Woche vor dem großen Verfall (Mär, Jun, Sep, Dez) von Mo- bis Do-Abend im DAX.", "Kalender"),
    "DAX kaufen & halten": ("Einmal kaufen und liegen lassen.", "Vergleich"),
    "MDAX kaufen & halten": ("Einmal kaufen und liegen lassen.", "Vergleich"),
    "S&P 500 kaufen & halten": ("Einmal kaufen und liegen lassen (Kursindex in Dollar).", "Vergleich"),
    "Nasdaq 100 kaufen & halten": ("Einmal kaufen und liegen lassen (Kursindex in Dollar).", "Vergleich"),
    "Gold kaufen & halten": ("Gold in Euro, einmal kaufen und liegen lassen.", "Vergleich"),
}


def labor_kurse(start=LABOR_START):
    d = yf.download(list(LABOR_TICKER.values()), start=start, progress=False, auto_adjust=True)["Close"]
    d = d.rename(columns={v: k for k, v in LABOR_TICKER.items()})
    d = d.ffill().dropna()
    d["GOLD"] = d["GOLD_USD"] / d["EURUSD"]
    d.index = pd.to_datetime(d.index).tz_localize(None)
    return d[["DAX", "MDAX", "SP500", "NDX", "GOLD"]]


def _labor_dritter_freitag(j, m):
    d = pd.Timestamp(j, m, 1)
    return d + pd.Timedelta(days=(4 - d.weekday()) % 7 + 14)


def labor_renditen(k):
    """Tägliche Renditen aller Strategien als DataFrame."""
    r = k.pct_change().fillna(0.0)
    monat = r.index.month
    out = {}

    wahl = np.where(monat <= 7, "MDAX", np.where(monat <= 9, "GOLD", "DAX"))
    out["ETF-Hamster 2.0"] = pd.Series([r.iloc[i][w] for i, w in enumerate(wahl)], index=r.index)
    wahl = np.where(monat <= 6, "MDAX", np.where(monat <= 8, "GOLD", "DAX"))
    out["Rotation MDAX/Gold/DAX"] = pd.Series([r.iloc[i][w] for i, w in enumerate(wahl)], index=r.index)
    out["Sell in May (DAX)"] = r["DAX"].where((monat >= 11) | (monat <= 4), 0.0)

    for name, col in [("200-Tage-Linie (DAX)", "DAX"), ("200-Tage-Linie (S&P 500)", "SP500")]:
        drin = (k[col] > k[col].rolling(200).mean()).shift(1).fillna(False).astype(bool)
        out[name] = r[col].where(drin, 0.0)

    # Mad Monday: Renditen von Di, Mi, Do (= Montagabend bis Donnerstagabend)
    out["Mad Monday (S&P 500)"] = r["SP500"].where(r.index.weekday.isin([1, 2, 3]), 0.0)

    # Hexensabbat: Di, Mi, Do der Woche des dritten Freitags im Quartalsendmonat
    tage = pd.Series(False, index=r.index)
    for j in range(r.index[0].year, r.index[-1].year + 1):
        for m in (3, 6, 9, 12):
            fr = _labor_dritter_freitag(j, m)
            tage[(r.index > fr - pd.Timedelta(days=4)) & (r.index <= fr - pd.Timedelta(days=1))] = True
    out["Hexensabbat (DAX)"] = r["DAX"].where(tage, 0.0)

    for name, col in [("DAX kaufen & halten", "DAX"), ("MDAX kaufen & halten", "MDAX"), ("S&P 500 kaufen & halten", "SP500"),
                      ("Nasdaq 100 kaufen & halten", "NDX"), ("Gold kaufen & halten", "GOLD")]:
        out[name] = r[col]
    return pd.DataFrame(out)[list(LABOR_STRATEGIEN)]


def labor_kurven(start=LABOR_START):
    """Wertentwicklung aller Strategien (Start = 100), täglich."""
    r = labor_renditen(labor_kurse(start))
    return (1 + r).cumprod() * 100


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
    """Wöchentliche Werte als kompaktes JSON für die iPad-Seite."""
    w = k.resample("W-FRI").last().dropna()
    w.index = [min(d, k.index[-1]) for d in w.index]  # letzte Woche: echtes Datum statt kommendem Freitag
    return dict(dates=[d.strftime("%Y-%m-%d") for d in w.index],
                werte={n: [round(float(v), 2) for v in w[n]] for n in w.columns},
                info={n: dict(text=t, gruppe=g) for n, (t, g) in LABOR_STRATEGIEN.items()},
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
        abfragen = [t]
    roh = []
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
    return dict(verlauf=verlauf, positionen=positionen, buchungen=alle, kennzahlen=kz)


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
