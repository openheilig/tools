#!/usr/bin/env python3
"""Check the existing release order, accepted exits and one active work unit; never execute work."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

WORK_FIELDS = ('question', 'expected_evidence', 'allowed_changes', 'check', 'stop_condition')


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{label} must be nonempty text')
    return value


def ids(value, label):
    if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() for v in value):
        raise ValueError(f'{label} must be a list of packet IDs')
    if len(value) != len(set(value)):
        raise ValueError(f'{label} contains duplicate packet IDs')
    return value


def verify_binding(binding, root):
    if not isinstance(binding, dict):
        raise ValueError('acceptance evidence must be a file/SHA object')
    name = Path(text(binding.get('file'), 'evidence.file'))
    path = (root / name).resolve()
    if name.is_absolute() or not path.is_relative_to(root.resolve()):
        raise ValueError('acceptance evidence must stay inside the workspace')
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != binding.get('sha256'):
        raise ValueError(f'acceptance evidence is missing or changed: {name}')


ROOT = Path(__file__).resolve().parents[4]
STATE = ROOT / 'plans/milestone-0.0.1-audit/release-todos.json'


def check(state, root=ROOT, packet=None):
    if not isinstance(state, dict) or not isinstance(state.get('replan'), dict):
        raise ValueError('worklist and replan must be objects')
    replan = state['replan']
    planned = ids(ids(replan.get('preserved_packet_ids'), 'preserved_packet_ids') +
                  ids(replan.get('new_packet_ids'), 'new_packet_ids'), 'planned packets')
    order = ids(replan.get('execution_order'), 'execution_order')
    rows = state.get('tasks')
    if not planned or not isinstance(rows, list) or any(not isinstance(t, dict) for t in rows):
        raise ValueError('tasks must contain the planned packets')
    row_ids = ids([t.get('id') for t in rows], 'tasks')
    if set(row_ids) != set(planned) or set(order) != set(planned):
        raise ValueError('tasks and execution_order must contain every planned packet exactly once')
    tasks = {t['id']: t for t in rows}
    positions = {name: i for i, name in enumerate(order)}
    for name in order:
        task = tasks[name]
        text(task.get('title'), f'{name}.title')
        text(task.get('exit'), f'{name}.exit')
        for dependency in ids(task.get('depends'), f'{name}.depends'):
            if dependency not in tasks or positions[dependency] >= positions[name]:
                raise ValueError(f'{name} has an unknown, cyclic or out-of-order dependency: {dependency}')

    accepted = {}
    for name in order:
        task = tasks[name]
        if 'acceptance' not in task:
            continue
        acceptance = task['acceptance']
        if not isinstance(acceptance, dict) or acceptance.get('reviewed_by') != 'Main':
            raise ValueError(f'{name} acceptance requires Main review')
        scope = text(acceptance.get('scope'), f'{name}.acceptance.scope')
        criterion = hashlib.sha256(task['exit'].encode()).hexdigest()
        if acceptance.get('exit_sha256') != criterion:
            raise ValueError(f'{name} acceptance does not bind its current exit')
        evidence = acceptance.get('evidence')
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f'{name} acceptance requires bound evidence')
        for binding in evidence:
            verify_binding(binding, root)
        missing = [dep for dep in task['depends'] if dep not in accepted]
        if missing:
            raise ValueError(f'{name} acceptance has unaccepted prerequisites: {", ".join(missing)}')
        accepted[name] = {'id': name, 'scope': scope}

    remaining = [name for name in order if name not in accepted]
    current = remaining[0] if remaining else None
    if state.get('next_execution_packet') != current:
        raise ValueError(f'next_execution_packet must be {current}, not {state.get("next_execution_packet")}')
    if packet is not None and packet != current:
        raise ValueError(f'cannot select {packet}; current packet is {current}')
    action = state.get('current_action')
    if current is None:
        if action is not None:
            raise ValueError('current_action must be null after every packet exit is accepted')
        unit = None
    else:
        if not isinstance(action, dict) or action.get('packet') != current:
            raise ValueError(f'current_action must belong to {current}')
        unit = action.get('work_unit')
        if not isinstance(unit, dict):
            raise ValueError('current_action.work_unit must describe one bounded question')
        for field in WORK_FIELDS:
            text(unit.get(field), f'current_action.work_unit.{field}')
    policy = state.get('workflow_control', {})
    if not isinstance(policy, dict):
        raise ValueError('workflow_control must be an object')
    mode = 'offline_only'
    if policy.get('native_launches_paused') is False:
        mode = 'packet_work_under_existing_gates'
    elif policy.get('provider_metadata_acquisition') is not None:
        mode = 'offline_or_explicit_provider_metadata_acquisition'
    elif policy.get('source_writer_acquisition') is not None:
        mode = 'offline_or_explicit_source_writer_acquisition'
    return {
        'schema': 1,
        'current_packet': current,
        'title': tasks[current]['title'] if current else None,
        'exit': tasks[current]['exit'] if current else None,
        'dependencies': tasks[current]['depends'] if current else [],
        'accepted_packets': list(accepted.values()),
        'remaining_packets': remaining,
        'work_unit': unit,
        'blocker': state.get('execution_blocker'),
        'mode': mode,
        'source_writer_acquisition': policy.get('source_writer_acquisition'),
        'provider_metadata_acquisition': policy.get('provider_metadata_acquisition'),
        'native_authority': False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=ROOT, help='root for relative evidence bindings')
    parser.add_argument('--state', type=Path, default=STATE, help='local worklist JSON')
    parser.add_argument('--packet', help='Require this packet to be the current one; does not select later work')
    args = parser.parse_args(argv)
    try:
        root = args.workspace.resolve(strict=True)
        if not root.is_dir():
            raise ValueError('workspace must be a directory')
        result = check(json.loads(args.state.read_text()), root, args.packet)
    except (OSError, ValueError) as error:
        print(f'phase workflow refused: {error}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
