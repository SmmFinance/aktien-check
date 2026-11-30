"""
Visuelle Oberfläche für das Analyse-Tool.
Start: Desktop-Symbol „Aktien-Check“ (oder: streamlit run app.py)
"""
import datetime as dt
import glob
import html
import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analyse as A

st.set_page_config(page_title="Aktien-Check", page_icon="icon.png" if os.path.exists("icon.png") else "📈",
                   layout="wide", initial_sidebar_state="expanded")

# ---------------------------------------------------------------- Design
# Farben wie auf der iPad-Seite: ruhiges Grau-Blau, ein Akzent, Ampelfarben nur für Bewertungen
C = dict(bg="#f4f6f9", panel="#ffffff", fg="#1b2230", muted="#5d6676", line="#e1e5ec", grid="#edf0f4",
         accent="#2f5bd3", good="#23885a", warn="#c08a00", bad="#c94040", orange="#d9731a",
         goodbg="#e3f3ea", warnbg="#fbf1d6", badbg="#f8e1e1", orangebg="#fbe9d8", gold="#c9971a", dax="#2b3245")
URTEIL = {"KAUFKANDIDAT": ("good", "Kaufkandidat"), "BEOBACHTEN": ("warn", "Beobachten"), "FINGER WEG": ("bad", "Finger weg"),
          "ZU WENIG DATEN": ("muted", "Zu wenig Daten"), "WARTEN AUF TREND": ("orange", "Warten auf Trend")}
