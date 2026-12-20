"""Index authored research units. Lexical signals never confer a semantic grade."""
from bisect import bisect_right
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

# Output files are not evidence for the next run. Keep both historical snapshots separate.
OMIT = {'.gitignore', 'LICENSE', 'progress.md', 'progress/progress.png', 'progress/progress.svg',
        'progress/progress-history.json', 'progress/coverage-history.json',
        'progress/openheilig-relations.sqlite.gz'}
LOG = 'log/autoresearch-results.tsv'
SCHEMA = {
    'progress_document': 'path TEXT PRIMARY KEY,kind TEXT,sha256 TEXT,units INTEGER',
    'progress_unit': 'path TEXT,locator TEXT,kind TEXT,label TEXT,systems TEXT,signals TEXT,PRIMARY KEY(path,locator)',
    'progress_citation': 'path TEXT,locator TEXT,reference INTEGER,candidate INTEGER,match TEXT,PRIMARY KEY(path,locator,reference)',
    'progress_native': 'build TEXT,address INTEGER,form TEXT,role TEXT,availability TEXT,PRIMARY KEY(build,address)',
    'progress_finding': 'id TEXT PRIMARY KEY,line INTEGER,slug TEXT,classification TEXT',
    'progress_reference': 'path TEXT,locator TEXT,finding TEXT,PRIMARY KEY(path,locator,finding)',
    'progress_opcode': 'opcode INTEGER PRIMARY KEY,records INTEGER,compiler TEXT,later TEXT,handler TEXT',
    'progress_balance': 'key TEXT PRIMARY KEY,file_offset INTEGER,global_address INTEGER,consumers INTEGER',
    'progress_disposition': 'address INTEGER PRIMARY KEY,path TEXT,locator TEXT,level INTEGER,system TEXT,assessment TEXT',
}
TABLE_KIND = {
    'armalion-script-api.tsv': 'script API', 'armalion-source-tree.tsv': 'method',
    'gold-linux-resource-comparison.tsv': 'resource comparison', 'balance-globals.tsv': 'balance consumer',
    'balance-keymap.tsv': 'balance field', 'combat-art-ids.tsv': 'combat art',
    'dialogue-functions.tsv': 'dialogue', 'settings-cfg-keys.tsv': 'setting',
    'skill-families.tsv': 'skill family', 'script-opcode-names.tsv': 'compiler keyword',
    'autoresearch-results.tsv': 'finding',
    'citation-review.tsv': 'citation review',
}
DOMAINS = {
    'world': r'world|sectors?|terrain|floor|tiles?|doors?|portals?|weather|dungeon|map',
    'movement': r'move\w*|motion|walk\w*|path\w*|waypoint|destination|steer\w*|brak\w*|arrival|arrive\w*|passability|collision|footprints?|nearpoint|held|drag',
    'combat': r'combat|attack\w*|damage|hit|melee|hp|defen[cs]e|weapon\w*|resist\w*|projectile\w*|kill\w*|death|enemy',
    'characters': r'character\w*|class(?:es)?|hero\w*|skill\w*|attributes?|experience|level|progression|stat\w*|dwarf|seraphim',
    'arts': r'spell\w*|arts?|rune\w*|cooldown\w*|cast\w*|buff\w*|curse\w*',
    'items': r'items?|loot|equip\w*|backpack|inventory|affix\w*|potions?|merchant\w*|trade|stash|pickup\w*|drops?',
    'ai': r'ai|aggro|pursu\w*|hostil\w*|wander\w*|targeting|acquisition|outlaw\w*|perception|steering',
    'campaigns': r'campaign\w*|quest\w*|mission\w*|script\w*|opcode\w*|funkcode|startcode|journal|ancaria|underworld|trigger\w*',
    'npcs': r'npc\w*|dialog\w*|talk\w*|vendor\w*|civilian\w*|creature\w*',
    'mounts': r'horse\w*|mounts?|mounted|riding|ride|dismount\w*|stablemaster',
    'saves': r'save\w*|saving|reload\w*|restore\w*|pax|quickload|serializ\w*|persistence|checkpoint\w*',
    'rendering': r'render\w*|pixel\w*|textures?|sprites?|shadows?|granny\w*|grn|depth|draw\w*|mesh\w*|animation\w*|rgb\w*|shader\w*|camera|frames?|lighting|visual\w*',
    'audio': r'audio|sound\w*|music|voice\w*|ambient|ambience|wav|ogg|sfx',
    'ui': r'ui|hud|gui|menus?|settings|input|buttons?|keyboard|mouse|touch|gamepad|taskbar|tooltip\w*|fonts?|cursor|panels?',
    'format': r'formats?|pak|archives?|bytes?|offsets?|header\w*|decode\w*|compression|loader|parser|global\.res|balance\.bin',
    'tooling': r'harness\w*|tools?|probe\w*|debug\w*|gdb|trace\w*|preload|shim|capture\w*|runner|timeout|harness|oracle\w*|observer\w*',
    'platform': r'android|linux|windows|godot|wine|opengl|vulkan|x11|fps|startup|runtime|performance',
    'identity': r'vtable\w*|rtti|identity|symbols?|decompil\w*|pseudocode|callables?|addresses|cross.build|ghidra|ida',
    'lifetime': r'destroy\w*|unregister\w*|lifetime|retirement|destructor\w*|callback\w*|allocator|malloc|free|cleanup',
    'execution': r'launch\w*|xshim|terminal|nosound|nodialog|gtk|locale|taskset|race|sweep\w*|threads?|rss|leak|x86|affinity|timing|clock|pausedelta|constructor|gtk|setlocale|openal',
    'method': r'measur\w*|diagnostic\w*|instrument\w*|observer|methodolog\w*|review|baseline|comparison|control\w*|disclosure|metric\w*|shortread|overs?tat\w*',
    'build': r'binaries|binary|elf|exe|insn|instructions?|supplement\w*|abi|packer|thunk|desync|patches|rsrc',
}
DOMAIN_RE = re.compile(r'\b(?:' + '|'.join(f'(?P<{key}>{value})' for key, value in DOMAINS.items()) + r')\b', re.I)
SIGNALS = {
    'correction': r'correct(?:ed|ion|s)|retract\w*|supersed\w*|overturn\w*|errata|reopened',
    'negative': r'refut\w*|fail\w*|negative|disprov\w*|reject\w*|invalid\w*|mismatch\w*|refus\w*|blocked|not verified|not confirmed',
    'open': r'unknown|unresolved|uncertain|unverified|unproven|open|pending|hypothes\w*|inconclusive|not yet',
    'proposal': r'proposal|proposed|plan|next|todo|candidate',
    'runtime': r'live|observed|sampled|traced|breakpoint\w*|watchpoint\w*|witness\w*|actual\d+',
    'static': r'disassembl\w*|decompil\w*|static|pseudocode|instruction\w*|caller\w*|callee\w*|rtti|vtable\w*',
    'implementation': r'implemented|landed|ported|godot|regression|patched|fixture\w*',
    'verification': r'(?<!not )(?<!never )(?:verified|confirmed|validated|matched|passes|passed)',
    'profile': r'profil\w*|benchmark\w*|throughput|latency|framerate',
}
PATTERNS = {k: re.compile(r'\b(?:' + v + r')\b', re.I) for k, v in SIGNALS.items()}
ADDRESS = re.compile(r'(?<![a-z0-9])(?:(?:0x|sub_|fun_|lgp|@|`)(0?8[0-9a-f]{6})|(0?8(?=[0-9a-f]{0,5}[a-f])[0-9a-f]{6}))(?![a-z0-9])', re.I)


