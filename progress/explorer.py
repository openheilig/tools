"""Browse the OpenHeilig portable relations snapshot locally. Python 3.11+."""

import argparse
import gzip
import hashlib
import sqlite3
import tempfile
import webbrowser
from contextlib import closing, contextmanager
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

ARCHIVE = 'openheilig-relations.sqlite.gz'
RESEARCH = Path(__file__).resolve().parent.parent.parent / 'research'
SHA256 = '915924b9383090f7b98b71a619c43c71fb4ec97d75b3b803b3a04ea5da4c36f9'
LIMIT = 30
# Ship the six authored cross-build correspondences with this
# snapshot so the downloaded script works alone. Tests check semantics.json.
BUILDS = ('linux1002', 'win228eng', 'gold228-rus')
MATCHES = {
    'StartQuest lifecycle': (0x0825E2F2, 0x0046C160, 0x0046C540),
    'Finish quest lifecycle': (0x0825FFE2, 0x0046CBE0, 0x0046CFC0),
    'Ground-press fallback command': (0x080C6348, 0x006172C0, 0x00617640),
    'Held-steering arithmetic': (0x08249872, 0x004FB7E0, 0x004FBBF0),
    'Stair command remapping': (0x080C6172, 0x00617030, 0x006173B0),
    'Mesh UV stream and diagonal offset': (0x08106E7A, 0x0040CA20, 0x0040CB60),
}
ROLES = {(b, a): role for role, addresses in MATCHES.items() for b, a in zip(BUILDS, addresses)}


@contextmanager
def database(path):
    # Open only the verified copy, even if the input file is replaced during startup.
    with tempfile.TemporaryDirectory(prefix='openheilig-') as folder:
        copy = Path(folder) / 'snapshot.sqlite'
        opener = gzip.open if path.suffix == '.gz' else open
        digest = hashlib.sha256()
        with opener(path, 'rb') as src, copy.open('xb') as out:
            while block := src.read(1024 * 1024):
                if out.tell() + len(block) > 128 * 1024 * 1024:
                    raise ValueError('Snapshot exceeds the expected size')
                digest.update(block)
                out.write(block)
        if digest.hexdigest() != SHA256:
            raise ValueError('Expected the matching sanitized OpenHeilig relations snapshot')
        yield copy.as_uri() + '?mode=ro&immutable=1'


def fold(text):
    return text.casefold().replace('ä', 'ae').replace('ö', 'oe').replace('ü', 'ue')


@contextmanager
def connect(uri):
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.create_function('fold', 1, fold, deterministic=True)
        yield db


STYLE = """
.graph{position:relative;display:grid;grid-template-columns:29% 42% 29%;align-items:center;margin:16px 0 24px;padding:0 2%;background:radial-gradient(ellipse at center,#203547,#121c26 75%);border:1px solid #334956;border-radius:10px}
.graph svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;fill:none;stroke-width:1.6}
.graph path{vector-effect:non-scaling-stroke;stroke:#488988}
.graph path.right{stroke:#ad8955}
.graph a{display:block;position:relative;background:#172832;padding:9px 14px;border:1px solid #488988;border-radius:6px;overflow-wrap:anywhere}
.graph .right a{border-color:#ad8955;color:#f1ce92}
.graph a:active,.graph a:focus-visible{background:#294758;border-color:currentColor;text-decoration:none}
@media(hover:hover) and (pointer:fine){.graph a:hover{background:#294758;border-color:currentColor;text-decoration:none}}
.graph small{display:block;font:12px system-ui;letter-spacing:.06em;margin-bottom:3px}
.graph .hub{grid-column:2;justify-self:center;text-align:center;border-radius:50%;width:156px;max-width:95%;aspect-ratio:1;display:grid;align-content:center;color:#f1ce92;border:1px solid #c39961;box-shadow:0 0 0 6px #15212b,0 0 0 7px #836e4b;background:#10171e;padding:5px}
.graph .hub strong{font:18px Georgia,serif}.hub small:last-child{margin:8px 0 0;color:#86dcd7}
.graph .branch{min-width:0;font:16px ui-monospace,monospace}
.graph .branch a:before{content:"";position:absolute;top:calc(50% - 4px);right:-5px;width:8px;height:8px;border-radius:50%;background:currentColor}
.graph .right a:before{left:-5px}
#records{scroll-margin:12px}.maphead{display:flex;align-items:baseline;justify-content:space-between}
*{box-sizing:border-box}body{margin:0;background:#10171e;color:#edf1ef;font:16px/1.5 system-ui,sans-serif}
main,header{max-width:1120px;margin:auto;padding:0 4%}header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;padding-top:22px;border-bottom:1px solid #394652}
header b{font: bold 20px Georgia,serif;color:#f1ce92;letter-spacing:.025em}nav,form,.pager{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center}nav a{padding:14px 0;color:#c4cfd5}nav [aria-current]{color:#f1ce92;box-shadow:inset 0 -2px}
main{padding-bottom:60px}h1,h2{font:normal clamp(30px,4vw,48px)/1.12 Georgia,serif;margin:30px 0 12px;overflow-wrap:anywhere}h2{font-size:25px}p,small{color:#b4c3cd}p{max-width:78ch;margin:8px 0 18px}a{color:#86dcd7;text-decoration:none}a:hover{text-decoration:underline}:focus-visible{outline:3px solid #f3bf6b;outline-offset:2px}
.stats,.pair{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;margin-top:24px}.stats div{border-top:1px solid #52616a;padding-top:10px}.stats strong{font:36px Georgia;color:#f1ce92;display:block}.pair{grid-template-columns:1fr 1fr}.pair section{min-width:0}meter{width:100%;height:14px;accent-color:#86dcd7}meter::-webkit-meter-optimum-value{background:#75cac5}
.scroll{overflow:auto}table{width:100%;text-align:left;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}td,th{padding:10px 12px;border-bottom:1px solid #2c3944}th{font-size:13px;color:#bdcbd5;background:#1a2530}tr:hover{background:#19232c}td a,code{font:15px ui-monospace,monospace}form,.pager{margin:20px 0}input,select,button{background:#192632;border:1px solid #4f6576;color:inherit;padding:10px;font:inherit;border-radius:4px;max-width:100%}input{flex:1;min-width:140px}button{background:#f1ce92;color:#182128;font-weight:600;cursor:pointer}
@media(max-width:720px){.pair{grid-template-columns:1fr;gap:0}.stats{gap:8px}.stats strong{font-size:24px}nav{gap:12px;font-size:14px}.graph{display:flex;flex-direction:column;padding:14px;gap:12px}.graph svg{display:none}.graph .branch{width:95%;border-left:1px solid #488988;padding-left:14px}.graph .branch a:before{left:-5px}.graph .hub{margin-bottom:6px;width:100%;aspect-ratio:auto;border-radius:6px}.graph .right{border-color:#ad8955}input{flex-basis:100%}td,th{padding:9px 7px}}
table{white-space:normal}td{overflow-wrap:anywhere}td[data-field="Procedures"] a{display:inline-block;max-width:100%;margin:4px 0}
.graph .hub{width:192px}.branch{padding-block:5px}
.search{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:12px;align-items:end;margin:24px 0}
.search:has(select){grid-template-columns:minmax(0,1fr) clamp(15em,21vw,18em) auto auto}
.search label{display:grid;gap:7px;min-width:0;color:#c4cfd5;line-height:1.4}
.search :is(input,select,button,a){min-width:0;height:var(--field-height,46px);padding:0 14px;border:1px solid #536979;border-radius:6px;font:inherit;line-height:1.3}
.search :is(input,select){width:100%;color:#edf1ef;background:#192632;caret-color:#86dcd7}
.search select{cursor:pointer}
@media not (forced-colors:active){
.search label:has(select){position:relative}
.search select{appearance:none;padding-right:2.5em}
.search label:has(select)::after{content:"";position:absolute;right:1.1em;bottom:calc(var(--field-height,46px) / 2);width:.48em;height:.48em;border:solid currentColor;border-width:0 2px 2px 0;transform:translateY(25%) rotate(45deg);pointer-events:none}
}
.search :is(input,select):focus{background:#1d3040;border-color:#86dcd7}
.search :is(button,a){display:grid;place-items:center;padding-inline:1.2em;white-space:nowrap;font-weight:600}
.search button{background:#86dcd7;color:#10171e;border-color:transparent}
.search a{color:#c4cfd5;text-decoration:none}
.search [aria-invalid=true]{border-color:#f1ce92}
[role=alert]{color:#f1ce92}
@media(hover:hover) and (pointer:fine){
.search :is(input,select):hover{border-color:#86dcd7}
.search button:hover{background:#a3ebe5}
.search a:hover{color:#edf1ef;background:#243746;border-color:#86dcd7}
}
.search button:active{background:#67c4bd}
.search a:active{background:#294758}
@media(prefers-reduced-motion:no-preference){
.search :is(input,select,button,a),.graph a{transition:background-color 130ms ease-out,border-color 130ms ease-out,color 130ms ease-out}
}
@media(max-width:760px){
.search,.search:has(select){grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.search label{grid-column:1/-1}
}
@media(max-width:720px){
.scroll table:has(th:nth-child(4)) thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
.scroll table:has(th:nth-child(4)) :is(tbody,tr){display:block}
.scroll table:has(th:nth-child(4)) tr{padding:10px 0;border-bottom:1px solid #394652}
.scroll table:has(th:nth-child(4)) td{display:block;border:0;padding:4px 6px}
.scroll table:has(th:nth-child(4)) td:before{content:attr(data-field);display:block;font:13px system-ui;color:#b4c3cd}
.graph .hub{width:100%}
}
"""


