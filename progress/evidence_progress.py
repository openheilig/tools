"""Derived progress relations. No changes to native owners or qualification flags."""
import argparse
import csv
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

import research_corpus

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT.parents[1] / 'evidence/workflow-reference-20261016'
DB = REF / 'native.sqlite'
EFFECTIVE = REF / 'full-oracle-source-20261019T065524246Z/effective-source-final/effective.sqlite'
HISTORY = ROOT / 'research/progress/coverage-history.json'
SYSTEMS = 'world movement combat characters arts items ai campaigns npcs mounts saves rendering audio ui'.split()
KINDS = 'field constant format opcode state correspondence'.split()
BUILD = 'linux1002'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def coverage(rows):
    result = dict(total=0, unknown=0, supported=[0]*6, reviewed=[0]*6)
    for level, review, weight in rows:
        result['total'] += weight
        if level is None:
            result['unknown'] += weight
            continue
        for threshold in range(level + 1):
            result['supported'][threshold] += weight
            if review == 'reviewed':
                result['reviewed'][threshold] += weight
    return result


def percent(n, total):
    if not total:
        return '—'
    if 0 < n * 1000 < total:
        return '<0.1%'
    return f'{100*n/total:.1f}%' if n not in (0, total) else ('100%' if n else '0%')


def graft_summary(repositories):
    require(set(repositories) == {'engine', 'research', 'tools'}, 'incomplete Graft inventory')
    for row in repositories.values():
        require(type(row['current']) is int and type(row['total']) is int
                and 0 <= row['current'] <= row['total'] and row['total'] > 0, 'invalid Graft file counts')
    current = sum(row['current'] for row in repositories.values())
    total = sum(row['total'] for row in repositories.values())
    return f'{current:,}/{total:,}' + (' (100%)' if current == total else '')


def measure_graft():
    launcher = ROOT.parents[3] / 'graft-gdscript/workspace'
    report = json.loads(subprocess.check_output([launcher, 'report', '--json'], timeout=30))
    inventory = report['coverage']['inventory']
    repositories = inventory['repositories']
    graft_summary(repositories)
    require(all(row['current'] == row['total'] for row in repositories.values())
            and inventory['current'] == inventory['total'] == inventory['classified']
            and not report['freshness']['supplement']['removed']
            and not report['freshness']['research']['removed']
            and all(not row['removed'] for row in report['freshness']['code'].values()),
            'incomplete Graft file inventory; rebuild the local graph before recording coverage')
    resolution = report['coverage']['resolution']
    return dict(date=str(date.today()), repositories=repositories,
                source=resolution['source'], source_categories=resolution['source_categories'], queue=resolution['queue'])


def source_rows(graft):
    if not graft or 'source' not in graft:  # Older snapshots only measured files.
        return []
    statuses, categories = graft['source'], graft['source_categories']
    require(all(isinstance(counts, dict) and all(type(n) is int and n >= 0 for n in counts.values())
                for counts in (statuses, categories))
            and sum(statuses.values()) == sum(categories.values()),
            'invalid or incomplete Graft source counts; rebuild the local graph')
    queue = graft.get('queue', {})
    if queue:
        require(set(queue) == {'paths', 'review', 'projections'}
                and all(type(n) is int and n >= 0 for n in queue.values())
                and queue['review'] <= queue['paths'], 'invalid queue coverage')
    return sorted((dimension, label, count, graft['date'])
                  for dimension, counts in (('status', statuses), ('category', categories), ('queue', queue))
                  for label, count in counts.items())


def advance(history, current):
    if history:
        old = history[-1]
        for a, b, x, y in zip(old['version'], current['version'], old['cohort'], current['cohort'], strict=True):
            require(b >= a and (x == y or b > a), 'changed denominator: increment the corresponding inventory version')
        if old['digest'] == current['digest']:
            return history
    return history + [current]


def admit(row):
    level = row['level']
    key = row['id']
    require(level is None or type(level) is int and 0 <= level <= 5, key)
    require(row['mode'] in ('ordinary', 'fixture', 'isolated', 'unknown'), key)
    require(type(row['difference']) is bool, key)
    require(not row['parity'] or level == 5, key)
    require(not row['implementation'] or row['implementation'].startswith('engine/') and row['implementation'].endswith('.gd'), f'{key}: implementation must be an engine source')
    test = row['test']
    require(not test or test == 'engine/tools/scenarios.json' or
            test.startswith(('engine/checks/', 'engine/tools/')) and test.endswith('_check.gd'),
            f'{key}: invalid regression path')
    if level is None:
        return
    require(bool(level) == bool(row['implementation']), f'{key}: inconsistent implementation level')
    require(level or row['evidence'], f'{key}: missing evidence for I0')
    require(level < 2 or row['evidence'], f'{key}: missing result')
    require(level < 3 or row['mode'] == 'ordinary', f'{key}: fixture cannot prove integration')
    require(level < 4 or row['test'], f'{key}: missing regression')
    if level == 5:
        require(row['review'] == 'reviewed' and row['parity'] and not row['difference'], f'{key}: unqualified parity')
        receipt = json.loads((ROOT / row['parity']).read_text())
        require(receipt['qualified'] is True and receipt['behaviour'] == key and receipt['matched'] is True,
                f'{key}: parity receipt mismatch')


def primary_claims(claims):
    # Different studies can cover disjoint branches. Never add their levels or byte spans.
    def rank(row):
        return (row['level'] if row['scope'] == 'function' else 1,
                row['review'] == 'reviewed', row['scope'] == 'function', row['level'])

    primary = {}
    for address, _, row in claims:
        if address not in primary or rank(row) > rank(primary[address]):
            primary[address] = row
    return primary


