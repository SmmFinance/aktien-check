"""
Visuelle Oberfläche für das Analyse-Tool.
Start: Desktop-Symbol „Aktien-Check“ (oder: streamlit run app.py)
"""
import datetime as dt
import glob
import html
import json
import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import analyse as A

st.set_page_config(page_title="Aktien-Check", page_icon="icon.png" if os.path.exists("icon.png") else "📈",
                   layout="wide", initial_sidebar_state="collapsed")

# ---------------------------------------------------------------- Design
# Fünf Farbdesigns. Gewählt wird oben rechts („Design“), gespeichert in berichte/einstellungen.json.
DESIGNS = {
    "navy": dict(name="Navy & Gold (bisher)", hell=False, bg="#0b1220", panel="#111a2b", panel2="#0e1626", fg="#ece6d8", muted="#8d96a8",
                 line="#1f2b40", grid="#172236", gold="#c9a45c", good="#5fb98c", warn="#d9aa45", bad="#e0766d", orange="#e38d50",
                 dax="#c9cfdb", mdax="#7f9bd6", lila="#b48ad6"),
    "hell": dict(name="Hell & Klar", hell=True, bg="#f6f4ef", panel="#ffffff", panel2="#fbfaf7", fg="#1d2433", muted="#6b7280",
                 line="#e3ded3", grid="#efebe3", gold="#a9782a", good="#1f8a5b", warn="#b7791f", bad="#c2413a", orange="#c8641f",
                 dax="#4b5563", mdax="#3d63b8", lila="#7c4dbe"),
    "graphit": dict(name="Graphit & Mint", hell=False, bg="#0f1112", panel="#17191b", panel2="#131516", fg="#e8eaea", muted="#8a9094",
                    line="#26292c", grid="#1d2022", gold="#3ddc97", good="#3ddc97", warn="#f5b942", bad="#f2665e", orange="#f28c45",
                    dax="#d1d5db", mdax="#60a5fa", lila="#c084fc"),
    "tiefsee": dict(name="Tiefsee & Türkis", hell=False, bg="#06181d", panel="#0b242a", panel2="#091f24", fg="#e6f2f1", muted="#86a3a6",
                    line="#16363d", grid="#102c32", gold="#2dd4bf", good="#4ade80", warn="#fbbf24", bad="#fb7185", orange="#fb923c",
                    dax="#cbd5e1", mdax="#a78bfa", lila="#f0abfc"),
    "bordeaux": dict(name="Bordeaux & Creme", hell=False, bg="#1a1012", panel="#25171a", panel2="#201416", fg="#f3e9dc", muted="#a8958f",
                     line="#3a262a", grid="#2e1e21", gold="#d9a86c", good="#86c08a", warn="#e9c46a", bad="#ef7a5c", orange="#e8945a",
                     dax="#e6dccf", mdax="#8fb3d9", lila="#c9a0dc"),
}
EINSTELLUNGEN = os.path.join(A.REPORT_DIR, "einstellungen.json")


def einstellungen():
    try:
        with open(EINSTELLUNGEN, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def einstellung_setzen(**werte):
    d = einstellungen()
    d.update(werte)
    os.makedirs(A.REPORT_DIR, exist_ok=True)
    with open(EINSTELLUNGEN, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def _rgba(h, a):
    h = h.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


DESIGN = st.session_state.get("design") or einstellungen().get("design") or "navy"
if DESIGN not in DESIGNS:
    DESIGN = "navy"
_D = DESIGNS[DESIGN]
C = {k: v for k, v in _D.items() if k not in ("name", "hell")}
C.update(accent=_D["gold"], goodbg=_rgba(_D["good"], .12 if _D["hell"] else .10), warnbg=_rgba(_D["warn"], .12 if _D["hell"] else .10),
         badbg=_rgba(_D["bad"], .12 if _D["hell"] else .10), orangebg=_rgba(_D["orange"], .12 if _D["hell"] else .10),
         mutedbg=_rgba(_D["muted"], .10), goldfill=_rgba(_D["gold"], .07), goldbg=_rgba(_D["gold"], .12))
MUSTERDEPOT_DATEI = os.path.join(A.REPORT_DIR, "musterdepot.json")
ECHT = (st.session_state.get("depot_quelle") or einstellungen().get("depot_quelle") or "Musterdepot") == "Echtes Depot"
A.DEPOT_DATEI = A.ECHTES_DEPOT_DATEI if ECHT else MUSTERDEPOT_DATEI
URTEIL = {"KAUFKANDIDAT": ("good", "Kaufkandidat"), "BEOBACHTEN": ("warn", "Beobachten"), "FINGER WEG": ("bad", "Finger weg"),
          "ZU WENIG DATEN": ("muted", "Zu wenig Daten"), "WARTEN AUF TREND": ("orange", "Warten auf Trend")}
AMPEL = {"GRÜN": "good", "GELB": "warn", "ROT": "bad"}
PHASE = {"MDAX": C["mdax"], "GOLD": C["gold"], "DAX": C["dax"]}
HEBEL_FARBEN = {1: C["dax"], 2: C["gold"], 3: C["orange"], 5: C["bad"], 10: C["lila"]}
FONT = "Jost, system-ui, sans-serif"
SERIF = "'Cormorant Garamond', Georgia, serif"
MONO = "'IBM Plex Mono', ui-monospace, monospace"

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,600;1,500&family=Jost:wght@300;400;500&family=IBM+Plex+Mono:wght@400;500&display=swap');
.stApp, .stApp p, .stApp li, .stApp input, .stApp td, .stApp label, .stApp button {{ font-family: {FONT} !important; }}
.stApp p, .stApp li, .stApp td {{ font-weight: 300; }}
.stApp b, .stApp strong {{ font-weight: 500; }}
.stApp {{ background: {C['bg']}; }}
#MainMenu, footer, header [data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stSidebarCollapsedControl"] {{ visibility: hidden; }}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding-top: 1.4rem; max-width: 1180px; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .titel {{ font-family: {SERIF} !important; font-weight: 600 !important; letter-spacing: 0; color: {C['fg']}; }}
.stApp h2 {{ font-size: 2rem; }} .stApp h3 {{ font-size: 1.4rem; }}
.gold {{ color: {C['gold']} !important; font-style: italic; }}
.stApp .mono, .stApp .mono * {{ font-family: {MONO} !important; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 2px; border-bottom: 1px solid {C['line']}; overflow-x: auto; }}
.stTabs [role="tab"] {{ padding: 10px 14px; }}
.stTabs [role="tab"] p, .stTabs [role="tab"] [data-testid="stMarkdownContainer"] p {{ font-family: {FONT} !important; font-size: .95rem; font-weight: 400; letter-spacing: .01em; }}
.stTabs [role="tab"][aria-selected="true"] p {{ color: {C['gold']}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background: {C['gold']}; height: 2px; }}
div[data-testid="stExpander"] {{ background: {C['panel2']}; border: 1px solid {C['line']}; border-radius: 12px; }}
.stButton button, .stFormSubmitButton button {{ border-radius: 10px; font-weight: 400; }}
.stFormSubmitButton button[kind="primaryFormSubmit"], .stButton button[kind="primary"] {{ background: {C['gold']}; border-color: {C['gold']}; color: {C['bg']}; }}
.stFormSubmitButton button[kind="primaryFormSubmit"] p, .stButton button[kind="primary"] p {{ color: {C['bg']}; font-weight: 500; }}
div[data-testid="stTextInput"] input {{ font-size: 1rem; }}
.card {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 14px; padding: 20px 22px; height: 100%; }}
.card h3 {{ margin: 0 0 4px; font-size: 1.35rem; line-height: 1.15; }}
.eyebrow {{ font-size: .72rem; letter-spacing: .12em; text-transform: uppercase; color: {C['muted']}; font-weight: 400; }}
.mono {{ font-family: {MONO}; font-variant-numeric: tabular-nums; }}
.muted {{ color: {C['muted']}; }}
.small {{ font-size: .9rem; }}
.pill {{ display: inline-flex; align-items: center; gap: 7px; padding: 3px 11px; border: 1px solid; border-radius: 999px; font-size: .78rem; white-space: nowrap; }}
.dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}
.topbar {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }}
.marke {{ font-family: {SERIF}; font-size: 1.5rem; font-weight: 600; letter-spacing: .02em; color: {C['fg']}; }}
.marke span {{ color: {C['gold']}; font-style: italic; }}
.band {{ overflow: hidden; border: 1px solid {C['line']}; border-radius: 12px; background: {C['panel2']}; margin: 0 0 14px; white-space: nowrap; }}
.band .lauf {{ display: inline-flex; animation: lauf 70s linear infinite; }}
.band:hover .lauf {{ animation-play-state: paused; }}
.band .it {{ font-family: {MONO}; font-size: .78rem; padding: 8px 24px; }}
@keyframes lauf {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-50%); }} }}
@media (prefers-reduced-motion: reduce) {{ .band .lauf {{ animation: none; }} }}
.verdict {{ padding: 20px 24px; border: 1px solid; border-radius: 14px; }}
.verdict .titel {{ font-variant-numeric: lining-nums; font-family: {SERIF}; font-size: 2.1rem; font-style: italic; font-weight: 600; line-height: 1.05; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 12px; }}
.kpi {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 14px; padding: 16px 18px; }}
.kpi .v {{ font-variant-numeric: lining-nums tabular-nums; font-family: {FONT}; font-size: 1.7rem; font-weight: 400; line-height: 1.15; margin: 6px 0 2px; }}
.kpi .k {{ font-size: .72rem; letter-spacing: .1em; text-transform: uppercase; color: {C['muted']}; }}
.kpi .u {{ font-size: .85rem; color: {C['muted']}; }}
.bar {{ display: grid; grid-template-columns: 180px minmax(0,1fr) 44px; gap: 14px; align-items: center; padding: 9px 0; border-bottom: 1px solid {C['grid']}; }}
.track {{ height: 5px; background: {C['grid']}; overflow: hidden; border-radius: 3px; }}
.track span {{ display: block; height: 100%; border-radius: 3px; }}
.rank {{ width: 100%; border-collapse: collapse; font-size: .95rem; }}
.rank th {{ text-align: left; font-size: .7rem; letter-spacing: .1em; text-transform: uppercase; color: {C['muted']}; font-weight: 400; padding: 10px 12px; border-bottom: 1px solid {C['line']}; }}
.rank td {{ padding: 11px 12px; border-bottom: 1px solid {C['grid']}; vertical-align: middle; }}
.rank tr:last-child td {{ border-bottom: none; }}
.rank tr:hover td {{ background: {C['grid']}88; }}
.rank .r {{ text-align: right; white-space: nowrap; }}
.stApp table.rank, .stApp table.rank tr, .stApp table.rank th, .stApp table.rank td {{ border-left: none !important; border-right: none !important; border-top: none !important; background: transparent; }}
.stApp table.rank {{ border: none !important; margin: 0; }}
.year {{ display: grid; grid-template-columns: repeat(12, minmax(0,1fr)); gap: 3px; position: relative; margin: 30px 0 12px; }}
.year div {{ height: 44px; display: flex; align-items: center; justify-content: center; font-size: .78rem; color: {C['bg']}; border-radius: 6px; }}
.today {{ position: absolute; top: -26px; bottom: -4px; width: 2px; background: {C['fg']}; }}
.today span {{ position: absolute; top: -3px; left: 7px; font-size: .72rem; letter-spacing: .1em; text-transform: uppercase; color: {C['fg']}; white-space: nowrap; }}
.signal {{ padding: 13px 18px; border: 1px solid; border-radius: 12px; }}
.treffer {{ padding: 10px 2px; border-bottom: 1px solid {C['grid']}; }}
.hinweis {{ font-size: .86rem; color: {C['muted']}; margin-top: 1rem; }}
.big {{ font-size: 2.6rem; font-weight: 400; line-height: 1.05; font-variant-numeric: tabular-nums; }}
.stApp, .stApp p, .stApp li, .stApp label, .stApp span, .stApp td, .stApp th, .stApp div[data-testid="stMarkdownContainer"] {{ color: {C['fg']}; }}
.stApp .muted, .stApp .muted * {{ color: {C['muted']} !important; }}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] * {{ color: {C['muted']} !important; }}
.stApp [data-testid="stTextInputRootElement"], .stApp [data-testid="stTextInputRootElement"] > div, .stApp [data-baseweb="input"] > div, .stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div, .stApp textarea,
.stApp [data-testid="stNumberInputContainer"], .stApp [data-testid="stDateInputField"] {{ background: {C['panel']} !important; border-color: {C['line']} !important; color: {C['fg']} !important; }}
.stApp input, .stApp textarea, .stApp [data-baseweb="select"] * {{ color: {C['fg']} !important; -webkit-text-fill-color: {C['fg']}; }}
.stApp input::placeholder {{ color: {C['muted']} !important; -webkit-text-fill-color: {C['muted']}; }}
.stApp [data-testid="stNumberInput"] button {{ background: {C['panel2']} !important; color: {C['fg']} !important; border-color: {C['line']} !important; }}
[data-baseweb="popover"] ul, [data-baseweb="popover"] li, [data-baseweb="menu"], [data-baseweb="popover"] [role="listbox"] {{ background: {C['panel']} !important; color: {C['fg']} !important; }}
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] li[aria-selected="true"] {{ background: {C['grid']} !important; }}
.stApp [data-testid="stSelectbox"] [role="group"], .stApp [data-testid="stMultiSelect"] [role="group"], .stApp .react-aria-ComboBox [role="group"] {{ background: {C['panel']} !important; border-color: {C['line']} !important; }}
.stApp [data-testid="stSelectbox"] button, .stApp .react-aria-ComboBox button {{ color: {C['muted']} !important; }}
.react-aria-Popover, [role="listbox"], .react-aria-ListBox {{ background: {C['panel']} !important; color: {C['fg']} !important; border-color: {C['line']} !important; }}
[role="listbox"] [role="option"], [role="listbox"] [role="option"] * {{ color: {C['fg']} !important; }}
[role="listbox"] [role="option"][data-focused], [role="listbox"] [role="option"]:hover, [role="listbox"] [role="option"][aria-selected="true"] {{ background: {C['grid']} !important; }}
[role="listbox"] header, [role="listbox"] [role="presentation"] {{ color: {C['muted']} !important; background: {C['panel']} !important; }}
[data-baseweb="popover"] li * {{ color: {C['fg']} !important; }}
[data-testid="stPopoverBody"] {{ background: {C['panel']} !important; color: {C['fg']}; border: 1px solid {C['line']}; }}
.stApp .stButton button[kind="secondary"], .stApp .stDownloadButton button, .stApp [data-testid="stPopover"] button,
.stApp .stFormSubmitButton button[kind="secondaryFormSubmit"] {{ background: {C['panel']}; border: 1px solid {C['line']}; color: {C['fg']}; }}
.stApp .stButton button[kind="secondary"]:hover, .stApp .stDownloadButton button:hover {{ border-color: {C['gold']}; color: {C['gold']}; }}
.stApp .stButton button[kind="secondary"] p, .stApp .stDownloadButton button p {{ color: inherit; }}
.stApp [data-testid="stButtonGroup"] button {{ background: {C['panel']}; border-color: {C['line']}; color: {C['muted']}; }}
.stApp [data-testid="stButtonGroup"] button[aria-checked="true"], .stApp [data-testid="stButtonGroup"] button[kind$="Active"] {{ background: {C['goldbg']}; border-color: {C['gold']}; color: {C['gold']}; }}
.stApp [data-testid="stButtonGroup"] button p {{ color: inherit; }}
.stApp [data-testid="stSlider"] [role="slider"], .stApp [data-testid="stSlider"] div[style*="translate"] > div:first-child {{ background: {C['gold']}; }}
.stApp [data-testid="stExpander"] summary, .stApp [data-testid="stExpander"] summary * {{ color: {C['fg']}; }}
.stApp [data-testid="stExpander"] details {{ border-color: {C['line']}; }}
.stApp [data-testid="stAlert"] {{ background: {C['panel2']}; color: {C['fg']}; }}
.stApp [data-testid="stCheckbox"] span, .stApp [data-testid="stRadio"] span {{ border-color: {C['muted']}; }}
.stApp [data-testid="stToggle"] label > div:first-child {{ background: {C['line']}; }}
.stApp [data-testid="stFileUploaderDropzone"] {{ background: {C['panel']}; border: 1px dashed {C['line']}; }}
.stApp [data-testid="stTabs"] [role="tab"] p {{ color: {C['muted']}; }}
.stApp [data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{ color: {C['gold']}; }}
.stApp [data-testid="stSpinner"] * {{ color: {C['muted']}; }}
.stApp code {{ background: {C['panel2']}; color: {C['fg']}; }}
[data-testid="stPopoverBody"] p, [data-testid="stPopoverBody"] label, [data-testid="stPopoverBody"] span {{ color: {C['fg']}; }}
[data-testid="stPopoverBody"] [data-testid="stCaptionContainer"] * {{ color: {C['muted']} !important; }}
@media (max-width: 800px) {{ .kpis {{ grid-template-columns: repeat(2, minmax(0,1fr)); }} .bar {{ grid-template-columns: 120px minmax(0,1fr) 36px; }} .big {{ font-size: 2rem; }} }}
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


