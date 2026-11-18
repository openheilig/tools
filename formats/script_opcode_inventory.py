#!/usr/bin/env python3
"""Static record framing over W0 exact content representatives, not execution frequency."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
from script_content_census import digest


def frames(code):
    cursor = 0
    while cursor < len(code):
        if cursor + 4 > len(code):
            raise ValueError('truncated header')
        op, length = struct.unpack_from('<HH', code, cursor)
        if length < 4 or cursor + length > len(code):
            raise ValueError('invalid record length')
        yield op
        cursor += length


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--install', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    assert list(frames(b'\x01\x00\x04\x00')) == [1]
    try:
        list(frames(b'\x01\x00\x05\x00'))
    except ValueError:
        pass
    else:
        raise AssertionError('invalid frame accepted')
    inventory = json.loads(args.inventory.read_text())
    code_files = {}
    for tree in inventory['trees']:
        label = tree['tree']
        campaign, name = label.split('/')
        root = args.install / 'bin'
        if campaign == 'underworld':
            root /= 'addon'
        data = (root / name / 'funkcode.bin').read_bytes()
        if digest(data) != tree['inputs']['funkcode.bin']:
            raise ValueError('code identity changed')
        code_files[label] = data
    counts, origins, invalid = Counter(), {}, []
    for content_id, entries in inventory['exact_contents'].items():
        row = entries[0]
        data = code_files[row['tree']][row['offset']:row['offset'] + row['length']]
        if digest(data) != content_id:
            raise ValueError('content identity mismatch')
        try:
            ops = list(frames(data))
        except ValueError as error:
            invalid.append({'content_sha256': content_id, 'origin': row, 'error': str(error)})
            continue
        counts.update(ops)
        for op in set(ops):
            origins.setdefault(op, []).append({'content_sha256': content_id, 'origin': row})
    result = {'class': 'measured', 'scope': 'record framing only; no operand decoding, reachability or runtime frequency',
              'inventory_sha256': digest(args.inventory.read_bytes()),
              'unique_contents': len(inventory['exact_contents']), 'invalid_framing': invalid,
              'opcodes': [{'opcode': op, 'records': count, 'unique_contents': len(origins[op]),
                           'origins': origins[op]} for op, count in counts.most_common()]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    print(json.dumps({'unique_contents': result['unique_contents'], 'invalid_framing': len(invalid),
                      'ranked_opcodes': [(r['opcode'], r['records']) for r in result['opcodes']]}))


if __name__ == '__main__':
    main()
