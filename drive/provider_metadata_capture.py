#!/usr/bin/env python3
"""Read-only preflight by default; one separately permitted startup with --execute."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT: Path
GATE: Path
SCRATCH: Path
gate: object
route: object
DRIVE = Path(__file__).resolve().parent


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def runtime_source_bindings(freeze, build, root, source_gate):
    bindings = []
    for native in freeze['native_build_inputs']:
        snapshots = {row['snapshot'] for row in freeze['inputs']
                     if row.get('source') == native['file'] and row.get('sha256') == native['sha256']}
        need(len(snapshots) == 1, 'selected runtime source snapshot is missing or ambiguous')
        relative = Path(next(iter(snapshots)))
        need(not relative.is_absolute() and '..' not in relative.parts,
             'selected runtime source snapshot escapes its build')
        snapshot = build / relative
        need(snapshot.resolve().is_relative_to(build.resolve()), 'selected runtime source snapshot leaves its build')
        binding = {'file': str(snapshot.relative_to(root)), 'sha256': native['sha256']}
        source_gate.file_binding(binding)
        bindings.append(binding)
    return bindings


def preflight(path, *, execute=False):
    card = route.relay_json(Path(path).read_text())
    context44 = gate.provider_phase(card) != 'provider_metadata'
    gate.require_provider_metadata_capture(card, execute=execute, context44=context44)
    need(type(card.get('schema')) is int and card['schema'] == 1 and
         card.get('kind') in ('provider-metadata-run-v1', 'provider-context44-run-v1', gate.CURRENT_PROVIDER_CARD),
         'unsupported provider run card')
    contract = {key: value for key, value in card.items()
                if key not in ('ready_to_launch', 'authorization', 'readiness')}
    contract_sha256 = hashlib.sha256(json.dumps(contract, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if execute:
        readiness = route.relay_json(gate.file_binding(card['readiness']).read_text())
        need(readiness.get('kind') == 'provider-metadata-preflight' and readiness.get('executed') is False and
             readiness.get('contract_sha256') == contract_sha256, 'provider readiness belongs to another preflight')
        presentation = route.relay_json(gate.file_binding(card['authorization']['presentation']).read_text())
        need(presentation.get('reviewed_by') == 'Main' and presentation.get('contract_sha256') == contract_sha256 and
             presentation.get('limits') == card['limits'] and
             presentation.get('ordinary_gameplay_released') is False,
             'provider full-cap presentation belongs to another scope')
    inputs = card.get('source_bindings')
    need(isinstance(inputs, list) and inputs, 'provider source bindings missing')
    for binding in inputs:
        gate.file_binding(binding)
    measurer = Path(os.environ["OPENHEILIG_CONTENT_MEASURER"]).resolve(strict=True)
    required = {str(path.relative_to(ROOT)) for path in
                (Path(__file__).resolve(), DRIVE / 'native_route.py',
                 DRIVE / 'native_provider_metadata.py', GATE, measurer)}
    need(required <= {row['file'] for row in inputs}, 'provider source closure is incomplete')
    bindings = card['bindings']
    install = gate.workspace_path(bindings['install_root'])
    need(gate.file_binding(bindings['executable']) == install / 'sacred' and
         bindings['executable']['sha256'] == route.LIVE_SHA256, 'provider executable differs')
    need(gate.file_binding(bindings['launcher']) == install / 'play.sh', 'provider launcher differs')
    need(bindings['readelf'].get('path') == '/usr/bin/readelf' and
         route.sha256(Path('/usr/bin/readelf')) == bindings['readelf'].get('sha256'),
         'qualified readelf identity differs')
    build = gate.workspace_path(bindings['build_directory'])
    need(set(bindings['preload_sha256']) == {'autopilot.so', 'native_route.so', 'bridge_scene_probe.so'},
         'provider preflight requires all three retained library identities')
    for name, digest in bindings['preload_sha256'].items():
        gate.file_binding({'file': str((build / name).relative_to(ROOT)), 'sha256': digest})
    compiled = route.relay_json(gate.file_binding(card['compiled_proof']).read_text())
    freeze = route.relay_json(gate.file_binding(compiled['input_freeze']).read_text())
    need(len(freeze['native_build_inputs']) == 32, 'provider requires the complete retained Native32 input set')
    runtime_sources = runtime_source_bindings(freeze, build, ROOT, gate)
    preserved = {row['file'] for row in freeze['native_build_inputs']} | {
        row['file'] for row in runtime_sources} | {row['file'] for row in compiled['libraries']} | {
        bindings['executable']['file'], bindings['launcher']['file']}
    need(preserved <= {row['file'] for row in inputs}, 'provider preservation inputs are incomplete')
    working_digests = {row['file']: row['sha256'] for row in inputs}
    working_deltas = [row['file'] for row in freeze['native_build_inputs']
                      if working_digests[row['file']] != row['sha256']]
    for group in ('libraries', 'compiled_cases', 'actual_CPU_contexts', 'composition_pressure'):
        for binding in compiled[group]:
            gate.file_binding(binding)
    need({row['file']: row['sha256'] for row in compiled['libraries']} ==
         {str((build / name).relative_to(ROOT)): digest for name, digest in bindings['preload_sha256'].items()},
         'reused compiled proof belongs to different libraries')
    home = gate.workspace_path(bindings['profile_home'])
    need(gate.profile_fingerprint(home) == bindings['profile_fingerprint'] and not gate.discover_saves(home),
         'provider baseline profile differs or contains a Save')
    need(route.sha256(home / '.lgp/sacred/settings.cfg') == bindings['settings_sha256'],
         'provider baseline settings differ')
    permit = route.relay_json(gate.file_binding(card['provider_metadata_acquisition']).read_text())
    config_path = gate.file_binding(permit['probe_config'])
    collector = gate.module('provider_preflight_collector', DRIVE / 'native_provider_metadata.py')
    config = collector.load_config(config_path)
    need((config['kind'] == 'native-provider-context44-v1') == context44,
         'provider card/config memory scope differs')
    if context44:
        collector.verify_installed_context(config['context'])
    need(Path(config['executable']['path']).resolve() == install / 'sacred' and
         config['executable']['sha256'] == bindings['executable']['sha256'], 'provider probe target differs')
    input_path = gate.file_binding(card['startup_input'])
    need(route.script_steps(input_path.read_text()) == route.script_steps(
        '6000 click 512 287; 12000 click 228 400; 16000 click 605 715'), 'provider startup input differs')
    output = gate.workspace_path(card['intended_outputs']['provider_metadata'])
    need(not output.exists() and not output.is_relative_to(install) and not output.is_relative_to(home),
         'provider output exists or overlaps protected inputs')
    with tempfile.TemporaryDirectory(prefix='provider-preflight-', dir=SCRATCH) as directory:
        scratch = Path(directory)
        for name in ('home', 'tmp'):
            (scratch / name).mkdir()
        measured = route.measure_runtime_content(install, scratch / 'content.json', scratch / 'home', scratch / 'tmp')
    need(measured['identity']['sha256'] == bindings['content_sha256'], 'current mounted content identity differs')
    command = [sys.executable, str(DRIVE / 'native_route.py'),
        '--install', str(install), '--preload-dir', str(build), '--output', str(output),
        '--input-file', str(input_path), '--shots', '24250', '--duration', '30',
        '--profile-source', str(home), '--relay', '--correct-clock-precision', '--bind-runtime-inputs',
        '--provider-config', str(config_path)]
    return card, output, command, {'contract_sha256': contract_sha256,
        'source_files_checked': len(inputs), 'runtime_source_snapshots_checked': len(runtime_sources),
        'working_native_sources_bound': len(freeze['native_build_inputs']), 'working_source_deltas': working_deltas,
        'libraries_checked': 3, 'content_sha256': measured['identity']['sha256'],
        'compiled_evidence': 'identity-matched reuse only; no new compiled cases',
        'profile_sha256': bindings['profile_fingerprint']['sha256'], 'ordinary_gameplay_released': False}


def execute(card, card_path, output, command):
    wire = Path(card_path).read_bytes()
    need(json.dumps(route.relay_json(wire.decode()), sort_keys=True) == json.dumps(card, sort_keys=True),
         'provider card changed after preflight')
    phase = gate.provider_phase(card)
    gate.claim_workflow_release(card, phase, hashlib.sha256(wire).hexdigest(), output)
    process = None
    error = None
    finished = False
    stdout = bytearray()
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + 30
        pending = bytearray()
        while process.poll() is None:
            remaining = deadline - time.monotonic()
            need(remaining > 0, 'provider driver exceeded its bounded shutdown deadline')
            if not select.select([process.stdout], [], [], min(remaining, 0.1))[0]:
                continue
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                break
            stdout.extend(chunk)
            need(len(stdout) <= 1024 * 1024, 'provider driver stdout exceeds bound')
            pending.extend(chunk)
            while b'\n' in pending:
                line, _, pending = pending.partition(b'\n')
                if not line.startswith(b'{'):
                    continue
                event = route.relay_json(line.decode())
                # An error notification can precede the child's final shutdown-audit report.
                if event.get('event') == 'error':
                    error = error or 'provider parent refused: ' + str(event.get('error'))
                if error is None and event.get('event') == 'checkpoint':
                    need(not finished and event.get('wanted_ms') == 24250, 'provider opening checkpoint differs')
                    process.stdin.write(b'{"finish":true}\n')
                    process.stdin.flush()
                    finished = True
        process.wait(timeout=max(0.001, deadline - time.monotonic()))
        if error is None:
            need(process.returncode == 0 and finished, 'provider parent did not complete its fixed acquisition')
    except (OSError, ValueError, subprocess.TimeoutExpired) as failure:
        error = (error + '; ' if error else '') + str(failure)
    finally:
        if process is not None:
            gate.stop_child(process, grace_timeout=1, terminate_timeout=2, kill_timeout=2)
            stdout.extend(process.stdout.read(1024 * 1024 + 1))
            process.stdout.close()
        if output.is_dir():
            (output / 'provider-driver.log').write_bytes(stdout)
    if error:
        raise ValueError(error + '; single-use claim remains consumed')
    run = route.relay_json((output / 'run.json').read_text())
    need(run.get('complete') is True and run.get('owned_finish_termination') is True and
         run.get('runtime_content', {}).get('content_sha256') == card['bindings']['content_sha256'] and
         len(run.get('captures', [])) == 1, 'provider owning run lacks complete capture/FINISH/content proof')
    metadata = run.get('provider_metadata', {})
    need(metadata.get('file') == 'provider-metadata.json' and
         route.sha256(output / 'provider-metadata.json') == metadata.get('sha256'), 'provider result identity differs')
    for binding in card['source_bindings']:
        gate.file_binding(binding)
    need(gate.profile_fingerprint(gate.workspace_path(card['bindings']['profile_home'])) ==
         card['bindings']['profile_fingerprint'], 'provider source profile changed during acquisition')
    need(route.sha256(Path('/usr/bin/readelf')) == card['bindings']['readelf']['sha256'],
         'qualified readelf changed during acquisition')
    return {'run': str(output / 'run.json'), 'metadata': str(output / 'provider-metadata.json'),
            'source_R0_qualified': False, 'ordinary_gameplay_released': False}


def main():
    global ROOT, GATE, SCRATCH, gate, route
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--card', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--gate', type=Path, required=True, help='trusted local consolidated capture gate')
    parser.add_argument('--scratch', type=Path, required=True, help='private preflight scratch directory')
    args = parser.parse_args()
    ROOT = args.workspace.resolve(strict=True)
    GATE = args.gate.resolve(strict=True)
    SCRATCH = args.scratch.resolve(strict=True)
    need(GATE.is_relative_to(ROOT) and GATE.is_file() and DRIVE.is_relative_to(ROOT),
         'gate and public drivers must be inside the declared workspace')
    need(SCRATCH.is_dir() and SCRATCH.is_relative_to(ROOT) and not SCRATCH.is_relative_to(DRIVE.parent),
         'scratch must be outside the tools checkout and inside the workspace')
    need(bool(os.environ.get("OPENHEILIG_CONTENT_MEASURER")), 'set OPENHEILIG_CONTENT_MEASURER')
    spec = importlib.util.spec_from_file_location('provider_capture_gate', GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    need(Path(gate.ROOT).resolve() == ROOT, 'gate workspace differs')
    route = gate.module('public_provider_route', DRIVE / 'native_route.py')
    card, output, command, proof = preflight(args.card, execute=args.execute)
    if args.execute:
        proof.update(execute(card, args.card, output, command))
    print(json.dumps({'kind': 'provider-metadata-preflight', 'executed': args.execute, **proof}))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit('provider metadata: ' + str(error))