def pz(x, nk=1):
    """Prozentzahl grün wenn positiv, rot wenn negativ."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    farbe = C["good"] if x > 0 else C["bad"] if x < 0 else C["fg"]
    return f'<span style="color:{farbe}">{"+" if x > 0 else ""}{A.fmt(x, "pct", nk)}</span>'


def eur(x, nk=2, vorzeichen=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    t = A.fmt(abs(x) if vorzeichen else x, nk=nk) + " €"
    if vorzeichen:
        farbe = C["good"] if x > 0 else C["bad"] if x < 0 else C["fg"]
        return f'<span style="color:{farbe}">{"+" if x > 0 else "−" if x < 0 else ""}{t}</span>'
    return t


def kopf(eyebrow, titel_html, text=None):
    md(f'<div class="eyebrow" style="margin-top:.6rem">{eyebrow}</div><h2 style="margin:0 0 .3rem">{titel_html}</h2>'
       + (f'<p class="muted" style="margin:0 0 1.1rem;max-width:760px">{text}</p>' if text else ""))


def chart_stil(fig, hoehe):
    fig.update_layout(height=hoehe, margin=dict(l=4, r=4, t=8, b=4), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT, color=C["muted"], size=12),
                      hovermode="x unified", hoverlabel=dict(font_family=FONT, bgcolor=C["panel"], bordercolor=C["line"], font_color=C["fg"]),
                      legend=dict(orientation="h", y=1.08, x=0, bgcolor="rgba(0,0,0,0)", font_color=C["muted"]), separators=",.")
    fig.update_xaxes(showgrid=False, linecolor=C["line"], tickfont_color=C["muted"])
    fig.update_yaxes(gridcolor=C["grid"], zeroline=False, tickfont_color=C["muted"])
    return fig


def linie(fig):
    """Beim Darüberfahren: senkrechte Linie über den ganzen Chart und das genaue Datum."""
    fig.update_xaxes(showspikes=True, spikemode="across", spikesnap="cursor", spikethickness=1, spikedash="solid",
                     spikecolor=C["muted"], hoverformat="%d.%m.%Y")
    fig.update_layout(hovermode="x unified", spikedistance=-1, hoverdistance=-1, separators=",.",
                      font_color=C["muted"], legend_font_color=C["muted"])
    fig.update_xaxes(tickfont_color=C["muted"], title_font_color=C["muted"])
    fig.update_yaxes(tickfont_color=C["muted"], title_font_color=C["muted"])
    return fig


def log_achse(fig, werte):
    lo, hi = max(float(np.nanmin(werte)), 0.5), float(np.nanmax(werte))
    dekaden = np.log10(hi / lo)
    basis = (1,) if dekaden > 2.5 else (1, 3) if dekaden > 1.3 else (1, 2, 5)
    alle = [b * 10 ** k for k in range(0, 8) for b in basis]
    stufen = [v for v in alle if lo / 1.6 <= v <= hi * 1.6]
    fig.update_yaxes(type="log", tickvals=stufen, ticktext=[f"{v:,}".replace(",", ".") for v in stufen])


def zeitraum_schnitt(index, wahl):
    if wahl in (None, "Alles", "Max"):
        return index[0]
    n, einheit = wahl.split()
    off = pd.DateOffset(months=int(n)) if einheit.startswith("M") else pd.DateOffset(years=int(n))
    return index[-1] - off


CHART_CFG = {"displayModeBar": False}


def geh(seite, **werte):
    """Zu einer anderen Seite wechseln (als on_click-Callback) und Werte mitgeben."""
    st.session_state["_springe"] = seite
    for k, v in werte.items():
        st.session_state[k] = v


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
    return A.labor_kurse()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def lade_labor_wert(ticker):
    return A.labor_wert(ticker)


LABOR_EIGEN_DATEI = os.path.join(A.REPORT_DIR, "labor_eigene.json")


def labor_eigene():
    try:
        with open(LABOR_EIGEN_DATEI, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def labor_eigene_setzen(name, ticker=None):
    d = labor_eigene()
    if ticker:
        d[name] = ticker
    else:
        d.pop(name, None)
    os.makedirs(A.REPORT_DIR, exist_ok=True)
    with open(LABOR_EIGEN_DATEI, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def kurzname(n):
    """„iShares Global Water UCITS ETF USD (Dist)“ -> „iShares Global Water“."""
    import re
    k = re.split(r"\s+(UCITS|ETF|\()", n, maxsplit=1)[0].strip(" -")
    return (k or n)[:38]


def _labor_hinzu(name, ticker):
    labor_eigene_setzen(name, ticker)
    st.session_state["suche_labor"] = ""


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def lade_suche(text):
    return A.suche(text)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def lade_hebel(ticker):
    c = A.hebel_kurse(ticker)
    if not len(c):
        raise ValueError("Keine Kurse")
    return c


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def lade_haltedauer(ticker, ab, stufen, art, aufschlag, gebuehr, tage):
    c = lade_hebel(ticker)
    c = c[c.index >= ab]
    return A.hebel_haltedauer(c, list(stufen), art, A.finanzierung(c.index, aufschlag), gebuehr, tage=tage)


@st.cache_data(ttl=900, show_spinner=False)
def lade_kurs(ticker, datum):
    return A.letzter_kurs_eur(ticker, datum)


def trend200(ticker):
    """Letzter Kurs gegen die 200-Tage-Linie: (abstand, ueber) oder None, wenn es zu wenige Kurse gibt."""
    try:
        c = lade_hebel(ticker).dropna()
    except Exception:
        return None
    if len(c) < 200:
        return None
    ma = float(c.iloc[-200:].mean())
    return (float(c.iloc[-1]) / ma - 1, float(c.iloc[-1]) >= ma)


def urteil_aus_rangliste(ticker):
    if df_s is None or not len(df_s):
        return None
    z = df_s[df_s.ticker == ticker]
    return z.iloc[0] if len(z) else None


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def lade_kurse_eur(ticker, jahre):
    ab = pd.Timestamp.today().normalize() - pd.DateOffset(years=jahre)
    k = A.kurse_eur([ticker], ab)
    return k[ticker].dropna() if ticker in k else pd.Series(dtype=float)


@st.cache_data(ttl=900, show_spinner=False)
def lade_depot(depot_json):
    return A.depot_berechnen(json.loads(depot_json))


@st.cache_data(ttl=900, show_spinner=False)
def lade_steuer(depot_json):
    d = json.loads(depot_json)
    return A.steuer_simulation(d, lade_depot(depot_json))


@st.cache_data(ttl=900, show_spinner=False)
def lade_steuer_verkauf(depot_json, ticker, stueck, kurs):
    d = json.loads(depot_json)
    return A.steuer_verkauf_vorab(d, lade_depot(depot_json), ticker, stueck, kurs)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def lade_termine(werte):
    return A.terminkalender(list(werte), tage_zurueck=7, tage_vor=120)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def lade_ueberschneidung(t1, t2):
    return A.etf_ueberschneidung(t1, t2)


@st.cache_data(ttl=3600, show_spinner=False)
def lade_wochenbericht(depot_json, merk_json):
    return A.wochenbericht(json.loads(depot_json) if depot_json else None, json.loads(merk_json))


@st.cache_data(ttl=600, show_spinner=False)
def lade_notenverlauf(ticker, _stand):
    return A.notenverlauf(ticker)


MERKLISTE = os.path.join(A.REPORT_DIR, "merkliste.json")


def merkliste():
    try:
        with open(MERKLISTE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def merkliste_umschalten(ticker, name):
    m = merkliste()
    m = [x for x in m if x["ticker"] != ticker] if any(x["ticker"] == ticker for x in m) else m + [dict(ticker=ticker, name=name)]
    os.makedirs(A.REPORT_DIR, exist_ok=True)
    with open(MERKLISTE, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)


def notenbalken(nv):
    """Kleine farbige Balken: eine Säule pro gespeichertem Tag, Höhe = Note, Farbe = Ergebnis-Bereich."""
    if nv is None or len(nv) < 2:
        return ""
    nv = nv.tail(30)
    lo_, hi_ = float(nv.note.min()), float(nv.note.max())
    if hi_ - lo_ < 20:   # mindestens 20 Punkte Spanne, damit kleine Schwankungen nicht riesig wirken
        mitte = (hi_ + lo_) / 2
        lo_, hi_ = mitte - 10, mitte + 10
    lo_ -= 4
    saeulen = "".join(
        f'<span title="{d:%d.%m.}: Note {n:.0f}" style="flex:1;min-width:3px;border-radius:2px 2px 0 0;'
        f'height:{max(6, min(100, (n - lo_) / (hi_ - lo_) * 100)):.0f}%;background:{C[score_farbe(n)]};opacity:{.55 if i < len(nv) - 1 else 1}"></span>'
        for i, (d, n) in enumerate(zip(nv.datum, nv.note)))
    a, b = int(nv.note.iloc[0]), int(nv.note.iloc[-1])
    diff = b - a
    pfeil = f'<span style="color:{C["good"] if diff > 0 else C["bad"] if diff < 0 else C["muted"]}">{"+" if diff > 0 else "−" if diff < 0 else "±"}{abs(diff)}</span>'
    return (f'<div style="margin:0 0 12px"><div class="eyebrow" style="margin-bottom:4px">Notenverlauf</div>'
            f'<div style="display:flex;align-items:flex-end;gap:2px;height:34px;border-bottom:1px solid {C["line"]}">{saeulen}</div>'
            f'<div class="small muted" style="display:flex;justify-content:space-between;margin-top:3px">'
            f'<span>{nv.datum.iloc[0]:%d.%m.}: {a}</span><span>heute {b} ({pfeil})</span></div></div>')


def letzter_screener():
    dateien = sorted(glob.glob(os.path.join(A.REPORT_DIR, "screener_*.json")))
    return (pd.read_json(dateien[-1]), os.path.basename(dateien[-1])[9:19]) if dateien else (None, None)


def suchfeld(key, platzhalter="Name, WKN, ISIN, Index oder Thema, z. B. Siemens, Nasdaq 100 oder Wasser ETF", label="Suche"):
    """Suchleiste mit Trefferliste. Gibt die Treffer zurück (Liste von dicts)."""
    q = st.text_input(label, key=key, placeholder=platzhalter, label_visibility="collapsed", icon=":material/search:")
    if not q.strip():
        return None, ""
    with st.spinner("Suche …"):
        try:
            return lade_suche(q.strip()), q.strip()
        except Exception:
            return [], q.strip()


# ---------------------------------------------------------------- Kopfzeile
for k, v in {"ticker": "SAP.DE", "frei": 1000, "verlauf": []}.items():
    st.session_state.setdefault(k, v)

df_s, stand_s = letzter_screener()
markt = df_s.ampel.mode().iloc[0] if df_s is not None and len(df_s) else None
md(f'<div class="topbar"><div class="marke">Aktien <span>Check</span></div>'
   f'<div style="display:flex;gap:14px;align-items:center"><span class="muted small">{dt.date.today():%d.%m.%Y}</span>'
   f'{pill("Markt-Ampel " + markt.lower(), AMPEL[markt]) if markt else ""}</div></div>')
_dw = st.columns([6, 1.3])[1]
with _dw.popover("Design", icon=":material/palette:", width="stretch"):
    _wahl = st.radio("Farbdesign", list(DESIGNS), index=list(DESIGNS).index(DESIGN), format_func=lambda k: DESIGNS[k]["name"],
                     key="design_wahl", label_visibility="collapsed")
    if _wahl != DESIGN:
        st.session_state["design"] = _wahl
        einstellung_setzen(design=_wahl)
        st.rerun()
    st.caption("Wird auf diesem Rechner gespeichert.")
band = lade_laufband()
if band:
    teile_ = "".join(f'<span class="it">{e(b["name"])} &nbsp;<span class="muted">{A.fmt(b["kurs"], nk=4 if b["kurs"] < 10 else 2)}</span>'
                     f' &nbsp;<span style="color:{C["good"] if b["veraenderung"] >= 0 else C["bad"]}">'
                     f'{"+" if b["veraenderung"] >= 0 else "−"}{abs(b["veraenderung"]) * 100:.2f} %</span></span>' for b in band)
    md(f'<div class="band"><div class="lauf">{teile_}{teile_}</div></div>')

SEITEN = ["Entdecken", "Analyse", "Vergleich", "Musterdepot", "Termine & Bericht", "Labor", "Hebelchinese", "ETF-Hamster", "So funktioniert's"]
ICONS = [":material/explore:", ":material/query_stats:", ":material/compare_arrows:", ":material/account_balance_wallet:",
         ":material/event_note:", ":material/science:", ":material/trending_up:", ":material/event_repeat:", ":material/help:"]
LABEL = {s: f"{i} {s}" for s, i in zip(SEITEN, ICONS)}
if st.session_state.get("_springe"):
    st.session_state["seite"] = LABEL[st.session_state.pop("_springe")]
try:
    tabs = st.tabs(list(LABEL.values()), key="seite", on_change="rerun")
except TypeError:   # ältere Streamlit-Version: Seiten ohne Sprungfunktion
    tabs = st.tabs(list(LABEL.values()))
tab_vorschlag, tab_analyse, tab_vergleich, tab_depot, tab_woche, tab_labor, tab_hebel, tab_hamster, tab_info = tabs
frei = st.session_state["frei"]


# ---------------------------------------------------------------- Entdecken
with tab_vorschlag:
    heute_str = f"{dt.date.today():%Y-%m-%d}"
    kopf("Vorschläge des Tages", 'Was gerade <span class="gold">gut aussieht</span>')
    if os.path.exists(os.path.join(A.REPORT_DIR, ".screener_laeuft")) and stand_s != heute_str:
        st.info("Die Vorschläge von heute werden gerade im Hintergrund berechnet (ca. 5 Minuten). "
                "Bis dahin siehst du die letzten. Danach F5 drücken.", icon=":material/hourglass_top:")
    if df_s is None:
        st.info("Noch keine Vorschläge vorhanden. Starte den Screener mit dem Knopf unten.")
    else:
        k = int((df_s.urteil == "KAUFKANDIDAT").sum())
        w = int((df_s.urteil == "WARTEN AUF TREND").sum())
        stand_txt = dt.date.fromisoformat(stand_s).strftime("%d.%m.%Y")
        md(f'<p class="muted" style="margin:-.6rem 0 1.2rem">{len(df_s)} Aktien aus DAX, MDAX, Europa und USA, Stand {stand_txt}: '
           f'<b style="color:{C["good"]}">{k} Kaufkandidaten</b> und {w} mit guten Zahlen, aber unter der 200-Tage-Linie.</p>')

        try:
            import tagesupdate as T
            fav = T.favoriten(df_s)
        except Exception:
            fav = []
        if fav:
            spalten = st.columns(len(fav))
            for sp, f in zip(spalten, fav):
                z = df_s[df_s.ticker == f["ticker"]].iloc[0]
                with sp:
                    md(f'<div class="card" style="min-height:440px"><div style="display:flex;justify-content:space-between;gap:8px;align-items:baseline">'
                       f'<h3>{e(z["name"])}</h3><span class="mono small muted">{e(z["ticker"])}</span></div>'
                       f'<div class="small muted" style="margin-bottom:12px">{e(z["sektor"] or "")}</div>'
                       f'<div style="display:flex;gap:22px;margin-bottom:12px"><div><div class="eyebrow">Note</div>'
                       f'<div style="font-size:1.6rem;color:{C["good"]}">{int(z["note"])}</div></div>'
                       f'<div><div class="eyebrow">über 200-Tage-Linie</div><div style="font-size:1.6rem">+{z["abstand_200"] * 100:.1f} %</div></div></div>'
                       f'{notenbalken(lade_notenverlauf(f["ticker"], stand_s))}'
                       f'<p class="small" style="margin:0 0 8px">{e(f["warum"])}</p>'
                       f'<p class="small" style="margin:0;color:{C["bad"]}">Risiko: {e(f["risiko"])}</p></div>')
                    st.button("Analyse öffnen", key="fav_" + f["ticker"], width="stretch", on_click=geh, args=("Analyse",),
                              kwargs=dict(ticker=f["ticker"]))
            md(f'<p class="small muted" style="margin-top:.6rem">Mit mindestens {A.MIN_POSITION_EUR} € pro Position: '
               f'{int(frei // A.MIN_POSITION_EUR)} Position(en) mit {A.fmt(frei, nk=0)} € verfügbarem Geld. Zwei verschiedene Branchen streuen das Risiko.</p>')

        # Signale: Merkliste und Depot-Positionen, die in den letzten 10 Handelstagen die 200-Tage-Linie gekreuzt haben
        beobachtet = {x["ticker"]: (x["name"], "Merkliste") for x in merkliste()}
        try:
            dep_ = A.depot_laden()
            if dep_ and dep_.get("buchungen") or dep_ and dep_.get("sparplaene"):
                for p_ in lade_depot(json.dumps(dep_, sort_keys=True))["positionen"]:
                    beobachtet[p_["ticker"]] = (p_["name"], "im Depot")
        except Exception:
            pass
        signale = []
        for tk_, (name_, wo_) in beobachtet.items():
            try:
                kz_ = A.letzte_kreuzung(lade_hebel(tk_))
            except Exception:
                kz_ = None
            if kz_:
                signale.append((kz_["datum"], tk_, name_, wo_, kz_))
        if signale:
            md('<h3 style="margin:1.4rem 0 .5rem">Neue Signale</h3>')
            zeilen = ""
            for datum_, tk_, name_, wo_, kz_ in sorted(signale, key=lambda x: x[0], reverse=True):
                if kz_["nach_oben"]:
                    was = "über die 200-Tage-Linie gestiegen"
                    regel = "Kaufsignal, wenn auch die Zahlen passen." if wo_ == "Merkliste" else "Trend wieder intakt."
                    f_ = "good"
                else:
                    was = "unter die 200-Tage-Linie gefallen"
                    regel = "Nach deiner Regel ein Verkaufssignal." if wo_ == "im Depot" else "Erst einmal nicht kaufen."
                    f_ = "bad"
                if kz_["jetzt_ueber"] != kz_["nach_oben"]:
                    regel = "Inzwischen schon wieder auf der anderen Seite, also eher ein Fehlsignal."
                    f_ = "muted"
                zeilen += (f'<div style="display:grid;grid-template-columns:14px minmax(0,1fr);gap:10px;padding:7px 0">'
                           f'<span class="dot" style="background:{C[f_]};margin-top:8px"></span><span><b>{e(name_)}</b> '
                           f'<span class="small muted">({e(wo_)})</span> ist am {datum_:%d.%m.} {was}. {regel} '
                           f'<span class="small muted">Abstand jetzt {A.fmt(kz_["abstand"], "pct")}.</span></span></div>')
            md(f'<div class="card">{zeilen}</div>')

        ml = merkliste()
        if ml:
            md('<h3 style="margin:1.8rem 0 .5rem">Deine Merkliste</h3>')
            zeilen = ""
            for x in ml:
                z = df_s[df_s.ticker == x["ticker"]]
                if len(z):
                    z = z.iloc[0]
                    farbe, label = URTEIL[z["urteil"]]
                    ab = z["abstand_200"]
                    ab_txt = "–" if ab is None or pd.isna(ab) else f'{"über" if ab >= 0 else "unter"} {abs(ab) * 100:.1f} %'
                    zeilen += (f'<tr><td><b>{e(x["name"])}</b><br><span class="mono small muted">{e(x["ticker"])}</span></td>'
                               f'<td class="r">{int(z["note"])}</td><td>{pill(label, farbe)}</td><td class="small">{ab_txt}</td></tr>')
                else:
                    zeilen += (f'<tr><td><b>{e(x["name"])}</b><br><span class="mono small muted">{e(x["ticker"])}</span></td>'
                               f'<td class="r muted">–</td><td class="small muted" colspan="2">nicht in der Rangliste, unter Analyse öffnen</td></tr>')
            md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Name</th><th class="r">Note</th>'
               f'<th>Urteil</th><th>200-Tage-Linie</th></tr>{zeilen}</table></div>')
            st.pills("Merkliste öffnen", [x["ticker"] for x in ml], key="ml_wahl", label_visibility="collapsed",
                     on_change=lambda: (geh("Analyse", ticker=st.session_state["ml_wahl"]) if st.session_state.get("ml_wahl") else None,
                                        st.session_state.__setitem__("ml_wahl", None)))

        md('<h3 style="margin:1.8rem 0 .5rem">Rangliste</h3>')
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
        def _aus_liste():
            w_ = st.session_state.get("schnell", "–")
            if w_ and w_ != "–":
                geh("Analyse", ticker=w_.rsplit("(", 1)[1].rstrip(")"))
            st.session_state["schnell"] = "–"
        st.selectbox("Titel aus der Rangliste analysieren", ["–"] + [f'{z["name"]} ({z["ticker"]})' for z in sicht.to_dict("records")],
                     key="schnell", on_change=_aus_liste)

    st.write("")
    if st.button("Screener jetzt neu starten", icon=":material/refresh:"):
        balken_ = st.progress(0.0)
        df = A.screener(fortschritt=lambda n, g, t: balken_.progress(n / g, text=f"{n}/{g}: {t}"))
        os.makedirs(A.REPORT_DIR, exist_ok=True)
        df.to_json(os.path.join(A.REPORT_DIR, f"screener_{heute_str}.json"), orient="records", force_ascii=False)
        st.rerun()
    md('<p class="hinweis">Keine Anlageberatung. Die Rangliste rechnet Faustregeln auf kostenlosen Daten aus.</p>')

# ---------------------------------------------------------------- Analyse
with tab_analyse:
    kopf("Einzelanalyse", 'Aktie oder ETF <span class="gold">prüfen</span>')
    such_sp, einst_sp = st.columns([3, 1])
    with such_sp:
        treffer, q = suchfeld("suche_analyse")
    with einst_sp.popover("Einstellungen", icon=":material/tune:", width="stretch"):
        st.number_input("Verfügbares Geld (€)", min_value=0, step=100, key="frei")
        news_an = st.toggle("Nachrichtenlage einrechnen", value=False, help="Die Einschätzung bekommst du von Claude im Projekt-Chat.")
        news = st.select_slider("Nachrichtenlage", options=[-2, -1, 0, 1, 2], value=0, disabled=not news_an,
                                format_func=lambda x: {-2: "sehr negativ", -1: "negativ", 0: "neutral", 1: "positiv", 2: "sehr positiv"}[x])
    if treffer is not None:
        if not treffer:
            st.warning(f"Nichts gefunden für „{q}“. Tipp: den Namen anders schreiben, die ISIN nehmen oder den Ticker (z. B. SAP.DE).",
                       icon=":material/search_off:")
        else:
            md(f'<div class="eyebrow" style="margin:.2rem 0 .2rem">{len(treffer)} Treffer · Börsen in Deutschland zuerst, wo es sie gibt</div>')
            for i, t in enumerate(treffer[:8]):
                a_, b_ = st.columns([5, 1], vertical_alignment="center")
                a_.markdown(f'<div class="treffer"><b>{e(t["name"])}</b> &nbsp;<span class="mono small muted">{e(t["symbol"])}</span><br>'
                            f'<span class="small muted">{e(t["art"])} · {e(t["boerse"])}</span></div>', unsafe_allow_html=True)
                b_.button("Analysieren", key=f"such_{i}_{t['symbol']}", width="stretch", on_click=geh, args=("Analyse",),
                          kwargs=dict(ticker=t["symbol"], suche_analyse=""))
    if st.session_state["verlauf"]:
        def _aus_verlauf():
            w_ = st.session_state.get("verlauf_wahl")
            if w_:
                st.session_state["ticker"] = w_
            st.session_state["verlauf_wahl"] = None
        md('<div class="eyebrow" style="margin:.6rem 0 .1rem">Zuletzt angesehen</div>')
        st.pills("Zuletzt angesehen", st.session_state["verlauf"], key="verlauf_wahl", label_visibility="collapsed", on_change=_aus_verlauf)

    eingabe = st.session_state["ticker"]
    try:
        with st.spinner("Hole Daten von Yahoo Finance …"):
            r = lade_analyse(eingabe.strip(), news if news_an else None)
    except ValueError as err:
        st.error(str(err))
        r = None
    if r is not None:
        v = [x for x in st.session_state["verlauf"] if x != r["ticker"]]
        st.session_state["verlauf"] = ([r["ticker"]] + v)[:6]
        info, p = r["info"], r["p"]
        teile = [("Index" if r.get("ist_index") else {"thema": "Themen-ETF", "klassisch": "Klassischer ETF"}.get(r.get("etf_typ"), "ETF")) if r["ist_etf"] else "Aktie"] + [x for x in (info.get("sector"), info.get("country")) if x]
        kurs = f'{A.fmt(p["kurs"], nk=2)} {r["waehrung"]}' if p else ""
        md(f'<div style="display:flex;justify-content:space-between;align-items:flex-end;flex-wrap:wrap;gap:8px;margin:1.2rem 0 1rem;'
           f'padding-top:1rem;border-top:1px solid {C["line"]}">'
           f'<div><div class="eyebrow">{e(" · ".join(teile))}</div><h2 style="margin:0">{e(r["name"])} '
           f'<span class="mono muted" style="font-size:1rem">{e(r["ticker"])}</span></h2></div>'
           f'<div style="font-size:1.6rem">{e(kurs)}</div></div>')

        # Eigene Gewichtung für diesen Wert (gespeichert in berichte/gewichte.json)
        gew_std = {g: round(w * 100) for g, (w, _) in r["gruppen"].items()}
        gew_eigen = A.gewichte_laden().get(r["ticker"])
        if gew_eigen and set(gew_eigen) == set(gew_std):
            note_e = A.note_mit_gewichten(r["k_teil"], gew_eigen)
            if note_e is not None:
                u_, er_ = A.urteil_bestimmen(note_e, r["abdeckung"], r.get("signal200"))
                r = dict(r, k_score_std=r["k_score"], urteil_std=r["urteil"], k_score=note_e, urteil=u_, erkl=er_, gew_eigen=gew_eigen)
        farbe, label = URTEIL[r["urteil"]]
        if r.get("gew_eigen"):
            f_s, l_s = URTEIL[r["urteil_std"]]
            md(f'<p class="small" style="margin:0 0 6px;color:{C["gold"]}">Mit deiner eigenen Gewichtung für diesen Wert. '
               f'Mit der Standard-Gewichtung: Note {r["k_score_std"]:.0f}, {l_s}.</p>')
        md(f'<div class="verdict" style="background:{C.get(farbe + "bg", C["grid"])};border-color:{C[farbe]}55">'
           f'<div class="eyebrow" style="color:{C[farbe]}">Ergebnis</div><div class="titel" style="color:{C[farbe]}">{label}</div>'
           f'<div style="margin-top:6px">{e(r["erkl"])} {e(r["timing"])}</div></div>')
        st.write("")
        x1, x2, x3, x4 = st.columns([1, 1, 1, 1])
        x4.button("Vergleichen", icon=":material/compare_arrows:", width="stretch", on_click=geh, args=("Vergleich",),
                  kwargs=dict(vgl_neu=(r["ticker"], r["name"])))
        gemerkt = any(x["ticker"] == r["ticker"] for x in merkliste())
        x3.button("Von der Merkliste" if gemerkt else "Auf die Merkliste", icon=":material/star:" if gemerkt else ":material/star_border:",
                  width="stretch", on_click=merkliste_umschalten, args=(r["ticker"], r["name"]))
        x1.button("Im Musterdepot kaufen", icon=":material/add_shopping_cart:", width="stretch", on_click=geh, args=("Musterdepot",),
                  kwargs=dict(depot_wahl=r["ticker"], depot_wahl_name=r["name"]))
        x2.button("Mit Hebel ansehen", icon=":material/trending_up:", width="stretch", on_click=geh, args=("Hebelchinese",),
                  kwargs=dict(hebel_eigen=r["ticker"], hebel_eigen_name=r["name"]))

        sig = r.get("signal200")
        a_f = AMPEL[r["ampel"]]
        kacheln = [("Note aus den Kennzahlen", f'{r["k_score"]:.0f}', score_farbe(r["k_score"]), "von 100, eigene Gewichtung" if r.get("gew_eigen") else "von 100"),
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

        # Notenverlauf aus den täglichen Ranglisten
        nv = lade_notenverlauf(r["ticker"], stand_s)
        if len(nv) >= 2:
            st.write("")
            st.markdown("### Notenverlauf")
            fig_n = go.Figure()
            fig_n.add_hrect(y0=A.SCHWELLE_KAUF, y1=100, fillcolor=C["good"], opacity=.06, line_width=0)
            fig_n.add_hrect(y0=0, y1=A.SCHWELLE_BEOBACHTEN, fillcolor=C["bad"], opacity=.06, line_width=0)
            fig_n.add_trace(go.Scatter(x=nv.datum, y=nv.note, name="Note", mode="lines+markers", line=dict(color=C["gold"], width=2.2),
                                       marker=dict(size=7, color=[C[URTEIL[u][0]] for u in nv.urteil], line=dict(color=C["bg"], width=1)),
                                       customdata=[URTEIL[u][1] for u in nv.urteil], hovertemplate="Note %{y:.0f} · %{customdata}<extra></extra>"))
            fig_n.add_trace(go.Scatter(x=nv.datum, y=nv.kurs, name="Kurs", yaxis="y2", line=dict(color=C["muted"], width=1.2, dash="dot"),
                                       hovertemplate="Kurs %{y:,.2f}<extra></extra>"))
            lo_ = max(0, min(float(nv.note.min()) - 8, A.SCHWELLE_BEOBACHTEN - 5))
            hi_ = min(100, max(float(nv.note.max()) + 8, A.SCHWELLE_KAUF + 5))
            fig_n.update_layout(yaxis=dict(range=[lo_, hi_], title=None), yaxis2=dict(overlaying="y", side="right", showgrid=False,
                                                                                         tickfont_color=C["muted"]))
            fig_n = linie(chart_stil(fig_n, 260))
            fig_n.update_xaxes(tickformat="%d.%m.")
            st.plotly_chart(fig_n, width="stretch", config=CHART_CFG)
            md(f'<p style="margin:0">{e(A.notenverlauf_text(nv))}</p>'
               f'<p class="small muted" style="margin:4px 0 0">Aus den täglichen Ranglisten seit {nv.datum.iloc[0]:%d.%m.%Y}. '
               f'Grün hinterlegt: ab {A.SCHWELLE_KAUF} Kaufkandidat, rot: unter {A.SCHWELLE_BEOBACHTEN} Finger weg. '
               'Ältere Tage sind mit den heutigen Gewichten neu gerechnet, damit sie vergleichbar sind.</p>')
        elif not r["ist_etf"]:
            md('<p class="small muted" style="margin-top:10px">Notenverlauf: Dieser Wert ist nicht in der täglichen Rangliste, '
               'darum gibt es noch keinen Verlauf. Setz ihn auf die Merkliste, dann siehst du ihn wenigstens in den Signalen.</p>')

        sb_ = r.get("steckbrief") or []
        if sb_:
            st.write("")
            st.markdown("### Kennzahlen auf einen Blick")
            md('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:12px">' + "".join(
                f'<div class="card"><div class="eyebrow" style="margin-bottom:6px">{e(bereich)}</div><table class="rank">' + "".join(
                    f'<tr><td>{e(k_)}' + (f'<br><span class="small muted">{e(h_)}</span>' if h_ else "") +
                    f'</td><td class="r" style="white-space:nowrap"><b>{e(v_)}</b></td></tr>' for k_, v_, h_ in zeilen) + "</table></div>"
                for bereich, zeilen in sb_) + "</div>")
            md('<p class="small muted" style="margin-top:6px">Rohdaten von Yahoo Finance, teils lückenhaft oder verzögert. „–“ heißt: Yahoo liefert den Wert nicht.</p>')

        c = r["kurse"]
        if len(c):
            st.write("")
            kopf_, vgl_sp, wahl = st.columns([1.6, 1.2, 1.4], vertical_alignment="bottom")
            kopf_.markdown("### Kursverlauf")
            vergleiche = {"Kein Vergleich": None, "DAX": "^GDAXI", "S&P 500": "^GSPC", "Nasdaq 100": "^NDX",
                          "MSCI World (ETF)": "EUNL.DE", "Gold (ETC)": "4GLD.DE"}
            vgl = vgl_sp.selectbox("Vergleichen mit", list(vergleiche), key="analyse_vgl", label_visibility="collapsed")
            zeitraum = wahl.segmented_control("Zeitraum", ["3 M.", "1 J.", "3 J.", "5 J."], required=True, default="1 J.", label_visibility="collapsed") or "1 J."
            tage = {"3 M.": 63, "1 J.": 252, "3 J.": 756, "5 J.": 1260}[zeitraum]
            fig = go.Figure()
            vgl_kurse = None
            if vergleiche[vgl]:
                try:
                    vgl_kurse = lade_hebel(vergleiche[vgl])
                except Exception:
                    st.caption("Vergleichswert gerade nicht verfügbar.")
            if vgl_kurse is not None:
                eigen = c[-tage:].copy()
                eigen.index = pd.to_datetime(eigen.index).tz_localize(None).normalize()
                anderer = vgl_kurse[vgl_kurse.index >= eigen.index[0]]
                for reihe, n, f_ in [(eigen, r["name"], C["gold"]), (anderer, vgl, C["mdax"])]:
                    y = (reihe / reihe.iloc[0] - 1) * 100
                    fig.add_trace(go.Scatter(x=y.index, y=y, name=n, line=dict(color=f_, width=2),
                                             hovertemplate=n + ": %{y:+.1f} %<extra></extra>"))
                fig.update_yaxes(ticksuffix=" %")
            else:
                ma = c.rolling(200).mean()
                fig.add_trace(go.Scatter(x=c.index[-tage:], y=c[-tage:], name="Kurs", line=dict(color=C["gold"], width=2),
                                         fill="tozeroy", fillcolor=C["goldfill"],
                                         hovertemplate="Kurs: %{y:,.2f}<extra></extra>"))
                fig.add_trace(go.Scatter(x=ma.index[-tage:], y=ma[-tage:], name="200-Tage-Linie",
                                         line=dict(color=C["muted"], width=1.4, dash="dot"), hovertemplate="200-Tage-Linie: %{y:,.2f}<extra></extra>"))
                lo, hi = float(c[-tage:].min()), float(c[-tage:].max())
                fig.update_yaxes(range=[lo * 0.95, hi * 1.03])
            st.plotly_chart(linie(chart_stil(fig, 340)), width="stretch", config=CHART_CFG)
            if p:
                md('<div class="kpis">' + "".join(
                    f'<div class="kpi"><div class="k">{k}</div><div class="v">{pz(p.get(s)) if farbig else A.fmt(p.get(s), "pct")}</div></div>'
                    for k, s, farbig in [("Rendite 12 Monate", "rend_1j", True), ("Schwankung p.a.", "vola", False),
                                         ("Größter Verlust (3 J.)", "max_dd_3j", True), ("Abstand zum 1-J.-Hoch", "vom_hoch", True)]) + "</div>")

        # Was hätte ein Sparplan in diesen Wert gebracht?
        with st.expander("Was wäre aus einem Sparplan geworden?", icon=":material/savings:"):
            s1, s2 = st.columns([1, 1.4])
            rate = s1.number_input("Rate pro Monat (€)", min_value=10.0, max_value=5000.0, value=100.0, step=25.0, key="an_sp_rate")
            sp_j = s2.segmented_control("Seit", [3, 5, 10], required=True, default=5, format_func=lambda j: f"{j} Jahren", key="an_sp_j") or 5
            try:
                ke = lade_kurse_eur(r["ticker"], sp_j)
            except Exception:
                ke = pd.Series(dtype=float)
            if len(ke) < 40:
                st.caption("Für diesen Wert gibt es nicht genug Kurse in Euro.")
            else:
                kauf_tage = ke.groupby([ke.index.year, ke.index.month]).head(1)   # erster Handelstag jedes Monats
                stk = (rate / kauf_tage).cumsum().reindex(ke.index).ffill().fillna(0.0)
                eingezahlt = (pd.Series(rate, index=kauf_tage.index).cumsum().reindex(ke.index).ffill().fillna(0.0))
                wert_sp = stk * ke
                ende, ein = float(wert_sp.iloc[-1]), float(eingezahlt.iloc[-1])
                seit = ke.index[0]
                md('<div class="kpis">' + "".join(
                    f'<div class="kpi"><div class="k">{k}</div><div class="v">{v}</div><div class="u">{u}</div></div>' for k, v, u in [
                        ("Eingezahlt", eur(ein, 0), f'{len(kauf_tage)} Raten seit {seit:%m/%Y}'),
                        ("Wert heute", eur(ende, 0), ""),
                        ("Gewinn", eur(ende - ein, 0, vorzeichen=True),
                         pz(ende / ein - 1) if ein else ""),
                        ("Einmal am Anfang", eur(ein * float(ke.iloc[-1]) / float(ke.iloc[0]), 0), "gleiche Summe am ersten Tag")]) + "</div>")
                fig_sp = go.Figure()
                fig_sp.add_trace(go.Scatter(x=wert_sp.index, y=wert_sp, name="Wert", line=dict(color=C["gold"], width=2),
                                            fill="tozeroy", fillcolor=C["goldfill"], hovertemplate="Wert: %{y:,.0f} €<extra></extra>"))
                fig_sp.add_trace(go.Scatter(x=eingezahlt.index, y=eingezahlt, name="Eingezahlt", line=dict(color=C["muted"], width=1.3, dash="dot"),
                                            hovertemplate="Eingezahlt: %{y:,.0f} €<extra></extra>"))
                fig_sp.update_yaxes(ticksuffix=" €")
                st.plotly_chart(linie(chart_stil(fig_sp, 260)), width="stretch", config=CHART_CFG)
                md('<p class="small muted">Gekauft am ersten Handelstag jedes Monats zum Schlusskurs, in Euro umgerechnet, ohne Kosten und Steuern, '
                   'Dividenden nicht eingerechnet. Vergangene Ergebnisse sagen nichts Sicheres über die Zukunft.</p>')

        st.write("")
        links, rechts = st.columns([1.15, 1])
        with links:
            st.markdown("### Kennzahlen")
            balken = ""
            gew_anz = r.get("gew_eigen") or gew_std
            gew_summe = sum(gew_anz.values()) or 1
            for gname, (g, zeilen) in r["gruppen"].items():
                s = r["k_teil"][gname]
                balken += (f'<div class="bar"><span>{gname} <span class="small muted">{gew_anz.get(gname, 0) / gew_summe * 100:.0f} %</span></span>'
                           f'<div class="track"><span style="width:{s or 0}%;background:{C[score_farbe(s)]}"></span></div>'
                           f'<span class="mono" style="text-align:right">{"–" if s is None else f"{s:.0f}"}</span></div>')
            md(f'<div class="card">{balken}</div>')
            with st.expander("Gewichtung für diesen Wert anpassen", icon=":material/tune:", expanded=bool(r.get("gew_eigen"))):
                md('<p class="small muted" style="margin-top:0">Stell ein, wie wichtig dir jeder Bereich bei diesem Wert ist. '
                   'Die Note und das Ergebnis oben rechnen sich mit deinen Gewichten neu. Gilt nur für diesen Wert, die Rangliste bleibt beim Standard.</p>')
                basis = r.get("gew_eigen") or gew_std
                neu_g = {}
                sp_ = st.columns(2)
                for i_, gname in enumerate(gew_std):
                    neu_g[gname] = sp_[i_ % 2].slider(f"{gname} (Standard {gew_std[gname]} %)", 0, 100, int(round(basis.get(gname, gew_std[gname]))), 5,
                                                      key=f'gew_{r["ticker"]}_{gname}')
                summe_g = sum(neu_g.values())
                note_v = A.note_mit_gewichten(r["k_teil"], neu_g) if summe_g else None
                if not summe_g:
                    st.warning("Mindestens ein Bereich braucht ein Gewicht über 0 %.")
                else:
                    u_v, _ = A.urteil_bestimmen(note_v if note_v is not None else 50, r["abdeckung"], r.get("signal200"))
                    md(f'<p style="margin:4px 0">Summe {summe_g} %' + ("" if summe_g == 100 else ", wird auf 100 % umgerechnet") +
                       f'. Note mit diesen Gewichten: <b>{"–" if note_v is None else f"{note_v:.0f}"}</b> ({URTEIL[u_v][1]}), '
                       f'mit Standard: {r.get("k_score_std", r["k_score"]):.0f}.</p>')
                b1, b2 = st.columns(2)
                if b1.button("Für diesen Wert speichern", icon=":material/save:", disabled=not summe_g, width="stretch", key=f'gew_save_{r["ticker"]}'):
                    A.gewichte_speichern(r["ticker"], neu_g)
                    st.rerun()
                if b2.button("Zurück auf Standard", icon=":material/restart_alt:", disabled=not r.get("gew_eigen") and neu_g == gew_std,
                             width="stretch", key=f'gew_std_{r["ticker"]}'):
                    A.gewichte_speichern(r["ticker"], None)
                    for gname in gew_std:
                        st.session_state.pop(f'gew_{r["ticker"]}_{gname}', None)
                    st.rerun()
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

        # Andere Aktien aus derselben Branche (aus der Rangliste)
        branche = info.get("sector")
        if branche and df_s is not None and not r["ist_etf"]:
            andere = df_s[(df_s.sektor == branche) & (df_s.ticker != r["ticker"])].sort_values("note", ascending=False).head(6)
            if len(andere):
                st.write("")
                st.markdown(f"### Andere aus der Branche {e(branche)}")
                f_, l_ = URTEIL.get(r["urteil"], ("muted", r["urteil"]))
                zeilen = (f'<tr style="background:{C["grid"]}"><td><b>{e(r["name"])}</b> <span class="small muted">(dieser Wert)</span></td>'
                          f'<td class="r">{r["k_score"]:.0f}</td><td>{pill(l_, f_)}</td><td class="r">{pz(p.get("abstand_200t") if p else None)}</td></tr>')
                for _, z in andere.iterrows():
                    f_, l_ = URTEIL[z["urteil"]]
                    zeilen += (f'<tr><td><b>{e(z["name"])}</b><br><span class="mono small muted">{e(z["ticker"])} · {e(z["gruppe"])}</span></td>'
                               f'<td class="r">{int(z["note"])}</td><td>{pill(l_, f_)}</td><td class="r">{pz(z["abstand_200"])}</td></tr>')
                md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Name</th><th class="r">Note</th>'
                   f'<th>Urteil</th><th class="r">Abstand 200-Tage-Linie</th></tr>{zeilen}</table></div>')
                st.pills("Vergleichswert öffnen", list(andere.ticker), key="branche_wahl", label_visibility="collapsed",
                         format_func=lambda t: df_s.loc[df_s.ticker == t, "name"].iloc[0],
                         on_change=lambda: (geh("Analyse", ticker=st.session_state["branche_wahl"]) if st.session_state.get("branche_wahl") else None,
                                            st.session_state.__setitem__("branche_wahl", None)))
                md('<p class="small muted">Aus der Rangliste von heute. Die Note vergleicht Bewertung, Gewinne, Wachstum und Trend. '
                   'Eine bessere Note heißt nicht automatisch bessere Aktie, aber es lohnt ein Blick.</p>')

        md('<p class="hinweis">Grenzen: kostenlose Daten, Faustregel-Schwellen. Banken, Versicherer und '
           'junge Wachstumsfirmen passen schlecht ins Raster. Das Tool sagt keine Kurse voraus. Keine Anlageberatung.</p>')


# ---------------------------------------------------------------- Musterdepot
BELIEBT = [(n, t) for n, (t, art) in A.HEBEL_WERTE.items() if art in ("ETF", "ETC", "Aktie", "Krypto")]


def depot_aendern(fn):
    d = A.depot_laden()
    fn(d)
    A.depot_speichern(d)
    lade_depot.clear()


def neue_id(d):
    d["nummer"] = int(d.get("nummer", 0)) + 1
    return str(d["nummer"])


def steuer_bereich(depot, R):
    """Steuerübersicht wie bei einer deutschen Bank: Jahre, Töpfe, Freistellungsauftrag, Erstattungen, Verkauf vorab durchrechnen."""
    dj = json.dumps(depot, sort_keys=True)
    try:
        with st.spinner("Rechne die Steuern durch …"):
            S = lade_steuer(dj)
    except Exception as err:
        st.warning(f"Die Steuer konnte gerade nicht berechnet werden ({type(err).__name__}).")
        return
    if not S["jahre"]:
        md('<p class="muted">Noch keine steuerlich relevanten Buchungen.</p>')
        return
    jahre = sorted(S["jahre"], reverse=True)
    heute_j = dt.date.today().year
    jahre_sichtbar = [j for j in jahre if j <= heute_j] or jahre
    jahr = st.segmented_control("Jahr", jahre_sichtbar, required=True, default=jahre_sichtbar[0], key="steuer_jahr",
                                format_func=lambda j: f"{j}" + (" (bis jetzt)" if j == heute_j else ""))
    J = S["jahre"][jahr]
    sz = S["saetze"]
    kacheln = [("Gezahlte Steuern", eur(J["steuer"]), f'Abgeltungsteuer {eur(J["kapest"])} · Soli {eur(J["soli"])}' + (f' · Kirche {eur(J["kist"])}' if J["kist"] > 0.004 else "")),
               ("Kapitalerträge", eur(J["ertrag"]), "nach Verlustverrechnung und Teilfreistellung"),
               ("Freistellungsauftrag", f'{eur(J["fsa_genutzt"], 0)} von {eur(J["fsa"], 0)}', f'frei: {eur(J["fsa"] - J["fsa_genutzt"], 0)}'),
               ("Erstattet im Jahr", eur(J["erstattungen"]), "durch spätere Verluste")]
    md('<div class="kpis">' + "".join(f'<div class="kpi"><div class="k">{k}</div><div class="v">{v}</div><div class="u">{u}</div></div>'
                                      for k, v, u in kacheln) + "</div>")
    st.write("")
    a, b = st.columns(2)
    zeilen = [("Gewinne aus Aktienverkäufen", J["aktien_gewinne"]), ("Verluste aus Aktienverkäufen", -J["aktien_verluste"]),
              ("Dividenden und Ausschüttungen", J["dividenden"]), ("Vorabpauschale (thesaurierende Fonds)", J["vorabpauschale"]),
              ("Gewinne aus Fonds, ETFs und ETCs", J["fonds_gewinne"]), ("Sonstige Verluste", -J["sonst_verluste"]),
              ("Verlustvortrag aus dem Vorjahr", -(J["topf_aktie_start"] + J["topf_sonst_start"])),
              ("Steuerfrei durch Teilfreistellung (nicht enthalten)", J["steuerfrei_tf"])]
    a.markdown("##### Erträge im Jahr")
    a.markdown('<table class="rank">' + "".join(f'<tr><td>{e(t)}</td><td class="r">{eur(v, vorzeichen=True) if "nicht enthalten" not in t else eur(v)}</td></tr>'
                                                 for t, v in zeilen if abs(v) > 0.004) +
               f'<tr><td><b>Steuerpflichtig nach Freibetrag</b></td><td class="r"><b>{eur(J["bemessung"])}</b></td></tr></table>', unsafe_allow_html=True)
    b.markdown("##### Verrechnungstöpfe am Jahresende")
    b.markdown(f'<table class="rank"><tr><td>Aktienverlusttopf</td><td class="r">{eur(J["topf_aktie_ende"])}</td></tr>'
               f'<tr><td>Allgemeiner Verlusttopf</td><td class="r">{eur(J["topf_sonst_ende"])}</td></tr>'
               f'<tr><td>Ausländische Quellensteuer gezahlt</td><td class="r">{eur(J["qst_gezahlt"])}</td></tr>'
               f'<tr><td>davon angerechnet</td><td class="r">{eur(J["qst_angerechnet"])}</td></tr></table>'
               '<p class="small muted">Aktienverluste dürfen nur mit Aktiengewinnen verrechnet werden, der allgemeine Topf mit allem. '
               'Was übrig bleibt, nimmt die Bank automatisch ins nächste Jahr mit.</p>', unsafe_allow_html=True)

    # Was kann ich mir zurückholen?
    tipps = []
    if J["topf_aktie_ende"] + J["topf_sonst_ende"] > 1:
        tipps.append(("warn", f'Offene Verluste von {eur(J["topf_aktie_ende"] + J["topf_sonst_ende"])}. Hast du Gewinne bei einer anderen Bank, '
                              'beantrage bis 15.12. eine Verlustbescheinigung. Dann verrechnet das Finanzamt sie mit der Steuererklärung (Anlage KAP).'))
    qz = [x for x in S["quellensteuer_zurueck"] if x["datum"][:4] == str(jahr)]
    if qz:
        summe_q = sum(x["betrag"] for x in qz)
        laender = sorted({x["land"] for x in qz if x["land"]})
        tipps.append(("warn", f'Zu viel ausländische Quellensteuer: {eur(summe_q)} ({", ".join(laender)}). Über 15 % rechnet Deutschland nicht an, '
                              'den Rest kannst du beim ausländischen Finanzamt zurückfordern. Lohnt sich meist erst ab größeren Beträgen.'))
    frei = J["fsa"] - J["fsa_genutzt"]
    if frei > 50 and J["ertrag"] < J["fsa"]:
        tipps.append(("good", f'{eur(frei, 0)} Freibetrag sind noch frei. Steuerfrei könntest du noch so viel Gewinn mitnehmen '
                              '(Verkaufen und gleich wieder kaufen, um den Einstandskurs zu erhöhen).'))
    if J["steuer"] > 0:
        tipps.append(("muted", 'Liegt dein persönlicher Steuersatz unter 25 % (z. B. Azubi, Student, Rente), kannst du mit der Günstigerprüfung '
                               'in der Steuererklärung Steuer zurückbekommen.'))
    pv = [x for x in S["privat"] if x["datum"][:4] == str(jahr) and not x.get("gedacht")]
    if pv:
        pfl = sum(x["pflichtig"] for x in pv)
        tipps.append(("muted", f'Gold und Krypto: {eur(sum(x["steuerfrei"] for x in pv))} steuerfrei (länger als 1 Jahr gehalten)'
                               + (f', {eur(pfl)} innerhalb eines Jahres. Das musst du selbst in der Steuererklärung angeben, '
                                  'unter 1.000 € Gewinn im Jahr bleibt es steuerfrei.' if abs(pfl) > 0.004 else ".")))
    md("<h5 style='margin-top:1rem'>Was du dir zurückholen oder sparen kannst</h5>")
    if tipps:
        md('<div class="card">' + "".join(
            f'<div style="display:grid;grid-template-columns:14px minmax(0,1fr);gap:10px;padding:6px 0">'
            f'<span class="dot" style="background:{C[f_]};margin-top:8px"></span><span>{e(t_)}</span></div>' for f_, t_ in tipps) + "</div>")
    else:
        md('<p class="small muted">Für dieses Jahr gibt es nichts zurückzuholen.</p>')

    # Steuerbuchungen
    bu = [x for x in S["buchungen"] if x["datum"][:4] == str(jahr) and not x.get("gedacht")]
    if bu:
        md("<h5 style='margin-top:1rem'>Steuerbuchungen</h5>")
        md('<div class="card" style="padding:6px 8px;max-height:360px;overflow-y:auto"><table class="rank"><tr><th>Datum</th><th>Anlass</th>'
           '<th>Wertpapier</th><th class="r">Steuerpflichtiger Ertrag</th><th class="r">Steuer</th></tr>' + "".join(
               f'<tr><td class="mono small">{dt.date.fromisoformat(x["datum"]):%d.%m.%Y}</td><td>{e(x["anlass"])}</td><td>{e(x["name"] or "")}</td>'
               f'<td class="r">{eur(x["ertrag"], vorzeichen=True)}</td>'
               f'<td class="r">{"Erstattung " + eur(-x["steuer"]) if x["steuer"] < -0.004 else eur(x["steuer"]) if x["steuer"] > 0.004 else "0,00 €"}</td></tr>'
               for x in reversed(bu)) + "</table></div>")

    # Verkauf vorab durchrechnen (Steuersimulation in der Ordermaske)
    if R["positionen"]:
        md("<h5 style='margin-top:1.2rem'>Verkauf vorab durchrechnen</h5>")
        v1, v2 = st.columns([2, 1])
        pos_w = v1.selectbox("Position", R["positionen"], format_func=lambda p_: f'{p_["name"]} ({A.fmt(p_["stueck"], nk=4 if p_["stueck"] % 1 else 0)} Stk.)',
                             key="steuer_pos")
        n_ = v2.number_input("Stück", min_value=0.0, max_value=float(pos_w["stueck"]), value=float(pos_w["stueck"]), key=f'steuer_n_{pos_w["ticker"]}')
        if n_ > 0:
            V_ = lade_steuer_verkauf(dj, pos_w["ticker"], float(n_), float(pos_w["kurs"]))
            if V_["privat"]:
                pr = V_["privat"]
                txt = (f'{e(pos_w["name"])} ist {e(V_["art"]["text"])}. Die Bank zieht keine Steuer ab. '
                       f'Steuerfreier Gewinn: {eur(pr["steuerfrei"])}' + (f', innerhalb eines Jahres: {eur(pr["pflichtig"])} (in der Steuererklärung angeben, Freigrenze 1.000 €)'
                                                                          if abs(pr["pflichtig"]) > 0.004 else "") + ".")
                md(f'<div class="card"><p style="margin:0">{txt}</p><p class="small muted" style="margin:6px 0 0">Erlös {eur(V_["erloes"])}</p></div>')
            else:
                kach = [("Erlös", eur(V_["erloes"]), f'{A.fmt(n_, nk=4 if n_ % 1 else 0)} × {eur(pos_w["kurs"])} minus Gebühr'),
                        ("Steuerpflichtiger Gewinn", eur(V_["ertrag"], vorzeichen=True), e(V_["art"]["text"])),
                        ("Steuer", ("Erstattung " + eur(-V_["steuer"])) if V_["steuer"] < -0.004 else eur(V_["steuer"]),
                         f'Freibetrag danach noch {eur(V_["fsa_nachher"], 0)}'),
                        ("Bleibt dir", eur(V_["netto"]), "nach Steuern")]
                md('<div class="kpis">' + "".join(f'<div class="kpi"><div class="k">{k}</div><div class="v">{v}</div><div class="u">{u}</div></div>'
                                                  for k, v, u in kach) + "</div>")
            md('<p class="small muted">Gerechnet zum letzten Schlusskurs. Wie bei der Bank gilt: Was zuerst gekauft wurde, wird zuerst verkauft (FIFO). '
               'Bei Fonds ist schon versteuerte Vorabpauschale abgezogen.</p>')
    md('<p class="small muted">Vereinfachte Simulation: Abgeltungsteuer 25 % plus Soli, Kirchensteuer nach Einstellung, Teilfreistellung 30 % für Aktienfonds, '
       f'Vorabpauschale mit dem Basiszins des BMF, Quellensteuer nach Börsenplatz geschätzt. Freistellungsauftrag und Kirchensteuer stellst du unter '
       '„Ein-/Auszahlung & Einstellungen“ ein. Keine Steuerberatung.</p>')


with tab_vergleich:
    kopf("Nebeneinander", 'Direkt<span class="gold">vergleich</span>',
         "Bis zu vier Aktien oder ETFs nebeneinander: Note, wichtige Kennzahlen und der Kursverlauf auf einen Blick. "
         "Bei zwei ETFs siehst du außerdem, wie stark sie sich überschneiden.")
    st.session_state.setdefault("vgl_liste", [["SAP.DE", "SAP"], ["SIE.DE", "Siemens"]])
    neu_ = st.session_state.pop("vgl_neu", None)
    if neu_ and neu_[0] not in [x[0] for x in st.session_state["vgl_liste"]]:
        st.session_state["vgl_liste"] = (st.session_state["vgl_liste"] + [list(neu_)])[-4:]
    liste_v = st.session_state["vgl_liste"]

    def _vgl_weg(t_):
        st.session_state["vgl_liste"] = [x for x in st.session_state["vgl_liste"] if x[0] != t_]

    def _vgl_hinzu(t_, n_):
        if t_ not in [x[0] for x in st.session_state["vgl_liste"]]:
            st.session_state["vgl_liste"] = (st.session_state["vgl_liste"] + [[t_, n_]])[-4:]
        st.session_state["suche_vgl"] = ""

    s_l, s_r = st.columns([3, 1.2])
    with s_l:
        treffer_v, _ = suchfeld("suche_vgl", "Wert dazunehmen: Name, WKN, ISIN, z. B. Allianz oder MSCI World")
    with s_r.popover("Aus Merkliste oder Depot", icon=":material/playlist_add:", width="stretch"):
        quellen_ = [(x["ticker"], x.get("name") or x["ticker"]) for x in merkliste()]
        try:
            dep_v = A.depot_laden()
            if dep_v:
                quellen_ += [(p_["ticker"], p_["name"]) for p_ in lade_depot(json.dumps(dep_v, sort_keys=True))["positionen"]]
        except Exception:
            pass
        gesehen_ = set()
        for t_, n_ in quellen_:
            if t_ in gesehen_:
                continue
            gesehen_.add(t_)
            st.button(n_, key=f"vglq_{t_}", on_click=_vgl_hinzu, args=(t_, n_), width="stretch",
                      disabled=len(liste_v) >= 4 or t_ in [x[0] for x in liste_v])
    if treffer_v is not None:
        if not treffer_v:
            st.caption("Nichts gefunden.")
        for i, t in enumerate(treffer_v[:6]):
            a_, b_ = st.columns([5, 1], vertical_alignment="center")
            a_.markdown(f'<div class="treffer"><b>{e(t["name"])}</b> &nbsp;<span class="mono small muted">{e(t["symbol"])}</span><br>'
                        f'<span class="small muted">{e(t["art"])} · {e(t["boerse"])}</span></div>', unsafe_allow_html=True)
            b_.button("Dazunehmen", key=f"vgl_{i}_{t['symbol']}", width="stretch", on_click=_vgl_hinzu, args=(t["symbol"], kurzname(t["name"])),
                      disabled=len(liste_v) >= 4)
        if len(liste_v) >= 4:
            st.caption("Es sind schon vier Werte im Vergleich. Nimm erst einen heraus.")

    if liste_v:
        sp_v = st.columns(4)
        for i, (t_, n_) in enumerate(liste_v):
            sp_v[i].button(f"{n_}", key=f"vglx_{t_}", icon=":material/close:", on_click=_vgl_weg, args=(t_,), width="stretch",
                           help="Aus dem Vergleich nehmen")
    if len(liste_v) < 2:
        st.info("Nimm mindestens zwei Werte dazu, über die Suche oder aus Merkliste und Depot.")
    else:
        daten_v = []
        with st.spinner("Hole Daten für den Vergleich …"):
            for t_, n_ in liste_v:
                try:
                    daten_v.append(lade_analyse(t_, None))
                except Exception as err:
                    st.warning(f"{n_}: {err}")
        if len(daten_v) >= 2:
            FARBEN_V = [C["gold"], C["mdax"], C["good"], C["lila"]]
            n_sp = len(daten_v)

            def _art(r_):
                return ("Index" if r_.get("ist_index") else {"thema": "Themen-ETF", "klassisch": "Klassischer ETF"}.get(r_.get("etf_typ"), "ETF")) \
                    if r_["ist_etf"] else "Aktie"

            def _bester(werte, hoch=True):
                ok = [w for w in werte if w is not None and not (isinstance(w, float) and np.isnan(w))]
                if len(ok) < 2:
                    return None
                return max(ok) if hoch else min(ok)

            kopfz = "".join(f'<th class="r" style="color:{FARBEN_V[i]}">{e(kurzname(r_["name"]))}<br>'
                            f'<span class="mono small muted">{e(r_["ticker"])}</span></th>' for i, r_ in enumerate(daten_v))
            zeilen_v = []

            def zeile(titel, werte, fmt_, hoch=True, hilfe=""):
                b_ = _bester(werte, hoch) if hoch is not None else None
                zellen = "".join(f'<td class="r"' + (f' style="color:{C["gold"]};font-weight:500"' if b_ is not None and w == b_ else "") +
                                 f'>{fmt_(w)}</td>' for w in werte)
                zeilen_v.append(f'<tr><td>{e(titel)}' + (f'<br><span class="small muted">{e(hilfe)}</span>' if hilfe else "") + f'</td>{zellen}</tr>')

            def _pc(x):
                return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else A.fmt(x, "pct")
            zeilen_v.append('<tr><td colspan="9" class="eyebrow" style="padding-top:14px">Überblick</td></tr>')
            zeile("Art", [_art(r_) for r_ in daten_v], e, None)
            zeile("Ergebnis", [r_["urteil"] for r_ in daten_v], lambda u: pill(URTEIL[u][1], URTEIL[u][0]), None)
            zeile("Note aus den Kennzahlen", [round(r_["k_score"]) for r_ in daten_v], lambda x: f"{x:.0f}")
            zeile("Abstand zur 200-Tage-Linie", [(r_["p"] or {}).get("abstand_200t") for r_ in daten_v], pz)
            zeilen_v.append('<tr><td colspan="9" class="eyebrow" style="padding-top:14px">Kurs und Risiko</td></tr>')
            zeile("Rendite 12 Monate", [(r_["p"] or {}).get("rend_1j") for r_ in daten_v], pz)
            zeile("Schwankung p.a.", [(r_["p"] or {}).get("vola") for r_ in daten_v], _pc, False, "kleiner ist ruhiger")
            zeile("Größter Verlust (3 J.)", [(r_["p"] or {}).get("max_dd_3j") for r_ in daten_v], pz)
            zeile("Abstand zum 1-J.-Hoch", [(r_["p"] or {}).get("vom_hoch") for r_ in daten_v], pz)
            gruppen_v = list(dict.fromkeys(g for r_ in daten_v for g in r_["k_teil"]))
            zeilen_v.append('<tr><td colspan="9" class="eyebrow" style="padding-top:14px">Teilnoten (0 bis 100)</td></tr>')
            for g in gruppen_v:
                zeile(g, [r_["k_teil"].get(g) for r_ in daten_v], lambda x: "–" if x is None else f"{x:.0f}")
            # Ausgewählte Rohwerte aus dem Steckbrief (nur Zeilen, die mindestens zwei Werte haben)
            sb_werte = {}
            for i, r_ in enumerate(daten_v):
                for bereich, zz in (r_.get("steckbrief") or []):
                    for k_, v_, _h in zz:
                        sb_werte.setdefault((bereich, k_), [None] * n_sp)[i] = v_
            sb_zeilen = [(b_, k_, w) for (b_, k_), w in sb_werte.items() if sum(1 for x in w if x not in (None, "–")) >= 2]
            md(f'<div class="card" style="padding:6px 8px;overflow-x:auto;margin-top:12px"><table class="rank"><tr><th></th>{kopfz}</tr>'
               + "".join(zeilen_v) + "</table></div>")
            md('<p class="small muted" style="margin-top:6px">Gold markiert den besten Wert in der Zeile. '
               'Aktien und ETFs haben unterschiedliche Teilnoten, darum stehen bei manchen Zeilen Striche.</p>')
            if sb_zeilen:
                with st.expander("Alle Kennzahlen nebeneinander", icon=":material/table_rows:"):
                    alt_b = None
                    zz_ = []
                    for b_, k_, w in sb_zeilen:
                        if b_ != alt_b:
                            zz_.append(f'<tr><td colspan="9" class="eyebrow" style="padding-top:14px">{e(b_)}</td></tr>')
                            alt_b = b_
                        zz_.append(f'<tr><td>{e(k_)}</td>' + "".join(f'<td class="r">{e(x if x is not None else "–")}</td>' for x in w) + "</tr>")
                    md(f'<div style="overflow-x:auto"><table class="rank"><tr><th></th>{kopfz}</tr>' + "".join(zz_) + "</table></div>")

            st.write("")
            k1_, k2_ = st.columns([2, 1.3], vertical_alignment="bottom")
            k1_.markdown("### Kursverlauf im Vergleich")
            zr_v = k2_.segmented_control("Zeitraum", ["3 M.", "1 J.", "3 J.", "5 J."], required=True, default="1 J.", key="vgl_zr",
                                         label_visibility="collapsed") or "1 J."
            tage_v = {"3 M.": 63, "1 J.": 252, "3 J.": 756, "5 J.": 1260}[zr_v]
            fig_v = go.Figure()
            start_v = max(pd.to_datetime(r_["kurse"].index[-min(tage_v, len(r_["kurse"]))]).tz_localize(None).normalize()
                          for r_ in daten_v if len(r_["kurse"]))
            for i, r_ in enumerate(daten_v):
                c_ = r_["kurse"].copy()
                if not len(c_):
                    continue
                c_.index = pd.to_datetime(c_.index).tz_localize(None).normalize()
                c_ = c_[c_.index >= start_v]
                if len(c_) < 2:
                    continue
                y = (c_ / c_.iloc[0] - 1) * 100
                nm = kurzname(r_["name"])
                fig_v.add_trace(go.Scatter(x=y.index, y=y, name=nm, line=dict(color=FARBEN_V[i], width=2),
                                           hovertemplate=nm.replace("%", "%%") + ": %{y:+.1f} %<extra></extra>"))
            fig_v.update_yaxes(ticksuffix=" %")
            st.plotly_chart(linie(chart_stil(fig_v, 360)), width="stretch", config=CHART_CFG)
            md(f'<p class="small muted">Alle starten am {start_v:%d.%m.%Y} bei 0 %, jeweils in ihrer Handelswährung, ohne Dividenden.</p>')

            # ETF-Überschneidung
            etfs_v = [r_ for r_ in daten_v if r_["ist_etf"] and not r_.get("ist_index")]
            st.write("")
            st.markdown("### ETF-Überschneidung")
            if len(etfs_v) < 2:
                md('<p class="muted">Nimm zwei ETFs in den Vergleich, z. B. MSCI World und Nasdaq 100. Dann siehst du hier, '
                   'wie viele der größten Positionen und welche Branchen beide gemeinsam haben.</p>')
            else:
                paare = [(a, b) for i_, a in enumerate(etfs_v) for b in etfs_v[i_ + 1:]]
                paar = paare[0]
                if len(paare) > 1:
                    paar = st.selectbox("Welche zwei?", paare, format_func=lambda pb: f"{kurzname(pb[0]['name'])} und {kurzname(pb[1]['name'])}",
                                        key="vgl_paar")
                a_r, b_r = paar
                with st.spinner("Hole die Zusammensetzung der ETFs …"):
                    U = lade_ueberschneidung(a_r["ticker"], b_r["ticker"])
                if not U:
                    st.info("Yahoo liefert für mindestens einen der beiden ETFs keine Zusammensetzung.")
                else:
                    na_, nb_ = kurzname(a_r["name"]), kurzname(b_r["name"])
                    f_u = "bad" if U["branchen_gleich"] >= .85 and U["anzahl_gemeinsam"] >= 7 else "warn" if U["anzahl_gemeinsam"] >= 2 or U["branchen_gleich"] >= .7 else "good"
                    md('<div class="kpis">' + "".join(
                        f'<div class="kpi"><div class="k">{k}</div><div class="v"{st_}>{v}</div><div class="u">{u}</div></div>' for k, v, u, st_ in [
                            ("Gemeinsame Top-10-Positionen", f'{U["anzahl_gemeinsam"]} von 10', "die zehn größten je ETF", f' style="color:{C[f_u]}"'),
                            ("Gleiches Gewicht in Top 10", A.fmt(U["top_gleich"], "pct"), "Summe der kleineren Anteile", ""),
                            ("Branchen-Übereinstimmung", A.fmt(U["branchen_gleich"], "pct"), "100 % = gleiche Branchenmischung", ""),
                            ("Top 10 machen aus", f'{A.fmt(U["top_a"], "pct")} / {A.fmt(U["top_b"], "pct")}', f"{na_} / {nb_}", "")]) + "</div>")
                    md(f'<div class="signal" style="margin-top:10px;background:{C[f_u + "bg"]};border-color:{C[f_u]}55">{e(U["urteil"])}</div>')
                    u1, u2 = st.columns([1, 1.1])
                    with u1:
                        zl = "".join(f'<tr><td>{e(x["name"])}</td><td class="r">{A.fmt(x["a"], "pct")}</td><td class="r">{A.fmt(x["b"], "pct")}</td></tr>'
                                     for x in U["gemeinsam"]) or '<tr><td colspan="3" class="muted">Keine gemeinsamen Top-10-Positionen</td></tr>'
                        nur = ", ".join(x["name"] for x in U["nur_a"][:5])
                        nur2 = ", ".join(x["name"] for x in U["nur_b"][:5])
                        md(f'<div class="card" style="padding:6px 8px"><table class="rank"><tr><th>In beiden Top 10</th><th class="r">{e(na_)}</th>'
                           f'<th class="r">{e(nb_)}</th></tr>{zl}</table></div>'
                           + (f'<p class="small muted" style="margin-top:8px">Nur in {e(na_)}: {e(nur)}.</p>' if nur else "")
                           + (f'<p class="small muted" style="margin-top:0">Nur in {e(nb_)}: {e(nur2)}.</p>' if nur2 else ""))
                    with u2:
                        sek_ = [x for x in U["sektoren"] if x["a"] > .005 or x["b"] > .005]
                        fig_u = go.Figure()
                        for nm_, key_, f_ in [(na_, "a", C["gold"]), (nb_, "b", C["mdax"])]:
                            fig_u.add_trace(go.Bar(y=[x["name"] for x in sek_], x=[x[key_] * 100 for x in sek_], name=nm_, orientation="h",
                                                   marker_color=f_, hovertemplate="%{y}: %{x:.1f} %<extra>" + nm_.replace("%", "") + "</extra>"))
                        fig_u = chart_stil(fig_u, 30 + 26 * len(sek_))
                        fig_u.update_layout(barmode="group", bargap=.25, hovermode="closest", legend=dict(y=1.12))
                        fig_u.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
                        fig_u.update_xaxes(ticksuffix=" %", showgrid=True, gridcolor=C["grid"])
                        st.plotly_chart(fig_u, width="stretch", config=CHART_CFG)
                    md('<p class="small muted">Yahoo liefert nur die zehn größten Positionen und die Branchenverteilung. Die echte Überschneidung '
                       'über alle Aktien kann etwas höher oder niedriger sein. Für die volle Liste: Factsheet des Anbieters.</p>')


def _quelle_merken():
    einstellung_setzen(depot_quelle=st.session_state.get("depot_quelle") or "Musterdepot")


FELD_NAMEN = {"isin": "ISIN", "wkn": "WKN", "name": "Name", "stueck": "Stück", "einstand_stk": "Einstand je Stück", "einstand_ges": "Einstand gesamt",
              "kurs": "Kurs", "betrag": "Betrag", "datum": "Datum", "typ": "Kauf/Verkauf", "gebuehr": "Gebühr"}


def csv_import():
    """Bank-CSV hochladen, prüfen, zuordnen und als echtes Depot speichern."""
    md('<p class="muted" style="margin-top:0">Lade die CSV-Datei deiner Bank hoch. Es geht beides: die <b>Depotübersicht</b> '
       '(Bestand mit Stückzahl und Einstandskurs) oder die <b>Umsatzliste</b> (Käufe und Verkäufe mit Datum). '
       'Die Datei bleibt auf diesem Rechner, gespeichert wird nur das Ergebnis in <span class="mono">berichte/echtes_depot.json</span>.</p>')
    up_ = st.file_uploader("CSV-Datei der Bank", type=["csv", "txt"], key="csv_up")
    c1_, c2_, c3_ = st.columns(3)
    kd_ = c1_.date_input("Kaufdatum, falls die Datei keins hat", value=dt.date.today() - dt.timedelta(days=365), format="DD.MM.YYYY",
                         min_value=dt.date(2005, 1, 1), max_value=dt.date.today(), key="csv_kd",
                         help="Bei einer Depotübersicht steht kein Kaufdatum drin. Ab diesem Tag rechnet der Verlauf.")
    geb_ = c2_.number_input("Ordergebühr für neue Käufe (€)", min_value=0.0, max_value=50.0, value=1.0, step=0.5, key="csv_geb")
    vorlage = ("Stück;Bezeichnung;WKN;ISIN;Einstandskurs\n10;iShares Core MSCI World;A0RPWH;IE00B4L5Y983;95,20\n"
               "5;Siemens;723610;DE0007236101;180,00\n").encode("utf-8")
    c3_.download_button("Vorlage zum Ausfüllen", vorlage, file_name="depot_vorlage.csv", mime="text/csv", icon=":material/download:",
                        width="stretch", help="Für Banken ohne CSV-Export (z. B. manche Neobroker): Bestand hier eintragen und hochladen.")
    if up_ is not None:
        try:
            g_ = A.csv_lesen(up_.getvalue())
        except ValueError as err:
            st.error(f"Die Datei konnte nicht gelesen werden: {err}")
            g_ = None
        if g_:
            art_ = "Umsatzliste (Käufe und Verkäufe)" if g_["art"] == "umsaetze" else "Depotübersicht (Bestand)"
            md(f'<p style="margin:8px 0 4px">Erkannt: <b>{art_}</b> mit {len(g_["eintraege"])} Zeilen. Spalten: '
               + ", ".join(f'{e(v)} → {FELD_NAMEN.get(k, k)}' for k, v in g_["spalten"].items()) + '</p>')
            if st.button("Wertpapiere zuordnen", type="primary", icon=":material/link:"):
                with st.spinner("Suche die passenden Wertpapiere (ISIN und WKN) …"):
                    try:
                        st.session_state["csv_ergebnis"] = A.depot_aus_csv(g_, kd_, geb_)
                    except ValueError as err:
                        st.error(str(err))
    erg_ = st.session_state.get("csv_ergebnis")
    if erg_:
        d_neu, offen_ = erg_
        zl_ = "".join(f'<tr><td>{e(b["name"])}<br><span class="small muted mono">{e(b.get("isin") or "")}</span></td>'
                      f'<td class="mono">{e(b["ticker"])}</td><td>{"Kauf" if b["typ"] == "kauf" else "Verkauf"} · {dt.date.fromisoformat(b["datum"]):%d.%m.%Y}</td>'
                      f'<td class="r">{A.fmt(b["stueck"], nk=4 if b["stueck"] % 1 else 0)}</td><td class="r">{eur(b["kurs"])}</td></tr>'
                      for b in d_neu["buchungen"])
        md(f'<div class="card" style="padding:6px 8px;overflow-x:auto;margin-top:8px"><table class="rank"><tr><th>Wertpapier</th><th>Kürzel</th>'
           f'<th>Buchung</th><th class="r">Stück</th><th class="r">Kurs</th></tr>{zl_}</table></div>')
        if offen_:
            st.warning("Nicht zugeordnet: " + ", ".join(x.get("name") or x.get("isin") or "?" for x in offen_) +
                       ". Diese Zeilen fehlen im Depot. Du kannst sie danach von Hand nachkaufen.")
        b1_, b2_ = st.columns(2)
        if b1_.button("Als echtes Depot übernehmen", type="primary", icon=":material/check:", width="stretch"):
            if os.path.exists(A.ECHTES_DEPOT_DATEI):
                os.replace(A.ECHTES_DEPOT_DATEI, A.ECHTES_DEPOT_DATEI.replace(".json", f"_alt_{dt.datetime.now():%Y%m%d_%H%M%S}.json"))
            tmp_ = A.ECHTES_DEPOT_DATEI + ".tmp"
            with open(tmp_, "w", encoding="utf-8") as f_:
                json.dump(d_neu, f_, ensure_ascii=False, indent=1)
            os.replace(tmp_, A.ECHTES_DEPOT_DATEI)
            st.session_state.pop("csv_ergebnis", None)
            st.rerun()
        if b2_.button("Verwerfen", width="stretch"):
            st.session_state.pop("csv_ergebnis", None)
            st.rerun()


with tab_depot:
    st.segmented_control("Welches Depot?", ["Musterdepot", "Echtes Depot"], required=True, key="depot_quelle",
                         default=einstellungen().get("depot_quelle") or "Musterdepot", on_change=_quelle_merken, label_visibility="collapsed")
    if ECHT:
        kopf("Deine echten Positionen", 'Dein <span class="gold">echtes Depot</span>',
             "Aus der CSV-Datei deiner Bank eingelesen. Hier laufen Depot-Check, Verlauf und Steuer-Simulation mit deinen echten Positionen. "
             "Zum Ausprobieren wechselst du oben zurück ins Musterdepot.")
    else:
        kopf("Spielgeld, echte Kurse", 'Dein <span class="gold">Musterdepot</span>',
             "Kaufe und verkaufe mit Spielgeld zu echten Schlusskursen, auch rückwirkend. Sparpläne laufen automatisch mit. "
             "So siehst du ohne Risiko, wie sich eine Idee entwickelt hätte.")
    depot = A.depot_laden()
    if ECHT and depot is not None and depot.get("import_art") == "bestand":
        md(f'<p class="small muted" style="margin-top:-6px">Eingelesen aus einer Depotübersicht am {dt.date.fromisoformat(depot["import_datum"]):%d.%m.%Y}. '
           f'Weil dort kein Kaufdatum steht, tut der Verlauf so, als wäre alles am {dt.date.fromisoformat(depot["start"]):%d.%m.%Y} zum Einstandskurs gekauft. '
           'Gewinn und Einstand stimmen, die Kurve und die zeitgewichtete Rendite davor sind nur eine Näherung. '
           'Mit der Umsatzliste deiner Bank wird es genau.</p>')
    if ECHT and depot is not None:
        with st.expander("Neue CSV-Datei einlesen (ersetzt das echte Depot)", icon=":material/upload_file:"):
            csv_import()
    if depot is None and ECHT:
        with st.container(border=True):
            md('<h3 style="margin:0">Echtes Depot einlesen</h3>')
            csv_import()
    elif depot is None:
        with st.container(border=True):
            md('<h3 style="margin:0">Depot eröffnen</h3><p class="small muted">Du kannst das Startdatum auch in die Vergangenheit legen und '
               'dann nachspielen, was seitdem passiert wäre.</p>')
            with st.form("depot_neu", border=False):
                a_, b_, c_ = st.columns(3)
                kap = a_.number_input("Startkapital (€)", min_value=100, max_value=10_000_000, value=10_000, step=1000)
                ab = b_.date_input("Startdatum", value=dt.date.today(), min_value=dt.date(2005, 1, 1), max_value=dt.date.today(), format="DD.MM.YYYY")
                geb = c_.number_input("Ordergebühr pro Kauf/Verkauf (€)", min_value=0.0, max_value=50.0, value=1.0, step=0.5,
                                      help="Neobroker meist 1 €, Filialbanken oft 10 € und mehr.")
                if st.form_submit_button("Depot eröffnen", type="primary"):
                    A.depot_speichern(A.depot_neu(kap, ab, geb))
                    st.rerun()
    else:
        try:
            with st.spinner("Bewerte dein Depot mit aktuellen Kursen …"):
                R = lade_depot(json.dumps(depot, sort_keys=True))
        except Exception as err:
            R = None
            st.error(f"Die Kurse ließen sich gerade nicht laden ({type(err).__name__}). Bitte gleich noch einmal versuchen.")
        if R is not None:
            K = R["kennzahlen"]
            V = R["verlauf"]
            bm_name = next((n for n, t in A.DEPOT_BENCHMARKS.items() if t == depot["benchmark"]), depot["benchmark"])

            # Kopf: großer Depotwert, darunter Gewinn und Tagesveränderung
            g_farbe = C["good"] if K["gewinn"] >= 0 else C["bad"]
            md(f'<div class="card" style="padding:22px 26px"><div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:18px">'
               f'<div><div class="eyebrow">{e(depot.get("name", "Musterdepot"))} · Stand {K["stand"]:%d.%m.%Y}</div>'
               f'<div class="big" style="margin:6px 0 4px">{eur(K["wert"])}</div>'
               f'<div style="color:{g_farbe}">{eur(K["gewinn"], vorzeichen=True)} ({pz(K["gewinn_pct"], 2)}) gesamt'
               f' &nbsp;<span class="muted">·</span>&nbsp; {eur(K["heute"], vorzeichen=True)} ({pz(K["heute_pct"], 2)}) letzter Handelstag</div></div>'
               f'<div style="display:grid;grid-template-columns:repeat(3,auto);gap:6px 28px;align-content:center">'
               f'<div><div class="eyebrow">Bargeld</div><div>{eur(K["bar"])}</div></div>'
               f'<div><div class="eyebrow">Wertpapiere</div><div>{eur(K["investiert"])}</div></div>'
               f'<div><div class="eyebrow">Eingezahlt</div><div>{eur(K["einzahlungen"], 0)}</div></div>'
               f'<div><div class="eyebrow">Rendite (zeitgewichtet)</div><div>{pz(K["twr"])}</div></div>'
               f'<div><div class="eyebrow">{e(bm_name)}</div><div>{pz(K["benchmark"])}</div></div>'
               f'<div><div class="eyebrow">Größter Rückgang</div><div>{pz(K["maxdd"])}</div></div>'
               f'</div></div></div>')

            # Chart
            st.write("")
            k1, k2 = st.columns([1.3, 1.7])
            ansicht = k1.segmented_control("Ansicht", ["Depotwert", f"Rendite vs. {bm_name}"], required=True, default="Depotwert",
                                           label_visibility="collapsed", key="depot_ansicht") or "Depotwert"
            zr = k2.segmented_control("Zeitraum", ["1 M.", "3 M.", "6 M.", "1 J.", "3 J.", "Max"], required=True, default="Max",
                                      label_visibility="collapsed", key="depot_zr") or "Max"
            ab_ = max(zeitraum_schnitt(V.index, zr), V.index[0])
            Vz = V[V.index >= ab_]
            fig = go.Figure()
            if ansicht == "Depotwert":
                fig.add_trace(go.Scatter(x=Vz.index, y=Vz["wert"], name="Depotwert", line=dict(color=C["gold"], width=2),
                                         fill="tozeroy", fillcolor=C["goldfill"], hovertemplate="Depotwert: %{y:,.2f} €<extra></extra>"))
                fig.add_trace(go.Scatter(x=Vz.index, y=Vz["einzahlungen"], name="Eingezahlt", line=dict(color=C["muted"], width=1.3, dash="dot"),
                                         hovertemplate="Eingezahlt: %{y:,.0f} €<extra></extra>"))
                fig.add_trace(go.Scatter(x=Vz.index, y=Vz["benchmark_wert"], name=f"Alles in {bm_name}", line=dict(color=C["mdax"], width=1.3),
                                         visible="legendonly", hovertemplate=f"Alles in {bm_name}: " + "%{y:,.0f} €<extra></extra>"))
                lo = float(min(Vz["wert"].min(), Vz["einzahlungen"].min()))
                hi = float(max(Vz["wert"].max(), Vz["einzahlungen"].max()))
                fig.update_yaxes(range=[lo * 0.97, hi * 1.02], ticksuffix=" €")
            else:
                for spalte, n, f in [("rendite_kurve", "Dein Depot", C["gold"]), ("benchmark_kurve", bm_name, C["mdax"])]:
                    y = (Vz[spalte] / Vz[spalte].iloc[0] - 1) * 100
                    fig.add_trace(go.Scatter(x=Vz.index, y=y, name=n, line=dict(color=f, width=2), hovertemplate=n + ": %{y:+.2f} %<extra></extra>"))
                fig.update_yaxes(ticksuffix=" %")
            st.plotly_chart(linie(chart_stil(fig, 330)), width="stretch", config=CHART_CFG)
            if ansicht != "Depotwert":
                md('<p class="small muted" style="margin-top:-.6rem">Zeitgewichtete Rendite: Einzahlungen und Sparpläne werden herausgerechnet, '
                   'so kann man fair mit einem ETF vergleichen. Bargeld im Depot bremst die Rendite.</p>')

            # Rendite pro Kalenderjahr (zeitgewichtet) im Vergleich
            jahre_ = sorted(set(V.index.year))
            if len(V) > 60:
                zeilen = ""
                for j in reversed(jahre_):
                    teil = V[V.index.year == j]
                    davor = V[V.index.year < j]
                    basis = davor.iloc[-1] if len(davor) else teil.iloc[0]
                    rd = teil["rendite_kurve"].iloc[-1] / basis["rendite_kurve"] - 1
                    rb = teil["benchmark_kurve"].iloc[-1] / basis["benchmark_kurve"] - 1
                    zusatz = " (bis jetzt)" if j == V.index[-1].year else (" (ab Start)" if not len(davor) else "")
                    zeilen += (f'<tr><td><b>{j}</b><span class="small muted">{zusatz}</span></td><td class="r">{pz(rd)}</td>'
                               f'<td class="r">{pz(rb)}</td><td class="r">{pz(rd - rb)}</td></tr>')
                with st.expander("Rendite pro Jahr", icon=":material/calendar_month:"):
                    md(f'<table class="rank"><tr><th>Jahr</th><th class="r">Dein Depot</th><th class="r">{e(bm_name)}</th>'
                       f'<th class="r">Unterschied</th></tr>{zeilen}</table>'
                       '<p class="small muted">Zeitgewichtet, also ohne den Effekt von Ein- und Auszahlungen. Unterschied in Prozentpunkten.</p>')

            # Dividenden nach Jahr und nach Wertpapier
            divs = [b for b in R["buchungen"] if b["typ"] == "dividende"]
            if divs:
                with st.expander(f'Dividenden: bisher {A.fmt(sum(b["betrag"] for b in divs), nk=2)} €', icon=":material/payments:"):
                    d1, d2 = st.columns(2)
                    pro_jahr, pro_titel = {}, {}
                    for b in divs:
                        pro_jahr[b["datum"][:4]] = pro_jahr.get(b["datum"][:4], 0.0) + b["betrag"]
                        n_, z_ = pro_titel.get(b["ticker"], (b.get("name", b["ticker"]), 0.0))
                        pro_titel[b["ticker"]] = (n_, z_ + b["betrag"])
                    with d1:
                        md('<table class="rank"><tr><th>Jahr</th><th class="r">Dividenden</th></tr>' + "".join(
                            f'<tr><td>{j}</td><td class="r">{eur(v)}</td></tr>' for j, v in sorted(pro_jahr.items(), reverse=True)) + "</table>")
                    with d2:
                        md('<table class="rank"><tr><th>Wertpapier</th><th class="r">Summe</th></tr>' + "".join(
                            f'<tr><td>{e(n_)}</td><td class="r">{eur(v)}</td></tr>'
                            for n_, v in sorted(pro_titel.values(), key=lambda x: -x[1])) + "</table>")
                    letzte12 = sum(b["betrag"] for b in divs if b["datum"] >= f"{V.index[-1] - pd.DateOffset(years=1):%Y-%m-%d}")
                    md(f'<p class="small muted">Letzte 12 Monate: {eur(letzte12)}, das sind {A.fmt(letzte12 / K["wert"], "pct", 2)} vom Depotwert. '
                       'Vor Steuern, gutgeschrieben am Ex-Tag. Thesaurierende ETFs legen ihre Erträge selbst wieder an und tauchen hier nicht auf.</p>')

            # Positionen und Aufteilung
            st.write("")
            links, rechts = st.columns([1.75, 1])
            with links:
                st.markdown("### Positionen")
                if not R["positionen"]:
                    md('<div class="card"><p class="muted" style="margin:0">Noch keine Wertpapiere. Kauf rechts unter „Handeln“ dein erstes.</p></div>')
                else:
                    zeilen = ""
                    for p_ in R["positionen"]:
                        zeilen += (f'<tr><td><b>{e(p_["name"])}</b><br><span class="small muted"><span class="mono">{e(p_["ticker"])}</span> · '
                                   f'{A.fmt(p_["stueck"], nk=4 if p_["stueck"] % 1 else 0)} Stk. · Einstand {eur(p_["einstand"])}</span></td>'
                                   f'<td class="r">{eur(p_["kurs"])}<br><span class="small">{pz(p_["heute_pct"], 2)}</span></td>'
                                   f'<td class="r"><b>{eur(p_["wert"])}</b><br><span class="small muted">{A.fmt(p_["anteil"], "pct")}</span></td>'
                                   f'<td class="r">{eur(p_["gewinn"], vorzeichen=True)}<br><span class="small">{pz(p_["gewinn_pct"])}</span></td></tr>')
                    md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Wertpapier</th><th class="r">Kurs · heute</th>'
                       f'<th class="r">Wert · Anteil</th><th class="r">Gewinn</th></tr>{zeilen}</table></div>')
            with rechts:
                st.markdown("### Aufteilung")
                teile = [(p_["name"], p_["wert"]) for p_ in R["positionen"]] + ([("Bargeld", K["bar"])] if K["bar"] > 0.005 else [])
                if teile:
                    palette = [C["gold"], C["mdax"], C["good"], C["orange"], C["lila"], "#6fb7c9", C["bad"], "#a3a86b", C["dax"]]
                    farben_ = [palette[i % len(palette)] for i in range(len(teile))]
                    if teile[-1][0] == "Bargeld":
                        farben_[-1] = C["line"]
                    fig = go.Figure(go.Pie(labels=[t[0] for t in teile], values=[t[1] for t in teile], hole=.68, sort=False,
                                           marker=dict(colors=farben_, line=dict(color=C["bg"], width=2)), textinfo="none",
                                           hovertemplate="%{label}: %{value:,.0f} € (%{percent})<extra></extra>"))
                    fig.update_layout(annotations=[dict(text=f'{len(R["positionen"])}<br><span style="font-size:11px">Positionen</span>',
                                                        showarrow=False, font=dict(size=22, color=C["fg"], family=FONT))])
                    fig = chart_stil(fig, 300)
                    fig.update_layout(legend=dict(orientation="h", y=-0.05), showlegend=True)
                    st.plotly_chart(fig, width="stretch", config=CHART_CFG)

            # Depot-Check: einfache Hinweise zur Streuung
            hinweise = []
            pos_ = R["positionen"]
            if pos_:
                fonds = [p_ for p_ in pos_ if any(w in (p_["name"] + " " + p_["ticker"]).upper()
                                                  for w in ("ETF", "ISHARES", "VANGUARD", "XTRACKERS", "UCITS", "MSCI", "AMUNDI"))]
                einzeln = [p_ for p_ in pos_ if p_ not in fonds]    # breite Fonds sind kein Klumpenrisiko
                if einzeln and einzeln[0]["anteil"] > 0.30:
                    groesste = einzeln[0]
                    hinweise.append(("warn", f'{groesste["name"]} macht {A.fmt(groesste["anteil"], "pct", 0)} des Depots aus. '
                                             'Fällt dieser eine Wert stark, trifft es das ganze Depot (Klumpenrisiko).'))
                if len(pos_) < 3 and not fonds:
                    hinweise.append(("warn", "Weniger als drei Einzelwerte und kein breiter ETF: Das Depot hängt an sehr wenigen Firmen."))
                elif fonds:
                    hinweise.append(("good", f'{len(fonds)} breit streuende(r) Fonds im Depot. Gute Basis.'))
                unter = []
                for p_ in pos_:
                    t200 = trend200(p_["ticker"])
                    if t200 and not t200[1]:
                        unter.append(f'{p_["name"]} ({A.fmt(t200[0], "pct")})')
                if unter:
                    hinweise.append(("bad", f'Unter der 200-Tage-Linie: {", ".join(unter)}. Nach deiner Regel ist das bei Bestand ein '
                                            'Verkaufssignal. Prüfe, ob du verkaufen oder bewusst halten willst.'))
                elif pos_:
                    hinweise.append(("good", "Alle Positionen liegen über ihrer 200-Tage-Linie."))
                for p_ in pos_:
                    if p_["gewinn_pct"] is not None and p_["gewinn_pct"] < -0.20:
                        hinweise.append(("bad", f'{p_["name"]} liegt {A.fmt(-p_["gewinn_pct"], "pct", 0)} unter deinem Einstand. '
                                                'Überlege dir vorher, ab wann du verkaufst (zum Beispiel unter der 200-Tage-Linie).'))
            if K["wert"] > 0 and K["bar"] / K["wert"] > 0.40:
                hinweise.append(("muted", f'{A.fmt(K["bar"] / K["wert"], "pct", 0)} sind Bargeld. Das bremst die Rendite, schützt aber in Krisen.'))
            if len(V) > 120:
                vorsprung = K["twr"] - K["benchmark"]
                hinweise.append(("good" if vorsprung >= 0 else "warn",
                                 f'Seit Start {"vor" if vorsprung >= 0 else "hinter"} {bm_name}: {A.fmt(abs(vorsprung) * 100, nk=1)} Prozentpunkte '
                                 f'({"gut gemacht" if vorsprung >= 0 else "ein einfacher ETF hätte mehr gebracht"}).'))
            if hinweise:
                st.write("")
                st.markdown("### Depot-Check")
                md('<div class="card">' + "".join(
                    f'<div style="display:grid;grid-template-columns:14px minmax(0,1fr);gap:10px;padding:7px 0">'
                    f'<span class="dot" style="background:{C[f_]};margin-top:8px"></span><span>{e(t_)}</span></div>' for f_, t_ in hinweise) + "</div>")

            # Handeln
            st.write("")
            st.markdown("### Handeln")
            with st.container(border=True):
                h1, h2 = st.columns([1.6, 1])
                with h1:
                    treffer, q = suchfeld("suche_depot", "Wertpapier suchen: Name, WKN, ISIN oder Ticker")
                    optionen = []
                    if st.session_state.get("depot_wahl"):
                        optionen.append((st.session_state.get("depot_wahl_name") or st.session_state["depot_wahl"], st.session_state["depot_wahl"]))
                    if treffer:
                        optionen += [(f'{t["name"]} · {t["art"]} · {t["boerse"]}', t["symbol"]) for t in treffer]
                    optionen += [(p_["name"], p_["ticker"]) for p_ in R["positionen"]] + BELIEBT
                    gesehen, opts = set(), []
                    for n, t in optionen:
                        if t not in gesehen:
                            gesehen.add(t)
                            opts.append((n, t))
                    wahl = st.selectbox("Wertpapier", opts, format_func=lambda x: f"{x[0]}  ({x[1]})",
                                        key=f"depot_wp|{q}|{st.session_state.get('depot_wahl', '')}")
                with h2:
                    art = st.segmented_control("Art", ["Kaufen", "Verkaufen"], required=True, default="Kaufen", key="depot_art") or "Kaufen"
                    datum = st.date_input("Ausführen am", value=dt.date.today(), min_value=dt.date.fromisoformat(depot["start"]),
                                          max_value=dt.date.today(), format="DD.MM.YYYY", key="depot_datum",
                                          help="Ein Datum in der Vergangenheit kauft zum Schlusskurs von damals.")
                tk = wahl[1] if wahl else None
                if tk:
                    kurs, kurs_tag = lade_kurs(tk, None if datum >= dt.date.today() else datum.isoformat())
                    gehalten = next((p_["stueck"] for p_ in R["positionen"] if p_["ticker"] == tk), 0.0)
                    if kurs is None:
                        st.warning("Für dieses Wertpapier gibt es an diesem Tag keinen Kurs. Anderes Datum oder anderen Börsenplatz wählen.")
                    else:
                        e1, e2, e3 = st.columns([1, 1, 1.2])
                        modus = e1.segmented_control("Menge in", ["Euro", "Stück"], required=True, default="Euro", key="depot_modus") or "Euro"
                        if modus == "Euro":
                            betrag = e2.number_input("Betrag (€)", min_value=0.0, value=1000.0, step=100.0, key="depot_betrag")
                            stueck = max(betrag - depot["gebuehr"], 0) / kurs if art == "Kaufen" else betrag / kurs
                        else:
                            stueck = e2.number_input("Stück", min_value=0.0, value=float(max(1, round(gehalten))) if art == "Verkaufen" and gehalten else 1.0,
                                                     step=1.0, key="depot_stueck")
                        summe = stueck * kurs + (depot["gebuehr"] if art == "Kaufen" else -depot["gebuehr"])
                        e3.markdown(f'<div class="small" style="line-height:1.6;margin-top:4px">Kurs {"am " + format(kurs_tag, "%d.%m.%Y")}: '
                                    f'<b>{eur(kurs)}</b><br>{A.fmt(stueck, nk=4)} Stück · Gebühr {eur(depot["gebuehr"])}<br>'
                                    f'{"Kosten" if art == "Kaufen" else "Erlös"}: <b>{eur(summe)}</b> · Bargeld danach {eur(K["bar"] - summe if art == "Kaufen" else K["bar"] + summe)}'
                                    + (f'<br><span class="muted">Im Bestand: {A.fmt(gehalten, nk=4 if gehalten % 1 else 0)} Stück</span>' if gehalten else "")
                                    + '</div>', unsafe_allow_html=True)
                        if art == "Kaufen":
                            infos = []
                            ru = urteil_aus_rangliste(tk)
                            if ru is not None and ru["urteil"] in URTEIL:
                                f_, l_ = URTEIL[ru["urteil"]]
                                infos.append(pill(f'Rangliste: {l_} · Note {ru["note"]:.0f}', f_))
                            t200 = trend200(tk)
                            if t200:
                                infos.append(pill(f'{"Über" if t200[1] else "Unter"} der 200-Tage-Linie ({A.fmt(t200[0], "pct")})',
                                                  "good" if t200[1] else "bad"))
                            if infos:
                                md('<div style="display:flex;gap:8px;flex-wrap:wrap;margin:2px 0 6px">' + "".join(infos) + "</div>")
                        fehler = None
                        if stueck <= 0:
                            fehler = "Bitte eine Menge eingeben."
                        elif art == "Kaufen" and summe > K["bar"] + 0.005:
                            fehler = f"Nicht genug Bargeld ({eur(K['bar'])}). Weniger kaufen oder unten Geld einzahlen."
                        elif art == "Verkaufen" and stueck > gehalten + 1e-9:
                            fehler = f"Du hast nur {A.fmt(gehalten, nk=4)} Stück davon."
                        else:   # rückwirkend: auch an jedem Tag danach muss alles aufgehen
                            fehler = A.depot_pruefen(depot["startkapital"], R["buchungen"], neu=dict(
                                id=str(10**9), datum=kurs_tag.strftime("%Y-%m-%d"), typ="kauf" if art == "Kaufen" else "verkauf", ticker=tk,
                                name=wahl[0].split(" · ")[0], stueck=float(stueck), kurs=float(kurs), gebuehr=float(depot["gebuehr"]), betrag=0.0))
                        if fehler:
                            st.caption(fehler)
                        if st.button(f"{art} bestätigen", type="primary", disabled=fehler is not None, key="depot_ok"):
                            def _buchen(d, tk=tk, name=wahl[0].split(" · ")[0], art=art, stueck=stueck, kurs=kurs, tag=kurs_tag):
                                d["buchungen"].append(dict(id=neue_id(d), datum=tag.strftime("%Y-%m-%d"), typ="kauf" if art == "Kaufen" else "verkauf",
                                                           ticker=tk, name=name, stueck=float(stueck), kurs=float(kurs), gebuehr=float(d["gebuehr"])))
                            depot_aendern(_buchen)
                            st.session_state.pop("depot_wahl", None)
                            st.toast(f"{art[:-2] if art == 'Kaufen' else 'Verkauf'} gebucht: {A.fmt(stueck, nk=4)} × {wahl[0].split(' · ')[0]}", icon=":material/check:")
                            st.rerun()

            # Sparpläne, Buchungen, Einstellungen
            st.write("")
            t1, t2, t4, t3 = st.tabs(["Sparpläne", "Buchungen", "Steuern", "Ein-/Auszahlung & Einstellungen"])
            with t1:
                plaene = [sp for sp in depot["sparplaene"] if not sp.get("fortgesetzt")]
                if plaene:
                    zeilen = "".join(
                        f'<tr><td><b>{e(sp["name"])}</b><br><span class="mono small muted">{e(sp["ticker"])}</span></td>'
                        f'<td class="r">{eur(sp["betrag"], 0)}</td><td>am {sp["tag"]}. jeden Monats</td>'
                        f'<td>seit {dt.date.fromisoformat(sp["ab"]):%d.%m.%Y}</td>'
                        f'<td>{pill("pausiert", "muted") if sp.get("bis") else pill("aktiv", "good")}</td></tr>' for sp in plaene)
                    md(f'<div class="card" style="padding:6px 8px"><table class="rank"><tr><th>Wertpapier</th><th class="r">Rate</th><th>Ausführung</th>'
                       f'<th>Start</th><th>Status</th></tr>{zeilen}</table></div>')
                    s1, s2, s3 = st.columns([2, 1, 1], vertical_alignment="bottom")
                    sp_wahl = s1.selectbox("Sparplan", plaene, format_func=lambda sp: f'{sp["name"]}: {A.fmt(sp["betrag"], nk=0)} € monatlich')
                    if s2.button("Pausieren / fortsetzen", width="stretch"):
                        # Pausieren: alter Plan endet heute, beim Fortsetzen startet ein neuer Plan
                        def _umschalten(d, i=sp_wahl["id"]):
                            for sp in list(d["sparplaene"]):
                                if sp["id"] == i:
                                    if sp.get("bis"):
                                        neu = dict(sp, id=int(neue_id(d)), ab=(dt.date.today() + dt.timedelta(days=1)).isoformat())
                                        neu.pop("bis", None)
                                        d["sparplaene"].append(neu)
                                        sp["fortgesetzt"] = True
                                    else:
                                        sp["bis"] = dt.date.today().isoformat()
                        depot_aendern(_umschalten)
                        st.rerun()
                    if s3.button("Löschen", width="stretch", help="Löscht den Plan samt aller bisherigen Sparplan-Käufe."):
                        depot_aendern(lambda d, i=sp_wahl["id"]: d.__setitem__("sparplaene", [sp for sp in d["sparplaene"] if sp["id"] != i]))
                        st.rerun()
                else:
                    md('<p class="muted">Noch kein Sparplan. Ein Sparplan zahlt jeden Monat den Betrag ein und kauft sofort.</p>')
                with st.form("sparplan_neu"):
                    md('<b>Neuer Sparplan</b>')
                    f1, f2, f3, f4 = st.columns([2, 1, 1, 1.2])
                    opts = [(p_["name"], p_["ticker"]) for p_ in R["positionen"]] + BELIEBT
                    if wahl:
                        opts = [tuple(wahl)] + opts
                    opts = list(dict.fromkeys(opts))
                    sp_wp = f1.selectbox("Wertpapier", opts, format_func=lambda x: f"{x[0]}  ({x[1]})",
                                         help="Andere Wertpapiere oben unter „Handeln“ suchen, dann stehen sie hier ganz oben.")
                    sp_betrag = f2.number_input("Rate (€)", min_value=10.0, value=100.0, step=25.0)
                    sp_tag = f3.selectbox("Tag im Monat", [1, 15])
                    sp_ab = f4.date_input("Start", value=dt.date.fromisoformat(depot["start"]), min_value=dt.date.fromisoformat(depot["start"]),
                                          max_value=dt.date.today() + dt.timedelta(days=60), format="DD.MM.YYYY")
                    if st.form_submit_button("Sparplan anlegen", type="primary"):
                        def _sp(d):
                            d["sparplaene"].append(dict(id=int(neue_id(d)), ticker=sp_wp[1], name=sp_wp[0].split(" · ")[0], betrag=float(sp_betrag),
                                                        tag=int(sp_tag), ab=sp_ab.isoformat(), aktiv=True, gebuehr=0.0))
                        depot_aendern(_sp)
                        st.rerun()
                md('<p class="small muted">Sparpläne kosten hier keine Gebühr (bei vielen Neobrokern ist das so). Gekauft wird zum Schlusskurs '
                   'am gewählten Tag oder am nächsten Handelstag, auch in Bruchstücken.</p>')
            with t2:
                bu = R["buchungen"]
                if not bu:
                    md('<p class="muted">Noch keine Buchungen.</p>')
                else:
                    namen_typ = {"kauf": "Kauf", "verkauf": "Verkauf", "sparplan": "Sparplan", "einzahlung": "Einzahlung", "auszahlung": "Auszahlung",
                                 "dividende": "Dividende"}
                    def _betrag(b):   # Geldfluss aus Sicht des Bargelds
                        if b["typ"] in ("einzahlung", "auszahlung"):
                            return b["betrag"] * (1 if b["typ"] == "einzahlung" else -1)
                        if b["typ"] == "dividende":
                            return b["betrag"]
                        return -(b["stueck"] * b["kurs"] + b["gebuehr"]) if b["typ"] != "verkauf" else b["stueck"] * b["kurs"] - b["gebuehr"]
                    zeilen = ""
                    for b in reversed(bu[-200:]):
                        betrag = _betrag(b)
                        if b["typ"] in ("einzahlung", "auszahlung"):
                            detail = ""
                        elif b["typ"] == "dividende":
                            detail = f'{A.fmt(b["stueck"], nk=4 if b["stueck"] % 1 else 0)} × {eur(b["kurs"], 4 if b["kurs"] < 1 else 2)}'
                        else:
                            detail = f'{A.fmt(b["stueck"], nk=4 if b["stueck"] % 1 else 0)} × {eur(b["kurs"])}'
                        zeilen += (f'<tr><td class="mono small">{dt.date.fromisoformat(b["datum"]):%d.%m.%Y}</td><td>{namen_typ[b["typ"]]}</td>'
                                   f'<td>{e(b.get("name", ""))}</td><td class="small muted">{detail}</td><td class="r">{eur(betrag, vorzeichen=True)}</td></tr>')
                    md(f'<div class="card" style="padding:6px 8px;max-height:420px;overflow-y:auto"><table class="rank"><tr><th>Datum</th><th>Art</th>'
                       f'<th>Wertpapier</th><th>Menge</th><th class="r">Betrag</th></tr>{zeilen}</table></div>')
                    eigene = [b for b in depot["buchungen"]]
                    if eigene:
                        l1, l2 = st.columns([3, 1], vertical_alignment="bottom")
                        weg = l1.selectbox("Buchung rückgängig machen", list(reversed(eigene)),
                                           format_func=lambda b: f'{dt.date.fromisoformat(b["datum"]):%d.%m.%Y} · {namen_typ[b["typ"]]} · '
                                                                 f'{b.get("name", "")} {A.fmt(b.get("stueck") or b.get("betrag"), nk=2)}')
                        if l2.button("Rückgängig", width="stretch"):
                            problem = A.depot_pruefen(depot["startkapital"], R["buchungen"], weg_id=weg["id"])
                            if problem:
                                st.error(f"Geht nicht: {problem} Mach zuerst die spätere Buchung rückgängig.")
                            else:
                                depot_aendern(lambda d, i=weg["id"]: d.__setitem__("buchungen", [b for b in d["buchungen"] if b["id"] != i]))
                                st.rerun()
                    csv_ = pd.DataFrame([dict(Datum=b["datum"], Art=namen_typ.get(b["typ"], b["typ"]), Ticker=b.get("ticker", ""),
                                              Name=b.get("name", ""), Stueck=round(b["stueck"], 6) if b.get("stueck") else None,
                                              Kurs_EUR=b.get("kurs") or None, Gebuehr_EUR=b.get("gebuehr", 0.0), Betrag_EUR=round(_betrag(b), 2))
                                         for b in bu])
                    st.download_button("Buchungen als Tabelle (CSV)", csv_.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                                       file_name="musterdepot_buchungen.csv", mime="text/csv", icon=":material/download:")
                    md(f'<p class="small muted">Dividenden bisher: {eur(K.get("dividenden", 0.0), vorzeichen=True)} (vor Steuern, als Bargeld gutgeschrieben) · '
                       f'Gebühren: {eur(K["gebuehren"])} · realisierte Gewinne: {eur(K["realisiert"], vorzeichen=True)}</p>')
            with t3:
                z1, z2 = st.columns(2)
                with z1, st.form("einzahlung"):
                    md("<b>Geld ein- oder auszahlen</b>")
                    ea = st.segmented_control("Richtung", ["Einzahlen", "Auszahlen"], required=True, default="Einzahlen")
                    betrag = st.number_input("Betrag (€)", min_value=1.0, value=1000.0, step=100.0)
                    tag = st.date_input("Datum", value=dt.date.today(), min_value=dt.date.fromisoformat(depot["start"]),
                                        max_value=dt.date.today(), format="DD.MM.YYYY")
                    if st.form_submit_button("Buchen", type="primary"):
                        problem = A.depot_pruefen(depot["startkapital"], R["buchungen"], neu=dict(
                            id=str(10**9), datum=tag.isoformat(), typ="einzahlung" if ea != "Auszahlen" else "auszahlung", betrag=float(betrag)))
                        if ea == "Auszahlen" and betrag > K["bar"]:
                            st.error("So viel Bargeld ist nicht im Depot.")
                        elif problem:
                            st.error(problem)
                        else:
                            def _ea(d):
                                d["buchungen"].append(dict(id=neue_id(d), datum=tag.isoformat(), typ="einzahlung" if ea != "Auszahlen" else "auszahlung",
                                                           ticker="", name="Bargeld", betrag=float(betrag), stueck=0.0, kurs=0.0, gebuehr=0.0))
                            depot_aendern(_ea)
                            st.rerun()
                with z2:
                    with st.form("depot_einst"):
                        md("<b>Einstellungen</b>")
                        name = st.text_input("Name des Depots", value=depot.get("name", "Mein Musterdepot"))
                        bm_namen = list(A.DEPOT_BENCHMARKS)
                        bm = st.selectbox("Vergleichen mit", bm_namen, index=bm_namen.index(bm_name) if bm_name in bm_namen else 0)
                        geb = st.number_input("Ordergebühr (€)", min_value=0.0, max_value=50.0, value=float(depot["gebuehr"]), step=0.5)
                        fsa_ = st.number_input("Freistellungsauftrag (€ pro Jahr)", min_value=0.0, max_value=2000.0,
                                               value=float(depot.get("freistellung", 1000.0)), step=100.0,
                                               help="Bis 1.000 € im Jahr bleiben Kapitalerträge steuerfrei, bei Ehepaaren 2.000 €. "
                                                    "Hast du mehrere Banken, teilst du den Betrag auf.")
                        ki_namen = {0.0: "keine", 0.08: "8 % (Bayern, Baden-Württemberg)", 0.09: "9 % (übrige Länder)"}
                        ki_ = st.selectbox("Kirchensteuer", list(ki_namen), format_func=ki_namen.get,
                                           index=list(ki_namen).index(float(depot.get("kirche", 0.0))) if float(depot.get("kirche", 0.0)) in ki_namen else 0)
                        if st.form_submit_button("Speichern"):
                            def _e(d):
                                d["name"], d["benchmark"], d["gebuehr"] = name, A.DEPOT_BENCHMARKS[bm], float(geb)
                                d["freistellung"], d["kirche"] = float(fsa_), float(ki_)
                            depot_aendern(_e)
                            st.rerun()
                    with st.expander("Depot zurücksetzen"):
                        sicher = st.checkbox("Ja, alle Buchungen und Sparpläne löschen")
                        if st.button("Neu anfangen", disabled=not sicher):
                            os.replace(A.DEPOT_DATEI, A.DEPOT_DATEI.replace(".json", f"_alt_{dt.datetime.now():%Y%m%d_%H%M%S}.json"))
                            lade_depot.clear()
                            st.rerun()
                        md('<p class="small muted">Das alte Depot wird als Sicherung im Ordner „berichte“ aufgehoben.</p>')
            with t4:
                steuer_bereich(depot, R)
            md(f'<p class="hinweis">Kurse: Schlusskurse von Yahoo Finance, Fremdwährungen in Euro umgerechnet. Die Steuern rechnet der Reiter '
               f'„Steuern“ durch, vom Bargeld werden sie hier nicht abgezogen. Spielgeld, keine echten Orders. Keine Anlage- oder Steuerberatung.</p>')


with tab_woche:
    kopf("Deine Woche", 'Termine & <span class="gold">Wochenbericht</span>',
         "Wann kommen Quartalszahlen, wann gibt es Dividende? Und was hat sich in der Woche getan? "
         "Alles für deine Merkliste und dein Depot auf einer Seite.")
    werte_w = []
    try:
        dep_w = A.depot_laden()
        if dep_w:
            werte_w = [(p_["ticker"], p_["name"], "Depot") for p_ in lade_depot(json.dumps(dep_w, sort_keys=True))["positionen"]]
    except Exception:
        dep_w = None
    for m_ in merkliste():
        if m_["ticker"] not in [w[0] for w in werte_w]:
            werte_w.append((m_["ticker"], m_.get("name") or m_["ticker"], "Merkliste"))
    mit_kk = st.toggle("Auch die Kaufkandidaten aus der Rangliste zeigen", key="termine_kk")
    if mit_kk and df_s is not None:
        for _, z_ in df_s[df_s.urteil == "KAUFKANDIDAT"].iterrows():
            if z_.ticker not in [w[0] for w in werte_w]:
                werte_w.append((z_.ticker, z_["name"], "Kaufkandidat"))
    st.markdown("### Termine")
    if not werte_w:
        st.info("Setz Werte auf die Merkliste oder kauf etwas im Depot, dann erscheinen hier ihre Termine.")
    else:
        with st.spinner(f"Hole Termine für {len(werte_w)} Werte …"):
            T = lade_termine(tuple(werte_w))
        ETF_ = [w for w in werte_w if w[0].endswith(".DE") and any(x in (w[1] or "") for x in ("ETF", "iShares", "Xtrackers", "Vanguard", "Gold", "UCITS"))]
        if not T:
            st.caption("Yahoo meldet für diese Werte gerade keine Termine in den nächsten vier Monaten.")
        else:
            ART_F = {"zahlen": "mdax", "exdiv": "gold", "zahltag": "good"}
            monat_ = None
            html_ = ""
            WT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
            MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
            for t_ in T:
                d_ = dt.date.fromisoformat(t_["datum"])
                if (d_.year, d_.month) != monat_:
                    monat_ = (d_.year, d_.month)
                    html_ += f'<div class="eyebrow" style="margin:16px 0 6px">{MON[d_.month - 1]} {d_.year}</div>'
                vorbei = t_["tage"] < 0
                wann = "heute" if t_["tage"] == 0 else "morgen" if t_["tage"] == 1 else (f'in {t_["tage"]} Tagen' if t_["tage"] > 0 else f'vor {-t_["tage"]} Tagen')
                f_ = C[ART_F.get(t_["art"], "muted")]
                html_ += (f'<div style="display:grid;grid-template-columns:62px minmax(0,1fr) auto;gap:14px;align-items:center;padding:10px 0;'
                          f'border-bottom:1px solid {C["grid"]};{"opacity:.5" if vorbei else ""}">'
                          f'<div style="text-align:center;border:1px solid {C["line"]};border-radius:10px;padding:4px 0;background:{C["panel"]}">'
                          f'<div class="small muted">{WT[d_.weekday()]}</div><div style="font-size:1.25rem;line-height:1.1">{d_.day}.</div></div>'
                          f'<div><b>{e(t_["name"])}</b> <span class="small muted">· {e(t_["quelle"])}</span><br>'
                          f'<span style="color:{f_}">{e(t_["text"])}</span>' + (' <span class="small muted">(geschätzt)</span>' if t_.get("geschaetzt") else "")
                          + (f'<span class="small muted"> · {e(t_["info"])}</span>' if t_.get("info") else "") + '</div>'
                          f'<div class="small muted" style="text-align:right">{wann}</div></div>')
            md(f'<div class="card" style="padding:6px 22px 12px">{html_}</div>')
        md('<p class="small muted" style="margin-top:6px">Termine von Yahoo Finance. Quartalszahlen-Termine sind teils geschätzt und können sich verschieben. '
           'Bei ETFs meldet Yahoo meist keine Termine.</p>')

    st.write("")
    st.markdown("### Wochenbericht")
    md('<p class="muted" style="margin-top:0">So sähe der Bericht aus, der dir jeden Sonntag geschickt werden könnte. '
       'Das automatische Verschicken ist noch nicht eingeschaltet.</p>')
    with st.spinner("Stelle den Wochenbericht zusammen …"):
        B = lade_wochenbericht(json.dumps(dep_w, sort_keys=True) if dep_w else "", json.dumps(merkliste(), sort_keys=True))
    d_b = B.get("depot")
    if d_b and "fehler" not in d_b:
        md('<div class="kpis">' + "".join(
            f'<div class="kpi"><div class="k">{k}</div><div class="v">{v}</div><div class="u">{u}</div></div>' for k, v, u in [
                ("Depotwert", eur(d_b["wert"], 0), e(d_b.get("name") or "")),
                ("Diese Woche", eur(d_b["aenderung"], 0, vorzeichen=True), pz(d_b["aenderung_pct"])),
                ("Neue 200-Tage-Signale", str(len(B["signale_200"])), "in der Rangliste"),
                ("Ergebnis geändert", str(len(B["wechsel"])), "Titel in der Rangliste")]) + "</div>")
    st.write("")
    w1, w2 = st.columns(2)
    with w1:
        zz_ = "".join(f'<div class="treffer"><b>{e(s_["name"])}</b><br><span class="small" style="color:{C["good"] if s_["richtung"] == "über" else C["bad"]}">'
                      f'{"über" if s_["richtung"] == "über" else "unter"} die 200-Tage-Linie</span> <span class="small muted">· Note {s_["note"]}</span></div>'
                      for s_ in B["signale_200"][:8]) or '<p class="muted">Keine neuen Signale diese Woche.</p>'
        md(f'<div class="card"><div class="eyebrow">Neue Signale an der 200-Tage-Linie</div>{zz_}</div>')
    with w2:
        zz_ = "".join(f'<div class="treffer"><b>{e(w_["name"])}</b><br>{pill(URTEIL[w_["von"]][1], URTEIL[w_["von"]][0])} '
                      f'<span class="muted">→</span> {pill(URTEIL[w_["nach"]][1], URTEIL[w_["nach"]][0])} '
                      f'<span class="small muted">· Note {w_["note_von"]} → {w_["note_nach"]}</span></div>'
                      for w_ in B["wechsel"][:8]) or '<p class="muted">Kein Titel hat sein Ergebnis geändert.</p>'
        md(f'<div class="card"><div class="eyebrow">Ergebnis geändert</div>{zz_}</div>')
    txt_b = A.wochenbericht_text(B)
    with st.expander("Bericht als Text ansehen", icon=":material/article:"):
        st.markdown(txt_b)
    st.download_button("Wochenbericht herunterladen", txt_b.encode("utf-8"), file_name=f"wochenbericht_{B['datum']}.md", mime="text/markdown",
                       icon=":material/download:")


# ---------------------------------------------------------------- Labor
with tab_labor:
    kopf("Strategien im Vergleich", 'Das <span class="gold">Labor</span>',
         "Wähle zwei Strategien und bei jeder den Index, z. B. den ETF-Hamster mit Nasdaq 100 statt MDAX. So siehst du, wie sich 1.000 € seit 2004 entwickelt hätten. "
         "Vergangene Ergebnisse sagen nichts Sicheres über die Zukunft.")
    try:
        with st.spinner("Rechne die Strategien nach …"):
            K = lade_labor()
    except Exception as err:
        K = None
        st.error(f"Die Kursdaten ließen sich gerade nicht laden ({type(err).__name__}). Bitte später noch einmal versuchen.")
    if K is not None and len(K):
        with st.expander("Eigenen Index oder ETF dazunehmen", icon=":material/add_circle:"):
            md('<p class="small muted" style="margin-top:0">Suche nach Name, Ticker, WKN oder ISIN, auch auf Deutsch, z. B. „Wasser ETF“, '
               '„Schwellenländer ETF“ oder „Hang Seng“. Der Wert steht danach bei jeder Strategie in der Index-Auswahl.</p>')
            treffer_l, q_l = suchfeld("suche_labor", "z. B. Cyber Security ETF, Indien ETF, SDAX, A0RPWH")
            if treffer_l:
                for i, t in enumerate(treffer_l[:6]):
                    st.button(f'{t["name"]} · {t["symbol"]} · {t["art"]}', key=f"lab_hinzu_{i}_{t['symbol']}", width="stretch",
                              on_click=_labor_hinzu, args=(f'{kurzname(t["name"])} ({t["symbol"]})', t["symbol"]))
            elif treffer_l is not None:
                st.caption("Nichts gefunden.")
            eig_ = labor_eigene()
            if eig_:
                md('<div class="eyebrow" style="margin:10px 0 4px">Deine Werte im Labor</div>')
                for n_, t_ in list(eig_.items()):
                    c1_, c2_ = st.columns([5, 1], vertical_alignment="center")
                    c1_.markdown(f"{e(n_)}", unsafe_allow_html=True)
                    if c2_.button("Entfernen", key=f"lab_weg_{t_}"):
                        labor_eigene_setzen(n_)
                        st.rerun()
        fehlt = []
        for n_, t_ in labor_eigene().items():
            try:
                reihe = lade_labor_wert(t_)
                K = K.copy() if n_ not in K.columns else K
                K[n_] = reihe.reindex(K.index.union(reihe.index)).ffill().reindex(K.index)
            except Exception:
                fehlt.append(n_)
        if fehlt:
            st.warning("Für " + ", ".join(fehlt) + " gibt es gerade keine Kurse.")
        regeln = list(A.LABOR_REGELN)
        idx_namen = list(A.LABOR_INDIZES) + ["Gold"] + [n_ for n_ in A.LABOR_ETFS if n_ in K.columns] + [n_ for n_ in labor_eigene() if n_ in K.columns]
        for k_ in [k_ for k_ in st.session_state if str(k_).startswith(("lab_A_", "lab_B_"))]:
            if st.session_state[k_] not in idx_namen:
                del st.session_state[k_]
        w1, w2, w3 = st.columns([1.2, 1.2, 1.4])

        def strategie_wahl(sp, seite, regel_std, idx_std):
            regel = sp.selectbox(f"Strategie {seite}", regeln, index=regeln.index(regel_std), key=f"lab_{seite}")
            felder = A.LABOR_REGELN[regel][1]
            spalten = sp.columns(len(felder))
            idx = []
            for i, ((feld, std_), c_) in enumerate(zip(felder, spalten)):
                std_ = idx_std[i] if regel == regel_std and i < len(idx_std) else std_
                idx.append(c_.selectbox(feld if len(felder) > 1 else "Index", idx_namen, index=idx_namen.index(std_),
                                        key=f"lab_{seite}_{regel}_{i}", format_func=lambda x: "Gold (in Euro)" if x == "Gold" else x))
            return regel, tuple(idx)
        a_regel, a_idx = strategie_wahl(w1, "A", "ETF-Hamster 2.0", ("MDAX", "DAX"))
        b_regel, b_idx = strategie_wahl(w2, "B", "Kaufen & halten", ("DAX",))
        zr = w3.segmented_control("Zeitraum", ["Alles", "10 J.", "5 J.", "3 J.", "1 J."], required=True, default="Alles") or "Alles"
        a_name, b_name = A.labor_name(a_regel, a_idx), A.labor_name(b_regel, b_idx)
        info = {a_name: (a_regel, a_idx), b_name: (b_regel, b_idx)}
        info.update({A.labor_name(r_, i_): (r_, i_) for r_, i_ in A.LABOR_STANDARD})
        ab_ = K.index[-1] - pd.DateOffset(years=int(zr.split()[0])) if zr != "Alles" else K.index[0]
        alle = {n: A.labor_kurve(K, r_, i_) for n, (r_, i_) in info.items()}
        alle = {n: k_[k_.index >= ab_].dropna() for n, k_ in alle.items()}
        Kz = pd.DataFrame({n: alle[n] for n in dict.fromkeys([a_name, b_name])}).dropna()
        Kz = Kz / Kz.iloc[0] * 1000
        namen = list(info)
        farben = {a_name: C["gold"], b_name: C["mdax"]}
        if Kz.index[0] > ab_ + pd.Timedelta(days=10):
            md(f'<p class="small muted">Für diese Auswahl gibt es Kurse erst ab {Kz.index[0]:%m/%Y}, darum startet der Vergleich dort.</p>')
        log = st.toggle("Logarithmische Skala", value=zr == "Alles", help="Bei langen Zeiträumen sind gleiche prozentuale Schritte dann gleich hoch.")
        fig = go.Figure()
        for n in dict.fromkeys([a_name, b_name]):
            fig.add_trace(go.Scatter(x=Kz.index, y=Kz[n], name=n, line=dict(color=farben[n], width=2),
                                     hovertemplate=n + ": %{y:,.0f} €<extra></extra>"))
        if log:
            log_achse(fig, Kz[list(dict.fromkeys([a_name, b_name]))].values.ravel())
        st.plotly_chart(linie(chart_stil(fig, 380)), width="stretch", config=CHART_CFG)

        kart = st.columns(2)
        for sp, n in zip(kart, [a_name, b_name]):
            z = A.labor_kennzahlen(Kz[n])
            text, gruppe = A.labor_text(*info[n]), A.LABOR_REGELN[info[n][0]][0]
            werte = [("Rendite p.a.", pz(z["rendite"])), ("Schwankung p.a.", A.fmt(z["vola"], "pct")),
                     ("Größter Verlust", pz(z["maxdd"])), ("Aus 1.000 € wurden", f'{A.fmt(z["endwert"], nk=0)} €')]
            sp.markdown(f'<div class="card"><div class="eyebrow">{e(gruppe)}</div>'
                        f'<h3 style="color:{farben[n]}">{e(n)}</h3><p class="small muted" style="margin:0 0 14px">{e(text)}</p>'
                        f'<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px">'
                        + "".join(f'<div><div class="eyebrow">{k}</div><div style="font-size:1.3rem">{v}</div></div>' for k, v in werte)
                        + '</div></div>', unsafe_allow_html=True)

        st.write("")
        st.markdown("### Rückschläge")
        md('<p class="small muted" style="margin-top:-.4rem">Wie weit lag die Strategie jeweils unter ihrem bisherigen Höchststand? '
           'Das zeigt, wie viel Nerven sie gekostet hätte.</p>')
        fig2 = go.Figure()
        for n in dict.fromkeys([a_name, b_name]):
            dd = (Kz[n] / Kz[n].cummax() - 1) * 100
            fig2.add_trace(go.Scatter(x=dd.index, y=dd, name=n, line=dict(color=farben[n], width=1.4),
                                      hovertemplate=n + ": %{y:.1f} %<extra></extra>"))
        fig2.update_yaxes(ticksuffix=" %")
        fig2 = chart_stil(fig2, 220)
        fig2.update_layout(showlegend=False)
        st.plotly_chart(linie(fig2), width="stretch", config=CHART_CFG)

        st.markdown("### Alle Strategien im gewählten Zeitraum")
        zeilen = ""
        tab = sorted(((n, A.labor_kennzahlen(alle[n])) for n in namen), key=lambda x: -(x[1]["rendite"] or -9))
        for n, z in tab:
            mark = f' style="color:{farben[n]}"' if n in farben else ""
            zeilen += (f'<tr><td{mark}><b>{e(n)}</b><br><span class="small muted">{e(A.LABOR_REGELN[info[n][0]][0])}{" · ab " + f"{alle[n].index[0]:%m/%Y}" if len(alle[n]) and alle[n].index[0] > ab_ + pd.Timedelta(days=10) else ""}</span></td>'
                       f'<td class="r">{pz(z["rendite"])}</td><td class="r">{A.fmt(z["vola"], "pct")}</td>'
                       f'<td class="r">{pz(z["maxdd"])}</td><td class="r">{A.fmt(z["endwert"], nk=0)} €</td></tr>')
        md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Strategie</th><th class="r">Rendite p.a.</th>'
           f'<th class="r">Schwankung</th><th class="r">Größter Verlust</th><th class="r">Aus 1.000 €</th></tr>{zeilen}</table></div>')
        # Sparplan statt Einmalanlage: jeden Monat am ersten Handelstag die Rate in die Strategie
        st.write("")
        st.markdown("### Mit Sparplan statt Einmalbetrag")
        sp1, sp2 = st.columns([1, 3], vertical_alignment="bottom")
        rate = sp1.number_input("Monatliche Rate (€)", min_value=10, max_value=10_000, value=100, step=25, key="labor_rate")
        monatsanfang = Kz.index.to_series().groupby([Kz.index.year, Kz.index.month]).first().values
        zufluss = pd.Series(0.0, index=Kz.index)
        zufluss.loc[monatsanfang] = float(rate)
        eingezahlt = zufluss.cumsum()
        figs = go.Figure()
        werte_sp = {}
        for n in dict.fromkeys([a_name, b_name]):
            anteile = (zufluss / Kz[n]).cumsum()
            werte_sp[n] = anteile * Kz[n]
            figs.add_trace(go.Scatter(x=Kz.index, y=werte_sp[n], name=n, line=dict(color=farben[n], width=2),
                                      hovertemplate=n + ": %{y:,.0f} €<extra></extra>"))
        figs.add_trace(go.Scatter(x=Kz.index, y=eingezahlt, name="Eingezahlt", line=dict(color=C["muted"], width=1.3, dash="dot"),
                                  hovertemplate="Eingezahlt: %{y:,.0f} €<extra></extra>"))
        figs.update_yaxes(ticksuffix=" €")
        st.plotly_chart(linie(chart_stil(figs, 300)), width="stretch", config=CHART_CFG)
        ein = float(eingezahlt.iloc[-1])
        kacheln = [("Eingezahlt", f"{A.fmt(ein, nk=0)} €", C["fg"], f"{len(monatsanfang)} Raten")] + [
            (n, f"{A.fmt(float(werte_sp[n].iloc[-1]), nk=0)} €", farben[n], pz(float(werte_sp[n].iloc[-1]) / ein - 1) + " auf das Eingezahlte")
            for n in werte_sp]
        md('<div class="kpis">' + "".join(f'<div class="kpi"><div class="k">{e(k)}</div><div class="v" style="color:{f}">{v}</div>'
                                          f'<div class="u">{u}</div></div>' for k, v, f, u in kacheln) + "</div>")
        st.write("")
        with st.expander("Blick nach vorn: Sparrechner", icon=":material/calculate:"):
            r1, r2, r3, r4 = st.columns(4)
            v_rate = r1.number_input("Monatlich (€)", min_value=0, value=int(rate), step=25, key="vr_rate")
            v_start = r2.number_input("Startbetrag (€)", min_value=0, value=0, step=500, key="vr_start")
            v_jahre = r3.number_input("Jahre", min_value=1, max_value=60, value=20, key="vr_jahre")
            v_zins = r4.number_input("Rendite p.a. (%)", min_value=-5.0, max_value=15.0, value=7.0, step=0.5, key="vr_zins")

            def endwert(z):
                m = (1 + z / 100) ** (1 / 12) - 1
                w = float(v_start)
                for _ in range(int(v_jahre) * 12):
                    w = w * (1 + m) + v_rate
                return w
            ein_v = v_start + v_rate * 12 * v_jahre
            szen = [("Schlecht", v_zins - 3), ("Wie eingestellt", v_zins), ("Gut", v_zins + 2)]
            md('<div class="kpis" style="grid-template-columns:repeat(4,minmax(0,1fr))">'
               f'<div class="kpi"><div class="k">Eingezahlt</div><div class="v">{A.fmt(ein_v, nk=0)} €</div></div>'
               + "".join(f'<div class="kpi"><div class="k">{t} ({A.fmt(z, nk=1)} %)</div><div class="v" style="color:{C["gold"] if t == "Wie eingestellt" else C["fg"]}">'
                         f'{A.fmt(endwert(z), nk=0)} €</div><div class="u">davon Zinsen {A.fmt(endwert(z) - ein_v, nk=0)} €</div></div>' for t, z in szen)
               + '</div>')
            md('<p class="small muted" style="margin-top:.6rem">Zum Einordnen: Ein breiter Welt-ETF brachte über lange Zeit grob 6 bis 8 % im Jahr, '
               'mit Jahren von −40 % bis +30 % dazwischen. Ohne Steuern und Kosten, keine Garantie.</p>')

        md(f'<p class="hinweis">Daten {K.index[0]:%m/%Y} bis {K.index[-1]:%d.%m.%Y} von Yahoo Finance. '
           'Vereinfacht: keine Kosten, keine Steuern, kein Zins auf Bargeld. DAX, MDAX, SDAX und TecDAX enthalten Dividenden, alle anderen Indizes nicht. '
           'Ausländische Indizes sind in ihrer Währung gerechnet (S&P 500, Nasdaq, Dow in Dollar, Nikkei in Yen), Gold und die Xetra-ETFs in Euro. '
           'Häufiges Handeln wie bei Mad Monday kostet in echt deutlich mehr. Keine Anlageberatung.</p>')



# ---------------------------------------------------------------- Hebelchinese
with tab_hebel:
    kopf("Hebel verstehen", 'Der <span class="gold">Hebelchinese</span>',
         "Was wäre aus 1.000 € geworden, wenn du einen Wert mit Hebel gekauft hättest? Vergleiche mehrere Hebel auf einmal, "
         "mit echten Kursen und realistischen Kosten.")
    werte = list(A.HEBEL_WERTE)
    eigen = st.session_state.get("hebel_eigen")
    if eigen and eigen not in [t for t, _ in A.HEBEL_WERTE.values()]:
        werte = [f'{st.session_state.get("hebel_eigen_name") or eigen} ({eigen})'] + werte
    w1, w2 = st.columns([1.4, 1.6])
    with w1:
        start_i = 0 if eigen and werte[0].endswith(f"({eigen})") else werte.index(
            next((n for n, (t, _) in A.HEBEL_WERTE.items() if t == eigen), "DAX"))
        wahl = st.selectbox("Basiswert", werte, index=start_i,
                            format_func=lambda n: f"{n} · {A.HEBEL_WERTE[n][1]}" if n in A.HEBEL_WERTE else n)
        with st.expander("Anderen Wert suchen"):
            treffer, q = suchfeld("suche_hebel", "Name, WKN, ISIN oder Ticker")
            if treffer:
                for i, t in enumerate(treffer[:6]):
                    st.button(f'{t["name"]} · {t["symbol"]} · {t["art"]}', key=f"heb_{i}_{t['symbol']}", width="stretch",
                              on_click=geh, args=("Hebelchinese",), kwargs=dict(hebel_eigen=t["symbol"], hebel_eigen_name=t["name"], suche_hebel=""))
            elif treffer is not None:
                st.caption("Nichts gefunden.")
    with w2:
        stufen = st.segmented_control("Hebel", A.HEBEL_STUFEN, default=[1, 2, 3, 5], selection_mode="multi",
                                      format_func=lambda h: f"{h}×", key="hebel_stufen") or [1]
        zr = st.segmented_control("Zeitraum", ["1 J.", "3 J.", "5 J.", "10 J.", "20 J.", "Max"], required=True, default="10 J.", key="hebel_zr") or "10 J."
    a1, a2, a3 = st.columns([1.4, 0.8, 0.8])
    art = a1.radio("Produkt", list(A.HEBEL_ARTEN), format_func=lambda k: A.HEBEL_ARTEN[k][0], horizontal=True, key="hebel_art")
    aufschlag = a2.number_input("Zins: EZB + … (%)", min_value=0.0, max_value=10.0, value=2.0, step=0.5,
                                help="Auf den geliehenen Teil fallen Zinsen an: EZB-Einlagensatz des jeweiligen Tages plus dieser Aufschlag "
                                     "(bei Faktor-Zertifikaten meist 1 bis 3 Prozentpunkte).") / 100
    gebuehr = a3.number_input("Produktkosten p.a. (%)", min_value=0.0, max_value=5.0, value=0.5, step=0.25,
                              help="Laufende Gebühr des Emittenten, bei Faktor-Zertifikaten oft 0,3 bis 1 % pro Jahr.") / 100
    md(f'<p class="small muted" style="margin:-.3rem 0 .6rem">{e(A.HEBEL_ARTEN[art][1])}</p>')
    with st.expander("Was ist ein Faktor-Zertifikat, was ist Knock-out oder Kredit?", icon=":material/help:"):
        HE_KARTEN = [["Faktor-Zertifikat", "Hebel jeden Tag gleich", ["Ein Wertpapier einer Bank, das die <b>Tagesbewegung</b> eines Werts mit einem festen Faktor vervielfacht. Beispiel Faktor 3 auf den DAX: Der DAX steigt heute 1 %, das Zertifikat steigt etwa 3 %.", "Der Hebel wird <b>jeden Abend neu eingestellt</b>. Darum ist er immer gleich groß, egal wie weit der Kurs schon gelaufen ist.", "Es gibt keine feste Knock-out-Schwelle. Fällt der Wert an einem Tag sehr stark, greift eine Notbremse (Reset). Ein großer Teil des Geldes kann trotzdem weg sein.", "Haken: Auf und Ab ohne klare Richtung kostet Geld (Volatilitätsverlust). Eher für kurze, klare Trends."]], ["Knock-out-Zertifikat", "auch Turbo genannt, Hebel nur beim Kauf", ["Die Bank streckt den Großteil des Geldes vor. Du bezahlst nur den Abstand zwischen Kurs und <b>Basispreis</b>. Beispiel: DAX bei 24.000, Basispreis 20.000. Du zahlst nur für die 4.000 Punkte Abstand, das ergibt etwa Hebel 6.", "Der Hebel ist <b>nur beim Kauf</b> fest. Steigt der Kurs, wird er kleiner. Fällt der Kurs, wird er größer.", "Berührt der Kurs die <b>Knock-out-Schwelle</b>, ist der Schein sofort weg oder fast nichts mehr wert. Das gilt auch dann, wenn der Kurs danach wieder steigt.", "Kosten: Zinsen auf das vorgestreckte Geld. Die Bank verschiebt dafür jeden Tag den Basispreis ein kleines Stück."]], ["Kredit", "Wertpapierkredit, Hebel nur beim Kauf", ["Du leihst dir Geld bei deiner Bank und kaufst damit zusätzlich Aktien oder ETFs. 1.000 € eigenes Geld plus 1.000 € Kredit ergibt Hebel 2.", "Wie beim Knock-out gilt der Hebel nur beim Kauf. Auf den geliehenen Teil zahlst du laufend Zinsen.", "Fällt der Depotwert zu stark, verlangt die Bank mehr Sicherheit oder verkauft selbst (Nachschuss, „Margin Call“). Du kannst mehr verlieren als dein eigenes Geld."]]]
        HE_VGL = [["", "Faktor-Zertifikat", "Knock-out / Kredit"], ["Hebel", "bleibt jeden Tag gleich", "nur beim Kauf, ändert sich danach"], ["Kurs geht hin und her", "verliert Wert", "kaum Nachteil"], ["Starker Absturz", "Notbremse, hoher Verlust", "Knock-out, Geld weg"], ["Laufende Kosten", "Gebühr und Zinsen im Kurs", "Zinsen auf den geliehenen Teil"]]
        md('<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px">' + "".join(
            f'<div class="card"><h3 style="margin:0">{t}</h3><p class="small muted" style="margin:2px 0 8px">{u}</p>'
            + "".join(f'<p style="margin:0 0 8px;font-size:.92rem">{x}</p>' for x in pkte) + "</div>" for t, u, pkte in HE_KARTEN) + "</div>")
        md('<table class="rank" style="margin-top:12px">' + "".join(
            ("<tr>" + "".join(f"<th>{c}</th>" for c in z) + "</tr>") if i == 0 else
            (f"<tr><td><b>{z[0]}</b></td><td>{z[1]}</td><td>{z[2]}</td></tr>") for i, z in enumerate(HE_VGL)) + "</table>")
        md('<p class="small muted" style="margin-top:10px">Hier im Rechner: <b>Faktor-Zertifikat</b> rechnet den täglich neu eingestellten Hebel. <b>Knock-out / Kredit</b> rechnet beide gleich: Hebel nur beim Kauf, Zinsen auf den geliehenen Teil, und weg ist die Position erst, wenn das eigene Geld aufgebraucht ist. Echte Knock-out-Scheine fallen meist schon früher weg. Hebelprodukte sind sehr riskant. Keine Anlageberatung.</p>')

    ticker = A.HEBEL_WERTE[wahl][0] if wahl in A.HEBEL_WERTE else wahl.rsplit("(", 1)[1].rstrip(")")
    try:
        with st.spinner("Lade Kurse …"):
            c_alle = lade_hebel(ticker)
    except Exception as err:
        c_alle = None
        st.error(f"Für diesen Wert gibt es gerade keine Kurse ({type(err).__name__}).")
    if c_alle is not None and len(c_alle) > 30:
        ab_ = max(zeitraum_schnitt(c_alle.index, zr), c_alle.index[0])
        c = c_alle[c_alle.index >= ab_]
        stufen = sorted(stufen)
        H, KO = A.hebel_tabelle(c, stufen, art, A.finanzierung(c.index, aufschlag), gebuehr)
        log = st.toggle("Logarithmische Skala", value=zr in ("10 J.", "20 J.", "Max"), key="hebel_log",
                        help="Bei langen Zeiträumen und großen Hebeln sonst kaum lesbar.")
        fig = go.Figure()
        for h in stufen:
            y = H[h].where(H[h] > 0) if log else H[h]
            fig.add_trace(go.Scatter(x=H.index, y=y * 10, name=f"{h}×", line=dict(color=HEBEL_FARBEN[h], width=2 if h > 1 else 1.6),
                                     hovertemplate=f"{h}×: " + "%{y:,.0f} €<extra></extra>"))
            if KO[h] is not None:
                vor = H[h][H.index < KO[h]]
                y_ko = float(vor.iloc[-1] * 10) if log and len(vor) else 0.0
                fig.add_trace(go.Scatter(x=[KO[h]], y=[max(y_ko, 1) if log else 0], mode="markers+text", showlegend=False,
                                         marker=dict(symbol="x", size=11, color=HEBEL_FARBEN[h]), text=[f"{h}× weg"],
                                         textposition="top center", textfont=dict(color=HEBEL_FARBEN[h], size=11),
                                         hovertemplate=f"{h}×: Totalverlust<extra></extra>"))
        if log:
            log_achse(fig, (H.where(H > 0) * 10).stack().values)
        else:
            fig.update_yaxes(ticksuffix=" €")
        st.plotly_chart(linie(chart_stil(fig, 400)), width="stretch", config=CHART_CFG)

        # Kennzahlen je Hebel
        zeilen = ""
        for h in stufen:
            z = A.labor_kennzahlen(H[h].where(H[h] > 0).dropna()) if KO[h] is None else None
            if KO[h] is not None:
                zeilen += (f'<tr><td><b style="color:{HEBEL_FARBEN[h]}">{h}×</b></td><td class="r">{pz(-1.0)}</td><td class="r">–</td>'
                           f'<td class="r">{pz(-1.0)}</td><td class="r">0 €</td>'
                           f'<td><span style="color:{C["bad"]}">Totalverlust am {KO[h]:%d.%m.%Y}</span></td></tr>')
            else:
                zeilen += (f'<tr><td><b style="color:{HEBEL_FARBEN[h]}">{h}×</b></td><td class="r">{pz(z["rendite"])}</td>'
                           f'<td class="r">{A.fmt(z["vola"], "pct")}</td><td class="r">{pz(z["maxdd"])}</td>'
                           f'<td class="r"><b>{A.fmt(z["endwert"], nk=0)} €</b></td><td class="small muted">'
                           f'{"Basiswert ohne Hebel" if h == 1 else ""}</td></tr>')
        md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Hebel</th><th class="r">Rendite p.a.</th>'
           f'<th class="r">Schwankung</th><th class="r">Größter Verlust</th><th class="r">Aus 1.000 €</th><th></th></tr>{zeilen}</table></div>')

        st.write("")
        links, rechts = st.columns([1.3, 1])
        with links:
            st.markdown("### Rückschläge")
            md('<p class="small muted" style="margin-top:-.4rem">Wie weit lag die Position unter ihrem bisherigen Höchststand?</p>')
            fig2 = go.Figure()
            for h in stufen:
                dd = (H[h] / H[h].cummax() - 1) * 100
                fig2.add_trace(go.Scatter(x=dd.index, y=dd, name=f"{h}×", line=dict(color=HEBEL_FARBEN[h], width=1.3),
                                          hovertemplate=f"{h}×: " + "%{y:.1f} %<extra></extra>"))
            fig2.update_yaxes(ticksuffix=" %", range=[-101, 2])
            fig2 = chart_stil(fig2, 250)
            fig2.update_layout(showlegend=False)
            st.plotly_chart(linie(fig2), width="stretch", config=CHART_CFG)
        with rechts:
            st.markdown("### Jahr für Jahr")
            ende_j = H.groupby(H.index.year).last()
            vorher_j = ende_j.shift(1)
            vorher_j.iloc[0] = H.iloc[0]
            with np.errstate(divide="ignore", invalid="ignore"):
                jr = (ende_j / vorher_j - 1).where(vorher_j > 0)
            tage_j = H.groupby(H.index.year).size()
            jr = jr[tage_j >= 20].tail(12)     # angebrochenes erstes Jahr mit wenigen Tagen weglassen
            kopf_ = "".join(f'<th class="r" style="color:{HEBEL_FARBEN[h]}">{h}×</th>' for h in stufen)
            zeilen = ""
            for jahr, z in jr.iloc[::-1].iterrows():
                zellen = ""
                for h in stufen:
                    v = z[h]
                    if pd.isna(v):
                        zellen += '<td class="r muted">–</td>'
                    else:
                        a_ = min(abs(v), 1.0) * .35 + .04
                        bg = _rgba(C["good"], round(a_, 2)) if v > 0 else _rgba(C["bad"], round(a_, 2)) if v < 0 else "transparent"
                        zellen += f'<td class="r mono small" style="background:{bg}">{"+" if v > 0 else ""}{v * 100:.0f} %</td>'
                zeilen += f'<tr><td class="mono small">{jahr}</td>{zellen}</tr>'
            md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Jahr</th>{kopf_}</tr>{zeilen}</table></div>')

        # Alle Kaufzeitpunkte durchrechnen: wie oft hätte sich das Halten gelohnt?
        st.write("")
        st.markdown("### Wie oft hätte es sich gelohnt?")
        hd = st.segmented_control("Haltedauer", ["1 Jahr", "3 Jahre", "5 Jahre"], required=True, default="1 Jahr", key="hebel_hd") or "1 Jahr"
        hd_tage = {"1 Jahr": 252, "3 Jahre": 756, "5 Jahre": 1260}[hd]
        with st.spinner("Rechne alle Kaufzeitpunkte durch …"):
            HD = lade_haltedauer(ticker, ab_, tuple(stufen), art, aufschlag, gebuehr, hd_tage)
        if not HD:
            md(f'<p class="small muted">Für {hd} Haltedauer ist der gewählte Zeitraum zu kurz. Nimm einen längeren Zeitraum.</p>')
        else:
            n_ = next(iter(HD.values()))["n"]
            md(f'<p class="small muted" style="margin-top:-.4rem">Gekauft an {A.fmt(n_, nk=0)} verschiedenen Tagen im gewählten Zeitraum '
               f'(jede Woche einmal), jeweils {hd} gehalten. So siehst du, ob ein gutes Ergebnis nur Glück beim Kaufzeitpunkt war.</p>')
            zeilen = ""
            for h in stufen:
                if h not in HD:
                    continue
                v = HD[h]
                zeilen += (f'<tr><td><b style="color:{HEBEL_FARBEN[h]}">{h}×</b></td>'
                           f'<td class="r">{A.fmt(v["verlust_anteil"], "pct", 0)}</td>'
                           f'<td class="r" style="color:{C["bad"] if v["totalverlust_anteil"] > 0 else C["muted"]}">{A.fmt(v["totalverlust_anteil"], "pct", 0)}</td>'
                           f'<td class="r">{pz(v["median"], 0)}</td><td class="r">{pz(v["schlechteste"], 0)}</td><td class="r">{pz(v["beste"], 0)}</td></tr>')
            md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th>Hebel</th><th class="r">Mit Verlust</th>'
               f'<th class="r">Totalverlust</th><th class="r">Typisch</th><th class="r">Schlechtester</th><th class="r">Bester</th></tr>{zeilen}</table></div>'
               '<p class="small muted">„Typisch“ ist der Median: Die Hälfte der Kaufzeitpunkte war besser, die Hälfte schlechter. '
               'Totalverlust heißt: weniger als 0,1 % übrig.</p>')

        # Knock-out-Rechner für einen konkreten Schein
        st.write("")
        with st.expander("Knock-out-Rechner: einen echten Schein durchrechnen", icon=":material/calculate:"):
            md('<p class="small muted" style="margin-top:0">Die Werte findest du beim Broker oder auf der Seite des Emittenten. '
               'Der aktuelle Kurs ist schon eingetragen, du kannst ihn ändern.</p>')
            r1, r2, r3, r4 = st.columns(4)
            ko_long = r1.segmented_control("Richtung", ["Long", "Short"], required=True, default="Long", key="ko_ri") == "Long"
            ko_kurs = r2.number_input("Kurs Basiswert", min_value=0.0, value=float(round(c_alle.iloc[-1], 2)), key=f"ko_kurs_{ticker}")
            ko_basis = r3.number_input("Basispreis", min_value=0.0, value=float(round(c_alle.iloc[-1] * (0.8 if ko_long else 1.2), 2)),
                                       key=f"ko_basis_{ticker}_{ko_long}")
            ko_bv = r4.number_input("Bezugsverhältnis", min_value=0.0001, value=0.1 if c_alle.iloc[-1] < 5000 else 0.01, step=0.01,
                                    format="%.4f", key=f"ko_bv_{ticker}", help="0,1 heißt: 10 Scheine beziehen sich auf 1 Aktie bzw. 1 Indexpunkt.")
            r5, r6, r7 = st.columns(3)
            ko_schw = r5.number_input("Knock-out-Schwelle (0 = Basispreis)", min_value=0.0, value=0.0, key=f"ko_sw_{ticker}",
                                      help="Bei Turbos meist gleich dem Basispreis, bei Mini-Futures etwas darüber (Long) bzw. darunter (Short).")
            ko_preis = r6.number_input("Preis des Scheins (0 = ohne Aufgeld)", min_value=0.0, value=0.0, key=f"ko_pr_{ticker}")
            ko_einsatz = r7.number_input("Einsatz (€)", min_value=10.0, value=1000.0, step=100.0, key="ko_einsatz")
            KR = A.ko_rechner(ko_kurs, ko_basis, ko_bv, ko_schw or None, ko_long, ko_einsatz, ko_preis or None)
            if KR is None:
                st.caption("So kann der Schein nicht existieren: Bei Long muss der Kurs über Basispreis und Schwelle liegen, bei Short darunter.")
            else:
                md('<div class="kpis">' + "".join(
                    f'<div class="kpi"><div class="k">{k}</div><div class="v">{v}</div><div class="u">{u}</div></div>' for k, v, u in [
                        ("Hebel", f'{A.fmt(KR["hebel"], nk=1)}×', "jetzt, ändert sich mit dem Kurs"),
                        ("Abstand zum Knock-out", A.fmt(KR["abstand_ko"], "pct"), f'Schwelle {A.fmt(KR["schwelle"], nk=2)}'),
                        ("Preis je Schein", A.fmt(KR["preis"], nk=3), f'innerer Wert {A.fmt(KR["innerer_wert"], nk=3)}'),
                        ("Stück", A.fmt(KR["stueck"], nk=0), f'für {eur(ko_einsatz, 0)}')]) + "</div>")
                zeilen = ""
                for z in KR["zeilen"]:
                    hl = f' style="background:{C["grid"]}"' if z["bewegung"] == 0 else ""
                    zeilen += (f'<tr{hl}><td class="r">{"+" if z["bewegung"] > 0 else ""}{z["bewegung"]} %</td>'
                               f'<td class="r">{A.fmt(z["kurs"], nk=2)}</td><td class="r"><b>{eur(z["wert"], 0)}</b></td>'
                               f'<td class="r">{eur(z["gewinn"], 0, vorzeichen=True)}</td><td class="r">{pz(z["gewinn_pct"], 0)}</td>'
                               f'<td>{pill("Knock-out", "bad") if z["ko"] else ""}</td></tr>')
                md(f'<div class="card" style="padding:6px 8px;overflow-x:auto"><table class="rank"><tr><th class="r">Basiswert bewegt sich</th>'
                   f'<th class="r">Kurs</th><th class="r">Dein Schein</th><th class="r">Gewinn</th><th class="r"></th><th></th></tr>{zeilen}</table></div>'
                   '<p class="small muted">Vereinfacht: ohne Spread, ohne Finanzierungskosten über die Zeit (der Basispreis steigt bei Long jeden Tag ein wenig), '
                   'Aufgeld bleibt gleich. Wechselkurs nicht berücksichtigt: Liegt der Basiswert in Dollar, schwankt der Schein zusätzlich mit dem Dollar. '
                   'Nach einem Knock-out ist das Geld hier ganz weg, oft gibt es noch einen kleinen Restwert.</p>')

        st.write("")
        st.markdown("### Warum 2× nicht doppelt so viel bringt")
        bsp = []
        for h in (1, 2, 3, 5):
            w_ = 100.0
            for r_ in (0.10, -0.10):
                w_ *= 1 + h * r_
            bsp.append((h, w_))
        karten = "".join(f'<div class="kpi"><div class="k">{h}× Faktor</div><div class="v" style="color:{C["bad"] if w_ < 100 else C["fg"]}">'
                         f'{A.fmt(w_, nk=0)} €</div><div class="u">{"" if h == 1 else f"Verlust {A.fmt(100 - w_, nk=0)} €"}</div></div>'
                         for h, w_ in bsp)
        md(f'<p class="small" style="max-width:820px">Ein Kurs steigt an einem Tag um 10 % und fällt am nächsten um 10 %. Ohne Hebel bleiben von 100 € '
           f'99 € übrig. Mit täglichem Hebel wird jeder Tag einzeln vervielfacht, und der Verlust wächst viel schneller als der Hebel. '
           f'Das nennt man Volatilitätsverlust. Darum verlieren Faktor-Zertifikate in Seitwärtsphasen Geld, auch wenn der Kurs am Ende gleich ist.</p>'
           f'<div class="kpis">{karten}</div>')
        md(f'<p class="hinweis">Vereinfacht: Faktor-Zertifikate werden täglich zum Schlusskurs neu gehebelt. Fällt der Basiswert an einem Tag stark '
           f'(Schwelle 70 % geteilt durch den Hebel), wird wie bei echten Produkten innerhalb des Tages neu eingestellt (Reset). Der Spread beim Kauf fehlt. Knock-out hier erst bei 0 €, echte Knock-out-Scheine fallen meist schon früher weg. '
           f'Zinsen: EZB-Einlagensatz (vereinfacht) plus Aufschlag, auch bei Dollar-Werten. Kurse von Yahoo Finance in der Währung des Werts, Indizes ohne Dividenden (außer DAX und MDAX). Hebelprodukte sind sehr riskant, '
           f'Totalverlust ist möglich. Keine Anlageberatung.</p>')
    elif c_alle is not None:
        st.warning("Zu wenige Kurse für diesen Wert.")


# ---------------------------------------------------------------- Hamster
with tab_hamster:
    with st.spinner("Lade Hamster-Status …"):
        hs = lade_hamster(dt.date.today())
    phase, naechste = hs["phase"], hs["naechste"]
    h, n = A.HAMSTER[phase], A.HAMSTER[naechste]
    kopf("Saisonale Strategie", 'ETF-Hamster <span class="gold">2.0</span>')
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
                                       fill="tozeroy", fillcolor=C["goldfill"], name="Kurs",
                                       hovertemplate="%{y:,.2f} €<extra></extra>"))
            fig.update_yaxes(range=[ab.min() * 0.98, ab.max() * 1.02], title="€")
            st.plotly_chart(linie(chart_stil(fig, 280)), width="stretch", config=CHART_CFG)

    with st.expander("Steuern beim Wechsel (deutscher Broker)", icon=":material/receipt_long:"):
        for x in A.STEUER_HINWEISE:
            st.markdown(f"- {x}")
        st.caption("Keine Steuerberatung.")

# ---------------------------------------------------------------- Info
with tab_info:
    kopf("Anleitung", 'So <span class="gold">funktioniert\'s</span>')
    a, b = st.columns(2)
    a.markdown(f"""<div class="card"><div class="eyebrow">Note 0–100</div><h3>Aus den Kennzahlen</h3>
