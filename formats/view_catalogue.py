#!/usr/bin/env python3
"""Read-only browser + relation explorer for the retail-oracle catalogue.

Usage:
    python3 view_catalogue.py [catalogue.sqlite] [--db PATH] [--port N] [--no-open]

The landing page is a tag cloud of entities (hero classes, campaigns, builds).
Click one to open a visual relation graph; switch any entity to a table view.
The full table browser (every view, WHERE filter, row detail) lives under
/tables. The database is opened read-only (URI mode=ro); nothing here can
modify it, and only SELECT statements are ever executed.
"""
import argparse
import glob
import html
import os
import sqlite3
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from catalogue_relations import ENTITIES, RELATIONS

PAGE_SIZE = 100        # rows per page in the table browser
PREVIEW = 8            # a linked sample; relation pages expose all records
MAX_CELL = 160         # characters shown in a table cell

DB_PATH = "catalogue.sqlite"
_valid_objects = set()


def default_db():
    here = os.path.dirname(os.path.realpath(__file__))
    hits = glob.glob(os.path.join(
        here, "..", "..", "..", "..", "evidence", "workflow-reference-20261016",
        "retail-oracle.*", "catalogue.sqlite"))
    return hits[0] if hits else "catalogue.sqlite"


def connect():
    path = quote(os.path.abspath(DB_PATH))
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def query(sql, args=()):
    con = connect()
    try:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def fetch(sql, args=()):
    """Return (column_names, rows-as-lists) in cursor order."""
    con = connect()
    try:
        cur = con.execute(sql, args)
        cols = [d[0] for d in cur.description] if cur.description else []
        return cols, [list(r) for r in cur]
    finally:
        con.close()


def ident(name):
    return '"' + name.replace('"', '""') + '"'


def url(s):
    return quote(str(s), safe="")


def load_objects():
    global _valid_objects
    rows = query("SELECT type, name FROM sqlite_master "
                 "WHERE type IN ('view','table') AND name NOT LIKE 'sqlite_%' "
                 "ORDER BY type DESC, name")
    _valid_objects = {r["name"] for r in rows}
    return rows


def load_objects_safe():
    try:
        return load_objects()
    except sqlite3.Error:
        return []


# ------------------------------------------------------- entity explorer ----

def entity_url(kind, key):
    return f"/entity?kind={kind}&amp;key={url(key)}"


def relation_url(kind, key, index):
    return f"/rel?kind={kind}&amp;key={url(key)}&amp;i={index}"


def entity_params(kind, key):
    if kind not in ENTITIES or not key:
        raise ValueError("Unknown entity")
    _, fields, _ = ENTITIES[kind]
    parts = key.split(":")
    if len(parts) != len(fields):
        raise ValueError("Invalid catalogue key")
    values = []
    for field, part in zip(fields, parts):
        if field in ("build", "hero_name", "campaign"):
            values.append(part)
        elif part.isascii() and part.isdecimal() and len(part) <= 10:
            values.append(int(part))
        else:
            raise ValueError("Invalid catalogue key")
    return tuple(values)


def entity_rels(kind, key):
    params = entity_params(kind, key)
    return [(label, sql, params) for label, sql in RELATIONS[kind].items()]


def entity_info(kind, key):
    params = entity_params(kind, key)
    obj, fields, label = ENTITIES[kind]
    where = " AND ".join(f"{c}=?" for c in fields)
    rows = query(f"SELECT {label} label FROM {obj} WHERE {where} LIMIT 1", params)
    if not rows:
        raise ValueError("No matching catalogue record")
    display = rows[0]["label"] or f"{kind.title()} {key}"
    if kind == "source":
        display = os.path.basename(display)
    # Use SQLite's own literal quoting for the raw browser's editable filter.
    literals = fetch("SELECT " + ",".join("quote(?)" for _ in fields), params)[1][0]
    predicate = " AND ".join(f"{c}={v}" for c, v in zip(fields, literals))
    return display, f"/view?obj={obj}&amp;where={url(predicate)}"


def relation_count(sql, params):
    return query(f"SELECT COUNT(*) AS n FROM ({sql})", params)[0]["n"]


