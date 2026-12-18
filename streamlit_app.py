"""GridPin live demo for Streamlit Community Cloud: geocode an address, a point clicked on the map, or a list.

The screens are those of gridpin.dev/geocode-spreadsheet and of GridPin Desktop: one panel on the left, one line for an
address or a point with the answer on a card over the map, a table that comes back with the answers. The app downloads a
country sheet once (checked against the signed GridPin release) and geocodes from it on the server running the app;
queries are not sent to any geocoding service. Run locally:

    pip install -r requirements.txt
    streamlit run streamlit_app.py

The logic lives in demo_core.py; this file draws the page.
"""

from __future__ import annotations

import base64
import json
from html import escape
from pathlib import Path
from typing import List, Optional, Sequence

from demo_core import (
    ADDED, DEFAULT_COUNTRY, EXAMPLES, LISTS, MAX_ROWS, MOST, POINTS, VERDICT_WORDS, CsvError, DemoSession, address_line,
    annotate, card, from_params, list_rows, look_up, parse_point, pasted_table, queries, read_csv, run_list, summary,
    to_params, verdict,
)
from gridpin_mcp import sheets, tools

SITE = "https://gridpin.dev/from/streamlit-demo"
# The colours of gridpin.dev (:root of code/site/index.html, light and dark); a test compares them with the site.
PALETTE = {
    "light": {"bg": "#faf9f7", "raised": "#ffffff", "text": "#1e242b", "muted": "#5c6670", "line": "#e4e0d9",
              "accent": "#b04a0d", "good": "#2e7d4f"},
    "dark": {"bg": "#0e1216", "raised": "#151a20", "text": "#e7e3dc", "muted": "#98a1ab", "line": "#262d35",
             "accent": "#d97a3d", "good": "#5abd88"},
}
VERDICT_COLOUR = {"found": "good", "check": "accent", "none": "muted"}

OSM_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
# CARTO draws raster tiles up to zoom 18 (zoom 19 answers 403), OpenStreetMap up to 19; past that the map enlarges
# the deepest tile instead of asking for one that does not exist. {r} is "@2x" on a sharp screen.
CARTO_TILES = "https://basemaps.cartocdn.com/rastertiles/{style}/{{z}}/{{x}}/{{y}}{{r}}.png?key={key}"
CARTO_NATIVE_ZOOM, OSM_NATIVE_ZOOM, MAX_ZOOM = 18, 19, 20
CARTO_ATTR = OSM_ATTR + ', &copy; <a href="https://carto.com/attributions">CARTO</a>'
TABLES_KEPT = 5
HERE = Path(__file__).parent

# The mark of the site's header (code/site/index.html, .brand). st.html cleans the markup with DOMPurify's HTML-only
# profile, which drops <svg>; an <img> with a data: address passes, so the drawing goes in as one.
MARK_SVG = (
    '<svg viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">'
    '<line x1="32" y1="6" x2="32" y2="58" stroke="#d97a3d" stroke-width="5" stroke-linecap="round"/>'
    '<line x1="6" y1="32" x2="58" y2="32" stroke="#d97a3d" stroke-width="5" stroke-linecap="round"/>'
    '<circle cx="32" cy="32" r="11" fill="#ff9d5c"/><circle cx="32" cy="32" r="4.5" fill="#fff1e4"/></svg>'
)
MARK = ('<img class="gp-mark" alt="" width="22" height="22" src="data:image/svg+xml;base64,'
        + base64.b64encode(MARK_SVG.encode()).decode() + '">')
TOP = (
    f"<a class='gp-brand' href='{SITE}' target='_blank' rel='noopener' aria-label='GridPin home'>{MARK}"
    "<span>Grid<span class='gp-pin'>Pin</span></span></a><span class='gp-tag'>live demo</span>"
)
LINKS = (
    f"<nav class='gp-nav'><a href='{SITE}/docs' target='_blank' rel='noopener'>Docs</a>"
    f"<a class='gp-wide' href='{SITE}/guides' target='_blank' rel='noopener'>Guides</a>"
    "<a href='https://github.com/gridpin/gridpin' target='_blank' rel='noopener' aria-label='Star on GitHub'>"
    "<span aria-hidden='true'>★</span> Star<span class='gp-wide'> on GitHub</span></a></nav>"
)

# Two surfaces of the page the palette of the site does not name: the panel on the left and the head of a table.
SURFACES = {"light": {"side": "#f2f0ec", "inset": "#f2f0ec"}, "dark": {"side": "#0b0f13", "inset": "#10151a"}}