def link(path, label, **args):
    return f'<a href="{path}?{escape(urlencode(args))}">{escape(str(label))}</a>'


def function(build, address, variant='original'):
    return link('/function', f'0x{address:08X}', build=build, address=address, variant=variant)


def label(db, kind, key, scope='', fallback=None):
    row = db.execute(
        'SELECT label FROM labels WHERE kind=? AND scope=? AND id=? ORDER BY label LIMIT 1',
        (kind, str(scope), key),
    ).fetchone()
    if row:
        return f'{row[0]} · {key}'
    if fallback is not None:
        return fallback
    if kind == 'texture':
        return f'Unnamed texture slot · {key}'
    if kind == 'material':
        return f'Unnamed material · {key}'
    return str(key)


def script_label(db, kind, tree, key):
    if kind == 'procedure' and key == 0:
        return 'No procedure · 0'
    direct = label(db, kind, key, tree, '')
    if direct:
        return direct
    source, prefix = ('quest_hook', 'Entry hook') if kind == 'quest' else ('spawn_slot', 'Placeholder')
    context = label(db, source, key, tree, '')
    return f'{prefix}: {context}' if context else f'{kind.title()} {key}'


def procedure(db, tree, vector):
    if vector is None or vector == 0:
        return '—'
    return link('/procedure', script_label(db, 'procedure', tree, vector), tree=tree, vector=vector)


def table(headers, rows, empty='No records in this snapshot.'):
    fields = headers.split('|')
    body = ''.join(
        '<tr>' + ''.join(f'<td data-field="{escape(field)}">{x if x is not None else "—"}</td>'
                         for field, x in zip(fields, row, strict=True)) + '</tr>' for row in rows
    )
    if not body:
        return f'<p>{empty}</p>'
    head = ''.join(f'<th>{escape(h)}</th>' for h in fields)
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def overview(db):
    def count(query):
        return db.execute('SELECT count(*) FROM ' + query).fetchone()[0]

    total = count("functions WHERE variant='original'")
    stats = [(total, 'Original records'), (count('edges'), 'Text references'), (count('builds'), 'Builds')]
    result = '<h1>Research Explorer</h1><p>Follow a function across builds or trace a quest through its scripts. Search Names for catalogue labels, script identifiers and research findings.</p>'
    result += (
        '<div class="stats">'
        + ''.join(f'<div><strong>{n:,}</strong>{label}</div>' for n, label in stats)
        + '</div>'
    )
    result += '<div class="pair">'
    for title, source, levels in [
        (
            'Linux gameplay functions',
            'progress_owner WHERE excluded IS NULL',
            [
                (0, 'Recovered'),
                (1, 'Identified'),
                (2, 'Mapped'),
                (3, 'Understood'),
                (4, 'Verified'),
                (5, 'Specified'),
            ],
        ),
        (
            'Engine behaviors',
            'progress_behaviour WHERE 1',
            [
                (0, 'Assessed'),
                (1, 'Partial'),
                (2, 'Functional'),
                (3, 'Integrated'),
                (4, 'Regression tested'),
                (5, 'Retail verified'),
            ],
        ),
    ]:
        n = count(source)
        rows = []
        for threshold, label in levels:
            value = count(source + f' AND level >= {threshold}')
            rows.append((label, f'{value:,}', f'<meter min="0" max="{n}" value="{value}"></meter>'))
        result += f'<section><h2>{title}</h2>' + table(f'Threshold|Of {n:,}|Share', rows) + '</section>'
    named = count("progress_identity WHERE grade='S1b'")
    result += f'</div><p>Counts include higher grades and inferred assessments. Recovery does not mean game completion. Of the identified Linux functions, {named:,} have a documented purpose.</p>'
    result += '<h2>Cross-build references</h2><p>Six documented correspondences. Select an address to explore its neighbors. Equal addresses alone do not establish identity.</p>'
    result += table(
        'Role|' + '|'.join(BUILDS),
        (
            (role, *(function(b, a) for b, a in zip(BUILDS, addresses)))
            for role, addresses in MATCHES.items()
        ),
    )
    result += '<h2>Original exports</h2>' + table(
        'Build|Records|With text|Warnings|Unavailable',
        (
            (link('/functions', b, build=b), f'{n:,}', f'{n - missing:,}', warnings, missing)
            for b, n, warnings, missing in db.execute(
                "SELECT build,count(*),sum(availability='warned'),sum(availability='unavailable') FROM functions WHERE variant='original' GROUP BY build"
            )
        ),
    )
    return (
        result
        + '<p>Text counts include warnings. Supplements are separate variants. The archive contains no function bodies.</p>'
    )