def link_targets(cols, row, obj=None):
    """Only join declared fields. Never treat a generic id or ordinal as global."""
    data = dict(zip(cols, row))
    targets = {}

    def add(kind, key, *names):
        if key is not None:
            href = entity_url(kind, key)
            for name in names:
                if name in data:
                    targets[name] = href

    add("build", data.get("build"), "build")
    if obj == "armalion_item" or (obj is None and "build" in data and "type" in data):
        add("armalion", f"{data['build']}:{data['type']}", "type", "model_name")
    if obj and (obj.startswith(("armalion", "win_", "plus_")) or obj == "build_symbol"):
        add("source", data.get("source"), "source")
        return targets

    if obj:
        for kind, (table, fields, _) in ENTITIES.items():
            if obj == table and len(fields) == 1:
                add(kind, data.get(fields[0]), fields[0], "name", "path")
        if obj in ("npc", "locations", "stashes", "creatures", "item_hero", "exclusive_equipment",
                   "starting_item", "observed_equipment", "rune_hero", "rune_spell", "quest_pickup",
                   "item_model", "item_texture", "creature_animation", "npc_animation", "shop_candidate",
                   "equipment", "item_book", "item_book_text", "npc_texture", "creature_skill"):
            add("item", data.get("type"), "type", "item_name", "type_name", "creature_name", "name", "rune_name")
        if obj == "item_model":
            add("model", data.get("ordinal"), "ordinal", "internal_name")
        if obj == "asset":
            asset_kind = {64: "model", 65: "animation"}.get(data["kind"])
            if asset_kind:
                add(asset_kind, data["ordinal"], "name", "ordinal")
        if obj in ("quest", "quest_links", "quest_flow", "quest_reward", "quest_pickup",
                   "enemy_drop", "quest_hook", "quest_drop_pickup", "quest_objective"):
            for field, title in (("id", "title"), ("owner_quest", "owner_title"), ("target_quest", "target_title")):
                if data.get(field) and data[field] > 0:
                    add("quest", f"{data['tree']}:{data[field]}", field, title)
        if obj in ("rune_hero", "rune_spell") and data.get("status") == "matched":
            add("spell", data.get("rune_descriptor"), "rune_descriptor", "spell_name")
        if obj in ("starting_skill", "skill_art"):
            add("skill", data.get("skill"), "skill", "skill_name")
        if obj == "combat_art_animation":
            add("spell", data.get("art_id"), "art_id", "art_name")
        if obj in ("source", "source_origin"):
            add("source", data.get("id"), "id", "path")
    if data.get("tree") is not None and (data.get("quest_id") or 0) > 0:
        add("quest", f"{data['tree']}:{data['quest_id']}", "quest_id", "title")
    if obj is None or obj in ("tree", "build_tree", "npc", "locations", "stashes", "events", "event_sites", "hero_quest"):
        if data.get("campaign") in ("ancaria", "underworld"):
            add("campaign", data["campaign"], "campaign")
    add("hero", data.get("hero_name"), "hero_name")
    add("item", data.get("item_type"), "item_type", "item_name", "type_name", "rune_name", "creature_name")
    add("item", data.get("creature_type"), "creature_type", "creature_name")
    add("skill", data.get("skill_id"), "skill_id", "skill_name")
    if obj not in ("skill_target", "skill_art") or data.get("art_name"):
        add("spell", data.get("spell_id"), "spell_id", "spell_name", "art_name")
    if isinstance(data.get("model"), int):
        add("model", data["model"], "model", "model_name", "body_name")
    if isinstance(data.get("animation"), int):
        add("animation", data["animation"], "animation", "animation_name")
    if obj in ("hero", "hero_animation", "hero_spell", "hero_spell_animation", "combat_art_animation", "starting_item"):
        add("item", data.get("body"), "body")
    if obj in (None, "animation_audio", "sound_asset"):
        add("sound", data.get("sound_id"), "sound_id", "stem")
    add("texture", data.get("texture_id"), "texture_id", "texture_name")
    for field in ("model_source", "animation_source", "texture_source"):
        add("source", data.get(field), field)
    if isinstance(data.get("source"), int):
        add("source", data["source"], "source", "path")
    return targets


# ---------------------------------------------------------------- rendering --