def addresses(text):
    return {int(a or b, 16) for a, b in ADDRESS.findall(text)}


def signals(label, text):
    if not text.strip():
        return ['empty']
    sample = (label + ' ' + text).replace('_', ' ')
    return [key for key, pattern in PATTERNS.items() if pattern.search(sample)] or ['descriptive']


def blocks(text):
    """Preserve paragraph/list/table boundaries and fenced code, with 1-based positions."""
    heading, fence, buf, start = '', '', [], 1
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        marker = stripped[:3] if stripped.startswith(('```', '~~~')) else ''
        title = re.match(r'^#{1,6}\s+(.+)', line)
        if not fence and (not stripped or marker or title or line.startswith(('|', '- ', '* '))):
            if buf:
                yield start, heading, '\n'.join(buf)
                buf = []
            if not stripped:
                continue
            if title:
                heading = title[1].strip()
        if not buf:
            start = number
        buf.append(line)
        if marker and (not fence or marker == fence):
            fence = '' if fence else marker
    if buf:
        yield start, heading, '\n'.join(buf)


def table(name, text):
    kind = TABLE_KIND[name]
    seen = set()
    header = None
    for i, line in enumerate(text.splitlines(), 1):
        fields = line.split('\t')
        if kind == 'finding':
            if line.startswith('#'):
                continue
            if len(fields) != 4 or fields[0] in seen:
                raise ValueError(f'{name}:{i}: duplicate or malformed finding')
            seen.add(fields[0])
            yield i, fields[0] + ' ' + fields[2], kind, fields[3]
            continue
        if kind != 'resource comparison' and (i == 1 or fields == header):
            header = fields
            continue
        if len(fields) != (len(header) if header else 5):
            raise ValueError(f'{name}:{i}: column mismatch')
        label = fields[0]
        if kind in ('compiler keyword', 'resource comparison', 'method'):
            label = ' '.join(fields[:4] if kind == 'method' else fields[:2])
        yield i, label, 'later reading' if kind == 'compiler keyword' and fields[-1] == '-' else kind, line


