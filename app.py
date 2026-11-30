"""
Visuelle Oberfläche für das Analyse-Tool.
Start:  streamlit run app.py   (oder Doppelklick auf start_windows.bat / start_mac.command)
"""
import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analyse as A

st.set_page_config(page_title="Aktien- & ETF-Check", page_icon="📊", layout="wide")


# ---------------------------------------------------------------- Passwortschutz
def passwort_ok():
    import hmac
    import passwort_setzen as P
    daten = P.lade()
    if daten is None:
        try:
            daten = (st.secrets["passwort_salt"], st.secrets["passwort_hash"])
        except Exception:
            daten = None
    if daten is None:
        st.title("🔒 Passwort festlegen")
        st.write("Beim ersten Start legst du fest, mit welchem Passwort die App geöffnet wird.")
        with st.form("neu"):
            a = st.text_input("Neues Passwort (mind. 8 Zeichen)", type="password")
            b = st.text_input("Nochmal zur Bestätigung", type="password")
            ok = st.form_submit_button("Speichern")
        if ok:
            if len(a) < 8:
                st.error("Zu kurz, bitte mindestens 8 Zeichen.")
            elif a != b:
                st.error("Die beiden Eingaben stimmen nicht überein.")
            else:
                P.speichere(a)
                st.session_state["angemeldet"] = True
                st.rerun()
        return False
    if st.session_state.get("angemeldet"):
        return True
    salt, soll = daten
    st.title("🔒 Aktien- & ETF-Check")
    with st.form("login"):
        pw = st.text_input("Passwort", type="password")
        ok = st.form_submit_button("Öffnen")
    if ok:
        if hmac.compare_digest(P.hash_passwort(pw, salt), soll):
            st.session_state["angemeldet"] = True
            st.rerun()
        st.error("Falsches Passwort.")
    return False


if not passwort_ok():
    st.stop()

FARBE = {"GRÜN": "#2e9e5b", "GELB": "#e0a800", "ROT": "#d64545"}
URTEIL_FARBE = {"KAUFKANDIDAT": "#2e9e5b", "BEOBACHTEN": "#e0a800", "FINGER WEG": "#d64545", "ZU WENIG DATEN": "#888888", "WARTEN AUF TREND": "#e07b39"}
PHASE_FARBE = {"MDAX": "#3b6fd8", "GOLD": "#d4a017", "DAX": "#2b2d42"}


@st.cache_data(ttl=3600, show_spinner=False)
def lade_analyse(eingabe, news):
    return A.berechne(eingabe, news)


@st.cache_data(ttl=3600, show_spinner=False)
def lade_hamster(tag):
    return A.hamster_status(tag)


def tacho(wert, titel, schwellen, farben):
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=round(wert),
        number={"suffix": "/100", "font": {"size": 34}},
        title={"text": titel, "font": {"size": 16}},
        gauge={"axis": {"range": [0, 100]}, "bar": {"color": "#222", "thickness": 0.25},
               "steps": [{"range": [a, b], "color": f} for (a, b), f in zip(schwellen, farben)]}))
    fig.update_layout(height=230, margin=dict(l=20, r=20, t=50, b=10))
    return fig


def ampel_html(ampel):
    lichter = ""
    for name in ("ROT", "GELB", "GRÜN"):
        an = name == ampel
        lichter += (f'<div style="width:34px;height:34px;border-radius:50%;margin:6px auto;'
                    f'background:{FARBE[name] if an else "#ddd"};'
                    f'box-shadow:{"0 0 12px " + FARBE[name] if an else "none"}"></div>')
    return (f'<div style="background:#333;border-radius:14px;width:56px;padding:6px 0;margin:auto">{lichter}</div>'
            f'<p style="text-align:center;font-weight:600;margin-top:6px">Markt-Ampel: {ampel}</p>')


# ---------------------------------------------------------------- Seitenleiste
st.sidebar.title("📊 Aktien- & ETF-Check")
eingabe = st.sidebar.text_input("Aktie oder ETF", value="SAP.DE",
                                help="Ticker wie SAP.DE, RHM.DE, AAPL, EXS3.DE oder einfach ein Firmenname")