# The look of the page (integrations/desktop/ui/style.css) on the elements of Streamlit. The top padding clears the 60 px
# toolbar Streamlit Cloud draws over the page (opaque there, transparent when run locally).
CSS = """<style>
:root{--gp-bg:%(bg)s;--gp-raised:%(raised)s;--gp-text:%(text)s;--gp-muted:%(muted)s;--gp-line:%(line)s;--gp-accent:%(accent)s;--gp-good:%(good)s;
 --gp-side:%(side)s;--gp-inset:%(inset)s;--gp-cta:#b04a0d;--gp-soft:rgba(217,122,61,.12)}
.block-container{padding:4.25rem 20px 20px;max-width:none}
[data-testid=stMainBlockContainer]>div>[data-testid=stVerticalBlock]{gap:.6rem}
/* the panel on the left */
[data-testid=stSidebar]{background:var(--gp-side);border-right:1px solid var(--gp-line)}
@media(min-width:761px){[data-testid=stSidebar]{width:248px!important;min-width:248px!important}}
[data-testid=stSidebarHeader]{height:44px;min-height:0;padding:8px 12px 0;margin:0}
[data-testid=stSidebarUserContent]{padding:0 20px 12px;height:calc(100vh - 52px)}
[data-testid=stSidebarUserContent]>div,[data-testid=stSidebarUserContent]>div>[data-testid=stVerticalBlock]{height:100%%}
[data-testid=stSidebar] .stButton button{padding:0 8px;height:38px;min-height:38px}[data-testid=stSidebar] .stButton button p{white-space:nowrap}
[data-testid=stLayoutWrapper]:has(>.st-key-foot){margin-top:auto}
[data-testid=stSidebarUserContent] [data-testid=stVerticalBlock]{gap:8px}
.gp-head{display:flex;align-items:center;gap:8px;padding:0 0 8px}
.gp-brand{display:flex;align-items:center;gap:8px;font-weight:700;font-size:16px;color:var(--gp-text)!important;text-decoration:none!important}
.gp-brand .gp-mark{width:20px;height:20px;flex:none}
.gp-pin{color:var(--gp-accent)}
.gp-tag{white-space:nowrap;font-size:12px;color:var(--gp-muted);border:1px solid var(--gp-line);border-radius:999px;padding:0 8px}
.gp-sec{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--gp-muted);padding:8px 8px 0}
.gp-empty{font-size:14px;color:var(--gp-muted);padding:0 8px}
.gp-bottom{border-top:1px solid var(--gp-line);padding:10px 8px 0}
.gp-bottom a{color:var(--gp-text)!important;text-decoration:none!important;font-size:14px;font-weight:600;display:block}
.gp-bottom small{display:block;color:var(--gp-muted);font-weight:400;font-size:12px}
/* buttons, as on the page */
.stButton button,.stDownloadButton button{height:40px;min-height:40px;border-radius:8px;padding:0 18px}
.stButton button p,.stDownloadButton button p{font-size:14px;font-weight:600}
button[kind=primary]{background:var(--gp-cta)!important;border-color:var(--gp-cta)!important;color:#fff!important}
button[kind=primary]:hover{background:#8a3a0a!important}
button[kind=tertiary] p{color:var(--gp-accent);text-decoration:underline;font-weight:400!important}
.st-key-nav_look_on button{border-color:var(--gp-accent);background:var(--gp-soft)}
[class*=st-key-nav_table] button{background:none;border-color:transparent;justify-content:flex-start;padding:0 8px;height:auto}
[class*=st-key-nav_table_on] button{background:var(--gp-raised)}
[class*=st-key-nav_table] button>div{justify-content:flex-start;text-align:left;overflow:hidden}
/* the words */
.gp-nav{display:flex;justify-content:flex-end;gap:22px;font-size:14px;margin-top:-6px}
.gp-nav a{white-space:nowrap;color:var(--gp-muted)!important;text-decoration:none!important}
.gp-nav a:hover{color:var(--gp-text)!important}
.gp-q{font-size:26px;line-height:1.2;font-weight:700;margin:0 0 6px}.gp-sub{color:var(--gp-muted);font-size:16px;margin:0}
.gp-note{font-size:14px;color:var(--gp-muted)}
[data-testid=stMain] [data-testid=stHorizontalBlock] .stButton button{padding:0 12px}[data-testid=stMain] .stButton button p{overflow:visible;text-overflow:clip;white-space:nowrap}
.gp-c{text-align:center}.gp-first{padding-top:60px}.gp-under{margin-top:8px}
.st-key-words{margin-top:8px}
.gp-phone .gp-nav{margin:0 0 0 auto;gap:14px}
.gp-promises{display:flex;gap:8px 28px;flex-wrap:wrap;justify-content:center;font-size:14px;color:var(--gp-muted);margin-top:10px}
.gp-promises span::before{content:"✓ ";color:var(--gp-good);font-weight:700}
[data-testid=InputInstructions]{display:none}
[data-testid=stTextInputRootElement],[data-testid=stSelectbox] [data-baseweb=select]>div{height:40px;min-height:40px}
/* the drop field */
[data-testid=stFileUploaderDropzone]{border:2px dashed var(--gp-line);border-radius:14px;background:var(--gp-raised);padding:34px 24px;
 flex-direction:column!important;align-items:center!important;gap:12px;min-height:200px;justify-content:center}
[data-testid=stFileUploaderDropzone]::before{content:"⤓";font-size:40px;line-height:1}
[data-testid=stFileUploaderDropzone]::after{content:"CSV, up to 1,000 rows, 5 MB";color:var(--gp-muted);font-size:14px}
[data-testid=stFileUploaderDropzoneInstructions]{display:none}
[data-testid=stFileUploaderDropzone] button{background:var(--gp-cta)!important;border-color:var(--gp-cta)!important;color:#fff!important;height:40px;padding:0 18px}
[data-testid=stFileUploaderDropzone] button *{display:none}[data-testid=stFileUploaderDropzone] button::after{content:"Choose a file…";font-size:14px;font-weight:600}
[data-testid=stFileUploaderDropzone]::after{order:3}
.gp-note a{color:var(--gp-accent)!important}
/* the result */
.gp-tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:8px 0 6px}
.gp-tile{background:var(--gp-raised);border:1px solid var(--gp-line);border-radius:10px;padding:14px 18px}
.gp-tile b{display:block;font-size:34px;line-height:1.1}.gp-tile span{font-size:14px;color:var(--gp-muted)}
.gp-tile.found b{color:var(--gp-good)}.gp-tile.check b{color:var(--gp-accent)}
table.gp-t{width:100%%;border-collapse:separate;border-spacing:0;font-size:14px;background:var(--gp-raised);border:1px solid var(--gp-line);border-radius:10px;overflow:hidden}
table.gp-t th,table.gp-t td{padding:7px 12px;border:0;border-bottom:1px solid var(--gp-line);text-align:left;color:var(--gp-text)}
table.gp-t th{background:var(--gp-inset);font-weight:600;font-size:12px;color:var(--gp-muted);text-transform:uppercase;letter-spacing:.04em}
table.gp-t tr:last-child td{border-bottom:0}table.gp-t .m{color:var(--gp-muted)}table.gp-t .found{color:var(--gp-good)}table.gp-t .check{color:var(--gp-accent)}
iframe[title="streamlit_folium.st_folium"]{border:1px solid var(--gp-line);border-radius:10px}
@media(max-width:760px){.gp-q{font-size:22px}table.gp-t{display:block;overflow-x:auto}.gp-first{padding-top:8px}
 .gp-tiles{gap:8px}.gp-tile{padding:10px 12px}.gp-tile b{font-size:26px}
 [data-testid=stMain] [data-testid=stButtonGroup] button{padding:0 9px}.gp-wide{display:none}}
</style>"""