<p class="small">Aktien: Wachstum 30 %, Bewertung 25 %, Kurstrend 20 %, Profitabilität 15 %, Bilanz 5 %, Analysten 5 %.<br>
Klassische ETFs (z. B. MSCI World, S&P 500): Rendite 35 %, Risiko 30 %, Kurstrend 20 %, Fondsgröße 15 %.<br>
Themen-ETFs (z. B. Schwellenländer, Branchen, Nasdaq): Kurstrend 55 %, Rendite 20 %, Risiko 17 %, Fondsgröße 8 %.</p>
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
    st.write("")
    a, b = st.columns(2)
    a.markdown("""<div class="card"><div class="eyebrow">Spielgeld</div><h3>Musterdepot</h3>
<p class="small">Kaufen und verkaufen zu echten Schlusskursen, auch rückwirkend. Sparpläne laufen automatisch mit, Dividenden werden
als Bargeld gutgeschrieben. Die Rendite wird zeitgewichtet gerechnet, damit Einzahlungen den Vergleich mit einem ETF nicht verfälschen.
Das Depot auf dem PC und das auf dem iPad sind getrennt.</p></div>""", unsafe_allow_html=True)
    b.markdown("""<div class="card"><div class="eyebrow">Risiko verstehen</div><h3>Hebelchinese</h3>
<p class="small">Zeigt, was 1×, 2×, 3×, 5× oder 10× Hebel aus einem Wert gemacht hätten. Faktor-Zertifikate werden täglich neu gehebelt
und verlieren in Seitwärtsphasen Geld. Bei Knock-out oder Kredit gilt der Hebel nur beim Kauf. Zinsen: EZB-Satz plus Aufschlag.</p></div>""",
               unsafe_allow_html=True)
    st.write("")
    a, b = st.columns(2)
    a.markdown("""<div class="card"><div class="eyebrow">Suchen</div><h3>Name, WKN oder ISIN</h3>
<p class="small">Die Suche auf der Analyse-Seite findet Aktien, ETFs, ETCs und Indizes. Deutsche WKN stecken in der ISIN und werden direkt
gefunden; ausländische WKN fragt die App bei OpenFIGI nach. Es gewinnt immer der Handelsplatz Xetra, wenn es ihn gibt.</p></div>""",
               unsafe_allow_html=True)
    b.markdown("""<div class="card"><div class="eyebrow">Merken</div><h3>Merkliste</h3>
<p class="small">In der Analyse mit dem Stern auf die Merkliste setzen. Unter Entdecken siehst du dann jeden Tag Note, Urteil und
200-Tage-Linie deiner gemerkten Werte.</p></div>""", unsafe_allow_html=True)