frei = st.sidebar.number_input("Verfügbares Geld (€)", min_value=0, value=1000, step=100)
news_an = st.sidebar.checkbox("Nachrichtenlage einrechnen", value=False,
                              help="Die Einschätzung bekommst du von Claude im Projekt-Chat.")
news = st.sidebar.select_slider("Nachrichtenlage", options=[-2, -1, 0, 1, 2], value=0,
                                format_func=lambda x: {-2: "sehr negativ", -1: "negativ", 0: "neutral", 1: "positiv", 2: "sehr positiv"}[x],
                                disabled=not news_an)
st.sidebar.caption("Daten: Yahoo Finance (kostenlos, teils lückenhaft). Keine Anlageberatung.")

tab_vorschlag, tab_analyse, tab_hamster, tab_info = st.tabs(["⭐ Vorschläge", "🔎 Analyse", "🐹 ETF-Hamster", "ℹ️ So funktioniert's"])

# ---------------------------------------------------------------- Analyse
with tab_analyse:
    if not eingabe.strip():
        st.info("Gib links eine Aktie oder einen ETF ein.")
    else:
        try:
            with st.spinner("Hole Daten von Yahoo Finance …"):
                r = lade_analyse(eingabe.strip(), news if news_an else None)
        except ValueError as e:
            st.error(str(e))
            st.stop()

        info, p = r["info"], r["p"]
        st.header(f"{r['name']}  ·  {r['ticker']}")
        teile = ["ETF" if r["ist_etf"] else "Aktie"]
        if info.get("sector"):
            teile.append(info["sector"])
        if info.get("country"):
            teile.append(info["country"])
        if p:
            teile.append(f"Kurs {A.fmt(p['kurs'], nk=2)} {r['waehrung']}")
        st.caption(" · ".join(teile))

        # Ergebnis-Kopf
        f = URTEIL_FARBE[r["urteil"]]
        st.markdown(f'<div style="background:{f}22;border-left:6px solid {f};padding:14px 18px;border-radius:8px">'
                    f'<span style="font-size:1.6rem;font-weight:700;color:{f}">{r["urteil"]}</span>'
                    f'<br>{r["erkl"]} {r["timing"]}</div>', unsafe_allow_html=True)
        st.write("")

        c1, c2, c3 = st.columns([1.2, 1.2, 0.8])
        c1.plotly_chart(tacho(r["k_score"], "Note aus den Kennzahlen", [(0, 50), (50, 65), (65, 100)],
                              ["#f6d0d0", "#fbeab0", "#cdebd8"]), width="stretch")
        c2.plotly_chart(tacho(r["m_score"], "Marktumfeld", [(0, 40), (40, 60), (60, 100)],
                              ["#f6d0d0", "#fbeab0", "#cdebd8"]), width="stretch")
        c3.markdown(ampel_html(r["ampel"]), unsafe_allow_html=True)

        sig = r.get("signal200")
        if sig:
            (st.success if sig["ueber"] else st.error)(("📈 " if sig["ueber"] else "📉 ") + "**200-Tage-Linie:** " + sig["text"])
            if sig["hinweis"]:
                st.caption(sig["hinweis"])

        dtext = A.depot_text(frei, r["urteil"])
        if dtext:
            (st.success if "reicht für" in dtext else st.warning)("💶 " + dtext)
        if r["abdeckung"] < 1:
            st.caption(f"Datenabdeckung: {r['abdeckung'] * 100:.0f} % der Kennzahlen vorhanden.")

        # Kursverlauf
        c = r["kurse"]
        if len(c):
            st.subheader("Kursverlauf")
            zeitraum = st.radio("Zeitraum", ["1 Jahr", "3 Jahre", "5 Jahre"], horizontal=True, index=0, label_visibility="collapsed")
            tage = {"1 Jahr": 252, "3 Jahre": 756, "5 Jahre": 1260}[zeitraum]
            ma = c.rolling(200).mean()
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=c.index[-tage:], y=c[-tage:], name="Kurs", line=dict(color="#3b6fd8", width=2)))
            fig.add_trace(go.Scatter(x=ma.index[-tage:], y=ma[-tage:], name="200-Tage-Linie", line=dict(color="#e07b39", width=1.5, dash="dot")))
            fig.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
                              legend=dict(orientation="h", y=1.08), yaxis_title=r["waehrung"])
            st.plotly_chart(fig, width="stretch")
            if p:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Rendite 12 Monate", A.fmt(p.get("rend_1j"), "pct"))
                m2.metric("Schwankung p.a.", A.fmt(p.get("vola"), "pct"))
                m3.metric("Größter Verlust (3 J.)", A.fmt(p.get("max_dd_3j"), "pct"))
                m4.metric("Abstand zum 1-J.-Hoch", A.fmt(p.get("vom_hoch"), "pct"))

        # Kennzahlen
        st.subheader("Kennzahlen")
        namen = list(r["k_teil"].keys())
        werte = [r["k_teil"][n] if r["k_teil"][n] is not None else 0 for n in namen]
        fig = go.Figure(go.Bar(x=werte, y=[f"{n} ({r['gruppen'][n][0] * 100:.0f} %)" for n in namen], orientation="h",
                               marker_color=["#2e9e5b" if v >= 65 else "#e0a800" if v >= 50 else "#d64545" for v in werte],
                               text=[f"{v:.0f}" for v in werte], textposition="outside"))
        fig.update_layout(height=60 + 42 * len(namen), margin=dict(l=10, r=30, t=10, b=10),
                          xaxis=dict(range=[0, 110], title="Punkte"), yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch")
        for gname, (g, zeilen) in r["gruppen"].items():
            with st.expander(f"{gname}: Details"):
                st.dataframe(pd.DataFrame([{"Kennzahl": l, "Wert": A.fmt(w, a), "Punkte": "–" if s is None else f"{s:.0f}"}
                                           for l, w, a, s in zeilen]), hide_index=True, width="stretch")

        # Marktumfeld
        st.subheader("Marktumfeld")
        for label, wert, s, warum in r["m_zeilen"]:
            farbe = "#2e9e5b" if (s or 0) >= 60 else "#e0a800" if (s or 0) >= 40 else "#d64545"
            st.markdown(f'<span style="color:{farbe}">●</span> **{label}:** {wert}  \n'
                        f'<span style="color:#777;font-size:0.9em">{warum}</span>', unsafe_allow_html=True)
        st.markdown("**Politische Risiken nach Branche und Land**")
        for h in r["risiko_hinweise"]:
            st.markdown(f"- {h}")
        if r["abzug"]:
            st.caption(f"Abzug im Marktumfeld dafür: −{r['abzug']} Punkte")
        if r["news"] is not None:
            st.caption(f"Nachrichtenlage {r['news']:+d} ist zur Hälfte eingerechnet.")

        st.info("Grenzen: kostenlose Daten, Faustregel-Schwellen. Banken, Versicherer und junge Wachstumsfirmen passen schlecht ins Raster. "
                "Das Tool sagt keine Kurse voraus. Keine Anlageberatung.")

# ---------------------------------------------------------------- Hamster
with tab_hamster:
    with st.spinner("Lade Hamster-Status …"):
        hs = lade_hamster(dt.date.today())
    phase, naechste = hs["phase"], hs["naechste"]
    h, n = A.HAMSTER[phase], A.HAMSTER[naechste]
    st.header("🐹 ETF-Hamster 2.0")

    k1, k2, k3 = st.columns(3)
    k1.metric("Jetzt halten", phase, help=f"{h['etf']} · ISIN {h['isin']}")
    k2.metric("Seit Phasenbeginn", A.fmt(hs["perf"], "pct"))
    k3.metric("Nächster Wechsel", hs["wechsel"].strftime("%d.%m.%Y"), f"in {hs['tage']} Tagen", delta_color="off")

    # Jahresleiste
    monate = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
    zuordnung = ["MDAX"] * 7 + ["GOLD"] * 2 + ["DAX"] * 3
    heute = hs["heute"]
    fig = go.Figure()
    for i, (m, z) in enumerate(zip(monate, zuordnung)):
        fig.add_trace(go.Bar(x=[1], y=["Jahr"], base=[i], orientation="h", marker_color=PHASE_FARBE[z],
                             opacity=1 if z == phase else 0.35, showlegend=False, hovertext=f"{m}: {z}", hoverinfo="text",
                             text=m, textposition="inside", insidetextanchor="middle"))
    pos = heute.month - 1 + (heute.day - 1) / 31
    fig.add_vline(x=pos, line_width=3, line_color="#d64545")
    fig.add_annotation(x=pos, y=1.25, yref="paper", text="heute", showarrow=False, font=dict(color="#d64545"))
    for start, z in ((0, "MDAX"), (7, "GOLD / Geldmarkt"), (9, "DAX")):
        fig.add_annotation(x=start + 0.1, y=-0.45, yref="paper", text=f"<b>{z}</b>", showarrow=False, xanchor="left")
    fig.update_layout(barmode="stack", height=150, margin=dict(l=10, r=10, t=30, b=40),
                      xaxis=dict(visible=False, range=[0, 12]), yaxis=dict(visible=False))
    st.plotly_chart(fig, width="stretch")

    a, b = st.columns(2)
    with a:
        st.markdown(f"#### Jetzt: {phase}")
        st.markdown(f"**{h['etf']}**  \nISIN `{h['isin']}`")
        if phase == "GOLD":
            st.markdown(f"Alternative: {h['alt'][0]}  \nISIN `{h['alt'][1]}`")
    with b:
        st.markdown(f"#### Am {hs['wechsel']:%d.%m.%Y}: {naechste}")
        st.markdown(f"**{n['etf']}**  \nISIN `{n['isin']}`")
        st.markdown("Alles verkaufen, dann komplett kaufen. Neue Einzahlungen kommen bis dahin in die aktuelle Position.")

    c = hs["kurse"]
    if len(c):
        ab = c[[d >= hs["seit"] for d in c.index]]
        if len(ab) > 1:
            fig = go.Figure(go.Scatter(x=list(ab.index), y=ab.values, line=dict(color=PHASE_FARBE[phase], width=2), fill="tozeroy",
                                       fillcolor="rgba(59,111,216,0.08)"))
            fig.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), title=f"{h['etf']} seit Phasenbeginn",
                              yaxis=dict(range=[ab.min() * 0.98, ab.max() * 1.02], title="€"))
            st.plotly_chart(fig, width="stretch")

    with st.expander("💶 Steuern beim Wechsel (deutscher Broker)", expanded=False):
        for x in A.STEUER_HINWEISE:
            st.markdown(f"- {x}")
        st.caption("Keine Steuerberatung.")