# Inside the map: no line between tiles, and the controls wear the theme of the page. Leaflet adds the colours of two
# tiles where their edges meet (mix-blend-mode: plus-lighter), which draws a light line on a dark map; tiles are laid
# plainly instead, and the colour under them is the colour of the base map, so a hairline gap does not show.
MAP_CSS = """<style>
.leaflet-container img.leaflet-tile{mix-blend-mode:normal!important}
.leaflet-container{background:%(under)s;font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}
.leaflet-bar{border:1px solid %(line)s!important;box-shadow:none!important;border-radius:8px!important;overflow:hidden}
.leaflet-bar a,.leaflet-bar a:hover{background:%(raised)s;color:%(text)s;border-bottom-color:%(line)s}
.leaflet-control-layers{background:%(raised)s;color:%(text)s;border:1px solid %(line)s!important;box-shadow:none!important}
.leaflet-control-attribution{font-size:12px;white-space:nowrap;background:color-mix(in srgb,%(raised)s 82%%,transparent)!important;
  color:%(muted)s!important;border-top-left-radius:6px}
.leaflet-control-attribution a{color:%(muted)s!important;text-decoration:underline}
.leaflet-control-attribution a[href*="leafletjs"],.leaflet-control-attribution a[href*="leafletjs"]+span{display:none}
.leaflet-control-scale-line{background:color-mix(in srgb,%(raised)s 82%%,transparent);color:%(text)s;
  border-color:%(muted)s;font-size:12px}
.leaflet-control-scale-line:not(:first-child){display:none}
.leaflet-tooltip{background:%(raised)s;color:%(text)s;border:1px solid %(line)s;box-shadow:none;font-size:12px}
.leaflet-tooltip-top:before,.leaflet-tooltip-bottom:before,.leaflet-tooltip-left:before,.leaflet-tooltip-right:before{display:none}
</style>"""


# When CARTO refuses tiles (the free month of a million tiles is spent, or the key is wrong or restricted), the map
# goes over to OpenStreetMap after a few refused tiles instead of staying grey. FALLBACK_AFTER refusals, not one: a
# single lost tile on a bad network is not a refusal.
FALLBACK_AFTER = 3
FALLBACK_JS = """{%% macro script(this, kwargs) %%}
(function () {
  var layer = {{ this.layer }}, refused = 0;
  layer.on("tileerror", function () {
    refused += 1;
    if (refused !== %(after)d || layer._url.indexOf("cartocdn") < 0) return;
    layer.options.maxNativeZoom = %(osm_zoom)d;
    var control = {{ this.map }}.attributionControl;
    if (control) { control.removeAttribution(%(carto_attr)s); control.addAttribution(%(osm_attr)s); }
    {{ this.map }}.getContainer().style.background = %(osm_under)s;
    layer.setUrl(%(osm_url)s);
  });
})();
{%% endmacro %%}"""