def inventory():
    assessments = ROOT / 'research/assessments'
    domains = assessments / 'domains'
    semantics = json.loads((assessments / 'semantics.json').read_text())
    require(set(semantics['assessments']) == {p.name for p in domains.glob('assessments-*.json')},
            'missing or unregistered assessment file')
    claims = [(int(r['address'], 16), 'semantics.json', r) for r in semantics['records']]
    for family in semantics.get('assessments', []):
        path = domains / family
        require(path.parent == domains and path.name.startswith('assessments-'), 'invalid assessment source')
        additions = json.loads(path.read_text())['records']
        require(all(r['locator'].strip() for r in additions), f'missing evidence locator: {family}')
        semantics['records'].extend(additions)
        claims.extend((int(r['address'], 16), family, r) for r in additions)
    for addr, study, locator, level, system, title in research_corpus.dispositions(ROOT / 'research'):
        require(system in SYSTEMS and title.strip(), f'invalid citation review {addr:#x}')
        if level:
            claims.append((addr, 'citation-review.tsv', dict(
                address=f'0x{addr:08x}', scope='branch', level=level, review='inferred', system=system,
                spec='research/' + study, locator=locator, title=title, evidence=None, behaviours=[])))
    require(len({(a, family) for a, family, _ in claims}) == len(claims), 'duplicate owner within a study')
    engine = json.loads((ROOT / 'engine/docs/behaviours.json').read_text())
    versions = [semantics['version'], engine['version']]
    require(all(type(v) is int and v > 0 for v in versions), 'invalid inventory version')
    files = {}
    for row in engine['records'] + semantics['records'] + semantics['topics']:
        require(row['system'] in SYSTEMS and row['review'] in ('reviewed', 'inferred') and row['title'].strip() and row['spec'], str(row))
        for field in ('spec', 'implementation', 'test', 'evidence', 'parity'):
            name = row.get(field)
            if name is None or name in files:
                continue
            path = (ROOT / name).resolve()
            require(name.startswith(('engine/', 'research/')) and path.is_relative_to(ROOT / name.split('/')[0]) and path.is_file(), f'invalid evidence: {name}')
            files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    behaviours = {row['id']: row for row in engine['records']}
    topics = {row['id']: row for row in semantics['topics']}
    require(len(behaviours) == len(engine['records']) and len(topics) == len(semantics['topics']), 'duplicate inventory identity')
    require({r['system'] for r in behaviours.values()} == set(SYSTEMS), 'missing subsystem')
    require({r['kind'] for r in topics.values()} == set(KINDS), 'missing semantic category')
    for row in behaviours.values():
        admit(row)
    for addr, _, row in claims:
        level = row['level']
        require(row['scope'] in ('branch', 'function'), f'{addr:#x}: missing semantic scope')
        require(type(level) is int and 1 <= level <= 5 and (level < 4 or row['evidence'] and row['evidence'] != row['spec']), f'{addr:#x}: missing independent evidence')
        require(set(row['behaviours']) <= behaviours.keys() and len(set(row['behaviours'])) == len(row['behaviours']), f'{addr:#x}: invalid behaviour links')
    return versions, behaviours, claims, topics, files, semantics['cross_build']


def exclusion(name, size, role):
    if role == 'native_external_symbol_interface' or name.startswith('.') and size == 6:
        return 'imports/PLT'
    if 'alias' in role:
        return 'aliases'
    if role.startswith('ELF_') or re.match(r'^(?:[cd]tor_\d+$|\.(?:init|term)_proc$|_Unwind_|__.*frame|__divdi3$|_ZSt)', name):
        return 'runtime'
    return None


def identity(name, best, sources, documented, cross_build):
    """Exclusive grade and overlapping provenance. Never infer an algorithm from a name."""
    routes = []
    slot = re.search(r'(?:__|::)vf[0-9]+$', best, re.I)
    if slot or 'rtti=' in sources:
        routes.append('RTTI')
    if 'assert=' in sources:
        routes.append('assert')
    symbol = name and not name.startswith(('sub_', 'nullsub', 'unk_'))
    if symbol:
        routes.append('symbol')
    if documented:
        routes.append('documented')
    if cross_build:
        routes.append('cross-build')
    descriptive = symbol and not slot and ('::' in name or name in ('main', 'pow', 'ufc_crypt', 'setup_salt', 'mk_keytab', 'output_conversion'))
    if documented or cross_build or 'assert' in routes or descriptive:
        return 'S1b', routes
    return ('S1a' if routes else 'S0'), routes


def identity_counts(rows):
    counts = {'S1a': 0, 'S1b': 0}
    for grade, weight in rows:
        if grade in ('S1a', 'S1b'):
            counts['S1a'] += weight
        if grade == 'S1b':
            counts['S1b'] += weight
    return counts


def correspondences(db, records):
    path = 'research/engine/seraphim-native-route.md'
    lines = (ROOT / path).read_text().lower().splitlines()
    result = {}
    for record in records:
        line = record['line']
        require(0 < line <= len(lines) and record['role'].strip(), 'invalid correspondence')
        for build in (BUILD, 'win228eng', 'gold228-rus'):
            addr = int(record[build], 16)
            require(f'{addr:x}' in lines[line-1] and db.execute(
                "SELECT 1 FROM functions WHERE build=? AND address=? AND variant='original'",
                (build, addr)).fetchone(), f'cross-build mismatch at {path}:{line} ({build})')
        key = int(record[BUILD], 16)
        require(key not in result, 'duplicate correspondence')
        result[key] = encode(dict(record, spec=path))
    return result