AMPEL = {"GRÜN": "good", "GELB": "warn", "ROT": "bad"}
PHASE = {"MDAX": C["accent"], "GOLD": C["gold"], "DAX": C["dax"]}
FONT = "IBM Plex Sans, system-ui, sans-serif"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&family=Space+Grotesk:wght@500;700&display=swap');
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp button, .stApp td, .stApp th {{ font-family: {FONT} !important; }}
.stApp {{ background: {C['bg']}; }}
#MainMenu, footer, header [data-testid="stToolbar"], [data-testid="stDecoration"] {{ visibility: hidden; }}
.block-container {{ padding-top: 1.6rem; max-width: 1240px; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .titel {{ font-family: 'Space Grotesk', {FONT} !important; letter-spacing: -0.01em; color: {C['fg']}; }}
.stApp .mono, .stApp .mono * {{ font-family: 'IBM Plex Mono', monospace !important; }}
.fav {{ min-height: 320px; }}
section[data-testid="stSidebar"] {{ background: {C['panel']}; border-right: 1px solid {C['line']}; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 4px; border-bottom: 1px solid {C['line']}; }}
.stTabs [data-baseweb="tab"] {{ padding: 10px 16px; font-weight: 500; }}
.stTabs [aria-selected="true"] {{ color: {C['fg']}; }}
div[data-testid="stExpander"] {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 12px; }}
.stButton button, .stFormSubmitButton button {{ border-radius: 10px; font-weight: 600; }}
.card {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 14px; padding: 18px 20px; height: 100%; }}
.card h3 {{ margin: 0 0 4px; font-size: 1.1rem; }}
.eyebrow {{ font-size: .72rem; letter-spacing: .08em; text-transform: uppercase; color: {C['muted']}; font-weight: 600; }}
.mono {{ font-family: 'IBM Plex Mono', monospace; font-variant-numeric: tabular-nums; }}
.muted {{ color: {C['muted']}; }}
.small {{ font-size: .86rem; }}
.pill {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: .8rem; font-weight: 600; }}
.dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; }}
.topbar {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 6px; }}
.topbar h1 {{ font-size: 1.7rem; margin: 0; padding: 0; }}
.verdict {{ border-radius: 14px; padding: 18px 22px; border: 1px solid; }}
.verdict .titel {{ font-family: 'Space Grotesk', {FONT}; font-size: 1.7rem; font-weight: 700; line-height: 1.1; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 12px; }}
.kpi {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 12px; padding: 12px 14px; }}
.kpi .v {{ font-family: 'IBM Plex Mono', monospace; font-size: 1.25rem; font-weight: 500; }}
.kpi .k {{ font-size: .8rem; color: {C['muted']}; }}
.bar {{ display: grid; grid-template-columns: 170px minmax(0,1fr) 44px; gap: 12px; align-items: center; padding: 7px 0; border-bottom: 1px solid {C['grid']}; }}
.track {{ height: 10px; background: {C['grid']}; border-radius: 6px; overflow: hidden; }}
.track span {{ display: block; height: 100%; border-radius: 6px; }}
.rank {{ width: 100%; border-collapse: collapse; font-size: .92rem; }}
.rank th {{ text-align: left; font-size: .75rem; letter-spacing: .06em; text-transform: uppercase; color: {C['muted']}; font-weight: 600; padding: 8px 10px; border-bottom: 1px solid {C['line']}; }}
.rank td {{ padding: 9px 10px; border-bottom: 1px solid {C['grid']}; vertical-align: middle; }}
.rank tr:hover td {{ background: {C['bg']}; }}
.year {{ display: grid; grid-template-columns: repeat(12, minmax(0,1fr)); gap: 3px; position: relative; margin: 28px 0 10px; }}
.year div {{ height: 46px; display: flex; align-items: center; justify-content: center; font-size: .8rem; color: #fff; border-radius: 4px; }}
.today {{ position: absolute; top: -24px; bottom: -4px; width: 3px; background: {C['bad']}; border-radius: 2px; }}
.today span {{ position: absolute; top: -2px; left: 7px; font-size: .75rem; color: {C['bad']}; white-space: nowrap; font-weight: 600; }}
.signal {{ border-radius: 12px; padding: 12px 16px; border: 1px solid; }}
@media (max-width: 800px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} .bar {{ grid-template-columns: 120px minmax(0,1fr) 36px; }} }}
</style>
""", unsafe_allow_html=True)


def e(x):
    return html.escape(str(x if x is not None else ""))


def pill(text, farbe):
    return (f'<span class="pill" style="background:{C.get(farbe + "bg", C["grid"])};color:{C[farbe]}">'
            f'<span class="dot" style="background:{C[farbe]}"></span>{e(text)}</span>')


def score_farbe(s, gut=65, mittel=50):
    return "muted" if s is None else "good" if s >= gut else "warn" if s >= mittel else "bad"


def md(x):
    st.markdown(x, unsafe_allow_html=True)


def chart_stil(fig, hoehe):
    fig.update_layout(height=hoehe, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT, color=C["muted"], size=12),
                      hovermode="x unified", hoverlabel=dict(font_family=FONT),
                      legend=dict(orientation="h", y=1.1, x=0, bgcolor="rgba(0,0,0,0)"))
    fig.update_xaxes(showgrid=False, linecolor=C["line"])
    fig.update_yaxes(gridcolor=C["grid"], zeroline=False)
    return fig


CHART_CFG = {"displayModeBar": False}


# ---------------------------------------------------------------- Passwortschutz
def anmelde_karte(titel, text):
    _, mitte, _ = st.columns([1, 1.2, 1])
    with mitte:
        md(f'<div style="margin-top:12vh;text-align:center">'
           f'<div style="font-size:2.6rem">🔒</div><h2 style="margin:.2rem 0">{e(titel)}</h2>'
           f'<p class="muted">{e(text)}</p></div>')
        return mitte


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
        mitte = anmelde_karte("Passwort festlegen", "Beim ersten Start legst du fest, mit welchem Passwort die App geöffnet wird.")
        with mitte, st.form("neu"):
            a = st.text_input("Neues Passwort (mind. 8 Zeichen)", type="password")
            b = st.text_input("Nochmal zur Bestätigung", type="password")
            ok = st.form_submit_button("Speichern", type="primary", width="stretch")
        if ok:
            if len(a) < 8:
                mitte.error("Zu kurz, bitte mindestens 8 Zeichen.")
            elif a != b:
                mitte.error("Die beiden Eingaben stimmen nicht überein.")
            else:
                P.speichere(a)
                st.session_state["angemeldet"] = True
                st.rerun()
        return False
    if st.session_state.get("angemeldet"):
        return True
    salt, soll = daten
    mitte = anmelde_karte("Aktien-Check", "Bitte Passwort eingeben.")
    with mitte, st.form("login"):
        pw = st.text_input("Passwort", type="password")
        ok = st.form_submit_button("Öffnen", type="primary", width="stretch")
    if ok:
        if hmac.compare_digest(P.hash_passwort(pw, salt), soll):
            st.session_state["angemeldet"] = True
            st.rerun()
        mitte.error("Falsches Passwort.")
    return False


if not passwort_ok():
    st.stop()


# ---------------------------------------------------------------- Daten
@st.cache_data(ttl=3600, show_spinner=False)
def _analyse_cache(eingabe, news):
    return A.berechne(eingabe, news)


def lade_analyse(eingabe, news, versuche=3):
    """Yahoo liefert manchmal nur Teildaten. Dann nicht cachen, sondern neu versuchen."""
    r = None
    for _ in range(versuche):
        r = _analyse_cache(eingabe, news)
        if r["abdeckung"] >= 0.5:
            return r
        _analyse_cache.clear(eingabe, news)
    return r


@st.cache_data(ttl=3600, show_spinner=False)
def lade_hamster(tag):
    return A.hamster_status(tag)


def letzter_screener():
    dateien = sorted(glob.glob(os.path.join(A.REPORT_DIR, "screener_*.json")))
    return (pd.read_json(dateien[-1]), os.path.basename(dateien[-1])[9:19]) if dateien else (None, None)


# ---------------------------------------------------------------- Seitenleiste
with st.sidebar:
    md('<div class="eyebrow">Aktien-Check</div><h3 style="margin:.1rem 0 1rem">Einstellungen</h3>')
    eingabe = st.text_input("Aktie oder ETF", value=st.session_state.get("ticker", "SAP.DE"), key="ticker",
                            help="Ticker wie SAP.DE, RHM.DE, AAPL, EXS3.DE oder ein Firmenname")
    frei = st.number_input("Verfügbares Geld (€)", min_value=0, value=1000, step=100)
    news_an = st.toggle("Nachrichtenlage einrechnen", value=False, help="Die Einschätzung bekommst du von Claude im Projekt-Chat.")
    news = st.select_slider("Nachrichtenlage", options=[-2, -1, 0, 1, 2], value=0, disabled=not news_an,
                            format_func=lambda x: {-2: "sehr negativ", -1: "negativ", 0: "neutral", 1: "positiv", 2: "sehr positiv"}[x])
    st.divider()
    md(f'<p class="small muted">Daten: Yahoo Finance, kostenlos und teils lückenhaft.<br>Keine Anlageberatung.</p>')

# ---------------------------------------------------------------- Kopfzeile
df_s, stand_s = letzter_screener()
markt = df_s.ampel.mode().iloc[0] if df_s is not None and len(df_s) else None
md(f'<div class="topbar"><div><div class="eyebrow">{dt.date.today():%d.%m.%Y}</div><h1>Aktien-Check</h1></div>'
   f'<div>{pill("Markt-Ampel " + markt, AMPEL[markt]) if markt else ""}</div></div>')

tab_vorschlag, tab_analyse, tab_hamster, tab_info = st.tabs(
    [":material/star: Vorschläge", ":material/query_stats: Analyse", ":material/event_repeat: ETF-Hamster", ":material/help: So funktioniert's"])

# ---------------------------------------------------------------- Vorschläge
with tab_vorschlag:
    heute_str = f"{dt.date.today():%Y-%m-%d}"
    if os.path.exists(os.path.join(A.REPORT_DIR, ".screener_laeuft")) and stand_s != heute_str:
        st.info("Die Vorschläge von heute werden gerade im Hintergrund berechnet (ca. 5 Minuten). "
                "Bis dahin siehst du die letzten. Danach F5 drücken.", icon=":material/hourglass_top:")
    if df_s is None:
        st.info("Noch keine Vorschläge vorhanden. Starte den Screener mit dem Knopf unten.")
    else:
        k = int((df_s.urteil == "KAUFKANDIDAT").sum())
        w = int((df_s.urteil == "WARTEN AUF TREND").sum())
        stand_txt = dt.date.fromisoformat(stand_s).strftime("%d.%m.%Y")
        md(f'<p class="muted" style="margin:.2rem 0 1rem">{len(df_s)} Aktien aus DAX, MDAX, Europa und USA, Stand {stand_txt}: '
           f'<b style="color:{C["good"]}">{k} Kaufkandidaten</b> und {w} mit guten Zahlen, aber unter der 200-Tage-Linie.</p>')

        try:
            import tagesupdate as T
            fav = T.favoriten(df_s)
        except Exception:
            fav = []
        if fav:
            md('<h3 style="margin:.4rem 0 .6rem">Favoriten</h3>')
            spalten = st.columns(len(fav))
            for sp, f in zip(spalten, fav):
                z = df_s[df_s.ticker == f["ticker"]].iloc[0]
                with sp:
                    md(f'<div class="card fav"><div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline">'
                       f'<h3>{e(z["name"])}</h3><span class="mono small muted">{e(z["ticker"])}</span></div>'
                       f'<div class="small muted" style="margin-bottom:10px">{e(z["sektor"] or "")}</div>'
                       f'<div style="display:flex;gap:16px;margin-bottom:10px"><div><div class="eyebrow">Note</div>'
                       f'<div class="mono" style="font-size:1.6rem;color:{C["good"]}">{int(z["note"])}</div></div>'
                       f'<div><div class="eyebrow">200 Tage</div><div class="mono" style="font-size:1.6rem">+{z["abstand_200"] * 100:.1f} %</div></div></div>'
                       f'<p class="small" style="margin:0 0 6px">{e(f["warum"])}</p>'
                       f'<p class="small" style="margin:0;color:{C["bad"]}">Risiko: {e(f["risiko"])}</p></div>')
                    if st.button("Analyse öffnen", key="fav_" + f["ticker"], width="stretch"):
                        st.session_state["ticker"] = f["ticker"]
                        st.rerun()
            md(f'<p class="small muted" style="margin-top:.6rem">Mit mindestens {A.MIN_POSITION_EUR} € pro Position: '
               f'{int(frei // A.MIN_POSITION_EUR)} Position(en) mit deinem verfügbaren Geld. Zwei verschiedene Branchen streuen das Risiko.</p>')

        md('<h3 style="margin:1.2rem 0 .4rem">Rangliste</h3>')
        f1, f2 = st.columns([3, 1])
        maerkte = f1.segmented_control("Märkte", list(A.UNIVERSUM.keys()), default=list(A.UNIVERSUM.keys()),
                                       selection_mode="multi", label_visibility="collapsed")
        nur = f2.toggle("Nur die Besten", value=True)
        sicht = df_s[df_s.gruppe.isin(maerkte or [])]
        if nur:
            sicht = sicht[sicht.urteil.isin(["KAUFKANDIDAT", "WARTEN AUF TREND"])]
        zeilen = ""
        for z in sicht.to_dict("records"):
            farbe, label = URTEIL[z["urteil"]]
            ab = z["abstand_200"]
            ab_txt = "–" if ab is None or pd.isna(ab) else f'{"über" if ab >= 0 else "unter"} {abs(ab) * 100:.1f} %'
            zeilen += (f'<tr><td><b>{e(z["name"])}</b><br><span class="mono small muted">{e(z["ticker"])} · {e(z["gruppe"])}</span></td>'
                       f'<td class="small muted">{e(z["sektor"] or "")}</td>'
                       f'<td><div style="display:flex;align-items:center;gap:8px"><div class="track" style="width:80px">'
                       f'<span style="width:{z["note"]}%;background:{C[score_farbe(z["note"])]}"></span></div>'
                       f'<span class="mono">{int(z["note"])}</span></div></td>'
                       f'<td>{pill(label, farbe)}</td><td class="mono small">{ab_txt}</td></tr>')
        md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Name</th><th>Branche</th>'
           f'<th>Note</th><th>Urteil</th><th>200-Tage-Linie</th></tr>{zeilen}</table></div>')

    st.write("")
    if st.button("Screener jetzt neu starten", icon=":material/refresh:"):
        balken_ = st.progress(0.0)
        df = A.screener(fortschritt=lambda n, g, t: balken_.progress(n / g, text=f"{n}/{g}: {t}"))
        os.makedirs(A.REPORT_DIR, exist_ok=True)
        df.to_json(os.path.join(A.REPORT_DIR, f"screener_{heute_str}.json"), orient="records", force_ascii=False)
        st.rerun()
    md('<p class="small muted">Keine Anlageberatung. Die Rangliste rechnet Faustregeln auf kostenlosen Daten aus.</p>')

# ---------------------------------------------------------------- Analyse
with tab_analyse:
    if not eingabe.strip():
        st.info("Gib links eine Aktie oder einen ETF ein.")
    else:
        try:
            with st.spinner("Hole Daten von Yahoo Finance …"):
                r = lade_analyse(eingabe.strip(), news if news_an else None)
        except ValueError as err:
            st.error(str(err))
            st.stop()
        info, p = r["info"], r["p"]
        teile = ["ETF" if r["ist_etf"] else "Aktie"] + [x for x in (info.get("sector"), info.get("country")) if x]
        kurs = f'{A.fmt(p["kurs"], nk=2)} {r["waehrung"]}' if p else ""
        md(f'<div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin:.3rem 0 1rem">'
           f'<div><div class="eyebrow">{e(" · ".join(teile))}</div><h2 style="margin:0">{e(r["name"])} '
           f'<span class="mono muted" style="font-size:1rem">{e(r["ticker"])}</span></h2></div>'
           f'<div class="mono" style="font-size:1.5rem">{e(kurs)}</div></div>')

        farbe, label = URTEIL[r["urteil"]]
        md(f'<div class="verdict" style="background:{C.get(farbe + "bg", C["grid"])};border-color:{C[farbe]}55">'
           f'<div class="eyebrow" style="color:{C[farbe]}">Ergebnis</div><div class="titel" style="color:{C[farbe]}">{label}</div>'
           f'<div style="margin-top:6px">{e(r["erkl"])} {e(r["timing"])}</div></div>')
        st.write("")

        sig = r.get("signal200")
        a_f = AMPEL[r["ampel"]]
        kacheln = [("Note aus den Kennzahlen", f'{r["k_score"]:.0f}', score_farbe(r["k_score"]), "von 100"),
                   ("Marktumfeld", f'{r["m_score"]:.0f}', a_f, f'Ampel {r["ampel"].lower()}'),
                   ("200-Tage-Linie", ("über" if sig["ueber"] else "unter") if sig else "–",
                    ("good" if sig["ueber"] else "bad") if sig else "muted",
                    A.fmt(p.get("abstand_200t"), "pct") if p else ""),
                   ("Datenabdeckung", f'{r["abdeckung"] * 100:.0f} %', "good" if r["abdeckung"] >= .8 else "warn", "der Kennzahlen")]
        md('<div class="kpis">' + "".join(
            f'<div class="kpi" style="border-top:3px solid {C[f]}"><div class="k">{k}</div><div class="v" style="color:{C[f]}">{v}</div>'
            f'<div class="k">{u}</div></div>' for k, v, f, u in kacheln) + "</div>")
        st.write("")
        if sig:
            sf = "good" if sig["ueber"] else "bad"
            md(f'<div class="signal" style="background:{C[sf + "bg"]};border-color:{C[sf]}55"><b>200-Tage-Linie:</b> {e(sig["text"])}'
               + (f'<br><span class="small muted">{e(sig["hinweis"])}</span>' if sig["hinweis"] else "") + "</div>")
        dtext = A.depot_text(frei, r["urteil"])
        if dtext:
            df_ = "good" if "reicht für" in dtext else "warn"
            md(f'<div class="signal" style="margin-top:10px;background:{C[df_ + "bg"]};border-color:{C[df_]}55">{e(dtext)}</div>')

        c = r["kurse"]
        if len(c):
            st.write("")
            kopf, wahl = st.columns([3, 1])
            kopf.markdown("### Kursverlauf")
            zeitraum = wahl.segmented_control("Zeitraum", ["1 J.", "3 J.", "5 J."], default="1 J.", label_visibility="collapsed") or "1 J."
            tage = {"1 J.": 252, "3 J.": 756, "5 J.": 1260}[zeitraum]
            ma = c.rolling(200).mean()
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=c.index[-tage:], y=c[-tage:], name="Kurs", line=dict(color=C["accent"], width=2.2),
                                     fill="tozeroy", fillcolor="rgba(47,91,211,0.06)"))
            fig.add_trace(go.Scatter(x=ma.index[-tage:], y=ma[-tage:], name="200-Tage-Linie",
                                     line=dict(color=C["gold"], width=1.8, dash="dot")))
            lo, hi = float(c[-tage:].min()), float(c[-tage:].max())
            fig.update_yaxes(range=[lo * 0.95, hi * 1.03])
            st.plotly_chart(chart_stil(fig, 340), width="stretch", config=CHART_CFG)
            if p:
                md('<div class="kpis">' + "".join(
                    f'<div class="kpi"><div class="k">{k}</div><div class="v">{A.fmt(p.get(s), "pct")}</div></div>'
                    for k, s in [("Rendite 12 Monate", "rend_1j"), ("Schwankung p.a.", "vola"),
                                 ("Größter Verlust (3 J.)", "max_dd_3j"), ("Abstand zum 1-J.-Hoch", "vom_hoch")]) + "</div>")

        st.write("")
        links, rechts = st.columns([1.15, 1])
        with links:
            st.markdown("### Kennzahlen")
            balken = ""
            for gname, (g, zeilen) in r["gruppen"].items():
                s = r["k_teil"][gname]
                balken += (f'<div class="bar"><span>{gname} <span class="small muted">{g * 100:.0f} %</span></span>'
                           f'<div class="track"><span style="width:{s or 0}%;background:{C[score_farbe(s)]}"></span></div>'
                           f'<span class="mono" style="text-align:right">{"–" if s is None else f"{s:.0f}"}</span></div>')
            md(f'<div class="card">{balken}</div>')
            with st.expander("Alle Kennzahlen im Detail"):
                st.dataframe(pd.DataFrame([{"Bereich": gname, "Kennzahl": l, "Wert": A.fmt(w, a), "Punkte": "–" if s is None else f"{s:.0f}"}
                                           for gname, (g, zeilen) in r["gruppen"].items() for l, w, a, s in zeilen]),
                             hide_index=True, width="stretch")
        with rechts:
            st.markdown("### Marktumfeld")
            punkte = ""
            for label_, wert, s, warum in r["m_zeilen"]:
                f_ = score_farbe(s, 60, 40)
                punkte += (f'<div style="display:grid;grid-template-columns:14px minmax(0,1fr);gap:10px;padding:8px 0;border-bottom:1px solid {C["grid"]}">'
                           f'<span class="dot" style="background:{C[f_]};margin-top:7px"></span><div><b>{e(label_)}:</b> '
                           f'<span class="mono small">{e(wert)}</span><br><span class="small muted">{e(warum)}</span></div></div>')
            risiken = "".join(f"<li>{e(h)}</li>" for h in r["risiko_hinweise"])
            extra = (f'<p class="small muted">Abzug dafür: −{r["abzug"]} Punkte</p>' if r["abzug"] else "") + \
                    (f'<p class="small muted">Nachrichtenlage {r["news"]:+d} zur Hälfte eingerechnet.</p>' if r["news"] is not None else "")
            md(f'<div class="card">{punkte}<div class="eyebrow" style="margin-top:12px">Politische Risiken</div>'
               f'<ul class="small" style="margin:.4rem 0 0;padding-left:18px">{risiken}</ul>{extra}</div>')

        md('<p class="small muted" style="margin-top:1rem">Grenzen: kostenlose Daten, Faustregel-Schwellen. Banken, Versicherer und '
           'junge Wachstumsfirmen passen schlecht ins Raster. Das Tool sagt keine Kurse voraus. Keine Anlageberatung.</p>')

# ---------------------------------------------------------------- Hamster
with tab_hamster:
    with st.spinner("Lade Hamster-Status …"):
        hs = lade_hamster(dt.date.today())
    phase, naechste = hs["phase"], hs["naechste"]
    h, n = A.HAMSTER[phase], A.HAMSTER[naechste]
    md(f'<div class="eyebrow" style="margin-top:.3rem">Saisonale Strategie</div><h2 style="margin:0 0 1rem">ETF-Hamster 2.0</h2>')
    kacheln = [("Jetzt halten", phase, PHASE[phase]), ("Seit Phasenbeginn", A.fmt(hs["perf"], "pct"), C["fg"]),
               ("Nächster Wechsel", f'{hs["wechsel"]:%d.%m.%Y}', C["fg"]), ("Noch", f'{hs["tage"]} Tage', C["fg"])]
    md('<div class="kpis">' + "".join(f'<div class="kpi"><div class="k">{k}</div><div class="v" style="color:{f}">{v}</div></div>'
                                      for k, v, f in kacheln) + "</div>")

    monate = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
    zuordnung = ["MDAX"] * 7 + ["GOLD"] * 2 + ["DAX"] * 3
    heute = hs["heute"]
    pos = ((heute.month - 1) + (heute.day - 1) / 31) / 12 * 100
    leiste = "".join(f'<div style="background:{PHASE[z]};opacity:{1 if z == phase else .35}">{m}</div>' for m, z in zip(monate, zuordnung))
    md(f'<div class="card"><div class="year">{leiste}<div class="today" style="left:{pos:.1f}%"><span>heute</span></div></div>'
       f'<div class="small muted">Jan–Jul MDAX · Aug–Sep Gold oder Geldmarkt · Okt–Dez DAX · '
       f'gewechselt wird am ersten Handelstag des Monats</div></div>')
    st.write("")
    a, b = st.columns(2)
    alt = (f'<p class="small muted" style="margin:.4rem 0 0">Alternative: {e(h["alt"][0])}, ISIN <span class="mono">{h["alt"][1]}</span></p>'
           if phase == "GOLD" else "")
    a.markdown(f'<div class="card"><div class="eyebrow">Jetzt</div><h3 style="color:{PHASE[phase]}">{phase}</h3>'
               f'<b>{e(h["etf"])}</b><br>ISIN <span class="mono">{h["isin"]}</span>{alt}</div>', unsafe_allow_html=True)
    b.markdown(f'<div class="card"><div class="eyebrow">Am {hs["wechsel"]:%d.%m.%Y}</div><h3 style="color:{PHASE[naechste]}">{naechste}</h3>'
               f'<b>{e(n["etf"])}</b><br>ISIN <span class="mono">{n["isin"]}</span>'
               f'<p class="small muted" style="margin:.4rem 0 0">Alles verkaufen, dann komplett kaufen. Neue Einzahlungen kommen bis dahin in die aktuelle Position.</p></div>',
               unsafe_allow_html=True)

    c = hs["kurse"]
    if len(c):
        ab = c[[d >= hs["seit"] for d in c.index]]
        if len(ab) > 1:
            st.write("")
            st.markdown(f"### {h['etf']} seit Phasenbeginn")
            fig = go.Figure(go.Scatter(x=list(ab.index), y=ab.values, line=dict(color=PHASE[phase] if phase != "DAX" else C["accent"], width=2.2),
                                       fill="tozeroy", fillcolor="rgba(47,91,211,0.06)", name="Kurs"))
            fig.update_yaxes(range=[ab.min() * 0.98, ab.max() * 1.02], title="€")
            st.plotly_chart(chart_stil(fig, 280), width="stretch", config=CHART_CFG)

    with st.expander("Steuern beim Wechsel (deutscher Broker)", icon=":material/receipt_long:"):
        for x in A.STEUER_HINWEISE:
            st.markdown(f"- {x}")
        st.caption("Keine Steuerberatung.")

# ---------------------------------------------------------------- Info
with tab_info:
    md(f'<h2 style="margin:.3rem 0 1rem">So funktioniert\'s</h2>')
    a, b = st.columns(2)
    a.markdown(f"""<div class="card"><div class="eyebrow">Note 0–100</div><h3>Aus den Kennzahlen</h3>