CSS = """
:root{color-scheme:light;--surface:white;--err-bg:#fdecea;--err-border:#d93025;
 --bg:#f6f8fb;--text:#19273b;--muted:#52647a;--border:#d0dbe6;--chip:#edf2f8;
 --accent:#1459b5;--tint:#e4edfc;--line:#9cb7dc;--ink:#174782}
:root[data-theme=dark]{color-scheme:dark;--err-bg:#3c1618;--err-border:#f85149;
 --bg:#0e151f;--surface:#161f2d;--chip:#202d40;--border:#344358;
 --text:#edf3ff;--muted:#b0bfd5;--accent:#8dbfff;--tint:#213957;--line:#466388;--ink:#aacfff}
*{box-sizing:border-box}
body{font:14px/1.45 "IBM Plex Sans","Segoe UI",Cantarell,sans-serif;font-variant-numeric:tabular-nums;
 margin:0;background:var(--bg);color:var(--text)}
header{position:sticky;top:0;background:var(--surface);padding:10px max(16px,calc((100vw - 1200px)/2));
 border-bottom:1px solid var(--border);display:flex;gap:10px;
 align-items:center;flex-wrap:wrap;z-index:5}
header h1{font-size:17px;margin:0 8px 0 0}
header .sub{color:var(--muted);font-size:12px}
input,select,button{font:inherit;padding:5px 8px;border-radius:6px;
 border:1px solid var(--border);background:var(--surface);color:var(--text)}
button{cursor:pointer}
.btn{display:inline-block;padding:5px 12px;border-radius:6px;
 border:1px solid var(--border);background:var(--surface);color:inherit;
 text-decoration:none;font-size:13px}
.btn:hover{border-color:var(--accent);color:var(--accent)}
.tagcloud{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 4px}
.tag{display:inline-block;padding:6px 14px;border-radius:999px;
 border:1px solid var(--border);background:var(--surface);text-decoration:none;
 color:inherit;font-size:14px}
.tag:hover{border-color:var(--accent);color:var(--accent)}
.objlist{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 18px}
.objlist a{display:inline-block;padding:3px 9px;border-radius:999px;
 border:1px solid var(--border);text-decoration:none;color:inherit;font-size:13px}
.objlist a.view{background:color-mix(in srgb,var(--accent) 14%,var(--surface))}
.objlist a.table{background:var(--chip)}
.objlist a:hover{border-color:var(--accent)}
table{border-collapse:separate;border-spacing:0;width:100%;background:var(--surface)}
th,td{border-bottom:1px solid var(--border);padding:8px 11px;text-align:left;
 vertical-align:top;font-size:13px}
th{background:var(--chip);position:sticky;top:0;white-space:nowrap;color:var(--muted);z-index:1}
td{max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
td.null{color:var(--muted);font-style:italic}
th.rn,td.rn{color:var(--muted);text-align:right;white-space:nowrap;cursor:default}
td.rn a{color:var(--accent);text-decoration:none}
.wrap{overflow:auto;max-height:calc(100vh - 150px);border-radius:8px}
.pager{display:flex;gap:8px;align-items:center;margin:10px 0}
.pager a,.pager span{padding:4px 10px;border-radius:6px;
 border:1px solid var(--border);text-decoration:none;color:inherit;font-size:13px}
.err{background:var(--err-bg);border:1px solid var(--err-border);
 border-radius:8px;padding:10px 12px;margin:10px 0}
.count{color:var(--muted);font-size:13px}
code{background:var(--chip);padding:1px 5px;border-radius:4px}
.detail{background:var(--surface);border:1px solid var(--border);
 border-radius:8px;padding:12px 16px;margin:10px 0}
.detail h3{margin:14px 0 4px;font-size:13px;color:var(--accent)}
.detail h3:first-child{margin-top:0}
.detail .val{white-space:pre-wrap;word-break:break-word;
 font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px}
a{color:var(--accent);text-underline-offset:3px}
a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
header h1{overflow-wrap:anywhere}
header .brand{font-weight:700;color:var(--text);text-decoration:none;margin-right:auto}
header .brand:before{content:"";display:inline-block;width:10px;height:10px;border:3px double var(--accent);
 transform:rotate(45deg);margin:0 12px 0 3px;vertical-align:-2px}
header .btn,button,input,select{min-height:36px}
header form,select,input[type=text]{min-width:0;max-width:100%}
main{max-width:1232px;margin:auto;padding:20px 16px 40px}
main.wide{max-width:none}
h1,h2,h3,p{overflow-wrap:anywhere}
h1{font-size:26px;letter-spacing:-.02em;margin:0}
h2.sec{font-size:17px;color:var(--text);margin:24px 0 10px}
.context{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;margin:0 0 18px}
.context p{margin:4px 0 0;color:var(--muted)}
.tag{padding:9px 14px;line-height:1.55;border-radius:20px;overflow-wrap:anywhere}
.tag small{color:var(--muted);margin-left:7px}
.tag:hover,.btn:hover,.branch:hover,.branch:focus-visible{background:var(--tint);border-color:var(--accent)}
.tag.primary{font-weight:600;background:var(--tint);border-color:var(--line);color:var(--ink)}
.objlist a{padding:6px 12px}
.map{position:relative;display:grid;grid-template-columns:31% 1fr 31%;align-items:center;isolation:isolate;
 max-width:1100px;margin:0 auto;border:1px solid var(--border);border-radius:16px;
 background:radial-gradient(var(--border) .8px,transparent 1px) center/18px 18px var(--bg)}
.map svg{position:absolute;width:100%;height:100%;inset:0;z-index:-1;pointer-events:none}
.map path{stroke:var(--line);stroke-width:1.4;vector-effect:non-scaling-stroke;fill:none}
.branch{display:flex;align-items:center;justify-content:space-between;gap:6px;min-height:43px;
 border:1px solid var(--border);border-radius:9px;padding:8px 13px;background:var(--surface);
 color:var(--text);text-decoration:none;font-weight:600;box-shadow:0 2px 3px #142c4c08;overflow-wrap:anywhere}
.map .branch{margin:0 16px}
.branch b{font:600 14px ui-monospace,monospace;color:var(--accent);white-space:nowrap;margin-left:auto}
.branch:after{content:'›';font-size:18px;color:var(--accent);line-height:1}
.center{grid-column:2;grid-row:1/-1;display:grid;place-content:center;justify-self:center;gap:6px;
 color:white;background:#164f98;border-radius:50%;width:180px;height:180px;text-decoration:none;
 text-align:center;box-shadow:0 0 0 5px var(--bg),0 0 0 6px var(--line),0 8px 20px #142c4c22}
.center strong{display:-webkit-box;overflow:hidden;-webkit-line-clamp:3;-webkit-box-orient:vertical;
 font-size:17px;line-height:1.2;overflow-wrap:anywhere;max-width:145px}
.center small{color:#d8e9ff}
.center:hover{text-decoration:underline;background:#113d78}
.hint{color:var(--muted);font-size:13px;margin:14px 0;max-width:78ch}
.layout{display:grid;grid-template-columns:218px minmax(0,1fr);gap:24px}
.nav a{display:block;color:inherit;padding:8px 10px;border-radius:6px;text-decoration:none}
.nav a:hover,.nav a[aria-current]{background:var(--tint);color:var(--ink)}
.nav a[aria-current]{font-weight:bold}
.find{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.find input{flex:1;max-width:380px;min-width:110px}
.results{min-width:0}
.results .wrap,.rel .wrap{max-height:calc(100dvh - 260px);min-height:48px}
.wrap{border:1px solid var(--border);background:var(--surface)}
th button{border:0;padding:0;font:inherit;font-weight:600;background:none}
th button:hover{color:var(--accent)}
td a{display:block;font-weight:550;min-height:22px;max-width:100%;overflow:hidden;text-overflow:ellipsis}
tr:hover td{background:var(--tint)}
.rel td,.results td{white-space:normal;overflow-wrap:anywhere;min-width:78px;max-width:440px}
.rel td a,.results td a{min-width:75px}
.pager{flex-wrap:wrap}
.pager .cur{background:var(--ink);color:var(--surface)}
.rel{margin:22px 0 34px}
.rel h2 a{color:var(--accent)}
code,.val,.rn{font-family:ui-monospace,monospace}
#themeBtn{min-width:36px}
@media(max-width:820px){
 .map{display:flex;flex-direction:column;align-items:stretch;gap:8px;padding:12px}
 .map svg{display:none}
 .map .branch{margin:0;min-height:46px}
 .center{align-self:stretch;width:auto;height:auto;min-height:70px;border-radius:8px;box-shadow:none}
 .center strong{max-width:none}
 .layout{display:block}
 .nav nav{display:none}
 .nav select{width:100%;min-height:44px}
 header .brand+.btn{display:none}
 .results td a{min-height:30px}
 header{position:static}
 main{padding-top:14px}
 .pager{gap:4px}
 .pager a,.pager span{padding:6px}
 .results .wrap,.rel .wrap{max-height:72dvh}
}
@media(min-width:821px){.nav select{display:none}}
"""