def owners(db, specs, peers):
    db.execute('ATTACH DATABASE ? AS recovered', (EFFECTIVE.as_uri() + '?mode=ro',))
    sha, = db.execute('SELECT binary_sha256 FROM builds WHERE build=?', (BUILD,)).fetchone()
    require(db.execute('SELECT binary_sha256 FROM recovered.builds WHERE build=?', (BUILD,)).fetchone() == (sha,), 'effective build mismatch')
    require(sha == '55ede8a88103672d48ecc28c440f59c92ec4365a77b0399ca95a67bd8681c995', 'semantic registry requires its staged Linux build')
    with (ROOT / 'research/builds/armalion-source-tree.tsv').open() as stream:
        catalogue = {(r['class'] + '__' + r['method']).casefold() for r in csv.DictReader(stream, delimiter=chr(9))}
    rows = db.execute('''SELECT f.address,f.name,json_extract(f.data,'$.size'),e.role,f.best_name,
            json_extract(f.data,'$.identity_join.name_sources')
        FROM functions f JOIN recovered.effective e USING(build,address)
        WHERE f.build=? AND f.variant='original' ORDER BY address''', (BUILD,))
    result, identities = {}, {}
    end = 0
    for addr, name, size, role, best, sources in rows:
        reason = exclusion(name, size, role)
        require(size > 0 and (reason or addr >= end), f'overlapping owner {addr:#x}')
        if not reason:
            end = addr + size
        spec = specs.get(addr)
        require(not (reason and spec), f'excluded owner {addr:#x}')
        grade, routes = identity(name, best, sources or '', bool(spec), addr in peers)
        if 'assert' in routes and best.casefold() in catalogue:
            routes.append('Armalion name')
        if reason:
            grade = 'excluded'
        identities[addr] = (BUILD, addr, grade, best, ','.join(routes), peers.get(addr))
        level = int(grade in ('S1a', 'S1b'))
        if spec:
            level = spec['level'] if spec['scope'] == 'function' else 1
        result[addr] = (BUILD, addr, size, reason, spec['system'] if spec else 'unmapped',
                        level, spec['review'] if spec else 'inferred',
                        encode(spec) if spec else None)
    require(len(result) == 16004 and specs.keys() <= result.keys(), f'incomplete Linux inventory or unknown owner: {specs.keys() - result.keys()}')
    return sha, result, identities


def leads(native):
    # Textual matches are leads, never extra S1 credit or proof of a call.
    pattern = re.compile(r'\b(?:0x|sub_)(0?8[0-9a-f]{6})\b', re.I)
    with (ROOT / 'research/log/autoresearch-results.tsv').open() as findings:
        for number, line in enumerate(findings, 1):
            for addr in sorted({int(m, 16) for m in pattern.findall(line)} & native.keys()):
                yield addr, number, line.split('\t', 1)[0]


def rechecks(root, queue, kind='armalion-recheck'):
    """Keep new observations distinct from missing originals and semantic grades."""
    evidence = [item for unit in queue['units'] for item in unit['evidence']]
    originals = {item['file'] for item in evidence}
    rows = []
    for item in evidence:
        if item.get('class') != kind:
            continue
        path = root / item['file']
        require(path.resolve() == path and path.is_relative_to(root / 'evidence/runs')
                and path.is_file(), 'unsafe reconstruction receipt')
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == item['sha256'], 'changed reconstruction receipt')
        records = json.loads(data)
        require(isinstance(records, list) and records, 'empty reconstruction receipt')
        for row in records:
            require(row['original'] in originals and row['original'].startswith('tmp/')
                    and row['verdict'] in ('reproduced', 'partial', 'open')
                    and row['limits'] and row['evidence'], 'invalid reconstruction binding')
            rows.append((row['original'], row['verdict'], item['file'], item['sha256'], encode(row)))
    require(len({r[0] for r in rows}) == len(rows), 'duplicate reconstruction binding')
    return sorted(rows)


def port_control(root, queue):
    items = [e for u in queue['units'] for e in u['evidence'] if e.get('class') == 'armalion-port-control']
    if not items:
        return None
    require(len(items) == 1, 'duplicate Armalion control')
    item = items[0]
    path = root / item['file']
    require(path.resolve() == path and path.is_relative_to(root / 'evidence/runs'), 'unsafe control path')
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == item['sha256'], 'changed Armalion control')
    record = json.loads(data)
    require(record['scope'] == 'port-only' and record['runs'] == 2
            and re.fullmatch(r'[\w.-]+', record['pair']) and not record['pair'].startswith('.')
            and record['paired_frames'] > 0
            and sum(name.endswith('.png') for name in record['hashes']) == record['paired_frames']
            and 'samples.json' in record['hashes'], 'invalid control scope')
    for run in ('a', 'b'):
        for name, expected in record['hashes'].items():
            base = path.parent / record['pair'] / run
            file = base / name
            require(file.resolve() == file and file.is_relative_to(base) and file.is_file(), 'unsafe capture path')
            with file.open('rb') as stream:
                require(hashlib.file_digest(stream, 'sha256').hexdigest() == expected, 'Armalion repeat drift')
    return {key: record[key] for key in ('paired_frames', 'orientations', 'commands', 'mesh_directories')}


def original_pointer(root, queue, kind='armalion-original-pointer'):
    items = [e for u in queue['units'] for e in u['evidence'] if e.get('class') == kind]
    if not items:
        return None
    require(len(items) == 1, 'duplicate original pointer receipt')
    item = items[0]
    path = root / item['file']
    require(path.resolve() == path and path.is_relative_to(root / 'evidence/runs'), 'unsafe observation path')
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == item['sha256'], 'changed original pointer receipt')
    record = json.loads(data)
    require(record['scope'] == kind + '-v1' and record['observations']
            and record['hashes'] and record['claims'], 'incomplete original pointer observation')
    if kind == 'armalion-held-pointer':
        for row in record['observations']:
            require(type(row.get('held_view_dx')) is int
                    and f"{row['build']}/frames/steering.jsonl" in record['hashes'],
                    'missing original release observation')
    if kind == 'armalion-timed-trajectory':
        require([r['build'] for r in record['observations']] == ['september', 'december']
                and len(record['claims']) == 4, 'incomplete trajectory builds or claims')
        for row in record['observations']:
            suffix = '/' + row['build'] + '/'
            require(row['clock_steps'] == row['frames'] > 0
                    and 0 < row['speed_samples'] == row['distance_samples'] <= row['frames']
                    and row['frequency'] > 0 and 0 < row['first_motion_ticks'] <= row['last_motion_ticks'] <= row['raw_ticks']
                    and all(any(path.endswith(suffix + name) for path in record['hashes'])
                            for name in ('clock.json', 'actual.json', 'frames/steering.jsonl', 'events.log')),
                    'incomplete elapsed trajectory')
    for base, bindings in ((path.parent, record['hashes']),
                           (root / 'evidence/workflow-reference-20261016/native-launch-claims', record['claims'])):
        for name, expected in bindings.items():
            source = base / name
            require(source.resolve() == source and source.is_relative_to(base) and source.is_file(),
                    'unsafe observation input')
            with source.open('rb') as stream:
                require(hashlib.file_digest(stream, 'sha256').hexdigest() == expected, 'original observation drift')
    return {key: record[key] for key in ('viewport', 'click', 'observations')}