def is_phone(st) -> bool:
    agent = str(st.context.headers.get("User-Agent", ""))
    return "Mobi" in agent or "Android" in agent


def scheme(st) -> str:
    return "dark" if getattr(st.context.theme, "type", "light") == "dark" else "light"


def tiles(st):
    """The base map: CARTO light or dark with the theme when a key is set in the app's secrets, else OpenStreetMap."""
    key = ""
    try:
        key = str(st.secrets.get("CARTO_BASEMAPS_KEY", ""))
    except Exception:  # no secrets file: run locally
        key = ""
    if key:
        style = "dark_all" if scheme(st) == "dark" else "light_all"
        return CARTO_TILES.format(style=style, key=key), CARTO_ATTR, CARTO_NATIVE_ZOOM
    return OSM_TILES, OSM_ATTR, OSM_NATIVE_ZOOM


def tile_background(url: str) -> str:
    """The colour under the tiles: the colour of the base map itself, so a gap between two tiles does not show as a
    light line on the dark map (11.12.2026, seen on the dark CARTO tiles)."""
    if "/dark_all/" in url:
        return "#0e0e0e"
    if "/light_all/" in url:
        return "#fafaf8"
    return "#f2efe9"


def fallback_script() -> str:
    """FALLBACK_JS with the numbers and addresses of OpenStreetMap put in (a Jinja macro: the layer and the map are
    named when the map is drawn)."""
    import json

    return FALLBACK_JS % {
        "after": FALLBACK_AFTER, "osm_zoom": OSM_NATIVE_ZOOM, "osm_url": json.dumps(OSM_TILES),
        "carto_attr": json.dumps(CARTO_ATTR), "osm_attr": json.dumps(OSM_ATTR),
        "osm_under": json.dumps(tile_background(OSM_TILES))}


def fallback(layer, m):
    """The script that swaps a refused CARTO layer for OpenStreetMap (FALLBACK_JS)."""
    from branca.element import MacroElement
    from jinja2 import Template

    element = MacroElement()
    element._template = Template(fallback_script())
    element.layer, element.map = layer.get_name(), m.get_name()
    return element