THEME_INIT = ("<script>try{var t=localStorage.getItem('oc-theme');"
              "if(!t)t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';"
              "document.documentElement.dataset.theme=t;}catch(e){}</script>")

THEME_BTN = ("<button id=themeBtn type=button onclick='toggleTheme()' "
             "aria-label='Toggle dark/light' title='Toggle dark/light'>\u263e</button>")

JS = """
function toggleTheme(){
  var r=document.documentElement;
  var next=r.dataset.theme==='dark'?'light':'dark';
  r.dataset.theme=next;
  try{localStorage.setItem('oc-theme',next);}catch(e){}
  updateThemeBtn();
}
function updateThemeBtn(){
  var b=document.getElementById('themeBtn');
  if(b)b.textContent=document.documentElement.dataset.theme==='dark'?'\u2600':'\u263e';
}
function prefillWhere(el){
  var w=document.querySelector('input[name=where]');
  if(w){w.value='"'+el.dataset.col.replaceAll('"','""')+'" = ';w.focus();}
}
function resetFilter(btn){
  var f=btn.closest('form');
  var w=f.querySelector('input[name=where]');
  if(w)w.value='';
  f.submit();
}
document.addEventListener('DOMContentLoaded',updateThemeBtn);
"""


def page(title, body):
    return ("<!doctype html><html><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title>" + THEME_INIT
            + f"<style>{CSS}</style></head>"
            f"<body>{body}<script>{JS}</script></body></html>")


def explorer_header():
    return ("<header><a class=brand href='/'>Oracle Catalogue</a>"
            "<a class=btn href='/'>Tags</a><a class=btn href='/tables'>Browse tables</a>"
            + THEME_BTN + "</header>")