def number(value):
    n = int(value, 16 if value.lower().startswith('0x') else 10)
    if not 0 <= n <= 0xFFFFFFFF:
        raise ValueError
    return n


def relation_map(kind, key, left, right):
    """Keep the original catalogue's SVG wiring separate from keyboard-accessible links."""
    height = max(3, min(6, max(len(left), len(right))))
    paths, branches = [], []
    for side, nodes in enumerate((left, right)):
        visible = nodes[:6]
        for i, (caption, anchor) in enumerate(visible):
            row = round((i + 0.5) * height / len(visible) - 0.5)
            y = (row + 0.5) * 100 / height
            x = 70 if side else 30
            style = 'right' if side else 'left'
            bend = 63 if side else 37
            paths.append(f'<path class="{style}" d="M50 50 C{bend} 50 {bend} {y} {x} {y}"/>')
            card = anchor.replace('>', f'><small>{escape(caption)}</small>', 1)
            branches.append(
                f'<div class="branch {style}" style="grid-column:{1 + 2 * side};grid-row:{row + 1}">{card}</div>'
            )
    if not branches:
        return '<p>No linked records in this snapshot.</p>'
    total = len(left) + len(right)
    return (
        f'<div class="maphead" id="map"><small>{len(branches)} of {total} links</small>'
        '<a href="#records">Table view ↓</a></div>'
        f'<div class="graph" style="grid-template-rows:repeat({height},minmax(84px,1fr))">'
        f'<svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none">{"".join(paths)}</svg>'
        f'<a class="hub" style="grid-row:1/{height + 1}" href="#records"><small>{escape(kind)}</small>'
        f'<strong>{escape(str(key)).replace("_", "_<wbr>")}</strong><small>Source rows ↓</small></a>{"".join(branches)}</div>'
        '<div id="records"><a href="#map">↑ Visual map</a></div>'
    )


def heroes(db, args):
    hero = number(args.get('hero', '8'))
    ids = [r[0] for r in db.execute('SELECT DISTINCT hero_type FROM hero_body ORDER BY hero_type')]
    if hero not in ids:
        raise ValueError
    out = '<h1>Hero relations</h1><p>Choose a hero to explore campaign trees, motion slots and starting skills.</p>'
    out += '<nav aria-label="Heroes">' + ''.join(
        f'<a href="/heroes?hero={h}"' + (' aria-current="page"' if h == hero else '')
        + f'>{escape(label(db, "hero", h))}</a>' for h in ids
    ) + '</nav>'
    trees = db.execute(
        'SELECT tree,campaign,count(*) FROM hero_quest WHERE hero_type=? GROUP BY tree,campaign ORDER BY tree',
        (hero,),
    ).fetchall()
    bodies = db.execute(
        'SELECT body,model,count(*),count(DISTINCT animation) FROM hero_animation WHERE hero_type=? GROUP BY body,model ORDER BY body',
        (hero,),
    ).fetchall()
    left = [(f'{c.title()} · tree {t}', link('/quests', f'{n} quests', tree=t)) for t, c, n in trees]
    right = [
        (f'{label(db, "body", b)} · {clips} clips', link('/animations', f'{n} motions', body=b))
        for b, _, n, clips in bodies
    ]
    assets_by_body = []
    for body, model, skin in db.execute('SELECT type,model,skin FROM entity WHERE hero_type=? ORDER BY type', (hero,)):
        form = label(db, 'body', body)
        right.append((form, model_link(db, model)))
        bindings, rows = appearance(db, model, skin)
        right.extend(bindings)
        assets_by_body.extend((escape(form), model_link(db, model), *row) for row in rows)
    out += relation_map('Hero', label(db, 'hero', hero), left, right)
    out += '<h2>Body textures</h2>' + table('Form|Model|Binding|Texture', assets_by_body)
    out += table(
        'Campaign|Tree|Quest declarations', ((c, link('/quests', t, tree=t), n) for t, c, n in trees)
    )
    out += table(
        'Body|Model|Motions|Distinct clips',
        (
            (link('/animations', label(db, 'body', b), body=b), model_link(db, model), n, clips)
            for b, model, n, clips in bodies
        ),
    )
    return (
        out
        + '<h2>Starting skills</h2>'
        + table(
            'Slot|Skill|Source',
            (
                (slot, escape(label(db, 'skill', skill)), src)
                for slot, skill, src in db.execute(
                    'SELECT slot,skill,source FROM hero_skill WHERE hero_type=? ORDER BY slot', (hero,)
                )
            ),
        )
    )


def function_role(db, build, address):
    role = ROLES.get((build, address)) or label(db, 'function', address, build, '')
    if role:
        return role
    slot = label(db, 'vtable_slot', address, build, '')
    return f'Vtable slot: {slot}' if slot else ''