# ---------------------------------------------------------------- Info
# ---------------------------------------------------------------- Vorschläge
with tab_vorschlag:
    import glob, json, os
    st.header("⭐ Vorschläge")
    st.caption(f"Der Screener rechnet rund {sum(len(v) for v in A.UNIVERSUM.values())} Titel aus DAX, MDAX, Europa und USA durch. "
               "Das dauert ein paar Minuten. Kaufkandidaten = gute Note und Kurs über der 200-Tage-Linie.")
    dateien = sorted(glob.glob(os.path.join(A.REPORT_DIR, "screener_*.json")))
    if st.button("Screener jetzt neu starten"):
        balken_ = st.progress(0.0)
        df = A.screener(fortschritt=lambda n, g, t: balken_.progress(n / g, text=f"{n}/{g}: {t}"))
        os.makedirs(A.REPORT_DIR, exist_ok=True)
        pfad = os.path.join(A.REPORT_DIR, f"screener_{dt.date.today():%Y-%m-%d}.json")
        df.to_json(pfad, orient="records", force_ascii=False)
        dateien = [pfad]
    heute_str = f"screener_{dt.date.today():%Y-%m-%d}.json"
    if os.path.exists(os.path.join(A.REPORT_DIR, ".screener_laeuft")) and not any(d.endswith(heute_str) for d in dateien):
        st.info("⏳ Die Vorschläge von heute werden gerade im Hintergrund berechnet (ca. 5 Minuten). "
                "Bis dahin siehst du die letzten. Danach Seite neu laden (F5).")
    if not dateien:
        st.info("Noch kein Screener-Lauf vorhanden. Klick auf den Knopf oben.")
    else:
        df = pd.read_json(dateien[-1])
        st.caption("Stand: " + os.path.basename(dateien[-1])[9:19])
        gruppen = st.multiselect("Märkte", list(A.UNIVERSUM.keys()), default=list(A.UNIVERSUM.keys()))
        nur = st.checkbox("Nur Kaufkandidaten", value=True)
        sicht = df[df.gruppe.isin(gruppen)]
        if nur:
            sicht = sicht[sicht.urteil == "KAUFKANDIDAT"]
        sicht = sicht.assign(**{"200-Tage": sicht.ueber_200.map({True: "📈 drüber", False: "📉 drunter"}),
                                "Abstand 200T": (sicht.abstand_200 * 100).round(1)})
        st.dataframe(sicht[["name", "ticker", "gruppe", "sektor", "urteil", "note", "ampel", "200-Tage", "Abstand 200T"]]
                     .rename(columns={"name": "Name", "ticker": "Ticker", "gruppe": "Markt", "sektor": "Sektor", "urteil": "Urteil",
                                      "note": "Note", "ampel": "Ampel"}),
                     hide_index=True, width="stretch",
                     column_config={"Note": st.column_config.ProgressColumn("Note", min_value=0, max_value=100, format="%d")})
        st.caption("Für Details den Ticker im Tab „Analyse“ eingeben. Mindestens 500 € pro Position. Keine Anlageberatung.")