def recheck_counts(first, followup):
    verdicts = {row[0]: row[1] for row in first}
    for original, verdict, *_ in followup:
        require(verdicts.get(original) == 'partial', 'follow-up requires a prior partial claim')
        verdicts[original] = verdict
    return Counter(verdicts.values())


TABLES = {
    **research_corpus.SCHEMA,
    'progress_identity': 'build TEXT,address INTEGER,grade TEXT,best_name TEXT,routes TEXT,correspondence TEXT,PRIMARY KEY(build,address)',
    'progress_claim': 'address INTEGER,study TEXT,scope TEXT,level INTEGER,review TEXT,record TEXT,PRIMARY KEY(address,study)',
    'progress_owner': 'build TEXT,address INTEGER PRIMARY KEY,bytes INTEGER,excluded TEXT,system TEXT,level INTEGER,review TEXT,spec TEXT',
    'progress_behaviour': 'id TEXT PRIMARY KEY,system TEXT,level INTEGER,review TEXT,mode TEXT,record TEXT',
    'progress_link': 'address INTEGER,behaviour TEXT,PRIMARY KEY(address,behaviour)',
    'progress_topic': 'id TEXT PRIMARY KEY,kind TEXT,system TEXT,record TEXT',
    'progress_lead': 'address INTEGER,line INTEGER,finding TEXT,PRIMARY KEY(address,line)',
    'progress_file': 'path TEXT PRIMARY KEY,sha256 TEXT',
    'progress_context': 'kind TEXT,id TEXT,status TEXT,evidence TEXT,PRIMARY KEY(kind,id)',
    'progress_graft': 'repository TEXT PRIMARY KEY,current INTEGER,total INTEGER,measured TEXT',
    'progress_graft_source': 'dimension TEXT,label TEXT,mentions INTEGER,measured TEXT,PRIMARY KEY(dimension,label)',
    'progress_armalion_recheck': 'original TEXT PRIMARY KEY,verdict TEXT,receipt TEXT,sha256 TEXT,record TEXT',
    'progress_armalion_followup': 'original TEXT PRIMARY KEY,verdict TEXT,receipt TEXT,sha256 TEXT,record TEXT',
    'progress_history': 'sequence INTEGER PRIMARY KEY,snapshot TEXT',
}