def units(path, text):
    if path.suffix == '.tsv':
        yield from table(path.name, text)
    elif path.suffix == '.json':
        data = json.loads(text)
        if 'records' in data:
            for group, kind in [('records', 'assessment'), ('topics', 'topic'), ('cross_build', 'cross-build role')]:
                for i, row in enumerate(data.get(group, [])):
                    yield f'/{group}/{i}', row.get('title') or row['role'], kind, json.dumps(row)
        else:
            category = {'balance-keymap.json': 'balance offset', 'script-opcodes.json': 'dispatch case'}[path.name]
            for key, value in data.items():
                yield '/' + key, key, category, json.dumps(value)
    elif path.suffix == '.md':
        for number, heading, paragraph in blocks(text):
            kind = 'prose'
            if path.name.startswith('script-opcodes') and re.match(r'^\| \d+ \|', paragraph):
                kind = 'opcode profile'
                heading = 'opcode ' + paragraph.split('|')[1].strip()
            yield number, heading, kind, paragraph
    else:
        raise ValueError(f'unclassified file type: {path}')


# Classify the stated conclusion separately from incidental signals in the body.
# A verifier can succeed at establishing a negative result.
def conclusion(slug, text):
    if not text.strip():
        return 'missing body'
    opening = re.sub(r'\b0 failed\b', '', (slug + ' ' + text[:100]).lower())
    for category, terms in (
        ('correction', r'correction|retract|supersed|withdrawn|erratum|reopen'),
        ('negative result', r'refut|rejected|refusal|refuses|negative|invalid|reverted|disprov|falsifi|does-not|not-terminal|failed'),
        ('open or proposed', r'^next\b|^unknown\b|^open\b|proposal|hypothesis|inconclusive|pending'),
        ('retrospective', r'retrospective|postmortem'),
        ('implementation', r'implemented|retained private|private engine|port-only|landed|^integrated-|integration now'),
        ('measurement', r'verified|observed|measured|profile only|benchmark|^measure\b'),
        ('method', r'^tool|^project|^harness|instrument|methodolog'),
    ):
        if re.search(terms, opening):
            return category
    return 'reported observation'


def opcodes(root):
    folder = root / 'formats/generated'
    names = {}
    later = {}
    for _, _, kind, line in table('script-opcode-names.tsv', (folder / 'script-opcode-names.tsv').read_text()):
        key, name, _, _ = line.split('\t')
        (later if kind == 'later reading' else names)[int(key)] = name

    def profile(file, column):
        result = {}
        for line in (folder / file).read_text().splitlines():
            if re.match(r'^\| \d+ \|', line):
                fields = line.split('|')
                key = int(fields[1])
                if key in result:
                    raise ValueError(f'duplicate opcode {key} in {file}')
                result[key] = int(fields[column])
        return result

    counts = profile('script-opcodes.md', 4)
    observed = profile('script-opcodes-behaviour.md', 2)
    handlers = json.loads((folder / 'script-opcodes.json').read_text())
    if (set(counts) != set(range(141)) or observed != {k: v for k, v in counts.items() if v}
            or sum(counts.values()) != 1360204 or len(names) != 120 or names.keys() & later.keys()):
        raise ValueError('inconsistent opcode census')
    return [(k, n, names.get(k), later.get(k), handlers.get(str(k), {}).get('handler'))
            for k, n in sorted(counts.items())]


def balance(root):
    folder = root / 'formats/generated'
    offsets = json.loads((folder / 'balance-keymap.json').read_text())
    with (folder / 'balance-keymap.tsv').open() as stream:
        fields = {r['key']: int(r['offset']) for r in csv.DictReader(stream, delimiter=chr(9))}
    if fields != offsets:
        raise ValueError('balance offsets disagree between JSON and TSV')
    result = {key: (key, offset, None, None) for key, offset in fields.items()}
    with (folder / 'balance-globals.tsv').open() as stream:
        for row in csv.DictReader(stream, delimiter=chr(9)):
            key = row['key']
            offset = int(row['file_offset']) if row['file_offset'] else None
            count = int(row['n_consumers'])
            if offset != offsets.get(key) or count != len(row['consumers'].split()):
                raise ValueError(f'inconsistent balance binding: {key}')
            result[key] = (key, offset, int(row['global'], 16), count)
    return sorted(result.values())


