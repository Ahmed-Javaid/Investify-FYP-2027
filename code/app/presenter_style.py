"""Visual language of the presenter: palette, stylesheet and small HTML pieces.

The palette comes from the team poster (Poster/FYPPoster-F26-003-Investify.pdf): warm paper,
navy ink from the logo, and the five iteration colours with their pastel washes (blue, green,
amber, red, purple). Teal stays the interactive accent because it is the configured Streamlit
primary colour. Every HTML piece escapes its text; nothing here reads evidence.
"""
from html import escape

import streamlit as st

FONT = '"Source Sans", "Source Sans Pro", "Segoe UI", system-ui, -apple-system, sans-serif'
PAPER = '#F8F5F2'
SURFACE = '#FFFFFF'
INK = '#13202E'
INK_SOFT = '#45525F'
MUTED = '#6B7682'
LINE = '#E6E0D9'
ACCENT = '#267B86'
# Poster iteration colours: (strong, wash).
BLUE, BLUE_WASH = '#3874B4', '#DCEAF6'
GREEN, GREEN_WASH = '#5E8F22', '#E0EFE4'
AMBER, AMBER_WASH = '#F0A010', '#FCF0C8'
RED, RED_WASH = '#D85054', '#F8DCD8'
PURPLE, PURPLE_WASH = '#684CA0', '#E4E0F4'

# Status chips: (wash, text, mark). Text colours keep at least 4.5:1 on their wash.
CHIPS = {
    'Observe': (BLUE_WASH, '#1F4E86', BLUE),
    'Buy': (GREEN_WASH, '#2E5E12', GREEN),
    'Hold': (AMBER_WASH, '#6E4A00', AMBER),
    'Sell': (RED_WASH, '#9B2C31', RED),
    'good': (GREEN_WASH, '#2E5E12', GREEN),
    'bad': (RED_WASH, '#9B2C31', RED),
    'neutral': (PURPLE_WASH, '#4A3485', PURPLE),
    'info': (BLUE_WASH, '#1F4E86', BLUE),
}
CHIP_ICONS = {'good': '&#10003;', 'bad': '&#10005;', 'neutral': '&#9675;'}

