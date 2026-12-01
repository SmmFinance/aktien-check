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
# Dunkles Navy, Gold als Akzent, Serifenschrift für Überschriften, Monospace für Zahlen und Labels
C = dict(bg="#0a1120", panel="#0f1828", fg="#ece6d8", muted="#8a93a6", line="#223049", grid="#18233a",
         accent="#c9a45c", good="#5fb98c", warn="#d9aa45", bad="#e0766d", orange="#e38d50",
         goodbg="rgba(95,185,140,.10)", warnbg="rgba(217,170,69,.10)", badbg="rgba(224,118,109,.10)",
         orangebg="rgba(227,141,80,.10)", mutedbg="rgba(138,147,166,.10)", gold="#c9a45c", dax="#c9cfdb", mdax="#7f9bd6")
URTEIL = {"KAUFKANDIDAT": ("good", "Kaufkandidat"), "BEOBACHTEN": ("warn", "Beobachten"), "FINGER WEG": ("bad", "Finger weg"),
          "ZU WENIG DATEN": ("muted", "Zu wenig Daten"), "WARTEN AUF TREND": ("orange", "Warten auf Trend")}
AMPEL = {"GRÜN": "good", "GELB": "warn", "ROT": "bad"}
PHASE = {"MDAX": C["mdax"], "GOLD": C["gold"], "DAX": C["dax"]}
FONT = "Jost, system-ui, sans-serif"
SERIF = "'Cormorant Garamond', Georgia, serif"
MONO = "'IBM Plex Mono', ui-monospace, monospace"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;0,600;1,400;1,500&family=Jost:wght@300;400;500&family=IBM+Plex+Mono:wght@400;500&display=swap');
.stApp, .stApp p, .stApp li, .stApp input, .stApp td {{ font-family: {FONT} !important; font-weight: 300; }}
.stApp b, .stApp strong {{ font-weight: 500; }}
.stApp label, .stApp button, .stApp th, .stTabs [data-baseweb="tab"] p {{ font-family: {MONO} !important; }}
.stApp {{ background: {C['bg']}; background-image: linear-gradient({C['grid']}55 1px, transparent 1px), linear-gradient(90deg, {C['grid']}55 1px, transparent 1px); background-size: 64px 64px; }}
#MainMenu, footer, header [data-testid="stToolbar"], [data-testid="stDecoration"] {{ visibility: hidden; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 1.2rem; max-width: 1240px; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .titel {{ font-family: {SERIF} !important; font-weight: 500 !important; letter-spacing: 0; color: {C['fg']}; }}
.stApp h2 {{ font-size: 2.1rem; }} .stApp h3 {{ font-size: 1.55rem; }}
.gold {{ color: {C['gold']} !important; font-style: italic; }}
.stApp .mono, .stApp .mono * {{ font-family: {MONO} !important; }}
.fav {{ min-height: 420px; }}
section[data-testid="stSidebar"] {{ background: {C['panel']}; border-right: 1px solid {C['line']}; }}
section[data-testid="stSidebar"] label p {{ font-size: .72rem; letter-spacing: .16em; text-transform: uppercase; color: {C['muted']}; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom: 1px solid {C['line']}; }}
.stTabs [role="tab"] {{ padding: 12px 16px; }}
.stTabs [role="tab"] p, .stTabs [role="tab"] [data-testid="stMarkdownContainer"] p {{ font-family: {MONO} !important; font-size: .74rem; letter-spacing: .18em; text-transform: uppercase; }}
.stTabs [role="tab"][aria-selected="true"] p {{ color: {C['gold']}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {C['gold']}; }}
div[data-testid="stExpander"] {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 2px; }}
.stButton button, .stFormSubmitButton button {{ border-radius: 2px; font-size: .76rem; letter-spacing: .16em; text-transform: uppercase; padding: .6rem 1.1rem; }}
.stButton button p, .stFormSubmitButton button p {{ font-family: {MONO} !important; font-size: .76rem; }}
.stFormSubmitButton button[kind="primaryFormSubmit"], .stButton button[kind="primary"] {{ background: {C['gold']}; border-color: {C['gold']}; color: {C['bg']}; }}
.card {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 2px; padding: 22px 24px; height: 100%; }}
.card h3 {{ margin: 0 0 4px; font-size: 1.45rem; line-height: 1.15; }}
.eyebrow {{ font-family: {MONO}; font-size: .68rem; letter-spacing: .2em; text-transform: uppercase; color: {C['muted']}; font-weight: 400; }}
.mono {{ font-family: {MONO}; font-variant-numeric: tabular-nums; }}
.muted {{ color: {C['muted']}; }}
.small {{ font-size: .88rem; }}
.pill {{ display: inline-flex; align-items: center; gap: 7px; padding: 4px 10px; border: 1px solid; border-radius: 2px; font-family: {MONO}; font-size: .68rem; letter-spacing: .14em; text-transform: uppercase; white-space: nowrap; }}
.dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}
.topbar {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; padding-bottom: 14px; border-bottom: 1px solid {C['line']}; }}
.marke {{ font-family: {SERIF}; font-size: 1.45rem; letter-spacing: .3em; line-height: 1.25; text-transform: uppercase; color: {C['fg']}; }}
.marke span {{ color: {C['gold']}; }}
.band {{ overflow: hidden; border-bottom: 1px solid {C['line']}; background: {C['panel']}cc; margin: 0 0 22px; white-space: nowrap; }}
.band .lauf {{ display: inline-flex; animation: lauf 60s linear infinite; }}
.band:hover .lauf {{ animation-play-state: paused; }}
.band .it {{ font-family: {MONO}; font-size: .8rem; letter-spacing: .08em; padding: 10px 28px; border-right: 1px solid {C['line']}; }}
@keyframes lauf {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-50%); }} }}
@media (prefers-reduced-motion: reduce) {{ .band .lauf {{ animation: none; }} }}
.hero {{ font-family: {SERIF}; font-size: 3.1rem; line-height: 1.05; font-weight: 400; margin: .2rem 0 .3rem; color: {C['fg']}; }}
.verdict {{ padding: 22px 26px; border: 1px solid; border-radius: 2px; }}
.verdict .titel {{ font-variant-numeric: lining-nums; font-family: {SERIF}; font-size: 2.3rem; font-style: italic; font-weight: 500; line-height: 1.05; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 14px; }}
.kpi {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 2px; padding: 18px 20px; }}
.kpi .v {{ font-variant-numeric: lining-nums; font-family: {SERIF}; font-size: 2.1rem; font-weight: 500; line-height: 1.1; margin: 8px 0 2px; }}
.kpi .k {{ font-family: {MONO}; font-size: .66rem; letter-spacing: .18em; text-transform: uppercase; color: {C['muted']}; }}
.kpi .u {{ font-size: .85rem; color: {C['muted']}; }}
.bar {{ display: grid; grid-template-columns: 180px minmax(0,1fr) 44px; gap: 14px; align-items: center; padding: 9px 0; border-bottom: 1px solid {C['grid']}; }}
.track {{ height: 4px; background: {C['grid']}; overflow: hidden; }}
.track span {{ display: block; height: 100%; }}
.rank {{ width: 100%; border-collapse: collapse; font-size: .95rem; }}
.rank th {{ text-align: left; font-family: {MONO}; font-size: .66rem; letter-spacing: .18em; text-transform: uppercase; color: {C['muted']}; font-weight: 400; padding: 10px 12px; border-bottom: 1px solid {C['line']}; }}
.rank td {{ padding: 11px 12px; border-bottom: 1px solid {C['grid']}; vertical-align: middle; }}
.rank tr:hover td {{ background: {C['grid']}88; }}
.year {{ display: grid; grid-template-columns: repeat(12, minmax(0,1fr)); gap: 2px; position: relative; margin: 30px 0 12px; }}
.year div {{ height: 46px; display: flex; align-items: center; justify-content: center; font-family: {MONO}; font-size: .72rem; letter-spacing: .1em; color: {C['bg']}; }}
.today {{ position: absolute; top: -26px; bottom: -4px; width: 2px; background: {C['fg']}; }}
.today span {{ position: absolute; top: -3px; left: 7px; font-family: {MONO}; font-size: .66rem; letter-spacing: .16em; text-transform: uppercase; color: {C['fg']}; white-space: nowrap; }}
.signal {{ padding: 14px 18px; border: 1px solid; border-radius: 2px; }}
@media (max-width: 800px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} .bar {{ grid-template-columns: 120px minmax(0,1fr) 36px; }} .hero {{ font-size: 2.3rem; }} }}
</style>
""", unsafe_allow_html=True)


def e(x):
    return html.escape(str(x if x is not None else ""))


def pill(text, farbe):
    return (f'<span class="pill" style="background:{C.get(farbe + "bg", C["grid"])};color:{C[farbe]};border-color:{C[farbe]}55">'
            f'<span class="dot" style="background:{C[farbe]}"></span>{e(text)}</span>')


def score_farbe(s, gut=65, mittel=50):
    return "muted" if s is None else "good" if s >= gut else "warn" if s >= mittel else "bad"


def md(x):
    st.markdown(x, unsafe_allow_html=True)


def chart_stil(fig, hoehe):
    fig.update_layout(height=hoehe, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family=MONO, color=C["muted"], size=11),
                      hovermode="x unified", hoverlabel=dict(font_family=MONO, bgcolor=C["panel"], bordercolor=C["line"], font_color=C["fg"]),
                      legend=dict(orientation="h", y=1.1, x=0, bgcolor="rgba(0,0,0,0)"))
    fig.update_xaxes(showgrid=False, linecolor=C["line"])
    fig.update_yaxes(gridcolor=C["grid"], zeroline=False)
    return fig


CHART_CFG = {"displayModeBar": False}


# ---------------------------------------------------------------- Passwortschutz
def anmelde_karte(titel, text):
    _, mitte, _ = st.columns([1, 1.2, 1])
    with mitte:
        md(f'<div style="margin-top:14vh;text-align:center"><div class="marke">Aktien <span>Check</span></div>'
           f'<div style="width:40px;height:1px;background:{C["gold"]};margin:22px auto"></div>'
           f'<h2 style="margin:.2rem 0">{e(titel)}</h2><p class="muted">{e(text)}</p></div>')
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
    mitte = anmelde_karte("Willkommen zurück", "Bitte Passwort eingeben.")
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


@st.cache_data(ttl=900, show_spinner=False)
def lade_laufband():
    return A.laufband()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def lade_labor():
    return A.labor_kurven()


def letzter_screener():
    dateien = sorted(glob.glob(os.path.join(A.REPORT_DIR, "screener_*.json")))
    return (pd.read_json(dateien[-1]), os.path.basename(dateien[-1])[9:19]) if dateien else (None, None)


# ---------------------------------------------------------------- Seitenleiste
with st.sidebar:
    md('<div class="marke" style="font-size:1.15rem;margin:.2rem 0 1.4rem">Aktien<br><span>Check</span></div>')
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
md(f'<div class="topbar"><div class="eyebrow">{dt.date.today():%d.%m.%Y} · Analyse für Aktien und ETFs</div>'
   f'<div>{pill("Markt-Ampel " + markt, AMPEL[markt]) if markt else ""}</div></div>')
band = lade_laufband()
if band:
    teile_ = "".join(f'<span class="it">{e(b["name"])} &nbsp;<span class="muted">{A.fmt(b["kurs"], nk=4 if b["kurs"] < 10 else 2)}</span>'
                     f' &nbsp;<span style="color:{C["good"] if b["veraenderung"] >= 0 else C["bad"]}">'
                     f'{"+" if b["veraenderung"] >= 0 else "−"}{abs(b["veraenderung"]) * 100:.2f} %</span></span>' for b in band)
    md(f'<div class="band"><div class="lauf">{teile_}{teile_}</div></div>')
md('<div class="hero">Ruhig entscheiden,<br><span class="gold">mit klaren Zahlen.</span></div>')

tab_vorschlag, tab_analyse, tab_labor, tab_hamster, tab_info = st.tabs(
    [":material/explore: Entdecken", ":material/query_stats: Analyse", ":material/science: Labor",
     ":material/event_repeat: ETF-Hamster", ":material/help: So funktioniert's"])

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
            md('<h3 style="margin:.4rem 0 .8rem">Die <span class="gold">Favoriten</span> von heute</h3>')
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

        md('<h3 style="margin:1.6rem 0 .5rem">Rangliste</h3>')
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
            f'<div class="kpi"><div class="k">{k}</div><div class="v" style="color:{C[f]}">{v}</div>'
            f'<div class="u">{u}</div></div>' for k, v, f, u in kacheln) + "</div>")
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
            fig.add_trace(go.Scatter(x=c.index[-tage:], y=c[-tage:], name="Kurs", line=dict(color=C["gold"], width=2),
                                     fill="tozeroy", fillcolor="rgba(201,164,92,0.07)"))
            fig.add_trace(go.Scatter(x=ma.index[-tage:], y=ma[-tage:], name="200-Tage-Linie",
                                     line=dict(color=C["muted"], width=1.4, dash="dot")))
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

# ---------------------------------------------------------------- Labor
def pz(x):
    """Prozentzahl grün wenn positiv, rot wenn negativ."""
    if x is None:
        return "–"
    farbe = C["good"] if x > 0 else C["bad"] if x < 0 else C["fg"]
    return f'<span style="color:{farbe}">{"+" if x > 0 else ""}{A.fmt(x, "pct")}</span>'


with tab_labor:
    md('<div class="eyebrow" style="margin-top:.3rem">Strategien im Vergleich</div>'
       '<h2 style="margin:0 0 .4rem">Das <span class="gold">Labor</span></h2>'
       '<p class="muted" style="margin:0 0 1.2rem">Wähle zwei Strategien und sieh, wie sich 100 € damit seit 2004 entwickelt hätten. '
       'Vergangene Ergebnisse sagen nichts Sicheres über die Zukunft.</p>')
    try:
        with st.spinner("Rechne die Strategien nach …"):
            K = lade_labor()
    except Exception as err:
        K = None
        st.error(f"Die Kursdaten ließen sich gerade nicht laden ({type(err).__name__}). Bitte später noch einmal versuchen.")
    if K is not None and len(K):
        namen = list(A.LABOR_STRATEGIEN)
        w1, w2, w3 = st.columns([1.2, 1.2, 1.4])
        a_name = w1.selectbox("Strategie A", namen, index=namen.index("ETF-Hamster 2.0"))
        b_name = w2.selectbox("Strategie B", namen, index=namen.index("DAX kaufen & halten"))
        zr = w3.segmented_control("Zeitraum", ["Alles", "10 J.", "5 J.", "3 J.", "1 J."], default="Alles") or "Alles"
        if zr != "Alles":
            ab_ = K.index[-1] - pd.DateOffset(years=int(zr.split()[0]))
            Kz = K[K.index >= ab_]
        else:
            Kz = K
        Kz = Kz / Kz.iloc[0] * 100
        farben = {a_name: C["gold"], b_name: C["mdax"]}
        log = st.toggle("Logarithmische Skala", value=zr == "Alles", help="Bei langen Zeiträumen sind gleiche prozentuale Schritte dann gleich hoch.")
        fig = go.Figure()
        for n in dict.fromkeys([a_name, b_name]):
            fig.add_trace(go.Scatter(x=Kz.index, y=Kz[n], name=n, line=dict(color=farben[n], width=2),
                                     hovertemplate="%{y:,.0f}<extra>" + n + "</extra>"))
        if log:
            stufen = [v for v in (25, 50, 100, 200, 500, 1000, 2000, 5000, 10000)
                      if Kz[[a_name, b_name]].min().min() / 1.6 <= v <= Kz[[a_name, b_name]].max().max() * 1.6]
            fig.update_yaxes(type="log", tickvals=stufen, ticktext=[f"{v:,}".replace(",", ".") for v in stufen])
        st.plotly_chart(chart_stil(fig, 380), width="stretch", config=CHART_CFG)

        kart = st.columns(2)
        for sp, n in zip(kart, [a_name, b_name]):
            z = A.labor_kennzahlen(Kz[n])
            text, gruppe = A.LABOR_STRATEGIEN[n]
            werte = [("Rendite p.a.", pz(z["rendite"])), ("Schwankung p.a.", A.fmt(z["vola"], "pct")),
                     ("Größter Verlust", pz(z["maxdd"])), ("Aus 1.000 € wurden", f'{A.fmt(z["endwert"], nk=0)} €')]
            sp.markdown(f'<div class="card"><div class="eyebrow">{e(gruppe)}</div>'
                        f'<h3 style="color:{farben[n]}">{e(n)}</h3><p class="small muted" style="margin:0 0 14px">{e(text)}</p>'
                        f'<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px">'
                        + "".join(f'<div><div class="eyebrow">{k}</div><div class="mono" style="font-size:1.3rem">{v}</div></div>' for k, v in werte)
                        + '</div></div>', unsafe_allow_html=True)

        st.write("")
        st.markdown("### Rückschläge")
        md('<p class="small muted" style="margin-top:-.4rem">Wie weit lag die Strategie jeweils unter ihrem bisherigen Höchststand? '
           'Das zeigt, wie viel Nerven sie gekostet hätte.</p>')
        fig2 = go.Figure()
        for n in dict.fromkeys([a_name, b_name]):
            dd = (Kz[n] / Kz[n].cummax() - 1) * 100
            fig2.add_trace(go.Scatter(x=dd.index, y=dd, name=n, line=dict(color=farben[n], width=1.4),
                                      hovertemplate="%{y:.1f} %<extra>" + n + "</extra>"))
        fig2.update_yaxes(ticksuffix=" %")
        st.plotly_chart(chart_stil(fig2, 220), width="stretch", config=CHART_CFG)

        st.markdown("### Alle Strategien im gewählten Zeitraum")
        zeilen = ""
        tab = sorted(((n, A.labor_kennzahlen(Kz[n])) for n in namen), key=lambda x: -(x[1]["rendite"] or -9))
        for n, z in tab:
            mark = f' style="color:{farben[n]}"' if n in farben else ""
            zeilen += (f'<tr><td{mark}><b>{e(n)}</b><br><span class="small muted">{e(A.LABOR_STRATEGIEN[n][1])}</span></td>'
                       f'<td class="mono">{pz(z["rendite"])}</td><td class="mono">{A.fmt(z["vola"], "pct")}</td>'
                       f'<td class="mono">{pz(z["maxdd"])}</td><td class="mono">{A.fmt(z["endwert"], nk=0)} €</td></tr>')
        md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Strategie</th><th>Rendite p.a.</th>'
           f'<th>Schwankung</th><th>Größter Verlust</th><th>Aus 1.000 €</th></tr>{zeilen}</table></div>')
        md(f'<p class="small muted" style="margin-top:.8rem">Daten {K.index[0]:%m/%Y} bis {K.index[-1]:%d.%m.%Y} von Yahoo Finance. '
           'Vereinfacht: keine Kosten, keine Steuern, kein Zins auf Bargeld. DAX und MDAX enthalten Dividenden, S&P 500 und Nasdaq 100 nicht '
           '(und sind in Dollar gerechnet). Häufiges Handeln wie bei Mad Monday kostet in echt deutlich mehr. Keine Anlageberatung.</p>')

# ---------------------------------------------------------------- Hamster
with tab_hamster:
    with st.spinner("Lade Hamster-Status …"):
        hs = lade_hamster(dt.date.today())
    phase, naechste = hs["phase"], hs["naechste"]
    h, n = A.HAMSTER[phase], A.HAMSTER[naechste]
    md(f'<div class="eyebrow" style="margin-top:.3rem">Saisonale Strategie</div><h2 style="margin:0 0 1rem">ETF-Hamster <span class="gold">2.0</span></h2>')
    kacheln = [("Jetzt halten", phase, PHASE[phase]), ("Seit Phasenbeginn", A.fmt(hs["perf"], "pct"), C["fg"]),
               ("Nächster Wechsel", f'{hs["wechsel"]:%d.%m.%Y}', C["fg"]), ("Noch", f'{hs["tage"]} Tage', C["fg"])]
    md('<div class="kpis">' + "".join(f'<div class="kpi"><div class="k">{k}</div><div class="v" style="color:{f}">{v}</div></div>'
                                      for k, v, f in kacheln) + "</div>")

    monate = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
    zuordnung = ["MDAX"] * 7 + ["GOLD"] * 2 + ["DAX"] * 3
    heute = hs["heute"]
    pos = ((heute.month - 1) + (heute.day - 1) / 31) / 12 * 100
    leiste = "".join(f'<div style="background:{PHASE[z]}">{m}</div>' if z == phase else
                     f'<div style="background:transparent;border:1px solid {PHASE[z]}66;color:{PHASE[z]}">{m}</div>'
                     for m, z in zip(monate, zuordnung))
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
            fig = go.Figure(go.Scatter(x=list(ab.index), y=ab.values, line=dict(color=PHASE[phase], width=2),
                                       fill="tozeroy", fillcolor="rgba(201,164,92,0.07)", name="Kurs"))
            fig.update_yaxes(range=[ab.min() * 0.98, ab.max() * 1.02], title="€")
            st.plotly_chart(chart_stil(fig, 280), width="stretch", config=CHART_CFG)

    with st.expander("Steuern beim Wechsel (deutscher Broker)", icon=":material/receipt_long:"):
        for x in A.STEUER_HINWEISE:
            st.markdown(f"- {x}")
        st.caption("Keine Steuerberatung.")

# ---------------------------------------------------------------- Info
with tab_info:
    md(f'<h2 style="margin:.3rem 0 1rem">So <span class="gold">funktioniert\'s</span></h2>')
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