with tab_info:
    st.header("So funktioniert's")
    st.markdown(f"""
**Note (0–100)** kommt nur aus den Kennzahlen der Firma bzw. des ETFs.
- Aktien: Bewertung 25 %, Profitabilität 20 %, Wachstum 20 %, Bilanz 15 %, Kurstrend 10 %, Analysten 10 %
- ETFs: Rendite 35 %, Risiko 30 %, Kurstrend 20 %, Fondsgröße 15 %
- ab {A.SCHWELLE_KAUF}: **Kaufkandidat** · {A.SCHWELLE_BEOBACHTEN}–{A.SCHWELLE_KAUF - 1}: **Beobachten** · darunter: **Finger weg**

**Markt-Ampel** zeigt das Umfeld und hilft beim Timing: US-Zinsen, Angstbarometer VIX, Trend des Heimatmarkts, Ölpreis,
dazu Abzüge für Handelskonflikt mit China, Russland/Energie und Zinsempfindlichkeit je nach Branche.
Die Nachrichtenlage holst du dir von Claude im Projekt-Chat und stellst sie links ein.
- Grün (ab {A.AMPEL_GRUEN}): Umfeld unterstützt · Gelb: mit Limit kaufen · Rot (unter {A.AMPEL_GELB}): eher warten

**200-Tage-Linie:** Liegt der Schlusskurs über dem Durchschnitt der letzten 200 Schlusskurse, ist das ein Kaufsignal.
Darunter wird nicht gekauft, und wer die Aktie hat, bekommt ein Verkaufssignal. Ein Kaufkandidat unter der Linie wird zu **Warten auf Trend**.
Der Filter bringt vor allem weniger Schwankung und kleinere Verluste in Krisen, nicht unbedingt mehr Rendite.

**Geld:** Mindestens {A.MIN_POSITION_EUR} € pro Einzelposition.

**ETF-Hamster:** Jan–Jul MDAX · Aug–Sep Gold oder Geldmarkt · Okt–Dez DAX. Du handelst selbst, die App erinnert dich.

Daten von Yahoo Finance, kostenlos und teils lückenhaft. Keine Anlage- oder Steuerberatung.
""")