CSS = f"""
:root {{
  --inv-paper:{PAPER}; --inv-surface:{SURFACE}; --inv-ink:{INK}; --inv-ink-soft:{INK_SOFT};
  --inv-muted:{MUTED}; --inv-line:{LINE}; --inv-accent:{ACCENT};
  --inv-blue:{BLUE}; --inv-blue-wash:{BLUE_WASH}; --inv-green:{GREEN}; --inv-green-wash:{GREEN_WASH};
  --inv-amber:{AMBER}; --inv-amber-wash:{AMBER_WASH}; --inv-red:{RED}; --inv-red-wash:{RED_WASH};
  --inv-purple:{PURPLE}; --inv-purple-wash:{PURPLE_WASH};
  --inv-radius:14px; --inv-shadow:0 1px 2px rgba(19,32,46,.05), 0 6px 18px rgba(19,32,46,.05);
  --inv-ease:cubic-bezier(.2,.7,.2,1);
}}
.stApp {{ background:var(--inv-paper); color:var(--inv-ink); }}
.stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp input, .stApp textarea {{ font-family:{FONT}; }}
[data-testid="stHeader"] {{ background:transparent; pointer-events:none; }}
[data-testid="stHeader"] * {{ pointer-events:auto; }}
[data-testid="stDecoration"], [data-testid="stToolbar"] {{ visibility:hidden; }}
.block-container {{ max-width:1200px; padding-top:3.2rem; padding-bottom:2.5rem; }}
@media (max-width:640px) {{ .block-container {{ padding-left:1rem; padding-right:1rem; padding-top:3rem; }} }}
h1, h2, h3, h4 {{ color:var(--inv-ink); font-family:{FONT}; letter-spacing:-.015em; }}
h1 {{ font-size:clamp(1.9rem, 3.2vw, 2.55rem) !important; font-weight:750 !important; line-height:1.15 !important; }}
h2 {{ font-size:1.6rem !important; font-weight:720 !important; }}
h3 {{ font-size:1.12rem !important; font-weight:700 !important; }}
.stApp p, .stApp li {{ line-height:1.58; }}
[data-testid="stCaptionContainer"], .stCaption {{ color:var(--inv-muted); }}
hr {{ border-color:var(--inv-line) !important; }}

/* Motion: cards rise in, progress moves smoothly. Off under prefers-reduced-motion. */
@keyframes inv-rise {{ from {{ opacity:0; transform:translateY(10px); }} to {{ opacity:1; transform:none; }} }}
@keyframes inv-fade {{ from {{ opacity:0; }} to {{ opacity:1; }} }}
@keyframes inv-grow {{ from {{ transform:scaleX(0); }} }}
@keyframes inv-pop {{ 0% {{ opacity:0; transform:scale(.6); }} 70% {{ transform:scale(1.08); }} 100% {{ opacity:1; transform:none; }} }}
.inv-rise {{ animation:inv-rise .5s var(--inv-ease) both; }}
[class*="st-key-inv_card"], [data-testid="stVegaLiteChart"] {{ animation:inv-rise .5s var(--inv-ease) both; }}
[data-testid="stAlert"], [data-testid="stMetric"] {{ animation:inv-fade .45s ease-out both; }}

/* Brand header */
.inv-header {{ display:flex; align-items:center; justify-content:space-between; gap:1rem; flex-wrap:wrap;
  padding:.15rem 0 .9rem; border-bottom:1px solid var(--inv-line); margin-bottom:.35rem; animation:inv-fade .6s ease-out both; }}
.brand {{ display:flex; align-items:center; gap:.8rem; }}
.inv-logo {{ display:inline-flex; width:44px; height:44px; border-radius:12px; background:var(--inv-ink);
  align-items:center; justify-content:center; box-shadow:var(--inv-shadow); flex:none; }}
.inv-wordmark {{ font-size:1.45rem; font-weight:850; letter-spacing:.32em; color:var(--inv-ink); line-height:1.1; }}
.inv-tagline {{ font-size:.82rem; color:var(--inv-muted); letter-spacing:.02em; margin-top:.15rem; }}
.inv-header-meta {{ display:flex; gap:.45rem; align-items:center; flex-wrap:wrap; }}

/* Chips */
.inv-chip {{ display:inline-flex; align-items:center; gap:.4rem; padding:.22rem .7rem; border-radius:999px;
  font-size:.8rem; font-weight:700; letter-spacing:.02em; line-height:1.4; white-space:nowrap; vertical-align:middle; }}
.inv-chip .dot {{ width:.5rem; height:.5rem; border-radius:50%; display:inline-block; }}
.inv-chip.lg {{ font-size:.95rem; padding:.35rem .95rem; }}
.inv-chip.milestone {{ background:var(--inv-ink); color:#fff; }}
.inv-chip.quiet {{ background:var(--inv-surface); color:var(--inv-ink-soft); border:1px solid var(--inv-line); }}
.inv-chip.pop {{ animation:inv-pop .45s var(--inv-ease) both; }}

/* Type helpers */
.eyebrow {{ color:var(--inv-blue); font-size:.78rem; font-weight:750; text-transform:uppercase; letter-spacing:.16em; margin:.35rem 0 .1rem; }}
.summary {{ font-size:1.12rem; max-width:760px; color:var(--inv-ink-soft); }}
.inv-lede {{ font-size:1.02rem; color:var(--inv-ink-soft); margin:.1rem 0 .6rem; max-width:860px; }}
.quiet-note {{ padding:.7rem .95rem; border-left:3px solid var(--inv-amber); background:#FFF8E6;
  color:#5C4000; border-radius:8px; font-size:.88rem; margin:.8rem 0; }}
.scope-line {{ color:var(--inv-muted); font-size:.79rem; border-top:1px solid var(--inv-line); padding-top:.75rem; margin-top:1.6rem; }}

/* Cards and tiles */
[class*="st-key-inv_card"] {{ background:var(--inv-surface); border:1px solid var(--inv-line) !important;
  border-radius:var(--inv-radius) !important; box-shadow:var(--inv-shadow); padding:1.05rem 1.15rem !important; }}
.inv-tiles {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:.85rem; margin:.6rem 0 1rem; }}
.inv-tile {{ background:var(--inv-surface); border:1px solid var(--inv-line); border-radius:var(--inv-radius);
  box-shadow:var(--inv-shadow); padding:.95rem 1.05rem; animation:inv-rise .5s var(--inv-ease) both; position:relative; overflow:hidden; }}
.inv-tile::before {{ content:""; position:absolute; inset:0 auto 0 0; width:4px; background:var(--tile, var(--inv-blue)); }}
.inv-tile:nth-child(2) {{ animation-delay:.07s; }} .inv-tile:nth-child(3) {{ animation-delay:.14s; }}
.inv-tile:nth-child(4) {{ animation-delay:.21s; }}
.inv-tile .k {{ font-size:.75rem; text-transform:uppercase; letter-spacing:.12em; color:var(--inv-muted); font-weight:700; }}
.inv-tile .v {{ font-size:1.5rem; font-weight:750; color:var(--inv-ink); margin:.2rem 0 .35rem; line-height:1.2; }}
.inv-tile .t {{ font-size:.88rem; color:var(--inv-ink-soft); line-height:1.45; }}
.inv-flow {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:.6rem; margin:.4rem 0 .8rem; counter-reset:flow; }}
.inv-flow div {{ border-radius:12px; padding:.7rem .8rem; font-size:.88rem; color:var(--inv-ink); animation:inv-rise .5s var(--inv-ease) both; }}
.inv-flow div b {{ display:block; font-size:.74rem; letter-spacing:.12em; text-transform:uppercase; margin-bottom:.15rem; }}
.inv-flow div:nth-child(2) {{ animation-delay:.06s; }} .inv-flow div:nth-child(3) {{ animation-delay:.12s; }}
.inv-flow div:nth-child(4) {{ animation-delay:.18s; }} .inv-flow div:nth-child(5) {{ animation-delay:.24s; }}

/* Case bar */
.inv-case {{ display:flex; align-items:center; gap:.7rem; flex-wrap:nowrap; background:var(--inv-surface);
  border:1px solid var(--inv-line); border-radius:var(--inv-radius); padding:.6rem .85rem; box-shadow:var(--inv-shadow); }}
.inv-ticker {{ background:var(--inv-ink); color:#fff; font-weight:800; letter-spacing:.08em; border-radius:8px; padding:.2rem .55rem; font-size:.9rem; flex:none; }}
.inv-case .meta {{ color:var(--inv-ink-soft); font-size:.92rem; flex:none; }}
.inv-case .meta.what {{ flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }}
.inv-case .inv-chip {{ flex:none; }}
[data-testid="stHeaderActionElements"] {{ display:none; }}
.inv-case .meta b {{ color:var(--inv-ink); }}
.inv-case .sp {{ flex:1 1 auto; }}

/* Confidence gauge */
.inv-gauge {{ margin:.2rem 0 .3rem; }}
.inv-gauge .g-row {{ position:relative; height:1.45rem; font-size:.8rem; color:var(--inv-ink-soft); }}
.inv-gauge .g-row span {{ position:absolute; transform:translateX(-50%); white-space:nowrap; }}
.inv-gauge .g-row.top span {{ font-weight:700; color:var(--inv-ink); bottom:.1rem; }}
.inv-gauge .g-row.bottom span {{ top:.15rem; }}
.inv-gauge .g-row.scale {{ height:1.1rem; font-size:.74rem; color:var(--inv-muted); }}
.inv-gauge .g-row span.start {{ left:0; transform:none; }}
.inv-gauge .g-row span.end {{ right:0; transform:none; }}
.inv-gauge .g-track {{ position:relative; height:16px; border-radius:999px; background:var(--inv-blue-wash); overflow:visible; }}
.inv-gauge .g-band {{ position:absolute; top:-4px; bottom:-4px; border-radius:6px; background:repeating-linear-gradient(135deg, rgba(240,160,16,.30) 0 6px, rgba(240,160,16,.14) 6px 12px);
  border:1px solid rgba(201,133,0,.55); }}
.inv-gauge .g-fill {{ position:absolute; left:0; top:0; bottom:0; border-radius:999px; background:var(--inv-blue);
  transform-origin:left center; animation:inv-grow .9s var(--inv-ease) both; }}
.inv-gauge .g-tick {{ position:absolute; top:-7px; bottom:-7px; width:2px; margin-left:-1px; border-radius:2px; }}
.inv-gauge .g-tick.chance {{ background:var(--inv-muted); top:-3px; bottom:-3px; width:1px; }}
.inv-gauge .g-tick.tau {{ background:var(--inv-ink); width:3px; margin-left:-1.5px; animation:inv-fade .6s .35s both; }}
.inv-gauge .g-verdict {{ margin:.55rem 0 0; font-size:.93rem; color:var(--inv-ink); }}
.inv-gauge .g-verdict b {{ font-weight:750; }}
.inv-gauge .g-note {{ margin:.25rem 0 0; font-size:.82rem; color:#7A2E1F; }}

/* Chart legend */
.inv-legend {{ display:flex; flex-wrap:wrap; gap:.35rem 1.1rem; font-size:.82rem; color:var(--inv-ink-soft); margin:.15rem 0 .35rem; }}
.inv-legend span {{ display:inline-flex; align-items:center; gap:.4rem; }}
.inv-legend i {{ display:inline-block; width:14px; height:10px; border-radius:3px; }}
.inv-legend i.line {{ height:3px; border-radius:2px; }}
.inv-chart-title {{ font-weight:700; color:var(--inv-ink); font-size:1rem; margin:.1rem 0 .1rem; }}
.inv-chart-sub {{ color:var(--inv-muted); font-size:.85rem; margin-bottom:.2rem; }}

/* Decision helper */
.inv-helper-head {{ display:flex; align-items:baseline; gap:.6rem; flex-wrap:wrap; margin:.2rem 0 .1rem; }}
.inv-helper-head b {{ font-size:1.12rem; color:var(--inv-ink); }}
.inv-helper-head span {{ color:var(--inv-muted); font-size:.88rem; }}
.inv-answer {{ background:linear-gradient(180deg, #FBFDFF, #F4F8FC); border:1px solid #D5E3F1; border-radius:14px;
  padding:.85rem 1rem .75rem; margin:.4rem 0 .5rem; animation:inv-rise .45s var(--inv-ease) both; }}
.inv-answer .q {{ display:inline-block; background:var(--inv-ink); color:#fff; border-radius:12px 12px 12px 4px;
  padding:.3rem .75rem; font-weight:650; font-size:.9rem; margin-bottom:.55rem; }}
.inv-answer p {{ margin:.35rem 0; color:var(--inv-ink); font-size:.95rem; }}
.inv-answer ol {{ margin:.3rem 0 .4rem 1.1rem; padding:0; }}
.inv-answer li {{ margin:.15rem 0; font-size:.93rem; }}
.inv-answer .num {{ font-variant-numeric:tabular-nums; font-weight:650; }}

/* Native widgets */
[data-testid="stMetric"] {{ padding:.2rem 0 .35rem; }}
[data-testid="stMetricLabel"] p {{ font-size:.76rem !important; text-transform:uppercase; letter-spacing:.12em; color:var(--inv-muted) !important; font-weight:700 !important; }}
[data-testid="stMetricValue"] {{ font-size:1.6rem; font-weight:750; color:var(--inv-ink); }}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{ white-space:normal !important; overflow-wrap:anywhere; overflow:visible !important; text-overflow:clip !important; line-height:1.25; }}
.stButton button, .stFormSubmitButton button {{ min-height:2.7rem; height:auto; white-space:normal; border-radius:10px; font-weight:650;
  transition:transform .15s ease, box-shadow .2s ease, background-color .2s ease; }}
.stButton button:hover {{ transform:translateY(-1px); box-shadow:0 4px 12px rgba(19,32,46,.10); }}
[data-testid="stExpander"] details {{ border-radius:12px !important; border-color:var(--inv-line) !important; background:var(--inv-surface); }}
[data-testid="stExpander"] summary p {{ font-weight:650; }}
.stCode pre {{ white-space:pre-wrap; overflow-wrap:anywhere; }}
[data-testid="stAlert"] {{ border-radius:12px; }}

/* Workspace navigation */
.st-key-ui_page [data-testid="stButtonGroup"] > div {{ gap:.35rem; }}
.st-key-ui_page button[data-variant="segmented_control"] {{ min-height:2.6rem; height:auto; white-space:normal; border-radius:10px !important;
  font-weight:650; transition:background-color .25s ease, color .25s ease, box-shadow .25s ease; }}
.st-key-ui_page button[data-selected="true"] {{ background:var(--inv-ink) !important; color:#fff !important; border-color:var(--inv-ink) !important;
  box-shadow:0 4px 14px rgba(19,32,46,.18); }}
.st-key-ui_page button[data-selected="true"] p {{ color:#fff !important; }}

/* Walkthrough stepper: the step radio drawn as numbered stages with a progress line. */
.st-key-ui_step {{ width:100% !important; }}
.st-key-ui_step [data-testid="stRadioGroup"] {{ display:flex; flex-wrap:nowrap; gap:0; width:100%; position:relative;
  counter-reset:step; padding-bottom:.7rem; }}
.st-key-ui_step [data-testid="stRadioGroup"]::before, .st-key-ui_step [data-testid="stRadioGroup"]::after {{ content:""; position:absolute;
  left:0; bottom:0; height:4px; border-radius:4px; }}
.st-key-ui_step [data-testid="stRadioGroup"]::before {{ right:0; background:#E9E3DC; }}
.st-key-ui_step [data-testid="stRadioGroup"]::after {{ width:var(--inv-progress, 20%); background:linear-gradient(90deg, var(--inv-accent), var(--inv-blue));
  transition:width .5s var(--inv-ease); }}
.st-key-ui_step [data-testid="stRadioGroup"]:has(> label:nth-of-type(1)[data-selected="true"]) {{ --inv-progress:20%; }}
.st-key-ui_step [data-testid="stRadioGroup"]:has(> label:nth-of-type(2)[data-selected="true"]) {{ --inv-progress:40%; }}
.st-key-ui_step [data-testid="stRadioGroup"]:has(> label:nth-of-type(3)[data-selected="true"]) {{ --inv-progress:60%; }}
.st-key-ui_step [data-testid="stRadioGroup"]:has(> label:nth-of-type(4)[data-selected="true"]) {{ --inv-progress:80%; }}
.st-key-ui_step [data-testid="stRadioGroup"]:has(> label:nth-of-type(5)[data-selected="true"]) {{ --inv-progress:100%; }}
.st-key-ui_step [data-testid="stRadioOption"] {{ flex:1 1 0; margin:0; padding:.55rem .5rem .55rem .4rem; border-radius:12px;
  counter-increment:step; display:flex; align-items:center; gap:.55rem; cursor:pointer; transition:background-color .3s ease; min-width:0; }}
.st-key-ui_step [data-testid="stRadioOption"]:hover {{ background:rgba(56,116,180,.07); }}
.st-key-ui_step [data-testid="stRadioOption"] > div > div > div:first-child {{ display:none; }}
.st-key-ui_step [data-testid="stRadioOption"]::before {{ content:counter(step); flex:none; width:1.85rem; height:1.85rem; border-radius:50%;
  display:inline-flex; align-items:center; justify-content:center; font-weight:750; font-size:.9rem;
  background:#ECE6DF; color:var(--inv-ink-soft); transition:background-color .35s ease, color .35s ease, box-shadow .35s ease; }}
.st-key-ui_step [data-testid="stRadioOption"]:has(~ [data-selected="true"])::before {{ content:"\\2713"; background:var(--inv-accent); color:#fff; }}
.st-key-ui_step [data-testid="stRadioOption"][data-selected="true"]::before {{ background:var(--inv-ink); color:#fff; box-shadow:0 0 0 5px rgba(56,116,180,.18); }}
.st-key-ui_step [data-testid="stRadioOption"] p {{ font-weight:650; color:var(--inv-ink-soft); font-size:.95rem; line-height:1.25; }}
.st-key-ui_step [data-testid="stRadioOption"][data-selected="true"] p {{ color:var(--inv-ink); font-weight:750; }}
@media (max-width:760px) {{ .st-key-ui_step [data-testid="stRadioOption"] p {{ display:none; }}
  .st-key-ui_step [data-testid="stRadioOption"][data-selected="true"] {{ flex:3 1 auto; }}
  .st-key-ui_step [data-testid="stRadioOption"][data-selected="true"] p {{ display:block; white-space:nowrap; }}
  [data-testid="stMetricValue"] {{ font-size:1.3rem; }} }}

/* Sub-navigation radios drawn as pill tabs */
.st-key-ui_family [data-testid="stRadioGroup"], .st-key-ui_study [data-testid="stRadioGroup"], .st-key-ui_finding [data-testid="stRadioGroup"] {{
  background:#EFEAE4; border-radius:12px; padding:.25rem; gap:.25rem; display:inline-flex; flex-wrap:wrap; }}
.st-key-ui_family [data-testid="stRadioOption"], .st-key-ui_study [data-testid="stRadioOption"], .st-key-ui_finding [data-testid="stRadioOption"] {{
  margin:0; padding:.38rem .9rem; border-radius:9px; transition:background-color .25s ease, box-shadow .25s ease; }}
.st-key-ui_family [data-testid="stRadioOption"] > div > div > div:first-child, .st-key-ui_study [data-testid="stRadioOption"] > div > div > div:first-child,
.st-key-ui_finding [data-testid="stRadioOption"] > div > div > div:first-child {{ display:none; }}
.st-key-ui_family [data-selected="true"], .st-key-ui_study [data-selected="true"], .st-key-ui_finding [data-selected="true"] {{
  background:var(--inv-surface); box-shadow:0 1px 3px rgba(19,32,46,.12); }}
.st-key-ui_family [data-testid="stRadioOption"] p, .st-key-ui_study [data-testid="stRadioOption"] p, .st-key-ui_finding [data-testid="stRadioOption"] p {{ font-weight:650; }}

/* Helper questions drawn as suggestion chips */
.st-key-ui_helper button {{ border-radius:999px !important; border:1px solid #CFDDEB !important; background:#F6FAFE !important;
  color:#1F4E86 !important; font-weight:650; transition:background-color .2s ease, transform .15s ease; }}
.st-key-ui_helper button:hover {{ transform:translateY(-1px); background:#EAF2FB !important; }}
.st-key-ui_helper button[aria-checked="true"], .st-key-ui_helper button[data-selected="true"] {{ background:var(--inv-ink) !important; color:#fff !important; border-color:var(--inv-ink) !important; }}
.st-key-ui_helper button[data-selected="true"] p {{ color:#fff !important; }}

@media (prefers-reduced-motion: reduce) {{
  .stApp *, .stApp *::before, .stApp *::after {{ animation:none !important; transition:none !important; scroll-behavior:auto !important; }}
}}
"""

