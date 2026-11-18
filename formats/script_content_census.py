#!/usr/bin/env python3
"""Read-only W0 exact-byte identities; vectoren layout: formats/vectoren.gd.

Exact bytes do not establish semantic equivalence: operands can be tree-local.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def digest(data):
    return hashlib.sha256(data).hexdigest()


def procedures(vector, code):
    if len(vector) < 4:
        raise ValueError('missing procedure count')
    count, = struct.unpack_from('<I', vector)
    if count == 0 or 4 + count * 84 + 4 > len(vector):
        raise ValueError('invalid procedure table')
    for index in range(count):
        pos = 4 + index * 84
        offset, length, quest = struct.unpack_from('<iii', vector, pos + 64)
        if length == 0:
            continue
        if offset < 0 or length < 0 or offset + length > len(code):
            raise ValueError(f'invalid procedure span {index}')
        yield {'index': index, 'name': vector[pos:pos + 64].split(b'\0', 1)[0].decode('latin-1'),
               'offset': offset, 'length': length, 'quest': quest,
               'content_sha256': digest(code[offset:offset + length])}


def self_check():
    vector = bytearray(92)
    struct.pack_into('<I', vector, 0, 1)
    vector[4:8] = b'test'
    struct.pack_into('<iii', vector, 68, 1, 2, -1)
    row, = procedures(vector, b'abcd')
    assert row['content_sha256'] == digest(b'bc') and row['name'] == 'test'
    struct.pack_into('<i', vector, 72, 4)
    try:
        list(procedures(vector, b'abcd'))
    except ValueError:
        pass
    else:
        raise AssertionError('out-of-range span accepted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    self_check()
    baseline = json.loads(args.baseline.read_text())
    files, spans, contents, names = {}, {}, {}, {}
    trees = []
    for target in baseline:
        campaign, tree = target['campaign'], target['tree']
        root = args.install / 'bin'
        if campaign == 'underworld':
            root /= 'addon'
        elif campaign != 'ancaria':
            raise ValueError(f'unknown campaign {campaign}')
        directory = root / tree
        inputs = {name: (directory / name).read_bytes() for name in ('vectoren.bin', 'funkcode.bin')}
        identities = {name: digest(data) for name, data in inputs.items()}
        if identities != target['inputs']:
            raise ValueError(f'baseline identity mismatch: {campaign}/{tree}')
        code_id = identities['funkcode.bin']
        label = f'{campaign}/{tree}'
        files.setdefault(code_id, []).append(label)
        rows = list(procedures(inputs['vectoren.bin'], inputs['funkcode.bin']))
        trees.append({'tree': label, 'inputs': identities, 'nonempty_procedures': len(rows)})
        for row in rows:
            origin = {'tree': label, **row}
            spans.setdefault(f"{code_id}:{row['offset']}:{row['length']}", []).append(origin)
            contents.setdefault(row['content_sha256'], []).append(origin)
            names.setdefault(row['name'], set()).add(row['content_sha256'])
    result = {'evidence_class': 'measured', 'scope': 'exact static bytes only; not semantic or runtime equivalence',
              'limits': 'Same names with different bytes are not classified as similar. Exact bytes can reference distinct tree-local symbols.',
              'summary': {'trees': len(trees), 'code_file_identities': len(files),
                          'nonempty_procedure_occurrences': sum(t['nonempty_procedures'] for t in trees),
                          'target_bound_span_identities': len(spans), 'exact_content_identities': len(contents),
                          'names_with_different_content': sum(len(ids) > 1 for ids in names.values())},
              'trees': trees, 'code_files': files, 'target_bound_spans': spans, 'exact_contents': contents}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    print(json.dumps(result['summary'], sort_keys=True))


if __name__ == '__main__':
    main()
