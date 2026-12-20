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
SHA256 = 'cffc276b3bd4b5855b650ea8e1dd7d12bb88bdb694bf8e88b2f8444bbbf846d2'
LIMIT = 30
# The portable DB omits names. Ship the six authored correspondences with this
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
                if out.tell() + len(block) > 92868608:
                    raise ValueError('Snapshot exceeds the expected size')
                digest.update(block)
                out.write(block)
        if digest.hexdigest() != SHA256:
            raise ValueError('Expected the matching sanitized OpenHeilig relations snapshot')
        yield copy.as_uri() + '?mode=ro&immutable=1'


@contextmanager
def connect(uri):
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        yield db


STYLE = """
@media(min-width:721px){
.graph section:first-child{border-right:1px solid #44616c}
.graph section:last-child{border-left:1px solid #44616c}
.graph b:before,.graph b:after{content:"→";position:absolute;color:#86dcd7;top:15%;font:24px monospace}
.graph b{position:relative;padding:0 16px}
.graph b:before{left:-15px}.graph b:after{right:-15px}
}
.graph small{overflow-wrap:anywhere}
*{box-sizing:border-box}body{margin:0;background:#10171e;color:#edf1ef;font:16px/1.5 system-ui,sans-serif}
main,header{max-width:1120px;margin:auto;padding:0 4%}header{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;padding-top:22px;border-bottom:1px solid #394652}
header b{font: bold 20px Georgia,serif;color:#f1ce92;letter-spacing:.025em}nav,form,.pager{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center}nav a{padding:14px 0;color:#c4cfd5}nav [aria-current]{color:#f1ce92;box-shadow:inset 0 -2px}
main{padding-bottom:60px}h1,h2{font:normal clamp(30px,4vw,48px)/1.12 Georgia,serif;margin:30px 0 12px;overflow-wrap:anywhere}h2{font-size:25px}p,small{color:#b4c3cd}p{max-width:78ch;margin:8px 0 18px}a{color:#86dcd7;text-decoration:none}a:hover{text-decoration:underline}:focus-visible{outline:3px solid #f3bf6b;outline-offset:2px}
.stats,.pair{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;margin-top:24px}.stats div{border-top:1px solid #52616a;padding-top:10px}.stats strong{font:36px Georgia;color:#f1ce92;display:block}.pair{grid-template-columns:1fr 1fr}.pair section{min-width:0}meter{width:100%;height:14px;accent-color:#86dcd7}meter::-webkit-meter-optimum-value{background:#75cac5}
.scroll{overflow:auto}table{width:100%;text-align:left;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}td,th{padding:10px 12px;border-bottom:1px solid #2c3944}th{font-size:13px;color:#bdcbd5;background:#1a2530}tr:hover{background:#19232c}td a,code{font:15px ui-monospace,monospace}form,.pager{margin:20px 0}input,select,button{background:#192632;border:1px solid #4f6576;color:inherit;padding:10px;font:inherit;border-radius:4px;max-width:100%}input{flex:1;min-width:140px}button{background:#f1ce92;color:#182128;font-weight:600;cursor:pointer}
.graph{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;text-align:center;background:#15202a;padding:20px 8px;gap:14px}.graph a{display:block;padding:7px;position:relative;border:1px solid #44616c;margin:8px auto;max-width:185px;background:#10171e}.graph b{color:#f1ce92}.graph summary{cursor:pointer}.graph small{display:block}.graph code{display:block}details{margin-top:12px}summary{cursor:pointer;color:#86dcd7}
@media(max-width:720px){.pair{grid-template-columns:1fr;gap:0}.stats{gap:8px}.stats strong{font-size:24px}nav{gap:12px;font-size:14px}.graph{grid-template-columns:1fr}.graph b{padding:10px;border-block:1px solid #546775}input{flex-basis:100%}td,th{padding:9px 7px}}
"""


def link(path, label, **args):
    return f'<a href="{path}?{escape(urlencode(args))}">{escape(str(label))}</a>'


def function(build, address, variant='original'):
    return link('/function', f'0x{address:08X}', build=build, address=address, variant=variant)


def procedure(tree, vector):
    if vector is None:
        return '—'
    return link('/procedure', vector, tree=tree, vector=vector)


def table(headers, rows):
    body = ''.join(
        '<tr>' + ''.join(f'<td>{x if x is not None else "—"}</td>' for x in row) + '</tr>' for row in rows
    )
    if not body:
        return '<p>No matching records. Try another ID or clear the filters.</p>'
    head = ''.join(f'<th>{escape(h)}</th>' for h in headers.split('|'))
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def overview(db):
    def count(query):
        return db.execute('SELECT count(*) FROM ' + query).fetchone()[0]

    total = count("functions WHERE variant='original'")
    stats = [(total, 'Original records'), (count('edges'), 'Text references'), (count('builds'), 'Builds')]
    result = '<h1>Research Explorer</h1><p>Follow a reference from a build to a function, or trace a quest through its scripts. The snapshot contains IDs and evidence, not game text or code.</p>'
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