def collect(db, graft):
    versions, behaviours, claims, topics, files, bindings = inventory()
    specs = primary_claims(claims)
    sha, native, identities = owners(db, specs, correspondences(db, bindings))
    links = sorted({(addr, key) for addr, _, spec in claims for key in spec['behaviours']})
    tables = dict(progress_owner=list(native.values()), progress_link=links,
                  progress_identity=list(identities.values()),
                  progress_claim=sorted((a, f, r['scope'], r['level'], r['review'], encode(r)) for a, f, r in claims),
                  progress_behaviour=sorted((k, b['system'], b['level'], b['review'], b['mode'], encode(b)) for k, b in behaviours.items()),
                  progress_topic=sorted((k, t['kind'], t['system'], encode(t)) for k, t in topics.items()),
                  progress_file=sorted(files.items()), progress_lead=sorted(leads(native)))
    documents, corpus = research_corpus.classify(ROOT / 'research', native)
    tables.update(documents)
    tables['progress_native'] = list(db.execute('''SELECT f.build,f.address,e.source_form,e.role,f.availability
        FROM functions f JOIN recovered.effective e USING(build,address)
        WHERE f.variant='original' ORDER BY f.build,f.address'''))
    builds = Counter(row[0] for row in tables['progress_native'])
    require(builds == dict(db.execute('SELECT build,records FROM builds')) and sum(builds.values()) == 74592,
            'effective owner coverage mismatch')
    corpus['builds'] = builds
    corpus['owners'] = len(specs)
    corpus['identity_routes'] = Counter(route for row in identities.values() if row[2] != 'excluded'
                                        for route in row[4].split(',') if route)
    corpus['best_named'] = sum(not r[3].startswith(('sub_', 'nullsub')) for r in identities.values())
    corpus['excluded_named'] = sum(r[2] == 'excluded' and not r[3].startswith(('sub_', 'nullsub')) for r in identities.values())
    corpus['claims'] = len(claims)
    examined = specs.keys() | {r[0] for r in tables['progress_disposition']}
    exact = {r[3] for r in tables['progress_citation'] if r[4] == 'start' and not native[r[3]][3]}
    corpus['exact'] = len(exact)
    corpus['pending'] = len(exact - examined)
    corpus['branches'] = Counter(f"S{r['level']}" for _, _, r in claims if r['scope'] == 'branch')
    groups = {}
    for system in ['all', *SYSTEMS, 'unmapped']:
        functions = [r for r in native.values() if not r[3] and system in ('all', r[4])]
        units = [b for b in behaviours.values() if system in ('all', b['system'])]
        groups[system] = dict(S=coverage((r[5], r[6], 1) for r in functions),
                              identity=identity_counts((identities[r[1]][2], 1) for r in functions),
                              identity_bytes=identity_counts((identities[r[1]][2], r[2]) for r in functions),
                              bytes=coverage((r[5], r[6], r[2]) for r in functions),
                              I=coverage((b['level'], b['review'], 1) for b in units))
    queue = json.loads((ROOT / 'engine/docs/full-reimplementation-work-queue.json').read_text())
    scenarios = json.loads((ROOT / 'engine/tools/scenarios.json').read_text())['scenarios']
    require(len({u['id'] for u in queue['units']}) == len(queue['units']), 'duplicate queue unit')
    require(len({s['name'] for s in scenarios}) == len(scenarios), 'duplicate scenario')
    with (ROOT / 'engine/verify/ledger.tsv').open() as stream:
        regressions = list(csv.DictReader(stream, delimiter=chr(9)))
    if any(b['level'] == 5 for b in behaviours.values()):
        gates = {u['id']: u['status'] for u in queue['units']}
        require(gates['R0-current-qualified-reference'] == 'done', 'I5 requires an admitted retail reference')
    tables['progress_context'] = sorted(
        [('queue', u['id'], u['status'], encode(u['evidence'])) for u in queue['units']] +
        [('scenario', s['name'], 'repeat only', encode(s)) for s in scenarios] +
        [('regression', r['id'], r['status'], encode(r)) for r in regressions])
    tables['progress_armalion_recheck'] = rechecks(ROOT.parents[1], queue)
    followup = rechecks(ROOT.parents[1], queue, 'armalion-followup')
    tables['progress_armalion_followup'] = followup
    verdicts = recheck_counts(tables['progress_armalion_recheck'], followup)
    tables['progress_graft'] = []
    tables['progress_graft_source'] = source_rows(graft)
    if graft:
        graft_summary(graft['repositories'])
        tables['progress_graft'] = sorted((name, row['current'], row['total'], graft['date'])
                                          for name, row in graft['repositories'].items())
    snapshot = dict(version=versions, date=str(date.today()), groups=groups, corpus=corpus,
                    cohort=[digest([sha, [(a, r[2:5]) for a, r in native.items()], sorted(topics)]),
                            digest(sorted((k, b['system'], b['title']) for k, b in behaviours.items()))],
                    exclusions=Counter(r[3] for r in native.values() if r[3]),
                    topics=Counter(t['kind'] for t in topics.values()), modes=Counter(b['mode'] for b in behaviours.values()),
                    branches=Counter(f"S{s['level']}" for s in specs.values() if s['scope'] == 'branch'),
                    leads=len(tables['progress_lead']), links=len(links), source=digest(tables),
                    differences=sum(b['difference'] for b in behaviours.values()),
                    contexts=Counter(r[0] for r in tables['progress_context']))
    control = port_control(ROOT.parents[1], queue)
    if control:
        snapshot['armalion_port_control'] = control
    if original := original_pointer(ROOT.parents[1], queue):
        snapshot['armalion_original_pointer'] = original
    if held := original_pointer(ROOT.parents[1], queue, 'armalion-held-pointer'):
        snapshot['armalion_held_pointer'] = held
    if timed := original_pointer(ROOT.parents[1], queue, 'armalion-timed-trajectory'):
        snapshot['armalion_timed_trajectory'] = timed
    if verdicts:
        snapshot['armalion_recheck'] = verdicts
    if followup:
        snapshot['armalion_followup'] = Counter(row[1] for row in followup)
    if graft:
        snapshot['graft'] = graft
    snapshot['digest'] = digest({k: v for k, v in snapshot.items() if k != 'date'})
    return tables, snapshot


def history():
    entries = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
    require(isinstance(entries, list), 'expected a snapshot list')
    for index, entry in enumerate(entries):
        require(digest({k: v for k, v in entry.items() if k not in ('date', 'digest')}) == entry['digest'],
                f'corrupt coverage snapshot {index + 1}')
        if index:
            require(entry['date'] >= entries[index - 1]['date'], 'out-of-order snapshots')
            advance([entries[index - 1]], entry)
    return entries


def sync(write=False, refresh_graft=False):
    # Measure before opening the writer. Graft reads this DB; the dashboard is itself indexed.
    measured = measure_graft() if refresh_graft else None
    mode = 'rw' if write else 'ro'
    with sqlite3.connect(DB.as_uri() + '?mode=' + mode, uri=True) as db:
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        previous = history()
        graft = measured or (previous[-1].get('graft') if previous else None)
        tables, current = collect(db, graft)
        if write and db.execute("SELECT 1 FROM sqlite_master WHERE name='progress_history'").fetchone():
            retained = [row[0] for row in db.execute('SELECT snapshot FROM progress_history ORDER BY sequence')]
            require(retained == [encode(s) for s in previous[:len(retained)]], 'history diverged; preserve and reconcile both copies')
        entries = advance(previous, current)
        require(write or entries == previous, 'stale evidence; run evidence_progress.py sync and regenerate the dashboard')
        tables['progress_history'] = [(i, encode(s)) for i, s in enumerate(entries, 1)]
        for name, schema in TABLES.items():
            rows = tables[name]
            if write:
                db.execute(f'CREATE TABLE IF NOT EXISTS {name}({schema})')
                if sorted(db.execute(f'SELECT * FROM {name}')) == rows:
                    continue
                db.execute(f'DELETE FROM {name}')
                if rows:
                    db.executemany(f'INSERT INTO {name} VALUES ({",".join("?" * len(rows[0]))})', rows)
            require(sorted(db.execute(f'SELECT * FROM {name}')) == rows, f'stale relations: {name}')
        if write and entries != previous:
            tmp = HISTORY.with_suffix('.json.tmp')
            tmp.write_text('[\n' + ',\n'.join(encode(s) for s in entries) + '\n]\n')
            tmp.replace(HISTORY)
    return entries


