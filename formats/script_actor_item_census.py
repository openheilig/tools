#!/usr/bin/env python3
"""W0 definitions and static CreateNPC operands. No gameplay or semantic admission."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
from pak import probe, blob_index
from startcode import parse
from script_content_census import digest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--install', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    creature_path = a.install / 'pak/creature.pak'
    creature_bytes = creature_path.read_bytes()
    if len(creature_bytes) < 256 or (len(creature_bytes) - 256) % 86:
        raise ValueError('invalid creature stride')
    creatures = {}
    for pos in range(256, len(creature_bytes), 86):
        ident = struct.unpack_from('<I', creature_bytes, pos)[0]
        creatures.setdefault(ident, {'id': ident, 'class': creature_bytes[pos + 4], 'row': (pos - 256) // 86})
    item_path = a.install / 'pak/items.pak'
    _, _, count, layout, _ = probe(item_path)
    if layout != 'blob':
        raise ValueError('items requires blob layout')
    item_bytes = item_path.read_bytes()
    items = {}
    for index, (_, offset, size) in enumerate(blob_index(item_path, count)):
        if offset < 256 + count * 12 or size < 0 or offset + size > len(item_bytes):
            raise ValueError('invalid item index')
        body = item_bytes[offset:offset + size]
        if len(body) < 64:
            continue
        items[index] = {'category': body[46], 'name': body[55:].split(b'\0', 1)[0].decode('latin-1')}
    inventory = json.loads(a.inventory.read_text())
    code = {}
    for tree in inventory['trees']:
        campaign, name = tree['tree'].split('/')
        root = a.install / 'bin'
        if campaign == 'underworld':
            root /= 'addon'
        data = (root / name / 'funkcode.bin').read_bytes()
        if digest(data) != tree['inputs']['funkcode.bin']:
            raise ValueError('input identity drift')
        code[tree['tree']] = data
    references, unresolved = [], []
    for content, origins in inventory['exact_contents'].items():
        row = origins[0]
        data = code[row['tree']][row['offset']:row['offset'] + row['length']]
        if digest(data) != content:
            raise ValueError('content identity drift')
        for offset, op, length, values, ok, tags in parse(data, with_tags=True):
            if op != 1:
                continue
            ids = [value for tag, value in zip(tags, values) if tag == 2]
            origin = {'content_sha256': content, 'procedure': row, 'record_relative_offset': offset}
            if not ok or not ids:
                unresolved.append(origin)
                continue
            references.append({'origin': origin, 'creature_id': ids[0],
                               'creature_class': creatures.get(ids[0], {}).get('class'),
                               'main_hand': ids[1] if len(ids) > 1 else 0,
                               'off_hand': ids[2] if len(ids) > 2 else 0})
    result = {'class': 'measured', 'scope': 'available definitions and decoded CreateNPC operand candidates; not executed births',
              'limits': ['Existing startcode parser is tolerant; candidate operands are not strict full-record admission.',
                         'Static world placements, FillSector, generated drops, chest, reward, shop and dynamic variable producers are not enumerated by this pass.',
                         'Class membership is a necessary filter only; profile runtime, bonuses, skills and ownership can still refuse.',
                         'Shared exact bytes retain tree-local binding uncertainty; representatives are not independent observations.'],
              'inputs': {'creature.pak': digest(creature_bytes), 'items.pak': digest(item_bytes), 'inventory': digest(a.inventory.read_bytes())},
              'creatures': list(creatures.values()), 'items': items,
              'definition_classes': dict(Counter(r['class'] for r in creatures.values() if r['id'])),
              'item_categories': dict(Counter(r['category'] for r in items.values())),
              'static_creature_class_candidates': dict(Counter(r['creature_class'] for r in references)),
              'create_npc_candidates': references, 'unresolved_create_npc': unresolved,
              'consumer_boundary': {'file': 'world/actor_stats.gd:266-271', 'hero': 'references 1..16 require class1',
                                    'nonhero': 'class3/6 or types313/308 class14; other runtime guards still apply'},
              'verified_behavior': 'Only retained corridor evidence from full plan; no new behavior verified by this census.'}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    assert sum(result['definition_classes'].values()) == sum(r['id'] != 0 for r in creatures.values())
    print(json.dumps({'definitions': result['definition_classes'], 'item_categories': result['item_categories'],
                      'create_npc_candidates': len(references), 'unresolved_create_npc': len(unresolved),
                      'referenced_classes': result['static_creature_class_candidates']}))


if __name__ == '__main__':
    main()