def render_tagcloud():
    builds = query("SELECT build,game,version,platform,kind FROM build_inventory "
                   "ORDER BY (build='linux-installed') DESC,build")
    groups = []
    for kind, title, rows in (
        ("hero", "Hero classes", query("SELECT DISTINCT hero_name AS key FROM hero ORDER BY hero_name")),
        ("campaign", "Campaigns", query("SELECT DISTINCT campaign AS key FROM tree ORDER BY campaign")),
        ("build", "Armalion", [b for b in builds if b["game"] == "Armalion"]),
        ("build", "Sacred builds", [b for b in builds if b["game"] != "Armalion" and
                                  b["kind"] not in ("server", "local variant", "historical logs only", "analysis variant")]),
    ):
        chips = []
        for row in rows:
            key = row["build"] if kind == "build" else row["key"]
            extra = ""
            if kind == "build":
                extra = f"<small>{html.escape(row['version'] or 'Unversioned')} · {html.escape(row['platform'])}</small>"
            style = "tag primary" if kind == "hero" or key == "linux-installed" else "tag"
            chips.append(f"<a class='{style}' href='{entity_url(kind, key)}'>{html.escape(key)}{extra}</a>")
        groups.append(f"<h2 class=sec>{title} <span class=count>{len(rows)}</span></h2>"
                      f"<div class=tagcloud>{''.join(chips)}</div>")
    return page("Oracle Catalogue", explorer_header() + "<main><h1>Explore relations</h1>"
                + "".join(groups) + "<p><a href='/view?obj=build_inventory'>All build records</a></p></main>")


def context(kind, key, display, action):
    info = kind.title() if key == display else f"{kind.title()} · {key}"
    if kind == "hero":
        origin = query("SELECT build,version,platform FROM hero_animation WHERE hero_name=? LIMIT 1", (key,))
        if origin:
            info += " · {build} · {version} · {platform}".format(**origin[0])
    return (f"<div class=context><div><h1>{html.escape(display)}</h1>"
            f"<p>{html.escape(info)}</p></div>{action}</div>")


def render_entity(kind, key, mode):
    display, record = entity_info(kind, key)
    rels = entity_rels(kind, key)
    counts = [relation_count(sql, params) for _, sql, params in rels]
    table = mode == "table"
    switch = "Visual view" if table else "Table view"
    dest = "visual" if table else "table"
    buttons = (f"<div><a class=btn href='{record}'>Source rows</a> "
               f"<a class=btn href='{entity_url(kind, key)}&amp;mode={dest}'>{switch}</a></div>")
    body = context(kind, key, display, buttons)
    if table:
        for index, ((label, sql, params), count) in enumerate(zip(rels, counts)):
            if not count:
                continue
            cols, rows = fetch(sql + " LIMIT ?", (*params, PREVIEW))
            href = relation_url(kind, key, index)
            body += (f"<section class=rel><h2 class=sec><a href='{href}'>{html.escape(label)}"
                     f" · {count:,} &rarr;</a></h2>{relation_table(cols, rows)}</section>")
            if count > PREVIEW:
                body += f"<a href='{href}'>View all {count:,} rows</a>"
        if not any(counts):
            body += "<p>No related records in this catalogue. Open Source rows to inspect the definition.</p>"
    else:
        body += entity_graph(kind, key, display, record, rels, counts)
    return page(f"{display} — relations", explorer_header() + "<main>" + body + "</main>")


def entity_graph(kind, key, display, record, rels, counts):
    # HTML anchors own the hit areas. The SVG is decorative and never intercepts clicks.
    nodes = [(i, label, count) for i, ((label, _, _), count) in enumerate(zip(rels, counts)) if count]
    half = (len(nodes) + 1) // 2
    height = max(5, half)
    wires, branches = [], []
    for pos, (index, label, count) in enumerate(nodes):
        side = pos >= half
        size = len(nodes) - half if side else half
        slot = pos - half if side else pos
        row = round((slot + .5) * height / size - .5)
        x = 70 if side else 30
        y = 100 * (row + .5) / height
        wires.append(f"<path d='M50 50 C50 {y} {x} {y} {x} {y}'/>")
        branches.append(f"<a class=branch style='grid-column:{3 if side else 1};grid-row:{row+1}' "
                        f"href='{relation_url(kind, key, index)}'><span>{html.escape(label)}</span>"
                        f"<b>{count:,}</b></a>")
    caption = display if len(display) <= 12 else f"{kind.title()} · {key}" if key.isdigit() else kind.title()
    center = (f"<a class=center href='{record}'><strong>{html.escape(caption)}</strong>"
              "<small>Source rows &rarr;</small></a>")
    return (f"<div class=map style='grid-template-rows:repeat({height},minmax(64px,auto))'>"
            f"<svg aria-hidden='true' viewBox='0 0 100 100' preserveAspectRatio='none'>{''.join(wires)}</svg>"
            + center + "".join(branches) + "</div>"
            + "<p class=hint>Choose a relation to follow its records. Counts show matching rows, not observed uses.</p>")