LOGO = ('<svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">'
        '<rect x="4" y="10" width="4" height="10" rx="1" fill="#11998E"/><line x1="6" y1="7" x2="6" y2="23" stroke="#11998E" stroke-width="1.5"/>'
        '<rect x="12" y="12" width="4" height="7" rx="1" fill="#D9544D"/><line x1="14" y1="9" x2="14" y2="22" stroke="#D9544D" stroke-width="1.5"/>'
        '<rect x="20" y="6" width="4" height="11" rx="1" fill="#11998E"/><line x1="22" y1="3" x2="22" y2="20" stroke="#11998E" stroke-width="1.5"/>'
        '<path d="M3 25 L11 18 L16 21 L25 12" fill="none" stroke="#F0A010" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def inject():
    """Add the stylesheet once per run; it takes no layout space."""
    st.html('<style>' + CSS + '</style>')


def header_html():
    return ('<div class="inv-header"><div class="brand"><span class="inv-logo">' + LOGO + '</span><div>'
            '<div class="inv-wordmark">INVESTIFY</div>'
            '<div class="inv-tagline">Evidence-checked stock research &middot; F26-003 &middot; FAST NUCES Islamabad</div></div></div>'
            '<div class="inv-header-meta"><span class="inv-chip milestone">FYP-1 Final</span>'
            '<span class="inv-chip quiet">Iteration 2</span><span class="inv-chip quiet">Educational &middot; no advice</span></div></div>')


def chip(label, kind=None, *, large=False, pop=False):
    """A status chip. kind defaults to the label (Observe, Buy, Hold, Sell)."""
    wash, text, mark = CHIPS.get(kind or label, CHIPS['info'])
    icon = CHIP_ICONS.get(kind or '', '')
    lead = (f'<span aria-hidden="true">{icon}</span>' if icon else
            f'<span class="dot" style="background:{mark}"></span>')
    classes = 'inv-chip' + (' lg' if large else '') + (' pop' if pop else '')
    return f'<span class="{classes}" style="background:{wash};color:{text}">{lead}{escape(label)}</span>'


def eyebrow(text):
    return f'<div class="eyebrow">{escape(text)}</div>'


def tiles(items):
    """Summary tiles: (key, value, text, colour, chip_html_or_empty)."""
    cells = []
    for key, value, text, colour, badge in items:
        cells.append(f'<div class="inv-tile" style="--tile:{colour}"><div class="k">{escape(key)}</div>'
                     f'<div class="v">{escape(value)}</div><div class="t">{escape(text)}</div>'
                     + (f'<div style="margin-top:.5rem">{badge}</div>' if badge else '') + '</div>')
    return '<div class="inv-tiles">' + ''.join(cells) + '</div>'


def flow(items):
    """Numbered stages on poster washes: (title, text, wash, strong)."""
    return '<div class="inv-flow">' + ''.join(
        f'<div style="background:{wash}"><b style="color:{strong}">{escape(title)}</b>{escape(text)}</div>'
        for title, text, wash, strong in items) + '</div>'


def case_bar(ticker, day, horizon, source, action):
    return (f'<div class="inv-case"><span class="inv-ticker">{escape(ticker)}</span>'
            f'<span class="meta what" title="{escape(source)}"><b>{escape(day)}</b> &middot; {horizon}-session horizon &middot; {escape(source)}</span>'
            f'<span class="sp"></span><span class="meta">Policy</span>{chip(action, pop=True)}</div>')


def legend(items):
    """Chart legend: (label, colour, kind) with kind 'box', 'line' or 'wash'."""
    parts = []
    for label, colour, kind in items:
        style = f'background:{colour}' + (';border:1px solid rgba(19,32,46,.18)' if kind == 'wash' else '')
        parts.append(f'<span><i class="{"line" if kind == "line" else ""}" style="{style}"></i>{escape(label)}</span>')
    return '<div class="inv-legend">' + ''.join(parts) + '</div>'


def chart_heading(title, subtitle=''):
    return (f'<div class="inv-chart-title">{escape(title)}</div>'
            + (f'<div class="inv-chart-sub">{escape(subtitle)}</div>' if subtitle else ''))


def _pos(value):
    return f'{min(max(value, 0.0), 1.0) * 100:.2f}%'


def _label_pos(value):
    # Keep centred labels inside the track at its ends.
    return f'{min(max(value, 0.09), 0.91) * 100:.2f}%'


def gauge(confidence, *, band, threshold=None, allowance=None, chance=1 / 3, eligible=True, action='Observe', decision=''):
    """Calibrated confidence against the confidence the profile policy requires.

    band is (lowest, highest) requirement across profiles; threshold is the active profile's
    requirement, or None when no profile is applied.
    """
    low, high = band
    marks = [f'<div class="g-band" style="left:{_pos(low)};width:{(high - low) * 100:.2f}%"></div>',
             f'<div class="g-fill" style="width:{_pos(confidence)}"></div>',
             f'<div class="g-tick chance" style="left:{_pos(chance)}"></div>']
    if threshold is not None:
        marks.append(f'<div class="g-tick tau" style="left:{_pos(threshold)}"></div>')
        need = f'Profile needs {threshold:.1%} (R = {allowance:.3f})'
        bottom = f'<span style="left:{_label_pos(threshold)}">{escape(need)}</span>'
    else:
        bottom = (f'<span style="left:{_label_pos((low + high) / 2)}">Profiles need {low:.0%} to {high:.0%}</span>')
    top = f'<span style="left:{_label_pos(confidence)}">Model {confidence:.1%}</span>'
    scale = (f'<span class="start">0%</span><span style="left:{_pos(chance)}">chance {chance:.0%}</span>'
             '<span class="end">100%</span>')
    if not eligible:
        verdict = ('<p class="g-verdict"><b>Observe</b>: this archived calibration is a diagnosed failure, '
                   'so no confidence level unlocks a direction.</p>')
    elif decision == 'Hold':
        verdict = f'<p class="g-verdict"><b>{escape(action)}</b>: the model class is Hold, which has no direction.</p>'
    elif threshold is None:
        verdict = (f'<p class="g-verdict"><b>Observe</b>: no profile is applied. Even the most tolerant profile needs '
                   f'{low:.1%}; the model gives {confidence:.1%}.</p>')
    elif action == 'Observe':
        gap = '' if allowance == 0 else f', {max(threshold - confidence, 0) * 100:.1f} points short'
        rule = ' At R = 0 the policy never shows a direction.' if allowance == 0 else ''
        verdict = (f'<p class="g-verdict"><b>Observe</b>: {confidence:.1%} is below the {threshold:.1%} this profile needs'
                   f'{gap}.{rule}</p>')
    else:
        verdict = (f'<p class="g-verdict"><b>{escape(action)}</b>: {confidence:.1%} reaches the {threshold:.1%} '
                   f'this profile needs. A research label, not advice.</p>')
    label = f'Calibrated confidence {confidence:.1%}; ' + (
        f'this profile needs {threshold:.1%}' if threshold is not None else f'profiles need {low:.0%} to {high:.0%}')
    return (f'<div class="inv-gauge" role="img" aria-label="{escape(label)}"><div class="g-row top">{top}</div>'
            f'<div class="g-track">{"".join(marks)}</div><div class="g-row bottom">{bottom}</div>'
            f'<div class="g-row scale">{scale}</div>{verdict}</div>')


def answer(question, paragraphs, items=()):
    body = ''.join(f'<p>{escape(p)}</p>' for p in paragraphs[:1])
    if items:
        body += '<ol>' + ''.join(f'<li>{escape(i)}</li>' for i in items) + '</ol>'
    body += ''.join(f'<p>{escape(p)}</p>' for p in paragraphs[1:])
    return f'<div class="inv-answer"><div class="q">{escape(question)}</div>{body}</div>'