def node(db, args):
    b, a, v = args['build'], number(args['address']), args.get('variant', 'original')
    row = db.execute(
        'SELECT size,availability,first_line,last_line FROM functions WHERE build=? AND address=? AND variant=?',
        (b, a, v),
    ).fetchone()
    if not row:
        raise ValueError
    title = escape(function_role(db, b, a) or 'Native function')
    out = f'<h1>{title}</h1><p>{b} · 0x{a:08X} · {v} · {row[0]} bytes · {row[1]} · lines {row[2]}–{row[3]}</p>'
    for (purpose,) in db.execute(
        "SELECT label FROM labels WHERE kind='purpose' AND scope=? AND id=?", (b, a)
    ):
        out += f'<p>{escape(purpose)}</p>'
    if title in MATCHES:
        out += 'Compare: ' + ' · '.join(
            build + ' ' + function(build, addr) for build, addr in zip(BUILDS, MATCHES[title])
        )
    variants = [
        link('/function', other, build=b, address=a, variant=other)
        for (other,) in db.execute(
            'SELECT variant FROM functions WHERE build=? AND address=? AND variant<>?', (b, a, v)
        )
    ]
    if variants:
        out += '<p>Other variants: ' + ' · '.join(variants) + '</p>'
    out += '<h2>Reference graph</h2><p>Text references, not confirmed calls. Incoming links target this address; outgoing links use the selected variant.</p>'
    incoming = db.execute(
        'SELECT caller,variant,line FROM edges WHERE build=? AND target=? ORDER BY caller,variant,line',
        (b, a),
    )
    outgoing = db.execute(
        "SELECT target,'original',line FROM edges WHERE build=? AND caller=? AND variant=? ORDER BY target,line",
        (b, a, v),
    )
    groups, rows = [], []
    for direction, edges in [('Caller', incoming), ('Callee', outgoing)]:
        lines = {}
        for addr, variant, line in edges:
            lines.setdefault((addr, variant), []).append(str(line))
        group = []
        for (addr, variant), refs in lines.items():
            anchor = function(b, addr, variant)
            role = function_role(db, b, addr)
            group.append((f'{direction} · {role or "line " + refs[0]}', anchor))
            rows.append((direction, escape(role), anchor, variant, ', '.join(refs)))
        groups.append(group)
    out += relation_map(b, f'0x{a:08X}', *groups)
    out += table('Direction|Role|Address|Variant|Reference lines', rows)
    info = db.execute(
        'SELECT classification FROM annotations WHERE build=? AND address=?', (b, a)
    ).fetchone()
    if info:
        out += '<h2>Original assessment</h2>' + info[0]
    if b == 'linux1002':
        out += '<h2>Linux evidence</h2>' + table(
            'System|Level|Review|Exclusion',
            db.execute(
                'SELECT system,level,review,excluded FROM progress_owner WHERE build=? AND address=?',
                (b, a),
            ),
        )
        out += table(
            'Linked behavior|Level|Mode',
            db.execute(
                'SELECT behaviour,level,mode FROM progress_link JOIN progress_behaviour USING(behaviour) WHERE address=?',
                (a,),
            ),
            'No linked engine behaviors recorded.',
        )
    return out


def script(db, args):
    tree, vec = number(args['tree']), number(args['vector'])
    row = db.execute(
        'SELECT quest_id,start,length FROM procedure WHERE tree=? AND vector=?', (tree, vec)
    ).fetchone()
    if not row:
        raise ValueError
    quest = 'No owning quest'
    if row[0] >= 0:
        quest = f'Quest {row[0]}'
        if db.execute('SELECT 1 FROM hero_quest WHERE tree=? AND quest_id=?', (tree, row[0])).fetchone():
            quest = link('/quests', script_label(db, 'quest', tree, row[0]), tree=tree, q=row[0])
    name = script_label(db, 'procedure', tree, vec)
    heading = escape(name).replace('_', '_<wbr>')
    out = f'<h1>{heading}</h1><p>Tree {tree} · {quest} · offset {row[1]} · {row[2]} bytes</p>'
    tables = ''
    sides = [[], []]
    for title, key in [('Calls', 'caller'), ('Called by', 'callee')]:
        edges = db.execute(
            f'SELECT caller,callee,file,offset,opcode FROM procedure_edge WHERE tree=? AND {key}=? ORDER BY file,offset',
            (tree, vec),
        )
        edges = edges.fetchall()
        for caller, callee, _, offset, _ in edges:
            target = callee if key == 'caller' else caller
            if target:
                sides[int(key == 'caller')].append((f'{title} · {offset}', procedure(db, tree, target)))
        tables += f'<h2>{title}</h2>' + table(
            'Caller|Callee|File|Offset|Opcode',
            (
                (procedure(db, tree, c), procedure(db, tree, t), file, offset, op)
                for c, t, file, offset, op in edges
            ),
            'No outgoing calls recorded.' if key == 'caller' else 'No incoming calls recorded.',
        )
    return out + relation_map(f'Tree {tree}', name, *sides) + tables


PAGES = {
    '/': 'Overview',
    '/names': 'Names',
    '/heroes': 'Heroes',
    '/creatures': 'Creatures',
    '/npcs': 'NPCs',
    '/equipment': 'Equipment',
    '/functions': 'Functions',
    '/quests': 'Quests',
    '/items': 'Items',
    '/animations': 'Animations',
    '/models': 'Models',
    '/textures': 'Textures',
    '/materials': 'Materials',
}


def model_link(db, model):
    return link('/models', label(db, 'model', model), id=model)


def texture_link(db, texture):
    return link('/textures', label(db, 'texture', texture), id=texture) if texture is not None else '—'


def material_link(db, model, material):
    return link('/materials', label(db, 'material', material, model), model=model, id=material)


def appearance(db, model, skin):
    """Return graph edges and all bindings, keeping overridden defaults visible."""
    edges, rows = [], []
    if skin:
        if db.execute('SELECT 1 FROM texture WHERE id=?', (skin,)).fetchone():
            override = texture_link(db, skin)
            edges.append(('Skin override', override))
            rows.append(('Skin override', override))
        else:
            rows.append(('Unresolved override', skin))
    for node, tex, embedded, loose, replayed in db.execute(
        'SELECT node,texture_id,embedded_bytes,loose_present,replayed FROM model_texture WHERE model=? ORDER BY node',
        (model,),
    ):
        source = f'Node {node} · ' + ('Replaced default' if skin else 'Model default')
        if tex is not None:
            value = texture_link(db, tex)
            if not skin:
                edges.append((source, value))
        else:
            status = ('Not replayed' if not replayed else 'Embedded' if embedded else
                      'Loose' if loose else 'Unresolved')
            value = escape(label(db, 'lookup', node, model)) + ' · ' + status
        rows.append((source, value))
    return edges, rows


ENTITY_TYPES = {'/creatures': 'creature', '/npcs': 'npc_count', '/equipment': 'equipment'}


def entity_links(db, key):
    row = db.execute('SELECT hero_type,creature,npc_count,equipment FROM entity WHERE type=?', (key,)).fetchone()
    if not row:
        return []
    links = []
    if row[0] is not None:
        links.append(('Hero', link('/heroes', label(db, 'body', key), hero=row[0])))
    name = item_name(db, key)
    for path, present in zip(ENTITY_TYPES, row[1:]):
        if present:
            links.append((PAGES[path], link(path, name, id=key)))
    if not links:
        links.append(('Item', link('/items', name, q=key)))
    return links


def search_form(path, q, hint, filters='', *, invalid=False):
    error = ' aria-invalid="true" aria-describedby="search-error"' if invalid else ''
    return (
        f'<form class="search" role="search" action="{path}">'
        f'<label for="query">{escape(hint)}'
        f'<input id="query" type="search" name="q" value="{escape(q)}"{error}></label>'
        f'{filters}<button type="submit">Search</button><a href="{path}">Clear</a></form>'
    )


