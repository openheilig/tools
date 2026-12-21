#!/usr/bin/env python3
"""Authored class2 source cases, NOT native execution or R0 admission.

Sources and precision limits: engine/docs/evidence/w1/w1-class2-source-contract.md.
"""
import argparse
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import struct

ANALYSIS_SHA = '55ede8a88103672d48ecc28c440f59c92ec4365a77b0399ca95a67bd8681c995'
LOAD_BASE = 0x08048000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def f32(value):
    return struct.unpack('<f', struct.pack('<f', float(value)))[0]


def trunc_div(numerator, denominator):
    if denominator == 0:
        raise ValueError('zero denominator')
    sign = -1 if (numerator < 0) != (denominator < 0) else 1
    return sign * (abs(numerator) // abs(denominator))


def live_attribute(base, level):
    product = (base * (level - 1)) & 0xffffffff
    signed = product - 0x100000000 if product >= 0x80000000 else product
    return (base + trunc_div(signed, 10)) & 0xffff


def source_base(base, live, level, step, ratio):
    total = base[0] + base[3]
    denominator = base[0] + base[3] + trunc_div(base[0] * (level - 1), 10) + trunc_div(base[3] * (level - 1), 10)
    if denominator <= 0:
        raise ValueError('degenerate authored base')
    with localcontext() as context:
        context.prec = 80
        exponent = Decimal.from_float(step) * max(0, 60 - total) + Decimal('1.5')
        # The original x87 power path spills the power result to float64.
        powered = float(Decimal(denominator) ** exponent)
        composed = Decimal(live[0] + live[3]) / Decimal(denominator) * Decimal.from_float(powered) * Decimal.from_float(ratio)
        maximum = int(composed)
        alternative = int((live[0] + live[3]) / denominator * math.pow(denominator, float(exponent)) * ratio)
        distance = min(composed - int(composed), int(composed) + 1 - composed)
        if alternative != maximum or distance < Decimal('0.000001'):
            raise ValueError('authored case needs exact x87 numerical proof near truncation boundary')
        return maximum, str(distance)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert trunc_div(-19, 10) == -1 and trunc_div(19, 10) == 1
    assert live_attribute(255, 130) == 3544  # original32-bit multiply, signed division, u16 store
    assert live_attribute(65535, 65535) == 45875
    binary = args.binary.read_bytes()
    runtime = (args.install / 'sacred').read_bytes()
    if sha(binary) != ANALYSIS_SHA:
        raise ValueError('reference requires the selected Linux analysis binary identity')
    def scalar(address, fmt):
        offset = address - LOAD_BASE
        size = struct.calcsize(fmt)
        data = binary[offset:offset + size]
        if len(data) != size or data != runtime[offset:offset + size]:
            raise ValueError('selected runtime constant differs or is unavailable')
        return struct.unpack(fmt, data)[0]
    life_offset = 0x081f4ffa - LOAD_BASE
    if binary[life_offset:life_offset + 1462] != runtime[life_offset:life_offset + 1462]:
        raise ValueError('selected runtime life function differs')
    step = scalar(0x086e6174, '<f')
    ratio = scalar(0x086e6180, '<d')
    triple = scalar(0x086e618c, '<f')
    if triple != 3.0:
        raise ValueError('selected special life multiplier differs')
    creature_bytes = (args.install / 'pak/creature.pak').read_bytes()
    balance = (args.install / 'bin/balance.bin').read_bytes()
    if len(creature_bytes) < 256 or (len(creature_bytes) - 256) % 86 or len(balance) < 2252:
        raise ValueError('owned definition/balance input is truncated')
    def bf(offset):
        value, = struct.unpack_from('<f', balance, offset)
        if not math.isfinite(value):
            raise ValueError('nonfinite owned balance field')
        return value
    definitions = {}
    for offset in range(256, len(creature_bytes), 86):
        ident, = struct.unpack_from('<I', creature_bytes, offset)
        definitions.setdefault(ident, creature_bytes[offset:offset + 86])
    cases = []
    for ident in (41, 137):
        definition = definitions[ident]
        if definition[4] != 2 or 10 in definition[20:28]:
            raise ValueError('selected ordinary class2/no-skill10 definition changed')
        base = list(definition[12:18])
        for level in (1, 2):
            live = [live_attribute(value, level) for value in base]
            maximum, margin = source_base(base, live, level, step, ratio)
            for difficulty in (1, 2):
                points = [(bf(740 + i * 8), bf(744 + i * 8)) for i in range(5)]
                interval = next((i for i in range(3) if points[i][0] <= level <= points[i + 1][0]), 3)
                lo, hi = points[interval:interval + 2]
                with localcontext() as context:
                    context.prec = 80
                    slope = (Decimal.from_float(hi[1]) - Decimal.from_float(lo[1])) / (Decimal.from_float(hi[0]) - Decimal.from_float(lo[0]))
                    curve = f32(Decimal(level) * slope + Decimal.from_float(lo[1]))
                tail = f32(curve * bf(1836 + (difficulty - 1) * 4))
                for mode in ('ordinary', 'boss', 'champion', 'both'):
                    factor = 1.0
                    staged = maximum
                    if mode != 'ordinary':
                        factor = bf(2244 if mode in ('boss', 'both') else 2248)
                        if ident == 137:
                            factor = f32(factor * triple)
                        staged = int(staged * factor)
                    for block8 in (False, True):
                        before_tail = trunc_div(104 * staged, 100) if block8 else staged
                        if before_tail == 0:
                            before_tail = 100
                        cases.append({'type': ident, 'level': level, 'difficulty': difficulty,
                                      'base': base, 'live': live, 'source_skill_slots': list(definition[20:28]),
                                      'permanent_skill_ranks': [0] * 8, 'mode': mode, 'block_flag8': block8,
                                      'base_hp': maximum, 'base_truncation_margin': margin, 'special_factor_f32': factor,
                                      'curve_f32': curve, 'tail_f32': tail, 'expected_hp': int(before_tail * tail)})
    result = {'class': 'reasoned', 'scope': 'authored source-equation cases, not live native observations or accepted R0',
              'precision_limits': 'Decimal80 and binary64 agree on selected base integer truncation with margin>=1e-6; exact x87 execution/whole numerical domain remains unproved.',
              'authored_context': 'nonhero reference>16, life owner matches, no linked actor/multiplayer/equipment/effects/art/skill10; no gameplay state or RNG executed',
              'inputs': {'analysis_binary': sha(binary), 'runtime_binary': sha(runtime), 'creature.pak': sha(creature_bytes), 'balance.bin': sha(balance)},
              'machine_constants': {'step_f32': step, 'ratio_f64': ratio, 'special_multiplier_f32': triple},
              'cases': cases,
              'negative_contracts': ['owner mismatch writes no life fields in source; engine admission must refuse without mutation',
                                     'nonzero linked actor/multiplayer/effects require separately qualified state',
                                     'level>2 is not accepted by current engine native_profile',
                                     'missing creature definition must not invent default attributes']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'source_derived_cases': len(cases), 'types': [41, 137], 'R0_admitted': False, 'native_executed': False}))


if __name__ == '__main__':
    main()