def dashboard(entries):
    if not entries:
        return '## Evidence inventories\n\nNo versioned baseline available.'
    current = entries[-1]
    groups = current['groups']
    versions = '/'.join(map(str, current['version']))
    lines = ['## Evidence inventories', '',
             f"S/I versions **{versions}** · snapshot `{current['digest'][:12]}` · {current['date']}", '',
             'These are **documented lower bounds**, not estimates of game completion. '
             'Supported counts include inferred assessments. Reviewed counts are separate. '
             'A dash means no denominator. Unmapped owners stay in the global total.', '',
             '[Semantic evidence](assessments/semantics.json) · [Method](engine/progress-method.md) · '
             '[Behaviour catalogue](https://github.com/openheilig/engine/blob/main/docs/behaviours.json) · [History](#inventory-history)', '',
             '| Threshold | Supported / inventory | Reviewed | Native bytes / inventory | Reviewed bytes |',
             '|---|---:|---:|---:|---:|']

    def cell(data, level, review='supported'):
        total = data['total']
        if not total or total == data['unknown']:
            return '—'
        count = data[review][level]
        return f'{count:,}/{total:,} ({percent(count, total)})'

    for axis, labels in [('S', ['Recovered', 'Identified', 'Mapped', 'Understood', 'Verified', 'Specified']),
                         ('I', ['Assessed', 'Partial', 'Functional', 'Integrated', 'Regression tested', 'Retail verified'])]:
        for level, label in enumerate(labels):
            data = groups['all'][axis]
            size = groups['all']['bytes']
            if axis == 'S' and level == 1 and 'identity' in groups['all']:
                for grade, title in [('S1a', 'Structural identity'), ('S1b', 'Purpose identified')]:
                    count = groups['all']['identity'][grade]
                    weight = groups['all']['identity_bytes'][grade]
                    lines.append(f"| {grade}+ {title} | {count:,}/{data['total']:,} ({percent(count, data['total'])}) "
                                 f"| {cell(data, 1, 'reviewed')} | {weight:,}/{size['total']:,} ({percent(weight, size['total'])}) "
                                 f"| {cell(size, 1, 'reviewed')} |")
                continue
            cells = [f'{axis}{level}+ {label}', cell(data, level), cell(data, level, 'reviewed')]
            cells += [cell(size, level), cell(size, level, 'reviewed')] if axis == 'S' else ['—', '—']
            lines.append('| ' + ' | '.join(cells) + ' |')

    def describe(counts):
        return ', '.join(f'{key}: {value:,}' for key, value in sorted(counts.items()))

    if 'corpus' in current:
        c = current['corpus']
        if 'identity' in groups['all']:
            ids = groups['all']['identity']
            lines += ['', '### Identity evidence', '',
                      f"**{ids['S1a'] - ids['S1b']:,} structural only · {ids['S1b']:,} with an identified purpose.** "
                      'S1a includes S1b. Class and virtual slot alone never establish purpose. '
                      'An inferred name is not a verified behaviour.', '',
                      f"The original Linux export has {c['best_named']:,} best-named records. "
                      f"{c['excluded_named']:,} are outside the gameplay cohort. Documented roles also cover unnamed owners. "
                      f"Overlapping sources on eligible owners: {describe(c['identity_routes'])}.", '',
                      'The August call-target census uses a different denominator. Earlier snapshots did not split S1.']
        lines += ['', '### Research corpus', '',
                  f"**{c['documents']:,} research files · {c['units']['finding']:,} findings · "
                  f"{sum(c['builds'].values()):,} original records in {len(c['builds'])} builds.** "
                  'Only explicit assessments contribute above S1b. The index includes negative and superseded results.',
                  '', f"**{c['claims']} positive assessments across {c['owners']} distinct Linux owners.** "
                  'Each owner contributes its bytes once. Branch assessments by scope, including overlapping studies: '
                  + describe(c['branches']) + '.',
                  '', f"Of {c['exact']} eligible exact-start candidates, {c['pending']} await triage. "
                  f"[Citation review](assessments/citation-review.tsv) withheld credit for {c['withheld']} ambiguous or negative leads. "
                  'Interior references alone do not qualify.',
                  '', 'Inferred finding categories (one per log entry): ' + describe(c['conclusions']) + '.',
                  '', '<details><summary>Source families, research units and overlapping signals</summary>', '',
                  'Source files: ' + describe(c['families']) + '.',
                  '', 'Indexed units: ' + describe(c['units']) + '.',
                  '', f"{c['references']:,} references to log IDs. Finding signals (overlapping, not verdicts): " + describe(c['signals']) + '.',
                  '', f"**{c['used']} opcodes occur in the static records.** The 116 combined readings include unused opcodes. "
                  'Compiler names and later proposed readings are indexed separately.',
                  '', f"Balance keys: {c['balance']['both']} with file offset and global, "
                  f"{c['balance']['offset_only']} offset only, {c['balance']['global_only']} global only.",
                  '', 'Finding topics (overlapping): ' + describe(c['domains']) + '.',
                  '', '</details>',
                  '', f"Code references: {describe(c['matches'])}. {c['candidates']:,} distinct candidate Linux owners. "
                  'An address inside a span is not an entry point or proof that the builds match.',
                  '', 'See [classification rules](engine/progress-method.md#corpus-classification) and the [findings log](log/README.md).']
    lines += ['', f"**{groups['all']['S']['total'] - groups['all']['S']['supported'][1]:,} eligible owners have no credit beyond recovery.** "
              'An S4 or S5 count of zero means no whole-function evidence at that level in this inventory, not zero research.',
              '', 'Original Linux owners only. Other builds and supplements do not add gameplay units. '
              'Excluded: ' + describe(current['exclusions']) + '.',
              '', 'Indexed examples, not exhaustive totals: ' + describe(current['topics']) + '.',
              '', 'Owners graded from branch evidence only (capped at S1): ' + (describe(current['branches']) or 'none') + '.',
              '', f"{current['links']} explicit function-to-behaviour links. "
              'Evidence modes: ' + describe(current['modes']) + '.',
              '', f"Documented differences: **{current['differences']}**. Context only (no automatic credit): " + describe(current['contexts']) + '.',
              '', '### Subsystem coverage', '',
              'S columns count assigned native owners, not every function a subsystem might need. '
              'I columns count catalogued behaviours. Unknown I levels have no credit and are not proven missing.', '',
              '| System | S1a+ | S1b+ | S3+ | S4+ | S5+ | I2+ | I3+ | I4+ | I5 | Unknown I |',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']

    def identity_cells(group):
        total = group['S']['total']
        if not total or 'identity' not in group:
            return ['—', '—']
        return [f"{group['identity'][grade]:,}/{total:,}" for grade in ('S1a', 'S1b')]
    for system in SYSTEMS + ['unmapped']:
        g = groups[system]
        cells = [cell(g['S'], i) for i in (3, 4, 5)] + [cell(g['I'], i) for i in (2, 3, 4, 5)]
        lines.append('| ' + ' | '.join([system, *identity_cells(g), *cells, str(g['I']['unknown'])]) + ' |')
    if graft := current.get('graft'):
        repos = graft['repositories']
        split = ' · '.join(f"{name} {row['current']:,}/{row['total']:,}" for name, row in sorted(repos.items()))
        lines += ['', '### Graft file coverage', '',
                  f"**{graft_summary(repos)}** eligible files at the {graft['date']} index snapshot. {split}.", '',
                  'This counts hash-matched files across the three private integrations, including metadata-only '
                  'records. It excludes the separate private allowlist. It does not measure resolved links, '
                  'native ownership, understanding or parity. Run `./doctor graft` for live coverage.']
        if 'source' in graft:
            statuses = {'unresolved': 0, **graft['source']}
            lines += ['', '### Source resolution', '',
                      f"**{sum(statuses.values()):,} source mentions** at the {graft['date']} index snapshot. "
                      'Status and category count the same mentions. Neither adds S/I credit.', '']
            if queue := graft.get('queue'):
                lines += [f"Queue: {queue['review']:,} of {queue['paths']:,} distinct declared evidence paths need review. "
                          f"Counted {queue['projections']:,} mirrored mentions once. This snapshot includes logs, "
                          "text and directories omitted by earlier filename scans. Examples are not dependencies.", '']
            for title, counts in (('Status', statuses), ('Category', graft['source_categories'])):
                lines += [title + ': ' + ' · '.join(f'{k} {v:,}' for k, v in sorted(counts.items())), '']
    if checks := current.get('armalion_recheck'):
        lines += ['', '### Armalion evidence rechecks', '',
                  f"Of {sum(checks.values())} historical claims selected for follow-up: "
                  f"{checks.get('reproduced', 0)} reproduced, {checks.get('partial', 0)} partially supported, "
                  f"{checks.get('open', 0)} open. These are new observations, not restored originals, "
                  "semantic credit or retail parity. The original path gaps remain visible.", '']
        if again := current.get('armalion_followup'):
            lines += [f"Second pass on {sum(again.values())} partial claims: "
                      f"{again.get('reproduced', 0)} reproduced, {again.get('partial', 0)} partial, "
                      f"{again.get('open', 0)} open. These results are included above, not added to the total.", '']
    if control := current.get('armalion_port_control'):
        lines += ['**Port repeatability, not native parity.** Two isolated runs matched across '
                  f"{control['paired_frames']} frames, {control['orientations']} equipped orientations and "
                  f"{control['commands']} movement requests. These two runs sampled only the port.", '',
                  f"**Mesh directory verification complete:** both historical readers were tested on all "
                  f"{control['mesh_directories']} non-sentinel meshes. The old reader accepted none; the corrected "
                  "reader accepted all. The identities of the original seven samples remain unknown.", '']
    if original := current.get('armalion_original_pointer'):
        width, height = original['viewport']
        x, y = original['click']
        lines += ['### Armalion baseline: release position unrecorded', '',
                  f'Scenery displacement in pixels after a click at ({x}, {y}) on a {width}×{height} viewport. '
                  'Original Windows builds ran under Wine. This measures screen motion, not world speed or pause timing.', '',
                  '| Build | Original (x, y) | Port (x, y) |', '|---|---:|---:|']
        for row in original['observations']:
            lines.append(f"| {row['build'].title()} | {tuple(row['original_px'])} | {tuple(row['port_px'])} |")
        lines.append('')
    if held := current.get('armalion_held_pointer'):
        x, y = held['click']
        lines += ['### Armalion: matched release view', '',
                  f'At ({x}, {y}), compare scenery displacement in pixels when the camera has moved '
                  'the same distance at button release. The original held the button for 120 ms. '
                  'Matching the view does not establish equal elapsed time or general movement parity.', '',
                  '| Build | Camera x at release (px from start) | Original (x, y) | Port (x, y) |',
                  '|---|---:|---:|---:|']
        for row in held['observations']:
            lines.append(f"| {row['build'].title()} | {row['held_view_dx']} | "
                         f"{tuple(row['original_px'])} | {tuple(row['port_px'])} |")
        lines.append('')
    if timed := current.get('armalion_timed_trajectory'):
        lines += ['### Armalion: elapsed road movement', '',
                  'Replay starts from the measured pre-click clock. Input and raw frame intervals drive the port, '
                  'not the original positions. Times are relative to the pre-click frame. '
                  'The check covers the selected road and builds, not host performance or other routes.', '',
                  '| Build | Frames | First / last motion (ms) | Position / camera errors | Speed and distance pairs | Float32 errors | Clean exit |',
                  '|---|---:|---:|---:|---:|---:|---|']
        for row in timed['observations']:
            ms = 1000.0 / row['frequency']
            lines.append(f"| {row['build'].title()} | {row['frames']} | "
                         f"{row['first_motion_ticks']*ms:.1f} / {row['last_motion_ticks']*ms:.1f} | "
                         f"{row['position_errors']} / {row['camera_errors']} | {row['speed_samples']} | "
                         f"{row['float32_errors']} | {'Yes' if row['clean_exit'] else 'No'} |")
        lines.append('')
    lines += ['', '### Inventory history', '',
              'Compare within a version. A version change can add units without a regression. '
              'Full cumulative counts, review status and byte weights for each subsystem are in the history file.', '',
              '| Date | S/I versions | S1a+ | S1b+ | S3+ | S4+ | S5+ | I2+ | I3+ | I4+ | I5 |',
              '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for entry in entries[-12:]:
        g = entry['groups']['all']
        cells = [cell(g['S'], i) for i in (3, 4, 5)] + [cell(g['I'], i) for i in (2, 3, 4, 5)]
        lines.append('| ' + ' | '.join([entry['date'], '/'.join(map(str, entry['version'])), *identity_cells(g), *cells]) + ' |')
    if len(entries) == 1:
        lines += ['', 'First baseline. No trend yet.']
    else:
        last = entries[-2]
        lines += ['', 'Changes since the previous snapshot (supported counts, not percentage points):', '',
                  '| System | Eligible owners | S3+ | S4+ | S5+ | Behaviours | I2+ | I3+ | I4+ | I5 |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for system, group in sorted(groups.items()):
            before = last['groups'][system]
            changes = []
            for axis, start in [('S', 3), ('I', 2)]:
                changes.append(group[axis]['total'] - before[axis]['total'])
                changes.extend(group[axis]['supported'][i] - before[axis]['supported'][i] for i in range(start, 6))
            if system == 'all' or any(changes):
                lines.append('| ' + system + ' | ' + ' | '.join(f'{v:+d}' for v in changes) + ' |')
    return '\n'.join(lines)


def check_dashboard(entries):
    directory = HISTORY.parent
    require(entries, 'missing coverage history')
    require(dashboard(entries) in (directory.parent / 'progress.md').read_text(), 'dashboard is stale')
    require(entries[-1]['digest'][:12] in (directory / 'progress.svg').read_text(), 'SVG is stale')
    require(entries[-1]['digest'].encode() in (directory / 'progress.png').read_bytes(), 'PNG is stale')


def gaps():
    with sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True) as db:
        rows = db.execute('''SELECT b.id,b.level,b.record,min(o.level) FROM progress_behaviour b
            LEFT JOIN progress_link l ON l.behaviour=b.id LEFT JOIN progress_owner o USING(address)
            GROUP BY b.id ORDER BY b.id''')
        for key, level, raw, semantic in rows:
            row = json.loads(raw)
            if (semantic or 0) >= 3 and not row['implementation']:
                print('understood without implementation:', key)
            if row['implementation'] and (semantic or 0) < 3:
                print('implementation with incomplete S3 links:', key)
            if (level or 0) >= 2 and not row['test']:
                print('functional without linked regression:', key)
            if row['difference']:
                print('observed difference:', key)
        for address, count, ids in db.execute('''SELECT address,count(*),group_concat(behaviour)
                FROM progress_link JOIN progress_owner USING(address)
                WHERE level<3 GROUP BY address ORDER BY count(*) DESC,address'''):
            print(f'unresolved dependency: {address:#x} ({count} linked behaviours: {ids})')
        for address, in db.execute('SELECT address FROM progress_owner WHERE level>=3 AND address NOT IN (SELECT address FROM progress_link)'):
            print(f'understood without linked behaviour: {address:#x}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('sync', 'check', 'gaps', 'corpus'))
    parser.add_argument('--graft', action='store_true', help='record file coverage and source resolution during sync')
    parser.add_argument('--owner', type=lambda s: int(s, 0), help='show all candidate references for this Linux owner')
    parser.add_argument('--finding', help='show one finding, including suffixes such as 0b')
    try:
        args = parser.parse_args()
        action = args.action
        if args.graft and action != 'sync':
            parser.error('--graft requires sync')
        entries = sync(action == 'sync', args.graft)
        print('Evidence:', entries[-1]['digest'][:12], 'snapshots:', len(entries))
        if action == 'check':
            check_dashboard(entries)
            if checks := entries[-1].get('armalion_recheck'):
                print('Armalion rechecks (new evidence only):', checks)
            if again := entries[-1].get('armalion_followup'):
                print('Armalion second pass (included above):', again)
            if control := entries[-1].get('armalion_port_control'):
                print('Armalion port repeat only; original seven unidentified:', control)
            if original := entries[-1].get('armalion_original_pointer'):
                print('Armalion original pointer baseline:', original['observations'])
            if held := entries[-1].get('armalion_held_pointer'):
                print('Armalion matched release views (not timing parity):', held['observations'])
            if timed := entries[-1].get('armalion_timed_trajectory'):
                for row in timed['observations']:
                    print('Armalion timed road:', row['build'], row['frames'], 'frames, errors (XY/view/float32):',
                          row['position_errors'], row['camera_errors'], row['float32_errors'], 'clean exit:', row['clean_exit'])
        if action == 'gaps':
            gaps()
        if action == 'corpus':
            with sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True) as db:
                if args.owner is not None or args.finding:
                    result = db.execute('''SELECT u.path,u.locator,coalesce(f.classification,u.kind),u.label,u.systems,u.signals,
                        group_concat(printf('0x%08x',c.reference) || ':' || c.match)
                        FROM progress_unit u LEFT JOIN progress_citation c USING(path,locator)
                        LEFT JOIN progress_finding f ON u.kind='finding' AND f.line=cast(u.locator AS INTEGER)
                        WHERE (? IS NULL OR c.candidate=?) AND
                        (? IS NULL OR f.id=?)
                        GROUP BY u.path,u.locator ORDER BY u.path,cast(u.locator AS INTEGER)''',
                        (args.owner, args.owner, args.finding, args.finding))
                else:
                    result = db.execute('SELECT path,kind,units FROM progress_document ORDER BY path')
                for row in result:
                    print(*row, sep=chr(9))
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
        sys.exit(f'Progress refused: {error}')