# The card of the answer, laid over the map as on the page: the address, why to check it, the point, two buttons that
# copy, and the other places of the address; a press on one of them opens it without asking the server. Every text of
# the answer goes in as text, never as markup.
CARD_JS = """{% macro script(this, kwargs) %}
(function () {
  var map = {{ this.map }}, D = {{ this.data }}, at = 0, dot = null;
  function make(tag, text, cls) { var e = document.createElement(tag); e.textContent = text; e.className = cls || ""; return e; }
  var box = make("div", "", "gp-card");
  box.setAttribute("role", "status");
  L.DomEvent.disableClickPropagation(box); L.DomEvent.disableScrollPropagation(box);
  map.getContainer().appendChild(box);
  function mark() {
    var h = D.hits[at];
    if (dot) map.removeLayer(dot);
    if (h) dot = L.circleMarker([h.lat, h.lon], { radius: 8, color: D.rim, weight: 2, fillColor: h.check ? D.accent : D.good, fillOpacity: 1 }).addTo(map);
  }
  function go() {
    var h = D.hits[at], to = D.point || (h && [h.lat, h.lon]), size = map.getSize();
    if (!to) return;
    var z = D.point ? 17 : h.zoom, side = size.x > 620 ? 160 : 0, up = side ? 0 : size.y * 0.22;
    map.setView(map.unproject(map.project(to, z).add([-side, up]), z), z, { animate: false });
  }
  function copy(word, text) {
    var b = make("button", word, "gp-copy");
    function say(t) { b.textContent = t; setTimeout(function () { b.textContent = word; }, 1200); }
    b.onclick = function () {
      if (!navigator.clipboard) return say("Not copied");
      navigator.clipboard.writeText(text).then(function () { say("Copied"); }, function () { say("Not copied"); });
    };
    return b;
  }
  function draw() {
    var shut = make("button", "\\u00d7", "gp-x"), h = D.hits[at];
    shut.title = "Close";
    shut.onclick = function () { box.style.display = "none"; };
    box.replaceChildren(shut);
    if (!h) { box.append(make("b", D.point ? "No address near this point" : "Not found"), make("small", D.none)); return; }
    box.append(make("small", h.check ? "Check" : "Found", h.check ? "gp-chk" : "gp-ok"), make("b", h.address, "gp-big"), make("small", h.town));
    if (h.reason) box.append(make("p", h.reason, "gp-chk"));
    if (h.far) box.append(make("small", h.far + " from your point"));
    var point = h.lat.toFixed(6) + ", " + h.lon.toFixed(6), line = make("div", "", "gp-line");
    line.append(copy("Copy point", point), copy("Copy address", [h.address, h.town].filter(Boolean).join(", ")));
    box.append(make("code", point), line);
    if (D.hits.length < 2) return;
    box.append(make("small", D.point ? "Other addresses near" : "Other places with this address", "gp-other"));
    D.hits.forEach(function (o, i) {
      if (i === at) return;
      var b = make("button", [[o.address, o.town].filter(Boolean).join(", "), o.far].filter(Boolean).join(" \\u00b7 "), "gp-alt");
      b.onclick = function () { at = i; mark(); if (!D.point) go(); draw(); };
      box.append(b);
    });
  }
  draw();
  // the frame gets its size a moment after the script runs
  setTimeout(function () { map.invalidateSize(); go(); mark(); }, 60);
})();
{% endmacro %}"""
CARD_CSS = """<style>
.gp-card{position:absolute;left:12px;top:12px;z-index:1000;width:300px;max-width:calc(100%% - 70px);max-height:calc(100%% - 24px);
  overflow-y:auto;box-sizing:border-box;background:%(raised)s;color:%(text)s;border:1px solid %(line)s;border-radius:10px;padding:12px 14px;
  font:14px/1.5 ui-sans-serif,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;box-shadow:0 8px 28px rgba(0,0,0,.18);cursor:default}
.gp-card small{display:block;color:%(muted)s;font-size:12px;line-height:1.5}
.gp-card b{display:block;margin-bottom:6px;overflow-wrap:anywhere}.gp-card .gp-big{font-size:16px;margin:1px 0 0}
.gp-card p{margin:2px 0 0}.gp-card .gp-ok{color:%(good)s;font-weight:600}.gp-card .gp-chk{color:%(accent)s}
.gp-card small.gp-chk{font-weight:600}.gp-card .gp-other{margin-top:10px}
.gp-card code{display:block;margin-top:8px;padding:0;background:none;color:inherit;font:12.3px ui-monospace,Menlo,monospace}
.gp-card .gp-line{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px}
.gp-card button{font:inherit;cursor:pointer;color:%(text)s;border:1px solid %(line)s;background:%(raised)s}
.gp-card .gp-copy{font-weight:600;height:30px;padding:0 12px;border-radius:6px}
.gp-card .gp-x{position:absolute;right:8px;top:6px;border:0;background:none;color:%(muted)s;font-size:18px}
.gp-card .gp-alt{display:block;width:100%%;margin-top:4px;padding:4px 9px;font-size:12px;text-align:left;border-radius:6px;background:%(bg)s}
@media(max-width:620px){.gp-card{left:0;right:0;bottom:0;top:auto;width:auto;max-width:none;max-height:46%%;border-width:1px 0 0;border-radius:0}}
</style>"""
NOTHING = "The country file has nothing like this address. Check the street and the town."
NOTHING_NEAR = "The country file knows no address near it. Is the point in another country?"


def card_data(hits: Sequence[dict], country: str, colours: dict, point: Optional[tuple] = None) -> str:
    """The answers as the script of the card reads them; «</» is broken, so no name can close the script."""
    data = {"rim": colours["raised"], "good": colours["good"], "accent": colours["accent"], "point": point,
            "none": NOTHING_NEAR if point else NOTHING, "hits": card(hits, country, bool(point))}
    return json.dumps(data).replace("</", "<\\/")


def card_layer(m, hits: Sequence[dict], country: str, colours: dict, point: Optional[tuple]):
    from branca.element import MacroElement
    from jinja2 import Template

    element = MacroElement()
    element._template = Template(CARD_JS)
    element.map, element.data = m.get_name(), card_data(hits, country, colours, point)
    return element


def build_map(st, centre, pins: Sequence[dict] = (), country: str = "", click: Optional[tuple] = None):
    """A folium map. The rows of a table are pins: green is found, orange is to check, a weak answer is a hollow pin.
    A point asked is a small ring, the circle out to the first address and a line to it."""
    import folium

    p = PALETTE[scheme(st)]
    url, attr, native = tiles(st)
    m = folium.Map(location=centre, zoom_start=16, tiles=None, control_scale=True, max_zoom=MAX_ZOOM,
                   zoom_control="topright")
    layer = folium.TileLayer(url, attr=attr, name="Map", max_zoom=MAX_ZOOM, max_native_zoom=native).add_to(m)
    if "cartocdn" in url:
        m.add_child(fallback(layer, m))
    m.get_root().header.add_child(folium.Element(MAP_CSS % {**p, "under": tile_background(url)} + CARD_CSS % p))
    if click is not None:
        if pins:
            first = pins[0]
            if first.get("distance_m"):
                # the circle out to the nearest address, as the page draws it (map.js, asked)
                folium.Circle(click, radius=float(first["distance_m"]), color=p["accent"], weight=1.5, fill=True,
                              fill_color=p["accent"], fill_opacity=0.07, dash_array="3 6").add_to(m)
            folium.PolyLine([click, [first["lat"], first["lon"]]], color=p["accent"], weight=2,
                            dash_array="4 6").add_to(m)
        folium.CircleMarker(click, radius=5, color=p["text"], weight=2, fill=True, fill_color=p["raised"],
                            fill_opacity=1, tooltip="Your point").add_to(m)
        return m
    for hit in pins:
        v = verdict(hit)
        colour = p[VERDICT_COLOUR[v]]
        folium.CircleMarker(
            [hit["lat"], hit["lon"]], radius=6, color=colour, weight=3, fill=not hit.get("weak"), fill_color=colour,
            fill_opacity=0.85, tooltip=f"{escape(address_line(hit, country))} — {VERDICT_WORDS[v].lower()}",
        ).add_to(m)
    if pins:
        lats, lons = [h["lat"] for h in pins], [h["lon"] for h in pins]
        m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]], padding=(30, 30), max_zoom=17)
    return m