def entities(db, path, args):
    page = number(args.get('page', '1'))
    if not 1 <= page <= 100000:
        raise ValueError
    npc = path == '/npcs'
    tree = number(args['tree']) if npc and args.get('tree') else None
    key = number(args['id']) if 'id' in args else None
    q = args.get('q', '').strip()
    out = f'<h1>{PAGES[path]}</h1>'
    if npc:
        out += '<p>Script references grouped by type, not unique characters or confirmed spawns.</p>'
    filters = ''
    if q:
        key = None
    if npc:
        if key is not None:
            filters += f'<input type="hidden" name="id" value="{key}">'
        options = ''.join(f'<option{" selected" if tree == n else ""}>{n}</option>'
                          for n, in db.execute('SELECT DISTINCT tree FROM npc_usage ORDER BY tree'))
        filters += f'<label>Tree <select name="tree"><option value="">All</option>{options}</select></label>'
    out += search_form(path, q, 'Name, type ID or technical identifier', filters)
    sql = f'SELECT type,model,skin,npc_count,class FROM entity WHERE {ENTITY_TYPES[path]}>0'
    params = []
    if tree is not None:
        sql += ' AND type IN (SELECT type FROM npc_usage WHERE tree=?)'
        params.append(tree)
    if key is not None:
        sql += ' AND type=?'
        params.append(key)
    elif q:
        sql += """ AND (CAST(type AS TEXT)=? OR type IN (SELECT id FROM labels WHERE scope=''
            AND kind IN ('creature','equipment','item','internal','type_key','placement') AND instr(fold(label),?)))"""
        params.extend([q, fold(q)])
    offset = (page - 1) * LIMIT
    rows = db.execute(sql + ' ORDER BY type LIMIT ? OFFSET ?', (*params, LIMIT+1, 0 if key is not None else offset)).fetchall()
    if not rows:
        return out + '<p>No matching records. Try another type or clear the filters.</p>'
    more = len(rows) > LIMIT
    if key is None:
        records = []
        for t, model, skin, count, cls in rows[:LIMIT]:
            target = {'id': t}
            if tree is not None:
                target['tree'] = tree
                count = db.execute('SELECT instances FROM npc_usage WHERE type=? AND tree=?', (t, tree)).fetchone()[0]
            binding = texture_link(db, skin) if skin else 'Model default' if model is not None else 'No model'
            display = item_name(db, t)
            if q and fold(q) not in fold(display):
                matches = [alias for alias, in db.execute(
                    "SELECT label FROM labels WHERE kind='placement' AND scope='' AND id=? AND instr(fold(label),?)",
                    (t, fold(q)))]
                if matches:
                    display += ' · Placement: ' + ' / '.join(matches)
            records.append((link(path, display, **target), model_link(db, model) if model is not None else None,
                            binding, link('/npcs', count, **target) if count else None))
        out += table('Name and type|Model|Skin override|NPC references', records)
    else:
        t, model, skin, count, cls = rows[0]
        name = item_name(db, t)
        left = [('Item type', link('/items', name, q=t))]
        left.extend(pair for pair in entity_links(db, t) if pair[0] != PAGES[path])
        right, bindings = appearance(db, model, skin)
        if model is not None:
            right.insert(0, ('Model', model_link(db, model)))
        out += relation_map(PAGES[path], name, left, right)
        out += name_evidence(db, t)
        out += table('Relation|Record', left + right)
        out += table('Binding|Texture', bindings, 'No model texture binding recorded.')
        if cls is not None:
            out += f'<p>Creature class {cls} · {count:,} NPC references across all trees</p>'
        if path == '/equipment':
            variants = db.execute('''SELECT DISTINCT wearer,mesh FROM armour_switch WHERE group_id IN
                (SELECT group_id FROM armour_switch WHERE mesh=?) ORDER BY wearer,mesh''', (t,)).fetchall()
            if variants:
                out += '<h2>Armour variants</h2>' + table('Wearer code|Item type', (
                    (wearer, link('/items', item_name(db, mesh), q=mesh)) for wearer, mesh in variants))
        if not npc:
            return out
        sites = db.execute('''SELECT tree,file,offset,main_hand,off_hand,label FROM npc
            LEFT JOIN placement_name USING(tree,file,offset)
            WHERE type=? AND (? IS NULL OR tree=?) ORDER BY tree,file,offset LIMIT ? OFFSET ?''',
            (t, tree, tree, LIMIT+1, offset)).fetchall()
        more = len(sites) > LIMIT

        def hand(item):
            return link('/items', item_name(db, item), q=item) if item else None

        out += '<h2>Script references</h2>' + table('Placement name|Tree|File|Offset|Main hand|Off hand', (
            (escape(alias) if alias else None, link('/npcs', n, id=t, tree=n), file, pos, hand(main), hand(off))
            for n, file, pos, main, off, alias in sites[:LIMIT]))
    pager = [link(path, title, **{**args, 'page': n}) for title, n, show in
             [('Previous', page-1, page > 1), ('Next', page+1, more)] if show]
    return out + f'<div class="pager">Page {page} {" ".join(pager)}</div>'