<p class="small">Aktien: Bewertung 25 %, Profitabilität 20 %, Wachstum 20 %, Bilanz 15 %, Kurstrend 10 %, Analysten 10 %.<br>
ETFs: Rendite 35 %, Risiko 30 %, Kurstrend 20 %, Fondsgröße 15 %.</p>
<p class="small">{pill("Kaufkandidat", "good")} ab {A.SCHWELLE_KAUF} &nbsp; {pill("Beobachten", "warn")} ab {A.SCHWELLE_BEOBACHTEN} &nbsp; {pill("Finger weg", "bad")} darunter</p></div>""",
               unsafe_allow_html=True)
    b.markdown(f"""<div class="card"><div class="eyebrow">Timing</div><h3>Markt-Ampel</h3>
<p class="small">US-Zinsen, Angstbarometer VIX, Trend des Heimatmarkts und Ölpreis, dazu Abzüge für Handelskonflikt mit China,
Russland/Energie und Zinsempfindlichkeit je nach Branche. Die Nachrichtenlage bekommst du von Claude und stellst sie links ein.</p>
<p class="small">{pill("Grün", "good")} Umfeld unterstützt &nbsp; {pill("Gelb", "warn")} mit Limit kaufen &nbsp; {pill("Rot", "bad")} eher warten</p></div>""",
               unsafe_allow_html=True)
    st.write("")
    a, b = st.columns(2)
    a.markdown(f"""<div class="card"><div class="eyebrow">Trendfilter</div><h3>200-Tage-Linie</h3>
<p class="small">Schlusskurs über dem Durchschnitt der letzten 200 Schlusskurse: Kaufsignal. Darunter wird nicht gekauft, bei Bestand ist es
ein Verkaufssignal. Ein Kaufkandidat unter der Linie wird zu {pill("Warten auf Trend", "orange")}.
Der Filter bringt vor allem kleinere Verluste in Krisen, nicht unbedingt mehr Rendite.</p></div>""", unsafe_allow_html=True)
    b.markdown(f"""<div class="card"><div class="eyebrow">Geld & Strategie</div><h3>Regeln</h3>
<p class="small">Mindestens {A.MIN_POSITION_EUR} € pro Einzelposition.<br>
ETF-Hamster: Jan–Jul MDAX · Aug–Sep Gold oder Geldmarkt · Okt–Dez DAX. Du handelst selbst, die App erinnert dich.</p>
<p class="small muted">Daten von Yahoo Finance, kostenlos und teils lückenhaft. Keine Anlage- oder Steuerberatung.</p></div>""",
               unsafe_allow_html=True)
