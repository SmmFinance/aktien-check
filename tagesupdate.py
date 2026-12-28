"""
Tägliches Update: Screener laufen lassen, Favoriten wählen, Daten für die Web-Seite
und das Download-Paket neu erzeugen.

Aufruf:  python tagesupdate.py
Ergebnis:
  berichte/screener_<datum>.json   Rangliste aller Titel
  web/data.json                    Daten für die Seite (iPad / Browser)
  Aktien-Check.zip                 aktuelles Programm zum Herunterladen
"""
import datetime as dt
import json
import math
import os
import sys
import zipfile

ORDNER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ORDNER)
import analyse as A  # noqa: E402

WEB = os.path.join(ORDNER, "web")
ANALYSE_TITEL = ["SAP.DE", "RHM.DE", "SIE.DE", "ALV.DE", "AAPL", "MSFT", "NVDA", "EXS3.DE", "EXS1.DE"]
PAKET_DATEIEN = ["README.md", "aktien_check.pyw", "analyse.py", "app.py", "icon.ico", "icon.png", "installieren.py",
                 "installieren_mac.command", "installieren_windows.bat", "passwort_setzen.py", "requirements.txt",
                 "start_mac.command", "start_windows.bat", "tagesupdate.py", "updater.py", "update_quelle.txt", "version.json",
                 ".streamlit/config.toml"]