def cells(cols, row, obj=None):
    links = link_targets(cols, row, obj)
    result = []
    for col, value in zip(cols, row):
        if value is None:
            result.append("<td class=null>NULL</td>")
            continue
        text = str(value)
        shown = html.escape(text)
        if obj and len(text) > MAX_CELL:
            shown = html.escape(text[:MAX_CELL]) + "…"
        if col in links:
            shown = f"<a href='{links[col]}'>{shown or 'Open record'}</a>"
        result.append(f"<td>{shown}</td>")
    return "".join(result)


def relation_table(cols, rows):
    head = "".join(f"<th scope=col>{html.escape(c.replace('_', ' '))}</th>" for c in cols)
    body = "".join(f"<tr>{cells(cols, r)}</tr>" for r in rows)
    return (f"<div class=wrap><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{body}</tbody></table></div>")


HINTS = {
    "Quests": "Quest definitions in this class’s Ancaria and Underworld script trees. A definition does not imply eligibility or completion.",
    "Gear quest rules": "Positive enemy drop rules or collection callbacks for class-compatible or starting items in this hero’s script trees. Not guaranteed rewards.",
    "Animations": "A clip can occupy multiple motion slots. A model reference is not proof of playback.",
    "Spell animations": "Hero learn mask and spell selector. Rejected rider branches have no clip.",
    "Art animations": "Combat-art selector branches vary by weapon mode and riding state. Empty slots are not inferred.",
    "Textures": "Body defaults and item skin overrides are separate bindings. An unresolved texture has no archive link.",
    "Can equip": "The class gate allows these items. Level, slot and actor state are separate checks.",
}


def render_relation(kind, key, idx, page_no=1, search=""):
    display, _ = entity_info(kind, key)
    rels = entity_rels(kind, key)
    if not 0 <= idx < len(rels):
        raise ValueError("No such relation")
    label, sql, params = rels[idx]
    if search:
        cols, _ = fetch(sql + " LIMIT 0", params)
        term = f"?{len(params)+1}"
        match = " OR ".join(f"instr(lower({ident(c)}),lower({term}))" for c in cols)
        sql = f"SELECT * FROM ({sql}) WHERE {match}"
        params = (*params, search)
    count = relation_count(sql, params)
    pages = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
    page_no = min(page_no, pages)
    offset = (page_no - 1) * PAGE_SIZE
    cols, rows = fetch(sql + " LIMIT ? OFFSET ?", (*params, PAGE_SIZE, offset))
    back = f"<a class=btn href='{entity_url(kind, key)}'>&larr; Relation map</a>"
    nav, options = [], []
    for i, (other, _, _) in enumerate(rels):
        current = " aria-current=page" if idx == i else ""
        href = relation_url(kind, key, i)
        nav.append(f"<a{current} href='{href}'>{html.escape(other)}</a>")
        selected = " selected" if idx == i else ""
        options.append(f"<option value='{href}'{selected}>{html.escape(other)}</option>")
    hint = HINTS.get(label, "")
    if label == "Quests" and kind == "campaign":
        hint = "Each row is one quest in one script tree."
    if label == "Animations" and kind == "spell":
        hint = "Learnable spell and combat-art selectors only. A rejected or unresolved branch has no clip."
    if label == "Quests" and kind == "item":
        hint = "Positive enemy drop rules or pickup callbacks, grouped by script tree and quest ID."
    base = relation_url(kind, key, idx)
    pager = pager_html(base + f"&amp;q={url(search)}", page_no, pages)
    clear = f"<a class=btn href='{base}'>Clear</a>" if search else ""
    find = (f"<form class=find action='/rel'><input type=hidden name=kind value='{kind}'>"
            f"<input type=hidden name=key value='{html.escape(key)}'><input type=hidden name=i value='{idx}'>"
            f"<input type=search aria-label='Search relation' name=q placeholder='Find a name, ID or value…' value='{html.escape(search)}'>"
            f"<button>Search</button>{clear}</form>") if search or count > PREVIEW else ""
    summary = f"{offset+1:,}–{offset+len(rows):,} of {count:,}" if rows else "No records for this selection."
    body = (context(kind, key, display, back) + "<div class=layout><aside class=nav>"
            f"<nav aria-label='Relations'>{''.join(nav)}</nav>"
            f"<select aria-label='Relations' onchange='location.href=this.value'>{''.join(options)}</select></aside>"
            f"<div class=results><h2>{html.escape(label)} <span class=count>{summary}</span></h2>"
            + (f"<p class=hint>{hint}</p>" if hint else "") + find + pager
            + (relation_table(cols, rows) if rows else "") + pager + "</div></div>")
    return page(f"{label} — {display}", explorer_header() + "<main>" + body + "</main>")