def state_from_link(state, params) -> None:
    """On the first run of a visit, what the link asks for becomes the state of the page: a point is written into the
    same line as an address."""
    if state.get("_linked"):
        return
    state["_linked"] = True
    asked = from_params(dict(params))
    country = asked.get("country", DEFAULT_COUNTRY)
    text = asked.get("query", EXAMPLES[country])
    if asked.get("mode") == "point":
        text = f"{asked['lat']:.6f}, {asked['lon']:.6f}"
    state["kept"] = {"country": country, f"q-{country}": text}


def recall(state, key: str, start) -> None:
    """Streamlit forgets a field while its screen is not shown; what was in it is put back from `kept`."""
    if key not in state:
        state[key] = state["kept"].get(key, start)


def country_names() -> List[str]:
    return sorted(sheets.SHEETS, key=lambda code: sheets.SHEETS[code].name)


def country_box(st, where, state, key: str) -> str:
    recall(state, key, state["kept"].get("country", DEFAULT_COUNTRY))
    code = where.selectbox("Country", country_names(), key=key, format_func=lambda c: sheets.SHEETS[c].name,
                           label_visibility="collapsed")
    state["kept"][key] = state["kept"]["country"] = code
    return code


def open_screen(st, name: str, **more) -> None:
    st.session_state.update(screen=name, **more)
    st.rerun()


def look_screen(st, session, phone: bool) -> None:
    from streamlit_folium import st_folium

    state = st.session_state
    st.html("<h3 class='gp-q'>Look up an address or a point</h3>"
            "<p class='gp-sub'>Type an address or coordinates, or press a place on the map.</p>")
    one, two, three = (st, st, st) if phone else st.columns([1.7, 6, 1], gap="small")
    country = country_box(st, one, state, "country")
    field = f"q-{country}"
    recall(state, field, EXAMPLES[country])
    text = two.text_input("Address or coordinates", key=field, placeholder=EXAMPLES[country], max_chars=300,
                          label_visibility="collapsed").strip()
    state["kept"][field] = text
    three.button("Find", type="primary", width="stretch")
    st.html("<div class='gp-note'>Enter or Find shows the answer. Or press any place on the map.</div>")
    point = parse_point(text)
    hits: List[dict] = []
    if text:
        with st.spinner("Looking… The first answer of a country takes its file first."):
            if point:
                hits = session.reverse(point[0], point[1], country, MOST)["results"]
            else:
                found = look_up(session, text, country)
                hits = found.hits
                if found.clarify:
                    town = st.pills("The street is in several towns. Which one?", found.clarify,
                                    key=f"town-{country}-{text}")
                    if town:
                        state["_pending"] = {field: f"{text}, {town}"}
                        st.rerun()
        st.query_params.from_dict(to_params(country, "point", lat=point[0], lon=point[1]) if point
                                  else to_params(country, "address", query=text))
    centre = point or ((hits[0]["lat"], hits[0]["lon"]) if hits else POINTS[country])
    m = build_map(st, list(centre), hits if point else (), country, click=point)
    if text:
        m.add_child(card_layer(m, hits, country, PALETTE[scheme(st)], point))
    out = st_folium(m, key=f"look-{country}", height=430 if phone else 560, use_container_width=True,
                    returned_objects=["last_clicked"])
    pressed = (out or {}).get("last_clicked")
    if pressed:
        new = f"{pressed['lat']:.6f}, {pressed['lng']:.6f}"
        if new != state.get("_pressed"):
            state["_pressed"] = new
            state["_pending"] = {field: new}
            st.rerun()


def start_screen(st, session, phone: bool) -> None:
    _, middle, _ = st.columns([1, 3, 1])
    with middle:
        st.html("<h3 class='gp-q gp-c gp-first'>Turn a table of addresses into coordinates</h3>"
                "<p class='gp-sub gp-c'>A CSV file comes back with coordinates added to every row.</p>")
        upload = st.file_uploader("CSV file", type=["csv", "txt", "tsv"], key="upload", label_visibility="collapsed")
        with st.container(horizontal=True, horizontal_alignment="center"):
            if st.button("Or paste a list of addresses…", type="tertiary", key="paste"):
                open_screen(st, "paste")
        st.html(
            f"<div class='gp-promises'><span>No account</span><span>Up to {MAX_ROWS:,} rows here</span>"
            "<span>Your file is never changed</span></div><p class='gp-note gp-c'>An Excel file or a larger table? "
            f"<a href='{SITE}/geocode-spreadsheet' target='_blank' rel='noopener'>Geocode it in your browser</a>, "
            "nothing is uploaded.</p>")
    if upload is not None:
        open_screen(st, "columns", file=(upload.name, upload.getvalue()))