def assets(db, path, args):
    kind = path[1:-1]
    title = PAGES[path]
    page = number(args.get('page', '1'))
    if not 1 <= page <= 100000:
        raise ValueError
    q = args.get('q', '').strip()
    model = number(args['model']) if args.get('model') else None
    key = number(args['id']) if 'id' in args else None
    # Match the replay status before considering embedded or loose fallbacks.
    status = """CASE WHEN n.model IS NULL THEN 'No node' WHEN NOT n.replayed THEN 'Not replayed'
        WHEN n.texture_id IS NOT NULL THEN 'Archive' WHEN n.embedded_bytes>0 THEN 'Embedded'
        WHEN n.loose_present THEN 'Loose' ELSE 'Unresolved' END"""
    if kind == 'model':
        query = """SELECT ordinal AS id, '' AS scope, length, CASE WHEN root_ok THEN 'Parsed' ELSE 'Unchecked' END AS state,
            (SELECT count(*) FROM material WHERE model=ordinal) AS materials,
            (SELECT count(*) FROM model_animation WHERE model=ordinal) AS motions FROM models"""
        states = ('Parsed', 'Unchecked')
        headers = 'Model|Bytes|Root|Materials|Motion slots'
    elif kind == 'texture':
        query = """SELECT id, '' AS scope, width,height,kind,
            CASE WHEN EXISTS(SELECT 1 FROM model_texture WHERE texture_id=t.id)
                OR EXISTS(SELECT 1 FROM item_model WHERE skin=t.id AND skin<>0)
                THEN 'Referenced' ELSE 'No known use' END AS state FROM texture t"""
        states = ('Referenced', 'No known use')
        headers = 'Texture|Width|Height|Kind code|Usage'
    else:
        query = f"""SELECT m.material AS id, CAST(m.model AS TEXT) AS scope,m.node,n.texture_id,{status} AS state
            FROM material m LEFT JOIN model_texture n USING(model,node)"""
        states = ('Archive', 'Embedded', 'Loose', 'Unresolved', 'No node', 'Not replayed')
        headers = 'Material|Model|Node|Texture|Resolution'
    state = args.get('state', '')
    options = ''.join(f'<option{" selected" if state == s else ""}>{s}</option>' for s in states)
    out = f'<h1>{title}</h1>'
    filters = f'<label>Status <select name="state"><option value="">All</option>{options}</select></label>'
    if kind == 'material' and model is not None:
        filters += f'<input type="hidden" name="model" value="{model}">'
        out += f'<p>Model: {model_link(db, model)}</p>'
    out += search_form(path, q, f'{title} by name or ID', filters)
    sql = f"""SELECT a.* FROM ({query}) a LEFT JOIN labels l ON l.kind=? AND l.id=a.id AND l.scope=a.scope
              WHERE 1"""
    params = [kind]
    if q:
        sql += ' AND (CAST(a.id AS TEXT)=? OR instr(fold(coalesce(l.label,?)),?))'
        params.extend([q, '', fold(q)])
    for field, value in [('a.id', key), ('a.scope', str(model) if model is not None else None), ('a.state', state or None)]:
        if value is not None:
            sql += f' AND {field}=?'
            params.append(value)
    rows = db.execute(sql + ' ORDER BY a.scope,a.id LIMIT ? OFFSET ?', (*params, LIMIT + 1, (page-1)*LIMIT)).fetchall()
    if not rows:
        return out + '<p>No matching records. Try another ID or clear the filters.</p>'
    rendered = []
    for i, scope, *values in rows[:LIMIT]:
        if kind == 'material':
            node, tex, resolution = values
            rendered.append((material_link(db, scope, i), model_link(db, scope), node, texture_link(db, tex), resolution))
        else:
            anchor = model_link(db, i) if kind == 'model' else texture_link(db, i)
            rendered.append((anchor, *values))
    if len(rows) == 1 and page == 1:
        out += table(headers, rendered)
        return out + asset_detail(db, kind, i, scope, status)
    out += table(headers, rendered)
    for text, n, show in [('Previous', page-1, page > 1), ('Next', page+1, len(rows)>LIMIT)]:
        if show:
            out += link(path, text, **{**args, 'page': n}) + ' '
    return out


def asset_detail(db, kind, key, scope, status):
    left, right = [], []
    details = ''
    if kind == 'texture':
        for model, node in db.execute('SELECT model,node FROM model_texture WHERE texture_id=? ORDER BY model,node', (key,)):
            left.append((f'Default · node {node}', model_link(db, model)))
        for m, mat in db.execute('SELECT m.model,m.material FROM material m JOIN model_texture n USING(model,node) WHERE n.texture_id=?', (key,)):
            left.append((f'Model {m}', material_link(db, m, mat)))
    else:
        model = key if kind == 'model' else int(scope)
        if kind == 'model':
            for mat, in db.execute('SELECT material FROM material WHERE model=? ORDER BY material', (model,)):
                right.append(('Material', material_link(db, model, mat)))
            clips = db.execute('SELECT motion,animation FROM model_animation WHERE model=? ORDER BY motion', (model,)).fetchall()
            if clips:
                details += '<h2>Motion slots</h2>' + table('Motion|Clip', ((motion, escape(label(db, 'clip', clip))) for motion, clip in clips))
        else:
            left.append(('Model', model_link(db, model)))
        groups = db.execute('SELECT group_id,form_mesh,material FROM draw_group WHERE model=? AND (? IS NULL OR material=?) ORDER BY group_id',
                            (model, None if kind == 'model' else key, None if kind == 'model' else key))
        details += '<h2>Draw groups</h2>' + table('Group|Mesh|Material slot', groups)
        nodes = db.execute(f"""SELECT n.node,n.texture_id,{status} FROM model_texture n WHERE n.model=?
            AND (? IS NULL OR n.node=(SELECT node FROM material WHERE model=? AND material=?)) ORDER BY n.node""",
            (model, None if kind == 'model' else key, model, key)).fetchall()
        for node, tex, state in nodes:
            if tex is not None:
                right.append((f'Node {node}', texture_link(db, tex)))
        details += '<h2>Texture lookups</h2>' + table('Lookup|Resolution|Texture', (
            (escape(label(db, 'lookup', node, model)), state, texture_link(db, tex)) for node, tex, state in nodes))
    if kind != 'material':
        condition = 'i.ordinal=?' if kind == 'model' else '''(i.skin=? AND i.skin<>0) OR
            (coalesce(i.skin,0)=0 AND i.ordinal IN (SELECT model FROM model_texture WHERE texture_id=?))'''
        usage = db.execute(f'''SELECT i.type,i.skin FROM item_model i JOIN entity e USING(type)
            WHERE {condition} ORDER BY e.hero_type IS NULL,e.npc_count DESC,i.type''',
            (key,) if kind == 'model' else (key, key))
        side = left if kind == 'model' else right
        for t, skin in usage:
            binding = 'Skin override' if skin else 'Model default'
            side.extend((f'{role} · {binding}', anchor) for role, anchor in entity_links(db, t))
    return (relation_map(kind.title(), label(db, kind, key, scope), left, right)
            + table('Relation|Record', left + right, 'No linked records.') + details)


def name_evidence(db, key):
    sources = {'item': 'Type name', 'equipment': 'Equipment descriptor', 'type_key': 'Compiled symbol',
               'internal': 'Internal name', 'sprite_ref': 'Sprite reference'}
    rows = [(sources[k], escape(value)) for k, value in db.execute(
        "SELECT kind,label FROM labels WHERE scope='' AND id=? AND kind IN ('item','equipment','type_key','internal','sprite_ref')",
        (key,))]
    rows.extend((f'English placement · {count} site' + ('s' if count != 1 else ''), escape(name)) for name, count in db.execute(
        '''SELECT label,count(*) FROM npc JOIN placement_name USING(tree,file,offset)
           WHERE type=? GROUP BY label ORDER BY count(*) DESC,label''', (key,)))
    return '<h2>Name sources</h2>' + table('Source|Name', rows, escape(item_name(db, key)))