# ---------------------------------------------------------- table browser ----

def topbar(objs, cur_obj, search, where=""):
    opts = "".join(
        f"<option value='{html.escape(o['name'], True)}'"
        + (" selected" if o["name"] == cur_obj else "")
        + f">{html.escape(o['type'])} · {html.escape(o['name'])}</option>"
        for o in objs)
    return (
        "<header>"
        "<h1><a style='color:inherit;text-decoration:none' href=/>Oracle "
        "Catalogue</a></h1>"
        "<a class=btn href='/tables'>Tables</a>"
        "<form method=get action=/view style='display:flex;gap:8px;flex-wrap:wrap'>"
        f"<select aria-label='Table or view' name=obj onchange='resetFilter(this)'>{opts}</select>"
        f"<input type=text name=where aria-label='WHERE filter' value='{html.escape(where)}' "
        "placeholder='WHERE clause (e.g. type=5145)'>"
        "<button type=submit>View</button>"
        "<button type=button onclick='resetFilter(this)' "
        "title='Clear the WHERE filter'>Reset</button></form>"
        "<form method=get action=/tables>"
        "<input type=text name=q placeholder='Search objects…' "
        f"value='{html.escape(search, True)}'></form>"
        + THEME_BTN + "</header>")


def render_tables(objs, search):
    if search:
        s = search.lower()
        objs = [o for o in objs if s in o["name"].lower()]
    links = "".join(
        f"<a class='{o['type']}' href='/view?obj={url(o['name'])}'>"
        f"{html.escape(o['name'])}</a>" for o in objs)
    body = (topbar(objs, "", search)
            + f"<main><div class='count'>{len(objs)} objects"
            + (f" matching &lsquo;{html.escape(search)}&rsquo;" if search else "")
            + f"</div><div class='objlist'>{links or '<i>no match</i>'}</div>"
            + "<p><a class=btn href=/>← Tag cloud</a></p></main>")
    return page("Oracle Catalogue — tables", body)


def row_link(obj, where, off):
    href = f"/row?obj={url(obj)}&off={off}"
    if where:
        href += f"&where={url(where)}"
    return href


def render_view(obj, where, page_no):
    objs = load_objects_safe()
    if obj not in _valid_objects:
        return page("Not found", topbar(objs, "", "")
                    + "<div class=err>Unknown object "
                    f"<code>{html.escape(obj)}</code>.</div>")
    q = f"SELECT * FROM {ident(obj)}"
    if where:
        if ";" in where:
            return page("Error", topbar(objs, obj, "", where)
                        + "<div class=err>WHERE clause may not contain ';'.</div>")
        q += f" WHERE {where}"
    try:
        total = query(f"SELECT COUNT(*) AS n FROM ({q})")[0]["n"]
        page_no = min(page_no, max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE))
        cols, rows = fetch(f"{q} LIMIT ? OFFSET ?",
                           (PAGE_SIZE, (page_no - 1) * PAGE_SIZE))
    except sqlite3.Error as exc:
        return page("Query error", topbar(objs, obj, "")
                    + f"<div class=err>{html.escape(str(exc))}</div>")
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    head = "<th class=rn>#</th>" + "".join(
        f"<th><button data-col='{html.escape(c, True)}' onclick='prefillWhere(this)' "
        f"title='Click to filter'>{html.escape(c)}</button></th>"
        for c in cols)
    base_off = (page_no - 1) * PAGE_SIZE
    body_rows = []
    for i, r in enumerate(rows):
        off = base_off + i
        rn = f"<td class=rn><a href='{row_link(obj, where, off)}'>{off + 1}</a></td>"
        body_rows.append("<tr>" + rn + cells(cols, r, obj) + "</tr>")
    table = (f"<div class=wrap><table><thead><tr>{head}</tr></thead>"
             f"<tbody>{''.join(body_rows) or '<tr><td><i>no rows</i></td></tr>'}"
             f"</tbody></table></div>")
    pager = pager_html(f"/view?obj={url(obj)}&amp;where={url(where)}", page_no, pages)
    note = ("<p class=hint>These adjacent resource slots match the retained strings, "
            "but their interpretation as a book title and body is unverified.</p>"
            if obj == "item_book_text" else "")
    body = (topbar(objs, obj, "", where) + "<main class=wide>" + note
            + f"<p><code>{html.escape(obj)}</code> — {total:,} rows"
            + (f", showing {(page_no-1)*PAGE_SIZE+1}–{min(page_no*PAGE_SIZE,total)}"
               if total else "")
            + "</p>" + pager + table + pager + "</main>")
    return page(obj, body)


