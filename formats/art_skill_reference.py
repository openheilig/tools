#!/usr/bin/env python3
"""Skills 20/25 source-equation cases; no native execution or source/R0 admission.

Contract and precision limits: engine/docs/evidence/w1/w1-starting-art-skills-source.md.
"""
import argparse
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import struct

ANALYSIS_SHA = '55ede8a88103672d48ecc28c440f59c92ec4365a77b0399ca95a67bd8681c995'
GROUPS = {20: (0x086e6518, 0x48), 25: (0x086e6408, 0x110)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def f32(value):
    return struct.unpack('<f', struct.pack('<f', float(value)))[0]


def curve(rank, coefficients):
    if rank < 1:
        return 0.0
    with localcontext() as context:
        context.prec = 80
        base, scale, upper = map(Decimal.from_float, coefficients)
        value = base + 2 * (1 - 1 / ((Decimal(rank) - 1) / scale + 1)) * (upper - base)
        return f32(value)


def apply(rows, group, rank, coefficients, percent):
    result = [dict(row) for row in rows]
    if rank == 0:
        return result
    amount = curve(rank, coefficients)
    with localcontext() as context:
        context.prec = 80
        factor = 1 / (1 + Decimal.from_float(amount) * Decimal.from_float(percent))
        for art_id in group:
            for row in result:
                if row['id'] == art_id:
                    row['total'] = max(1.0, f32(Decimal.from_float(row['total']) * factor))
                    if row['remaining'] > row['total']:
                        row['remaining'] = row['total']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--install', type=Path, required=True)
    parser.add_argument('--inputs', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.binary.read_bytes()
    if sha(binary) != ANALYSIS_SHA:
        raise ValueError('selected analysis binary identity required')
    runtime = (args.install / 'sacred').read_bytes()

    def selected(address, size):
        # Exact first two file-backed PT_LOAD mappings of the hash-bound Linux build.
        if 0x08048000 <= address and address + size <= 0x087306d2:
            offset = address - 0x08048000
        elif 0x087316e0 <= address and address + size <= 0x08904e6c:
            offset = 0x6e86e0 + address - 0x087316e0
        else:
            raise ValueError('selected span is outside the qualified file-backed segments')
        data = binary[offset:offset + size]
        if len(data) != size or data != runtime[offset:offset + size]:
            raise ValueError('selected runtime bytes differ or are unavailable')
        return data

    spans = {}
    for address, size in [(0x081f55b0, 60), (0x081f55ec, 897), (0x081f596e, 10265),
                          (0x082047d4, 481), (0x0830740e, 49), (0x083077be, 49)]:
        spans[hex(address)] = {'size': size, 'sha256': sha(selected(address, size))}
    groups = {}
    for skill, (address, size) in GROUPS.items():
        data = selected(address, size)
        values = list(struct.unpack('<' + 'I' * (size // 4), data))
        if 0 not in values:
            raise ValueError('art-id list has no bounded sentinel')
        groups[skill] = values[:values.index(0)]
        spans[hex(address)] = {'size': size, 'sha256': sha(data)}
    spell_table = selected(0x087969a0, 148 * 71)
    spans['0x087969a0'] = {'size': len(spell_table), 'sha256': sha(spell_table)}
    percent, = struct.unpack('<f', selected(0x086e6248, 4))
    balance_bytes = (args.install / 'bin/balance.bin').read_bytes()
    coefficients = struct.unpack_from('<fff', balance_bytes, 356)
    if coefficients != (12.0, 50.0, 300.0):
        raise ValueError('selected owned KO tuning changed; requalify reference controls')
    inputs = json.loads(args.inputs.read_text())
    for hero in inputs['heroes']:
        path = Path(hero['path'])
        if path.resolve().parent != (args.install / 'templates').resolve() or sha(path.read_bytes()) != hero['sha256']:
            raise ValueError('owned template input identity differs')
    cases = []
    for skill, art_id, initial, remaining, rank, expected, expected_remaining in [
        (20, 1023, 3.0, 4.0, 1, 2.6785714626312256, 2.6785714626312256),
        (25, 1059, 15.0, 1.0, 1, 13.392857551574707, 1.0),
        (20, 1022, 30.0, 4.0, 1, 30.0, 4.0),
        (25, 1051, 6.0, 0.0, 1, 6.0, 0.0),
        (20, 1023, 0.25, 0.5, 1, 1.0, 0.5),
        (20, 1023, 0.25, 0.5, 0, 0.25, 0.5),
    ]:
        before = [{'id': art_id, 'total': initial, 'remaining': remaining}]
        after = apply(before, groups[skill], rank, coefficients, percent)
        assert after[0]['total'] == expected and after[0]['remaining'] == expected_remaining
        cases.append({'skill': skill, 'rank': rank, 'before': before, 'after': after})
    duplicate = [{'id': 1023, 'total': 3.0, 'remaining': 4.0}] * 2
    assert all(row['total'] == 2.6785714626312256 for row in apply(duplicate, groups[20], 1, coefficients, percent))
    assert curve(0, coefficients) == 0.0 and curve(1, coefficients) == 12.0
    assert curve(510, coefficients) > curve(255, coefficients)
    joins = []
    for hero in inputs['heroes']:
        for row in hero['art_coefficients']:
            c = row.get('coefficients')
            family = 'combat_art'
            if c is None:
                family = 'spell'
                for index in range(1, 0x47):
                    if struct.unpack_from('<H', spell_table, 148 * index)[0] == row['id']:
                        base, step = struct.unpack_from('<HH', spell_table, 148 * index + 62)
                        c = {'base': base, 'step': step}
                        break
                if c is None:
                    raise ValueError('starting row has neither owned art nor spell coefficients')
            total = f32(c['base'] + c['step'] * row['level'])
            rows = [{'id': row['id'], 'total': total, 'remaining': 0.0}]
            selected_skills = []
            for slot in hero['skills']:
                if slot['id'] in groups:
                    selected_skills.append(slot)
                    rows = apply(rows, groups[slot['id']], slot['level'], coefficients, percent)
            joins.append({'hero': hero['character_type'], 'art': row['id'], 'family': family,
                          'coefficients': c, 'unreduced_total': total,
                          'selected_skills': selected_skills, 'source_reference_total': rows[0]['total'],
                          'serialized_total': row['total'], 'matches_serialized_f32': rows[0]['total'] == f32(row['total'])})
    result = {'class': 'reasoned', 'scope': 'selected source equations and owned serialized input joins; not native observations',
              'analysis_sha256': sha(binary), 'runtime_sha256': sha(runtime), 'balance_sha256': sha(balance_bytes),
              'inputs_sha256': sha(args.inputs.read_bytes()), 'selected_spans': spans, 'groups': groups,
              'KO_coefficients': coefficients, 'percent_f32': percent, 'cases': cases, 'template_joins': joins,
              'controls': ['all duplicate matching rows updated', 'zero rank skipped before helper', 'rank sum may reach 510'],
              'limits': ['Decimal80 reference is not an x87 instruction execution or whole-domain rounding proof',
                         'template joins assume no temporary skill ranks and no item/effect contributions',
                         'saved totals are compared, never reused as unreduced inputs',
                         'other skill branches, art vector lifecycle, ABI and live clocks require qualification'],
              'native_executed': False, 'source_admitted': False, 'R0_admitted': False}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'authored_cases': len(cases), 'template_joins': len(joins), 'R0_admitted': False}))


if __name__ == '__main__':
    main()