def item_name(db, key):
    for kind, prefix in [
        ('item', ''),
        ('creature', ''),
        ('equipment', ''),
        ('placement', 'Placement: '),
        ('type_key', 'Type: '),
        ('internal', 'Internal: '),
        ('sprite_ref', 'Sprite: '),
    ]:
        if kind == 'placement':
            aliases = [r[0] for r in db.execute("SELECT label FROM labels WHERE kind='placement' AND scope='' AND id=? ORDER BY label", (key,))]
            if aliases:
                return prefix + ' / '.join(aliases) + f' · {key}'
            continue
        value = label(db, kind, key, fallback='')
        if value:
            return prefix + value
    row = db.execute('SELECT category FROM item WHERE type=?', (key,)).fetchone()
    if not row:
        return str(key)
    return ('Inactive slot' if not row[0] else 'Unresolved type') + f' · {key}'


def browse(db, path, args):
    page = number(args.get('page', '1'))
    if not 1 <= page <= 100000:
        raise ValueError
    q = args.get('q', '').strip()
    conditions, params, filters = [], [], ''
    numeric = q.isdecimal() or q.lower().startswith('0x')
    invalid_id = False
    if numeric and path in ('/quests', '/items', '/animations'):
        try:
            identifier = number(q)
        except ValueError:
            invalid_id = True
            numeric = False

    def where(sql, *values):
        conditions.append(sql)
        params.extend(values)

    def choose(key, values):
        nonlocal filters
        chosen = args.get(key, '')
        options = ''
        for x in values:
            text = label(db, 'body', x) if key == 'body' else str(x)
            options += (
                f'<option value="{x}"{" selected" if str(x) == chosen else ""}>{escape(text)}</option>'
            )
        filters += f'<label>{key.title()} <select name="{key}"><option value="">All</option>{options}</select></label>'
        if chosen:
            where(key + '=?', chosen)

    title = PAGES[path]
    if path == '/names':
        choose('kind', [x[0] for x in db.execute('SELECT DISTINCT kind FROM labels')])
        hint = 'Name, placement alias, German identifier or ID, e.g. Prutuk, Pferdehändler, 4053'
        query = 'SELECT kind,scope,id,label FROM labels'
        order = 'kind,scope,id,label'
        headers = 'Name|Kind|Scope|ID'
        if q:
            where('(instr(fold(label),?) OR CAST(id AS TEXT)=?)', fold(q), q)

        def cells(kind, scope, key, text):
            name = escape(text)
            if kind in ('hero', 'body'):
                name = (
                    link('/heroes', text, hero=key)
                    if kind == 'hero'
                    else link('/animations', text, body=key)
                )
            elif kind == 'placement':
                name = link('/npcs', text, id=key)
            elif kind in ('equipment', 'creature'):
                name = link('/equipment' if kind == 'equipment' else '/creatures', text, id=key)
            elif kind in ('item', 'type_key', 'internal', 'sprite_ref'):
                name = link('/items', text, q=key)
            elif kind in ('procedure', 'spawn_slot'):
                name = link('/procedure', text, tree=scope, vector=key)
            elif (
                kind in ('quest', 'quest_hook')
                and db.execute(
                    'SELECT 1 FROM hero_quest WHERE tree=? AND quest_id=?', (scope, key)
                ).fetchone()
            ):
                name = link('/quests', text, tree=scope, q=key)
            elif kind in ('function', 'purpose', 'vtable_slot'):
                name = link('/function', text, build=scope, address=key)
            elif kind == 'animation':
                name = link('/animations', text, animation=key)
            elif kind == 'model':
                name = model_link(db, key)
            elif kind == 'texture':
                name = texture_link(db, key)
            elif kind == 'material':
                name = material_link(db, scope, key)
            elif kind == 'lookup':
                name = link('/models', text, id=scope)
            return name, kind, escape(scope) or '—', key
    elif path == '/functions':
        choose('build', [x[0] for x in db.execute('SELECT build FROM builds ORDER BY build')])
        hint = 'Address, role, build or source hash'
        query = 'SELECT build,address,variant,size,availability FROM functions'
        order = 'build,address,variant'
        headers = 'Address|Build|Role|Variant|Bytes|Export'
        if q:
            clauses = [
                'instr(lower(build),?)',
                'instr(source_sha256,?)',
                "instr(printf('%08x',address),?)",
                'CAST(address AS TEXT)=?',
            ]
            values = [q.lower(), q.lower(), q.lower().removeprefix('0x'), q]
            clauses.append(
                "(build,address) IN (SELECT scope,id FROM labels WHERE kind IN ('function','purpose','vtable_slot') AND instr(fold(label),?))"
            )
            values.append(fold(q))
            for (b, a), role in ROLES.items():
                if q.lower() in role.lower():
                    clauses.append('(build=? AND address=?)')
                    values.extend([b, a])
            where('(' + ' OR '.join(clauses) + ')', *values)

        def cells(b, a, v, size, status):
            role = function_role(db, b, a) or label(db, 'purpose', a, b, '—')
            return function(b, a, v), b, escape(role), v, size, status
    elif path == '/quests':
        choose('tree', [x[0] for x in db.execute('SELECT DISTINCT tree FROM hero_quest ORDER BY tree')])
        hint = 'Quest title or ID, e.g. Piraten or 32'
        query = 'SELECT tree,quest_id,campaign,hero_type,offset FROM hero_quest'
        order = 'quest_id,tree,slot'
        headers = 'Quest|Tree|Campaign|Hero|Offset|Procedures'
        if q:
            if numeric:
                where('quest_id=?', identifier)
            else:
                where(
                    "(tree,quest_id) IN (SELECT CAST(scope AS INTEGER),id FROM labels WHERE kind IN ('quest','quest_hook') AND instr(fold(label),?))",
                    fold(q),
                )
        vectors = {}

        def cells(t, quest, campaign, hero, offset):
            links = vectors.get((t, quest), [])
            return (
                link(path, script_label(db, 'quest', t, quest), tree=t, q=quest),
                t,
                campaign,
                link('/heroes', label(db, 'hero', hero), hero=hero),
                offset,
                ' · '.join(links) or '—',
            )
    elif path == '/items':
        hint = 'Item, equipment or creature name, or type ID'
        query = 'SELECT type,category,source,slot,inherited_from FROM item'
        headers = 'Item|Category|Source|Slot|Inherits from|Sets|Modifiers'
        order = 'type'
        if q:
            if numeric:
                where('type=?', identifier)
            else:
                where(
                    "type IN (SELECT id FROM labels WHERE kind IN ('item','equipment','creature','type_key','internal','sprite_ref','placement') AND instr(fold(label),?))",
                    fold(q),
                )
        for key, relation in [('set_id', 'set_member'), ('modifier', 'modifier_item')]:
            if key in args:
                value = number(args[key])
                title += f' · {key} {value}'
                where(f'type IN (SELECT type FROM {relation} WHERE {key}=?)', value)

        item_sets, modifiers = [], []

        def cells(item, cat, src, slot, parent):
            sets = [
                link(path, s, set_id=s)
                for (s,) in db.execute('SELECT set_id FROM set_member WHERE type=?', (item,))
            ]
            mods = [
                link(path, m, modifier=m)
                for (m,) in db.execute('SELECT modifier FROM modifier_item WHERE type=?', (item,))
            ]
            if q:
                item_sets.extend(('Set', anchor) for anchor in sets)
                modifiers.extend(('Modifier', anchor) for anchor in mods)
            return (
                link(path, item_name(db, item), q=item),
                cat,
                src,
                slot,
                link(path, item_name(db, parent), q=parent) if parent is not None else None,
                ', '.join(sets) or '—',
                ', '.join(mods) or '—',
            )
    else:
        choose('body', [x[0] for x in db.execute('SELECT body FROM hero_body ORDER BY body')])
        hint = 'Motion slot, model or animation name'
        query = 'SELECT hero_type,body,model,motion,animation,reference_offset FROM hero_animation'
        order = 'body,motion'
        headers = 'Hero|Body|Model|Motion|Animation|Reference offset'
        if q and numeric:
            where('motion=?', identifier)
        elif q:
            where(
                """(model IN (SELECT id FROM labels WHERE kind='model' AND instr(fold(label),?))
                     OR (model,animation) IN (SELECT CAST(scope AS INTEGER),id FROM labels WHERE kind='animation' AND instr(fold(label),?)))""",
                fold(q),
                fold(q),
            )
        if 'animation' in args:
            where('animation=?', number(args['animation']))
            title += ' · clip ' + str(number(args['animation']))

        def cells(hero, body, model, motion, clip, offset):
            return (
                link('/heroes', label(db, 'hero', hero), hero=hero),
                link(path, label(db, 'body', body), body=body),
                model_link(db, model),
                link(path, motion, q=motion, body=body),
                link(path, label(db, 'animation', clip, model), animation=clip),
                offset,
            )

    out = f'<h1>{title}</h1>' + search_form(path, q, hint, filters, invalid=invalid_id)
    if invalid_id:
        return out + '<p id="search-error" role="alert">Enter an ID from 0 to 4294967295 or a hexadecimal ID such as 0x20.</p>'
    if conditions:
        query += ' WHERE ' + ' AND '.join(conditions)
    rows = db.execute(
        query + ' ORDER BY ' + order + ' LIMIT ? OFFSET ?', (*params, LIMIT + 1, (page - 1) * LIMIT)
    ).fetchall()
    if path == '/quests' and rows:
        wanted = [(r[0], r[1]) for r in rows[:LIMIT]]
        pairs = ','.join('(?,?)' for _ in wanted)
        for t, quest, vector in db.execute(
            f'SELECT tree,quest_id,vector FROM procedure WHERE (tree,quest_id) IN (VALUES {pairs}) ORDER BY vector',
            [x for pair in wanted for x in pair],
        ):
            vectors.setdefault((t, quest), []).append(procedure(db, t, vector))
    rendered = [cells(*r) for r in rows[:LIMIT]]
    if path == '/quests' and q and len(rows) == 1:
        t, quest, campaign, hero, _ = rows[0]
        out += relation_map(
            f'Tree {t}',
            script_label(db, 'quest', t, quest),
            [(campaign.title(), link('/heroes', label(db, 'hero', hero), hero=hero))],
            [('Procedure', a) for a in vectors.get((t, quest), [])],
        )
    elif path == '/items' and q and len(rows) == 1:
        item, _, _, _, parent = rows[0]
        if parent is not None:
            item_sets.append(('Inherits from', link(path, item_name(db, parent), q=parent)))
        bindings = []
        for model, skin in db.execute('SELECT ordinal,skin FROM item_model WHERE type=?', (item,)):
            if model is not None:
                item_sets.append(('Model', model_link(db, model)))
            edges, bindings = appearance(db, model, skin)
            modifiers.extend(edges)
        related = entity_links(db, item)
        item_sets.extend(pair for pair in related if pair[0] != 'Item')
        out += relation_map('Item', item_name(db, item), item_sets, modifiers)
        if item_sets or modifiers:
            out += table('Relation|Record', item_sets + modifiers)
        if bindings:
            out += table('Binding|Texture', bindings)
        out += name_evidence(db, item)
    elif path == '/animations' and q and len(rows) == 1:
        hero, body, model, motion, clip, _ = rows[0]
        out += relation_map(
            f'Body {body}',
            f'Motion {motion}',
            [('Hero', link('/heroes', label(db, 'hero', hero), hero=hero))],
            [('Animation', link(path, label(db, 'animation', clip, model), animation=clip))],
        )
    if not rows and page == 1:
        return out + '<p>No matching records. Try another name or ID, or clear the filters.</p>'
    out += table(headers, rendered)
    pager = [
        link(path, label, **{**args, 'page': n})
        for label, n, show in [('Previous', page - 1, page > 1), ('Next', page + 1, len(rows) > LIMIT)]
        if show
    ]
    return out + f'<div class="pager">Page {page} {" ".join(pager)}</div>'