def render_row(obj, where, off):
    objs = load_objects_safe()
    if obj not in _valid_objects:
        return page("Not found", topbar(objs, "", "")
                    + "<div class=err>Unknown object "
                    f"<code>{html.escape(obj)}</code>.</div>")
    q = f"SELECT * FROM {ident(obj)}"
    if where:
        if ";" in where:
            return page("Error", topbar(objs, obj, "")
                        + "<div class=err>WHERE clause may not contain ';'.</div>")
        q += f" WHERE {where}"
    try:
        cols, rows = fetch(f"{q} LIMIT 1 OFFSET ?", (off,))
    except sqlite3.Error as exc:
        return page("Query error", topbar(objs, obj, "")
                    + f"<div class=err>{html.escape(str(exc))}</div>")
    if not rows:
        return page("Row", topbar(objs, obj, "")
                    + f"<div class=err>No row at offset {off}.</div>")
    targets = link_targets(cols, rows[0], obj)
    blocks = []
    for c, value in zip(cols, rows[0]):
        text = "NULL" if value is None else html.escape(str(value))
        if c in targets and value is not None:
            text = f"<a href='{targets[c]}'>{text or 'Open record'}</a>"
        blocks.append(f"<h3>{html.escape(c)}</h3><div class=val>{text}</div>")
    back = f"/view?obj={url(obj)}&amp;page={off//PAGE_SIZE+1}&amp;where={url(where)}"
    body = (topbar(objs, obj, "", where)
            + f"<main><p><a href='{back}'>&larr; back to {html.escape(obj)}</a> · row {off + 1}</p>"
            + f"<div class=detail>{''.join(blocks)}</div></main>")
    return page(f"{obj} row {off + 1}", body)


def pager_html(base, page_no, pages):
    if pages <= 1:
        return ""

    def link(p, label, cls=""):
        href = f"{base}&amp;page={p}"
        return f"<a class='{cls}' href='{href}'>{label}</a>"

    parts = [link(1, "&laquo; first") if page_no > 1 else "<span>&laquo; first</span>"]
    if page_no > 1:
        parts.append(link(page_no - 1, "&lsaquo; prev"))
    parts.append(f"<span class=cur>{page_no} / {pages}</span>")
    if page_no < pages:
        parts.append(link(page_no + 1, "next &rsaquo;"))
    parts.append(link(pages, "last &raquo;") if page_no < pages
                 else "<span>last &raquo;</span>")
    return "<div class=pager>" + "".join(parts) + "</div>"


# ------------------------------------------------------------------ server --

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        obj = (qs.get("obj", [""])[0]).strip()
        where = (qs.get("where", [""])[0]).strip()
        search = (qs.get("q", [""])[0]).strip()
        kind = (qs.get("kind", [""])[0]).strip()
        name = (qs.get("name", [""])[0]).strip()
        mode = (qs.get("mode", ["visual"])[0]).strip()
        try:
            page_no = max(1, int(qs.get("page", ["1"])[0]))
        except ValueError:
            page_no = 1
        try:
            off = max(0, int(qs.get("off", ["0"])[0]))
        except ValueError:
            off = 0
        try:
            if u.path in ("/", ""):
                body = render_tagcloud()
            elif u.path == "/tables":
                body = render_tables(load_objects_safe(), search)
            elif u.path in ("/entity", "/rel"):
                key = qs.get("key", [name])[0].strip()
                if u.path == "/entity":
                    body = render_entity(kind, key, mode)
                else:
                    body = render_relation(kind, key, int(qs.get("i", ["-1"])[0]), page_no, search)
            elif u.path == "/view":
                body = render_view(obj, where, page_no)
            elif u.path == "/row":
                body = render_row(obj, where, off)
            else:
                self.send_error(404)
                return
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (ValueError, OverflowError):
            self.send_error(404, "Unknown catalogue entry or relation")
        except sqlite3.Error as exc:
            self.send_error(500, "Catalogue query failed", str(exc))
        except BrokenPipeError:
            pass

    def log_message(self, *args):
        pass


def main():
    global DB_PATH
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("db", nargs="?", help="path to catalogue.sqlite")
    ap.add_argument("--db", help="path to catalogue.sqlite (overrides positional)")
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--no-open", action="store_true", help="do not open a browser")
    args = ap.parse_args()
    DB_PATH = args.db or default_db()
    if not os.path.exists(DB_PATH):
        sys.exit(f"catalogue not found: {DB_PATH}")
    load_objects()
    srv_url = f"http://127.0.0.1:{args.port}/"
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Oracle catalogue viewer: {srv_url}\nDB: {os.path.abspath(DB_PATH)}")
    print("Read-only. Ctrl-C to stop.")
    if not args.no_open:
        threading.Timer(0.4, lambda: webbrowser.open(srv_url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()