def node(db, args):
    b, a, v = args['build'], number(args['address']), args.get('variant', 'original')
    row = db.execute(
        'SELECT size,availability,first_line,last_line FROM functions WHERE build=? AND address=? AND variant=?',
        (b, a, v),
    ).fetchone()
    if not row:
        raise ValueError
    title = ROLES.get((b, a), 'Native function')
    out = f'<h1>{title}</h1><p>{b} · 0x{a:08X} · {v} · {row[0]} bytes · {row[1]} · lines {row[2]}–{row[3]}</p>'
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
    groups = []
    for label, edges in [('Callers →', incoming), ('→ Callees', outgoing)]:
        lines = {}
        for addr, variant, line in edges:
            lines.setdefault((addr, variant), []).append(str(line))
        nodes = [
            function(b, addr, variant) + f'<small>{variant} · line {", ".join(refs)}</small>'
            for (addr, variant), refs in lines.items()
        ]
        more = (
            f'<details><summary>{len(nodes) - 6} more</summary>{"".join(nodes[6:])}</details>'
            if len(nodes) > 6
            else ''
        )
        groups.append(
            f'<section>{label} ({len(nodes)})'
            + (''.join(nodes[:6]) or '<small>None recorded</small>')
            + more
            + '</section>'
        )
    out += f'<div class="graph">{groups[0]}<b>{b}<code>0x{a:08X}</code></b>{groups[1]}</div>'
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
            quest = link('/quests', quest, tree=tree, q=row[0])
    out = f'<h1>Procedure {vec}</h1><p>Tree {tree} · {quest} · offset {row[1]} · {row[2]} bytes</p>'
    for title, key in [('Calls', 'caller'), ('Called by', 'callee')]:
        edges = db.execute(
            f'SELECT caller,callee,file,offset,opcode FROM procedure_edge WHERE tree=? AND {key}=? ORDER BY file,offset',
            (tree, vec),
        )
        out += f'<h2>{title}</h2>' + table(
            'Caller|Callee|File|Offset|Opcode',
            (
                (procedure(tree, c), procedure(tree, t), file, offset, op)
                for c, t, file, offset, op in edges
            ),
        )
    return out


PAGES = {
    '/': 'Overview',
    '/functions': 'Functions',
    '/quests': 'Quests',
    '/items': 'Items',
    '/animations': 'Animations',
}


def browse(db, path, args):
    page = number(args.get('page', '1'))
    if not 1 <= page <= 100000:
        raise ValueError
    q = args.get('q', '').strip()
    conditions, params, filters = [], [], ''

    def where(sql, *values):
        conditions.append(sql)
        params.extend(values)

    def choose(key, values):
        nonlocal filters
        chosen = args.get(key, '')
        options = ''.join(f'<option{" selected" if str(x) == chosen else ""}>{x}</option>' for x in values)
        filters += f'<label>{key.title()} <select name="{key}"><option value="">All</option>{options}</select></label>'
        if chosen:
            where(key + '=?', chosen)

    title = PAGES[path]
    if path == '/functions':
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
            for (b, a), role in ROLES.items():
                if q.lower() in role.lower():
                    clauses.append('(build=? AND address=?)')
                    values.extend([b, a])
            where('(' + ' OR '.join(clauses) + ')', *values)

        def cells(b, a, v, size, status):
            return function(b, a, v), b, ROLES.get((b, a), '—'), v, size, status
    elif path == '/quests':
        choose('tree', [x[0] for x in db.execute('SELECT DISTINCT tree FROM hero_quest ORDER BY tree')])
        hint = 'Quest ID, e.g. 32'
        query = 'SELECT tree,quest_id,campaign,hero_type,offset FROM hero_quest'
        order = 'quest_id,tree,slot'
        headers = 'Quest|Tree|Campaign|Hero|Offset|Procedures'
        if q:
            where('quest_id=?', number(q))
        vectors = {}

        def cells(t, quest, campaign, hero, offset):
            links = vectors.get((t, quest), [])
            return link(path, quest, tree=t, q=quest), t, campaign, hero, offset, ' · '.join(links) or '—'
    elif path == '/items':
        hint = 'Item type, e.g. 4053'
        query = 'SELECT type,category,source,slot,inherited_from FROM item'
        headers = 'Item|Category|Source|Slot|Inherits from|Sets|Modifiers'
        order = 'type'
        if q:
            where('type=?', number(q))
        for key, relation in [('set_id', 'set_member'), ('modifier', 'modifier_item')]:
            if key in args:
                value = number(args[key])
                title += f' · {key} {value}'
                where(f'type IN (SELECT type FROM {relation} WHERE {key}=?)', value)

        def cells(item, cat, src, slot, parent):
            sets = [
                link(path, s, set_id=s)
                for (s,) in db.execute('SELECT set_id FROM set_member WHERE type=?', (item,))
            ]
            mods = [
                link(path, m, modifier=m)
                for (m,) in db.execute('SELECT modifier FROM modifier_item WHERE type=?', (item,))
            ]
            return (
                link(path, item, q=item),
                cat,
                src,
                slot,
                link(path, parent, q=parent) if parent is not None else None,
                ', '.join(sets) or '—',
                ', '.join(mods) or '—',
            )
    else:
        choose('body', [x[0] for x in db.execute('SELECT body FROM hero_body ORDER BY body')])
        hint = 'Motion slot, e.g. 158'
        query = 'SELECT hero_type,body,model,motion,animation,reference_offset FROM hero_animation'
        order = 'body,motion'
        headers = 'Hero|Body|Model|Motion|Animation|Reference offset'
        if q:
            where('motion=?', number(q))
        if 'animation' in args:
            where('animation=?', number(args['animation']))
            title += ' · clip ' + str(number(args['animation']))

        def cells(hero, body, model, motion, clip, offset):
            return (
                hero,
                link(path, body, body=body),
                model,
                link(path, motion, q=motion),
                link(path, clip, animation=clip),
                offset,
            )

    out = f'<h1>{title}</h1><form action="{path}"><input type="search" name="q" aria-label="{hint}" placeholder="{hint}" value="{escape(q)}">{filters}<button>Search</button><a href="{path}">Clear</a></form>'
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
            vectors.setdefault((t, quest), []).append(procedure(t, vector))
    out += table(headers, (cells(*r) for r in rows[:LIMIT]))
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
    elif path == '/function':
        content = node(db, args)
    elif path == '/procedure':
        content = script(db, args)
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