def render(db, url):
    parsed = urlsplit(url)
    path = parsed.path
    args = dict(parse_qsl(parsed.query, max_num_fields=12))
    if path == '/':
        content = overview(db)
    elif path == '/heroes':
        content = heroes(db, args)
    elif path == '/function':
        content = node(db, args)
    elif path == '/procedure':
        content = script(db, args)
    elif path in ENTITY_TYPES:
        content = entities(db, path, args)
    elif path in ('/models', '/textures', '/materials'):
        content = assets(db, path, args)
    elif path in PAGES:
        content = browse(db, path, args)
    else:
        raise ValueError
    active = {'/function': '/functions', '/procedure': '/quests'}.get(path, path)
    nav = ''.join(
        f'<a href="{href}"' + (' aria-current="page"' if href == active else '') + f'>{label}</a>'
        for href, label in PAGES.items()
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{PAGES[active]} · OpenHeilig Research Explorer</title><style>{STYLE}</style>
<header><b>OpenHeilig</b><nav>{nav}</nav></header><main>{content}</main></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}':
            self.send_error(403)
            return
        try:
            with connect(self.server.uri) as db:
                body = render(db, self.path).encode()
        except (ValueError, KeyError):
            self.send_error(404, 'Unknown entry or invalid filter')
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header(
            'Content-Security-Policy',
            "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('db', nargs='?', type=Path, default=RESEARCH / 'progress' / ARCHIVE)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--no-open', action='store_true')
    args = parser.parse_args()
    try:
        with database(args.db) as uri, ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
            server.uri = uri
            url = f'http://127.0.0.1:{server.server_port}/'
            print('OpenHeilig Research Explorer:', url, flush=True)
            if not args.no_open:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, EOFError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