def document(path):
    if path.name == 'README.md':
        return 'index'
    if path.name == 'open-questions.md':
        return 'open questions'
    if 'experiment' in path.name:
        return 'experiment'
    if path.name == 'gamepad-and-mobile-touch.md':
        return 'design'
    if path.name == 'progress-method.md' or path.parts[0] == 'method':
        return 'method'
    if path.parts[0] == 'log':
        return 'findings'
    if path.parts[0] == 'builds':
        return 'build comparison'
    if path.parts[0] == 'assessments':
        return 'assessment registry'
    if 'generated' in path.parts:
        return 'generated catalogue'
    if path.parts[0] == 'formats':
        return 'format study'
    if 'proposal' in path.stem:
        return 'proposal'
    if 'correction' in path.stem:
        return 'correction'
    if path.stem.startswith(('native-', 'seraphim-native')):
        return 'native investigation'
    return 'engine study'


def dispositions(root):
    with (root / 'assessments/citation-review.tsv').open() as stream:
        for row in csv.DictReader(stream, delimiter=chr(9)):
            source = row['source']
            path, locator = (LOG, source) if source.isdecimal() else source.split(':')
            yield (int(row['address'], 16), path, locator, int(row['level']), row['system'], row['assessment'])


def classify(root, owners):
    # Include newly authored files before commit, never ignored private artifacts.
    raw = subprocess.check_output(['git', '-C', root, 'ls-files', '-co', '--exclude-standard', '-z'])
    paths = sorted(set(raw.decode().split('\0')) - OMIT - {''})
    documents, records, citations = [], [], []
    findings, references = [], set()
    reference = re.compile(r'\b(?:rows?|findings?)\s*#?(\d+[a-z]?)(?:[–-](\d+))?\b', re.I)
    totals, domains, flags, matches = Counter(), Counter(), Counter(), Counter()
    starts = sorted(owners)
    for name in paths:
        path = root / name
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError(f'missing or unsafe research input: {name}')
        raw = path.read_bytes()
        family = document(Path(name))
        count = 0
        for number, label, kind, text in units(Path(name), raw.decode()):
            locator = str(number)
            if kind in ('finding', 'prose', 'opcode profile'):
                tags = signals(label, text)
            else:
                tags = ['structured']
            search = (path.stem + ' ' + label + ' ' + text).replace('_', ' ')
            systems = sorted({m.lastgroup for m in DOMAIN_RE.finditer(search)}) or ['general']
            records.append((name, locator, kind, label, ','.join(systems), ','.join(tags)))
            count += 1
            totals[kind] += 1
            if kind == 'finding':
                flags.update(tags)
                domains.update(systems)
                identity, slug = label.split(' ', 1)
                findings.append((identity, number, slug, conclusion(slug, text)))
            if kind in ('finding', 'prose'):
                for first, last in reference.findall(text):
                    references.add((name, locator, first))
                    if last and first.isdecimal() and 0 < int(last) - int(first) <= 100:
                        references.update((name, locator, str(n)) for n in range(int(first)+1, int(last)+1))
            if family in ('build comparison', 'assessment registry') or kind in ('balance field', 'balance offset'):
                continue
            for ref in sorted(addresses(text)):
                i = bisect_right(starts, ref) - 1
                owner = starts[i] if i >= 0 and ref < starts[i] + owners[starts[i]][2] else None
                relation = 'unresolved' if owner is None else 'start' if owner == ref else 'interior'
                citations.append((name, locator, ref, owner, relation))
                matches[relation] += 1
        if not count:
            raise ValueError(f'empty research source: {name}')
        documents.append((name, family, sha256(raw).hexdigest(), count))
    ids = {row[0]: str(row[1]) for row in findings}
    starts = {(ref, path, loc) for path, loc, ref, owner, match in citations if match == 'start'}
    reviews = sorted(dispositions(root))
    for address, path, locator, level, system, title in reviews:
        line = ids.get(locator) if path == LOG else locator
        if level not in (0, 1, 2) or (address, path, line) not in starts:
            raise ValueError(f'unsupported citation grade or changed reference {address:#x}: {path}:{locator}')
    refs = sorted(r for r in references if r[2] in ids)
    profiles = opcodes(root)
    keys = balance(root)
    return dict(progress_document=documents, progress_unit=sorted(records), progress_citation=sorted(citations),
                progress_finding=sorted(findings), progress_reference=refs, progress_opcode=profiles,
                progress_balance=keys, progress_disposition=reviews), dict(
        withheld=sum(r[3] == 0 for r in reviews),
        balance=dict(both=sum(r[1] is not None and r[2] is not None for r in keys),
                     offset_only=sum(r[2] is None for r in keys), global_only=sum(r[1] is None for r in keys)),
        conclusions=Counter(row[3] for row in findings), references=len(refs),
        used=sum(bool(row[1]) for row in profiles),
        documents=len(paths), families=Counter(r[1] for r in documents), units=totals, signals=flags,
        domains=domains, matches=matches, candidates=len({r[3] for r in citations if r[3] is not None}))