def sauber(x):
    """NaN/Inf -> None, damit gültiges JSON entsteht."""
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: sauber(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [sauber(v) for v in x]
    if hasattr(x, "item"):
        return sauber(x.item())
    return x


def berechne_sicher(t, versuche=3):
    r = None
    for _ in range(versuche):
        try:
            r = A.berechne(t)
            if r["abdeckung"] >= 0.5:
                return r
        except Exception:
            pass
    return r


def titel_daten(r):
    c = r["kurse"][-1260:]
    ma = r["kurse"].rolling(200).mean()[-1260:]
    i = r["info"]
    return dict(ticker=r["ticker"], name=r["name"], etf=r["ist_etf"], etf_typ=r.get("etf_typ"), waehrung=r["waehrung"], sektor=i.get("sector"),
                land=i.get("country"), kurs=r["p"].get("kurs"), p=r["p"] | {"signal_seit": None},
                dates=[d.strftime("%Y-%m-%d") for d in c.index], close=[round(float(v), 2) for v in c],
                ma=[None if math.isnan(v) else round(float(v), 2) for v in ma],
                gruppen=[dict(name=g, gewicht=w, score=r["k_teil"][g],
                              zeilen=[dict(label=l, wert=A.fmt(v, a), punkte=None if s is None else round(s)) for l, v, a, s in z])
                         for g, (w, z) in r["gruppen"].items()],
                k_score=round(r["k_score"]), m_score=round(r["m_score"]), abdeckung=r["abdeckung"], urteil=r["urteil"],
                erkl=r["erkl"], ampel=r["ampel"], timing=r["timing"], signal200=r["signal200"],
                makro=[dict(label=l, wert=w, punkte=None if s is None else round(s), warum=y) for l, w, s, y in r["m_zeilen"]],
                risiken=r["risiko_hinweise"], abzug=r["abzug"], div=i.get("dividendYield"),
                steckbrief=[[b, [list(z) for z in zeilen]] for b, zeilen in r.get("steckbrief", [])])


STAERKE = {"Bewertung": "günstig bewertet", "Profitabilität": "sehr profitabel", "Wachstum": "wächst stark",
           "Bilanz": "solide Bilanz", "Kurstrend": "starker Kurstrend", "Analysten": "Analysten überwiegend positiv"}


def begruendung(zeile):
    teil = zeile["teil"] or {}
    gut = [STAERKE[k] for k, v in sorted(teil.items(), key=lambda kv: -(kv[1] or 0)) if v is not None and v >= 70][:3]
    warum = f"Note {zeile['note']}: " + (", ".join(gut) if gut else "ausgewogene Kennzahlen") + \
            f". Kurs {A.fmt(zeile['abstand_200'], 'pct')} über der 200-Tage-Linie."
    risiko = []
    if (teil.get("Bewertung") or 100) < 45:
        risiko.append("hoch bewertet, Rückschläge fallen dann oft stärker aus")
    if (teil.get("Bilanz") or 100) < 50:
        risiko.append("Bilanz nur mittelmäßig")
    if zeile["waehrung"] and zeile["waehrung"] != "EUR":
        risiko.append(f"Kurs in {zeile['waehrung']}, also Währungsrisiko")
    if zeile["sektor"] == "Energy":
        risiko.append("Gewinne hängen stark am Ölpreis")
    if zeile["sektor"] == "Technology":
        risiko.append("Tech-Werte schwanken bei Zinsänderungen besonders")
    if (zeile["abstand_200"] or 0) > 0.25:
        risiko.append("schon weit über der 200-Tage-Linie gelaufen")
    if (zeile["abstand_200"] or 0) < 0.02:
        risiko.append("nur knapp über der 200-Tage-Linie, das Signal kann schnell kippen")
    text = "; ".join(risiko) or "keine besonderen Auffälligkeiten in den Daten"
    return warum, text[0].upper() + text[1:] + "."


def favoriten(df, n=3):
    k = df[df.urteil == "KAUFKANDIDAT"]
    wahl, sektoren = [], set()
    for z in k.to_dict("records"):
        if z["sektor"] in sektoren:
            continue
        wahl.append(z)
        sektoren.add(z["sektor"])
        if len(wahl) == n:
            break
    out = []
    for z in wahl:
        warum, risiko = begruendung(z)
        out.append(dict(ticker=z["ticker"], warum=warum, risiko=risiko))
    return out


def markt_text(df, beispiel):
    ampel = df.ampel.mode().iloc[0] if len(df) else "GELB"
    zeilen = {m[0]: m for m in beispiel["m_zeilen"]} if beispiel else {}
    teile = [f"{label}: {wert}" for label, (label, wert, s, _) in zeilen.items() if label.startswith(("US-Zinsen", "Angst"))]
    rat = {"GRÜN": "Das Umfeld unterstützt Käufe.",
           "GELB": "Unruhiges Umfeld: wenn kaufen, dann mit Limit leicht unter dem aktuellen Kurs.",
           "ROT": "Ungünstiges Umfeld: nur mit Limit kaufen oder ein paar Wochen abwarten."}[ampel]
    return dict(ampel=ampel, text=rat + (" (" + ", ".join(teile) + ")" if teile else ""))


def labor_daten():
    try:
        return A.labor_web(A.labor_kurven())
    except Exception as e:  # Yahoo-Aussetzer: Seite funktioniert dann ohne Labor
        print("  Labor übersprungen:", e, flush=True)
        return None


HEBEL_AB = "2005-01-01"     # Hebelchinese auf der iPad-Seite: tägliche Kurse ab hier
DEPOT_AB = "2021-01-01"     # Musterdepot auf der iPad-Seite: Kurse in Euro ab hier


def _liste(werte, nk=5):
    return [None if v is None or (isinstance(v, float) and math.isnan(v)) else float(f"{v:.{nk}g}") for v in werte]


def kurse_daten(screener_df=None):
    """Tägliche Kurse für Hebelchinese und Musterdepot auf der iPad-Seite (web/kurse.json)."""
    import pandas as pd
    out = dict(stand=dt.date.today().strftime("%d.%m.%Y"))
    try:
        reihen = {}
        for name, (t, art) in A.HEBEL_WERTE.items():
            c = A.hebel_kurse(t)
            c = c[c.index >= HEBEL_AB]
            if len(c) > 30:
                reihen[name] = c
        df = pd.DataFrame(reihen)
        df = df[df.index.weekday < 5]     # Wochenenden (nur Bitcoin) weglassen, spart Platz
        out["hebel"] = dict(dates=[d.strftime("%Y-%m-%d") for d in df.index],
                            werte={n: _liste(df[n].tolist()) for n in df.columns},
                            art={n: A.HEBEL_WERTE[n][1] for n in df.columns}, ticker={n: A.HEBEL_WERTE[n][0] for n in df.columns},
                            ezb=A.EZB_EINLAGE)
    except Exception as e:
        print("  Hebel-Kurse übersprungen:", e, flush=True)
    try:
        titel = {t: (n, art) for n, (t, art) in A.HEBEL_WERTE.items() if art in ("ETF", "ETC", "Aktie", "Krypto")}
        if screener_df is not None:
            for z in screener_df.to_dict("records"):
                titel.setdefault(z["ticker"], (z["name"], "Aktie"))
        for name, t in A.DEPOT_BENCHMARKS.items():
            titel.setdefault(t, (name, "ETF"))
        p = A.kurse_eur(list(titel), DEPOT_AB)
        p = p[(p.index >= DEPOT_AB) & (p.index.weekday < 5)]
        out["depot"] = dict(dates=[d.strftime("%Y-%m-%d") for d in p.index],
                            titel={t: dict(name=titel[t][0], art=titel[t][1], k=_liste(p[t].tolist()),
                                           div=[[d.strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in A.dividenden_eur(t, DEPOT_AB).items()])
                                   for t in p.columns if t in titel and p[t].notna().sum() > 20},
                            benchmarks=A.DEPOT_BENCHMARKS, basiszins=A.BASISZINS)
        for t, z in out["depot"]["titel"].items():   # steuerliche Einordnung für die Steuersimulation (Aktien rechnet das iPad selbst)
            if z["art"] != "Aktie":
                try:
                    s_ = A.steuer_art(t, z["name"])
                    z["st"] = [s_["kat"], s_["tf"], 1 if s_["thes"] else 0]
                except Exception:
                    pass
    except Exception as e:
        print("  Depot-Kurse übersprungen:", e, flush=True)
    try:   # Labor: tägliche Indexkurse, damit das iPad jede Strategie mit jedem Index rechnen kann
        out["labor"] = A.labor_tageskurse_web(A.labor_kurse())
    except Exception as e:
        print("  Labor-Kurse übersprungen:", e, flush=True)
    return out


def paket():
    ziel = os.path.join(ORDNER, "Aktien-Check.zip")
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        for f in PAKET_DATEIEN:
            p = os.path.join(ORDNER, f)
            if not os.path.exists(p):
                continue
            zi = zipfile.ZipInfo.from_file(p, "Aktien-Check/" + f)
            if f.endswith(".command"):
                zi.external_attr = 0o100755 << 16
            with open(p, "rb") as fh:
                z.writestr(zi, fh.read(), zipfile.ZIP_DEFLATED)
    return ziel


FONDS_BELIEBT = {"EUNL.DE": "MSCI World", "VGWL.DE": "FTSE All-World", "SXR8.DE": "S&P 500", "SXRV.DE": "Nasdaq 100",
                 "IS3N.DE": "Schwellenländer", "EXS1.DE": "DAX", "EXS3.DE": "MDAX", "XDWT.DE": "MSCI World IT",
                 "IUSN.DE": "MSCI World Small Cap", "EXSA.DE": "Stoxx Europe 600"}


def zusatz_daten(daten, screener_df=None):
    """Vorschau-Add-ons für die iPad-Seite: Notenverlauf, Termine, Wochenbericht, ETF-Zusammensetzung."""
    out = {}
    try:
        out["verlauf"] = A.notenverlauf_web()
    except Exception as err:
        print("  Notenverlauf:", err)
    # Termine: Depot, Merkliste und Kaufkandidaten
    werte = []
    dep = A.depot_laden()
    try:
        if dep:
            werte = [(p_["ticker"], p_["name"], "Depot") for p_ in A.depot_berechnen(dep)["positionen"]]
    except Exception:
        pass
    try:
        with open(os.path.join(A.REPORT_DIR, "merkliste.json"), encoding="utf-8") as f:
            merk = json.load(f)
    except Exception:
        merk = []
    for m in merk:
        if m["ticker"] not in [w[0] for w in werte]:
            werte.append((m["ticker"], m.get("name") or m["ticker"], "Merkliste"))
    if screener_df is not None:
        for z in screener_df[screener_df.urteil == "KAUFKANDIDAT"].to_dict("records"):
            if z["ticker"] not in [w[0] for w in werte]:
                werte.append((z["ticker"], z["name"], "Kaufkandidat"))
    for t in daten:
        if t["ticker"] not in [w[0] for w in werte]:
            werte.append((t["ticker"], t["name"], "Analyse"))
    try:
        out["termine"] = A.terminkalender(werte, tage_zurueck=7, tage_vor=120)
    except Exception as err:
        print("  Termine:", err)
    try:
        b = A.wochenbericht(dep, merk)
        out["wochenbericht"] = dict(b, text=A.wochenbericht_text(b))
    except Exception as err:
        print("  Wochenbericht:", err)
    fonds = {}
    etfs = dict(FONDS_BELIEBT)
    for t in daten:
        if t.get("etf"):
            etfs.setdefault(t["ticker"], t["name"])
    for t, n in etfs.items():
        f = A.fonds_daten(t)
        if f:
            fonds[t] = dict(name=n, top={s: [v["name"], round(v["anteil"], 4)] for s, v in f["top"].items()},
                            sek={A.SEKTOR_DE.get(k, k): round(v, 4) for k, v in f["sektoren"].items()})
    out["fonds"] = fonds
    return out


def main():
    heute = dt.date.today()
    print("1/4 Screener ...", flush=True)
    df = A.screener(fortschritt=lambda n, g, t: print(f"  [{n}/{g}] {t}", flush=True) if n % 10 == 0 else None)
    os.makedirs(A.REPORT_DIR, exist_ok=True)
    df.to_json(os.path.join(A.REPORT_DIR, f"screener_{heute:%Y-%m-%d}.json"), orient="records", force_ascii=False)

    print("2/4 Analyse-Titel ...", flush=True)
    fav = favoriten(df)
    titel = list(dict.fromkeys(ANALYSE_TITEL + [f["ticker"] for f in fav]))
    daten = []
    beispiel = None
    for t in titel:
        r = berechne_sicher(t)
        if r:
            beispiel = beispiel or r
            daten.append(titel_daten(r))

    print("3/4 Hamster ...", flush=True)
    hs = A.hamster_status()
    c = hs["kurse"]
    ab = c[[d >= hs["seit"] for d in c.index]] if len(c) else c
    hamster = dict(phase=hs["phase"], naechste=hs["naechste"], wechsel=hs["wechsel"].strftime("%d.%m.%Y"), tage=hs["tage"],
                   perf=hs["perf"], dates=[str(d) for d in ab.index], close=[round(float(v), 2) for v in ab],
                   etfs={k: dict(etf=v["etf"], isin=v["isin"], alt=v.get("alt")) for k, v in A.HAMSTER.items()},
                   steuern=A.STEUER_HINWEISE, monat=heute.month, tag=heute.day)

    screener = [dict(ticker=z["ticker"], name=z["name"], gruppe=z["gruppe"], sektor=z["sektor"], urteil=z["urteil"],
                     note=int(z["note"]), ampel=z["ampel"], ueber=z["ueber_200"],
                     abstand=None if z["abstand_200"] is None else round(float(z["abstand_200"]), 3),
                     kurs=z["kurs"], waehrung=z["waehrung"]) for z in df.to_dict("records")]
    out = dict(stand=heute.strftime("%d.%m.%Y"), titel=daten, hamster=hamster, screener=screener, vorschlag=fav,
               markt=markt_text(df, beispiel), laufband=A.laufband(), labor=labor_daten(),
               regeln=dict(kauf=A.SCHWELLE_KAUF, beob=A.SCHWELLE_BEOBACHTEN, gruen=A.AMPEL_GRUEN, gelb=A.AMPEL_GELB,
                           minpos=A.MIN_POSITION_EUR))
    print("   Zusatz: Notenverlauf, Termine, Wochenbericht, ETF-Zusammensetzung ...", flush=True)
    out.update(zusatz_daten(daten, df))
    os.makedirs(WEB, exist_ok=True)
    with open(os.path.join(WEB, "data.json"), "w", encoding="utf-8") as f:
        json.dump(sauber(out), f, ensure_ascii=False, allow_nan=False)

    with open(os.path.join(WEB, "kurse.json"), "w", encoding="utf-8") as f:
        json.dump(sauber(kurse_daten(df)), f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

    print("4/4 Download-Paket ...", flush=True)
    paket()
    k = sum(1 for z in screener if z["urteil"] == "KAUFKANDIDAT")
    print(f"Fertig: {len(screener)} Titel, {k} Kaufkandidaten, Favoriten: {', '.join(f['ticker'] for f in fav)}, "
          f"Markt-Ampel {out['markt']['ampel']}")


def nur_zusatz():
    """Nur die Zusatzdaten an eine vorhandene web/data.json hängen (schnell, ohne Screener)."""
    import glob
    import pandas as pd
    with open(os.path.join(WEB, "data.json"), encoding="utf-8") as f:
        out = json.load(f)
    dateien = sorted(glob.glob(os.path.join(A.REPORT_DIR, "screener_*.json")))
    df = pd.read_json(dateien[-1]) if dateien else None
    out.update(zusatz_daten(out["titel"], df))
    with open(os.path.join(WEB, "data.json"), "w", encoding="utf-8") as f:
        json.dump(sauber(out), f, ensure_ascii=False, allow_nan=False)
    print("Zusatzdaten ergänzt:", ", ".join(k for k in ("verlauf", "termine", "wochenbericht", "fonds") if k in out))


if __name__ == "__main__":
    if "--nur-zusatz" in sys.argv:
        nur_zusatz()
    else:
        main()