def foot_buttons(st, back: str, ready: bool = True) -> bool:
    """← Back and Continue → on one line at the bottom; True when Continue is pressed."""
    with st.container(horizontal=True, horizontal_alignment="distribute"):
        if st.button("← Back", key="back"):
            open_screen(st, back)
        return st.button("Continue →", type="primary", key="next", disabled=not ready)


def geocode_table(st, session, name: str, table, columns, header: bool, country: str) -> None:
    """Run the table and open its result; what cannot be run is said in words on the screen that asked."""
    try:
        with st.spinner("Geocoding… The first answer of a country takes its file first."):
            hits = run_list(session, table, columns, header, country)
    except (CsvError, tools.ToolError) as exc:
        st.error(str(exc))
        return
    asked = queries(table, columns, header)
    done = {"name": name, "country": country, "data": annotate(table, header, hits), "hits": hits, "asked": asked,
            "header": header}
    state = st.session_state
    open_screen(st, "result", tables=[done, *state.get("tables", [])][:TABLES_KEPT], table=0)


def paste_screen(st, session, phone: bool) -> None:
    st.html("<h3 class='gp-q'>Paste your addresses</h3><p class='gp-sub'>One address per line.</p>")
    country = country_box(st, st.container(width=280), st.session_state, "paste-country")
    text = st.text_area("Addresses, one per line", "\n".join(LISTS[country]), height=300, key=f"list-{country}",
                        label_visibility="collapsed")
    lines = sum(1 for line in text.splitlines() if line.strip())
    st.html(f"<div class='gp-note'>{lines:,} line{'' if lines == 1 else 's'}</div>")
    if foot_buttons(st, "start", ready=lines > 0):
        table, header = pasted_table(text)
        geocode_table(st, session, "addresses.csv", table, [0], header, country)


ADDRESS_WORDS = ("address", "adres", "street", "city", "town", "zip", "postcode")


def columns_screen(st, session, phone: bool) -> None:
    name, data = st.session_state["file"]
    st.html(f"<h3 class='gp-q'>Which columns make the address?</h3><p class='gp-sub'>{escape(name)}. Pick them in the "
            "order the address is written.</p>")
    try:
        table = read_csv(data)
    except CsvError as exc:
        st.error(f"{name}: {exc}")
        foot_buttons(st, "start", ready=False)
        return
    country = country_box(st, st.container(width=280), st.session_state, "file-country")
    header = st.checkbox("The first line is the names of the columns", value=True, key="header")
    names = table.cells(0) if header else [f"Column {i + 1}" for i in range(table.width())]
    guess = [i for i, n in enumerate(names) if any(w in n.lower() for w in ADDRESS_WORDS)]
    columns = st.multiselect("Columns of the address", range(len(names)), default=guess[:3] or [0],
                             format_func=lambda i: names[i] or f"Column {i + 1}", key=f"columns-{header}",
                             label_visibility="collapsed", placeholder="Columns of the address")
    asked = [q for q in queries(table, columns, header) if q] if columns else []
    if asked:
        first = "".join(f"<tr><td>{escape(q)}</td></tr>" for q in asked[:3])
        st.html(f"<table class='gp-t'><tr><th>The first addresses, as they will be looked up</th></tr>{first}</table>"
                f"<div class='gp-note gp-under'>{len(asked):,} address{'' if len(asked) == 1 else 'es'}</div>")
    if foot_buttons(st, "start", ready=bool(asked)):
        geocode_table(st, session, name, table, columns, header, country)


def result_table(found: Sequence[dict]) -> str:
    """The rows of the result as a table of the page; every cell is escaped."""
    body = "".join(
        f"<tr><td class='m'>{r['row']:,}</td><td>{escape(r['asked'])}</td><td>{escape(r['found'])}</td>"
        f"<td class='{r['verdict']}'>{VERDICT_WORDS[r['verdict']]}</td><td class='m'>{escape(r['why'])}</td></tr>"
        for r in found)
    return ("<table class='gp-t'><tr><th>Row</th><th>Your address</th><th>What we found</th><th>Answer</th>"
            f"<th>Why</th></tr>{body}</table>")


