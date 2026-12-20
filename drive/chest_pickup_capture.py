#!/usr/bin/env python3
"""One read-only Seraphim chapel comparison, not a gameplay/R0 release."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import select
import subprocess as sp
import sys
import time

ROOT: Path
STATE: Path
INSTALL: Path
ROUTE = Path(__file__).with_name('native_route.py')
GATE: Path
KIND = 'seraphim-chapel-chest-pickup-v1'
START = '6000 click 512 287; 12000 click 228 400; 16000 click 605 715'
LIMITS = {'retail_startups': 1, 'host_seconds': 150, 'process_seconds': 140, 'captures': 12,
          'startup_clicks': 3, 'dialogue_clicks': 2, 'chest_clicks': 1, 'item_clicks': 1,
          'collect_all': 1, 'saves': 0, 'combat': 0, 'provider_probes': 0, 'retries': 0}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load(path):
    return json.loads(path.read_text())


def claim_once(path, record):
    with path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def review_input(role, frame_sha256, review):
    need(review.keys() == {'role', 'frame_sha256', 'action'} and review['role'] == role
         and review['frame_sha256'] == frame_sha256, 'input review is stale or scoped to another frame')
    action = review['action']
    need(isinstance(action, list) and len(action) == 3, 'review requires one fixed kind of click')
    kind, x, y = action
    need(type(x) is int and type(y) is int, 'click coordinates must be integral')
    if role == 'post_dream' and kind == 'help':
        need(180 <= x <= 840 and 400 <= y <= 665, 'help choice outside the dialog')
    elif role in ('post_dream', 'chest', 'item') and kind == 'click':
        need(185 <= x <= 760 and 80 <= y <= 555, 'chest or item outside the chapel view')
    else:
        raise ValueError('input not admitted for this role')
    return f'0 click {x} {y}'


def new_chapel_loot(state, previous):
    census = state['item_census']
    need(census.get('complete') is True, 'item census incomplete')
    return {i['ref'] for i in census['items'] if i['ref'] not in previous and i['ground_candidate']
            and 3228 <= i['position']['cell_x'] <= 3242 and 2507 <= i['position']['cell_y'] <= 2520}


def owned(state, refs):
    return {i['ref'] for i in state['item_census']['items'] if i['ref'] in refs
            and (i.get('carried_join') is True or i.get('equipped_join') is True)}


def preflight(permit_path, execute):
    spec = importlib.util.spec_from_file_location('chest_existing_source_gate', GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    need(Path(gate.ROOT).resolve() == ROOT, 'gate workspace differs')
    policy = load(STATE)['workflow_control']
    need(policy['native_launches_paused'] is True and policy['source_blocker_closed'] is False and
         all(policy.get(k) is None for k in ('release', 'source_writer_acquisition', 'provider_metadata_acquisition')),
         'ordinary and provider authority must stay paused')
    permit = load(permit_path)
    need(permit['kind'] == KIND and permit['reviewed_by'] == 'Main' and permit['limits'] == LIMITS and
         permit['frontier'] == policy['frontier'], 'scope, review or frontier differs')
    gate.file_binding(policy['frontier'])
    approved = load(gate.file_binding(permit['approval']))
    need(approved.get('kind') == KIND and approved.get('limits') == LIMITS and
         bool(approved.get('actual_user_text')), 'explicit bounded comparison approval required')
    qualification = load(gate.file_binding(permit['qualification']))
    need(qualification['kind'] == KIND and qualification['executed'] is False and
         qualification['scope_controls_passed'] is True, 'offline refusal controls not qualified')
    measurer = Path(os.environ["OPENHEILIG_CONTENT_MEASURER"]).resolve(strict=True)
    required = {str(path.relative_to(ROOT)) for path in
                (Path(__file__).resolve(), ROUTE.resolve(), GATE, measurer,
                 ROUTE.with_name('provider_metadata_capture.py').resolve())}
    need(required <= {row['file'] for row in qualification['inputs']},
         'qualification does not bind the public capture source closure')
    for binding in qualification['inputs']:
        gate.file_binding(binding)
    need(str(Path(__file__).resolve().relative_to(ROOT)) in {row['file'] for row in qualification['inputs']},
         'qualification does not bind this launcher')
    anchor = load(gate.file_binding(permit['retained_startup_preflight']))
    need(anchor['executed'] is False and anchor['runtime_source_snapshots_checked'] == 32 and
         anchor['libraries_checked'] == 3 and not anchor['ordinary_gameplay_released'], 'retained compiled/run inputs unavailable')
    card = load(gate.file_binding(permit['retained_build_card']))
    build = gate.workspace_path(card['bindings']['build_directory'])
    for name, digest in card['bindings']['preload_sha256'].items():
        gate.file_binding({'file': str((build / name).relative_to(ROOT)), 'sha256': digest})
    need(gate.file_binding(card['bindings']['executable']) == INSTALL / 'sacred'
         and gate.file_binding(card['bindings']['launcher']) == INSTALL / 'play.sh',
         'selected install differs from retained executable or launcher')
    compiled = load(gate.file_binding(card['compiled_proof']))
    freeze = load(gate.file_binding(compiled['input_freeze']))
    for binding in compiled['libraries']:
        gate.file_binding(binding)
    need(len(freeze['native_build_inputs']) == 32, 'compiled source proof differs')
    proof_driver = gate.module('chest_compiled_sources', ROUTE.with_name('provider_metadata_capture.py'))
    proof_driver.runtime_source_bindings(freeze, build, ROOT, gate)
    home = gate.workspace_path(card['bindings']['profile_home'])
    need(gate.profile_fingerprint(home) == card['bindings']['profile_fingerprint'] and not gate.discover_saves(home),
         'comparison requires the exact clean private profile')
    input_path = gate.file_binding(card['startup_input'])
    need(gate.route.script_steps(input_path.read_text()) == gate.route.script_steps(START), 'startup input differs')
    out = gate.workspace_path(permit['output'])
    need(not out.exists() and out.parent == permit_path.parent and out.name == 'retail', 'comparison output already exists or differs')
    claim = ROOT / 'evidence/workflow-reference-20261016/native-launch-claims' / (policy['frontier']['sha256'] + '-' + KIND + '.json')
    need(not claim.exists(), 'comparison claim already consumed')
    if execute:
        need(policy.get('chest_pickup_acquisition') == {'file': str(permit_path.relative_to(ROOT)), 'sha256': sha(permit_path)},
             'no exact active chapel comparison permit')
        readiness = load(permit_path.parent / 'readiness.json')
        need(readiness == {'kind': KIND, 'permit_sha256': sha(permit_path), 'executed': False},
             'comparison dry readiness is missing or stale')
    return claim, out, [sys.executable, '-B', str(ROUTE), '--install', str(INSTALL),
                        '--preload-dir', str(build), '--output', str(out), '--input-file', str(input_path),
                        '--shots', '24250', '--duration', str(LIMITS['process_seconds']), '--profile-source', str(home),
                        '--relay', '--correct-clock-precision', '--bind-runtime-inputs']


class Capture:
    def __init__(self, process, out, log, journal):
        self.process, self.out, self.log, self.journal = process, out, log, journal
        self.deadline = time.monotonic() + LIMITS['host_seconds']
        self.buffer = b''
        self.frames = 0

    def until(self, kind):
        while time.monotonic() < self.deadline:
            if b'\n' not in self.buffer:
                readable, _, _ = select.select([self.process.stdout], [], [], max(0, self.deadline - time.monotonic()))
                need(readable, 'comparison relay deadline')
                data = os.read(self.process.stdout.fileno(), 8192)
                need(data, 'comparison relay closed')
                self.buffer += data
                continue
            line, self.buffer = self.buffer.split(b'\n', 1)
            self.log.write(line + b'\n')
            self.log.flush()
            try:
                event = json.loads(line)
            except ValueError:
                continue
            need(event.get('event') != 'error', event.get('error', 'native relay failed'))
            if event.get('event') == kind:
                return event
        raise ValueError('comparison relay deadline')

    def send(self, **payload):
        self.process.stdin.write(json.dumps(payload).encode('ascii') + b'\n')
        self.process.stdin.flush()
        return self.until('accepted')

    def checkpoint(self, role, delay=None):
        need(self.frames < LIMITS['captures'], 'comparison exceeded the capture budget')
        if delay is not None:
            self.send(checkpoint=delay)
        event = self.until('checkpoint')
        self.frames += 1
        image = Path(event['image'])
        tick = event['wanted_ms']
        need(image.resolve() == self.out / f'sacred-{tick}.png', 'unexpected image path')
        state = load(self.out / f'state-{tick}.json')
        need(state['valid'] is True and state['qualified'] is True, 'unqualified chapel state')
        need(state['hero']['ref'] == 1 and 3228 <= state['hero']['position']['cell_x'] <= 3242 and
             2507 <= state['hero']['position']['cell_y'] <= 2520, 'hero left the bounded chapel')
        digest = sha(image)
        self.record(role=role, frame=state['frame'], actual_ms=state['actual_ms'], image=image.name,
                    image_sha256=digest, motion=state['hero']['motion'])
        return state, image, digest

    def record(self, **row):
        self.journal.write(json.dumps(row) + '\n')
        self.journal.flush()

    def approve(self, role, frame):
        _, image, digest = frame
        review = self.out.parent / f'review-{role}.json'
        print(f'REVIEW {role} {image} {digest}', flush=True)
        deadline = min(self.deadline - 2, time.monotonic() + 28)
        while time.monotonic() < deadline and self.process.poll() is None:
            if review.exists():
                data = load(review)
                command = review_input(role, digest, data)
                event = self.send(input=command)
                self.record(role=role, review=data, accepted_input=event['absolute_input'])
                return data['action'][0]
            time.sleep(0.10)
        raise ValueError(f'no timely frame-bound review for {role}')

    def run(self):
        self.until('ready')
        dream, _, _ = self.checkpoint('dream')
        need(dream['hero']['native_state']['state252'] == 10 and dream['input']['completed_steps'] == 3,
             'startup did not reach the observed Dream modal')
        existing = {i['ref'] for i in dream['item_census']['items']}
        self.record(role='skip_dream', accepted_input=self.send(input='0 click 605 636')['absolute_input'])
        frame = self.checkpoint('post_dream', 900)
        action = self.approve('post_dream', frame)
        if action == 'help':
            self.approve('chest', self.checkpoint('chest_ready', 450))
        launched = set()
        for name, delay in [('chest_early', 140), ('chest_middle', 300), ('chest_late', 420), ('landed', 950)]:
            frame = self.checkpoint(name, delay)
            launched |= new_chapel_loot(frame[0], existing)
        self.record(role='spawned', refs=sorted(launched))
        need(bool(launched), 'the single chest click produced no new chapel loot')
        self.approve('item', frame)
        for name, delay in [('click_early', 115), ('click_middle', 240), ('click_result', 590)]:
            frame = self.checkpoint(name, delay)
        clicked = owned(frame[0], launched)
        self.record(role='click_ownership', refs=sorted(clicked))
        if launched - clicked:
            event = self.send(input='0 key 97 38')
            self.record(role='collect_all', accepted_input=event['absolute_input'])
            frame = self.checkpoint('collect_result', 1400)
        final = owned(frame[0], launched)
        self.record(role='final_ownership', refs=sorted(final))
        self.send(finish=True)
        return bool(clicked) and final == launched


def main():
    global ROOT, STATE, INSTALL, GATE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('permit', type=Path)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--install', type=Path, required=True)
    parser.add_argument('--gate', type=Path, required=True, help='trusted local consolidated capture gate')
    args = parser.parse_args()
    ROOT = args.workspace.resolve(strict=True)
    STATE = args.state.resolve(strict=True)
    INSTALL = args.install.resolve(strict=True)
    GATE = args.gate.resolve(strict=True)
    need(all(path.is_relative_to(ROOT) for path in (STATE, INSTALL, GATE, ROUTE.resolve())),
         'state, install, gate and drivers must be inside the declared workspace')
    need(bool(os.environ.get("OPENHEILIG_CONTENT_MEASURER")), 'set OPENHEILIG_CONTENT_MEASURER')
    permit = args.permit.resolve()
    claim, out, command = preflight(permit, args.execute)
    if not args.execute:
        print(json.dumps({'kind': KIND, 'permit_sha256': sha(permit), 'executed': False}))
        return
    claim_once(claim, {'kind': KIND, 'permit_sha256': sha(permit), 'output': str(out.relative_to(ROOT)), 'limits': LIMITS})
    complete, scope_pass, error = False, False, None
    with (permit.parent / 'driver.log').open('xb') as log, (permit.parent / 'comparison.jsonl').open('x') as journal:
        child = sp.Popen(command, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.STDOUT)
        try:
            scope_pass = Capture(child, out, log, journal).run()
        except (ValueError, KeyError, OSError, TypeError) as failure:
            error = str(failure)
        finally:
            child.stdin.close()
            child.stdin = None
            tail, _ = child.communicate(timeout=20, input=None)
            log.write(tail or b'')
            complete = child.returncode == 0 and (out / 'run.json').is_file() and load(out / 'run.json')['complete'] is True
    summary = {'kind': KIND, 'retail_capture_complete': complete, 'direct_and_batch_collected': scope_pass,
               'error': error, 'driver_exit': child.returncode, 'ordinary_released': False, 'retry': False}
    claim_once(permit.parent / 'result.json', summary)
    print(json.dumps(summary), flush=True)
    need(complete and scope_pass, error or 'comparison did not transfer both stages of loot')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, sp.SubprocessError) as error:
        raise SystemExit(f'chapel comparison refused: {error}') from error