def result_screen(st, session, phone: bool) -> None:
    from streamlit_folium import st_folium

    state = st.session_state
    at = min(state.get("table", 0), len(state["tables"]) - 1)
    job = state["tables"][at]
    hits, country = job["hits"], job["country"]
    counts = summary(hits, job["asked"])
    total = sum(counts.values())
    saved = f"{job['name'].rsplit('.', 1)[0]}-gridpin.csv"
    tiles_html = "".join(f"<div class='gp-tile {kind}'><b>{counts[word]:,}</b><span>{says}</span></div>" for kind, word, says in
                         (("found", "found", "found"), ("check", "check", "to check"), ("none", "not found", "not found")))
    st.html(f"<h3 class='gp-q'>Done: {total:,} row{'' if total == 1 else 's'}</h3><p class='gp-sub'>Press Download to save "
            f"<b>{escape(saved)}</b>. Your file is not changed.</p><div class='gp-tiles'>{tiles_html}</div>")
    with st.container(horizontal=True):
        st.download_button("Download the result", data=job["data"], file_name=saved, mime="text/csv", type="primary",
                           key="download", help="Columns added: " + ", ".join(ADDED))
        if st.button("Geocode another table", key="another"):
            open_screen(st, "start")
    views = {"map": "Map", "check": f"Check {counts['check']:,}", "none": f"Not found {counts['not found']:,}",
             "all": "All rows"}
    view = st.segmented_control("What to show", list(views), default="map", key=f"view-{len(state['tables'])}-{at}",
                                format_func=views.get, required=True, label_visibility="collapsed")
    if view == "map":
        pins = [h for h in hits if h]
        st_folium(build_map(st, list(POINTS[country]), pins, country), key=f"rows-{len(state['tables'])}-{at}",
                  height=460, use_container_width=True, returned_objects=[])
        return
    rows_ = [r for r in list_rows(job["asked"], hits, country, job["header"]) if view in ("all", r["verdict"])]
    st.html(result_table(rows_) if rows_ else "<p class='gp-note'>No such rows.</p>")


def panel(st, screen: str, phone: bool) -> None:
    """The panel on the left, the one of the page; on a phone its two buttons and the tables stand above the work."""
    state = st.session_state
    asking = screen == "look"
    box = st.container(horizontal=True, key="phonenav") if phone else st.container()
    if box.button("＋ New table", type="primary", width="stretch", key="nav_new"):
        open_screen(st, "start")
    if box.button("⌖ Look up an address", width="stretch", key="nav_look_on" if asking else "nav_look"):
        open_screen(st, "look")
    tables = state.get("tables", [])
    if not phone:
        st.html("<div class='gp-sec'>Tables</div>" + ("" if tables else "<div class='gp-empty'>Your tables appear here.</div>"))
    for i, job in enumerate(tables):
        on = screen == "result" and state.get("table", 0) == i
        rows_ = sum(summary(job["hits"], job["asked"]).values())
        if st.button(f"{job['name']} · {rows_:,} row{'' if rows_ == 1 else 's'}", width="stretch",
                     key=f"nav_table{'_on' if on else ''}_{i}"):
            open_screen(st, "result", table=i)
    if not phone:
        foot = st.container(key="foot")
        foot.html(
            f"<div class='gp-bottom'><a href='{SITE}/geocode-spreadsheet' target='_blank' rel='noopener'>Large table or "
            "Excel?<small>Do it in your browser, no row limit</small></a></div>"
            f"<div class='gp-bottom'><a href='{SITE}/try' target='_blank' rel='noopener'>On your own machine"
            "<small>pip install gridpin</small></a></div>")


# The tab icon of gridpin.dev (site/favicon.svg), as a file beside the app: a local run asks no other server for it.
FAVICON = HERE / "favicon.svg"


# Every screen of the demo; tools/doors.json says which functions stand behind each.
SCREENS = {"look": look_screen, "start": start_screen, "paste": paste_screen, "columns": columns_screen,
           "result": result_screen}


def main() -> None:
    import streamlit as st

    phone = is_phone(st)
    st.set_page_config(page_title="GridPin — offline geocoding, live demo", page_icon=str(FAVICON), layout="wide",
                       initial_sidebar_state="collapsed" if phone else "expanded")
    st.html(CSS % {**PALETTE[scheme(st)], **SURFACES[scheme(st)]})
    session = st.cache_resource(DemoSession)()
    state = st.session_state
    state_from_link(state, st.query_params)
    # values a press asked for on the last run: a widget's own state may change only before the widget is drawn
    for name, value in state.pop("_pending", {}).items():
        state[name] = value
    screen = state.setdefault("screen", "look")
    if phone:
        st.html(f"<div class='gp-head gp-phone'>{TOP}{LINKS}</div>")
        panel(st, screen, phone)
    else:
        with st.sidebar:
            st.html(f"<div class='gp-head'>{TOP}</div>")
            panel(st, screen, phone)
        st.html(LINKS)
    try:
        SCREENS[screen](st, session, phone)
    except tools.ToolError as exc:
        st.error(str(exc))
    foot = st.container(key="words")
    foot.caption(
        "Here your query goes to Streamlit's server; installed on your machine, nothing leaves it. "
        "[Data: Overture Maps and national registries](https://github.com/gridpin/gridpin/blob/main/ATTRIBUTIONS.md). "
        "If GridPin is useful to you, [a star on GitHub](https://github.com/gridpin/gridpin) helps other people find it."
    )


if __name__ == "__main__":
    main()
