"""Public-base projections for doctor. Never change a checkout, ref or remote."""
import hashlib
import re
import subprocess
import tempfile
from pathlib import Path


# New files must belong to a public component, not just have a source extension.
PROFILES = {
    'engine': re.compile(
        r'(?:(?:world|view|formats|parity|shaders|tools)/)?[\w-]+\.(?:gd|gdshader|gdshaderinc|glsl|tscn|tres)(?:\.uid)?'
        r'|(?:checks|probes)/(?:[a-z_]+/)?[\w-]+\.gd(?:\.uid)?'
        r'|project\.godot|export_presets\.cfg|run\.sh|android/\.build_version|android/build/build\.gradle'
        r'|android/build/src/main/(?:AndroidManifest\.xml|java/com/godot/game/updater/\w+\.kt)'
        r'|tools/(?:scenarios\.json|(?:android_build_preview|android_build_sideload|android_install_preview|run_armalion_checks)\.sh'
        r'|(?:android_import_manifest|preview_history|boot_bench|graphical_child|(?:test_)?(?:artifact_lifecycle|checks_runner|verify_scenarios))\.py)'
        r'|(?:checks|probes|formats|parity|shaders|view|world|prototypes/vita|docs/screenshots)/README\.md'
        r'|prototypes/vita/stage\.sh|verify/ledger\.tsv|docs/behaviours\.json'
        r'|docs/(?:tooling|parity-ledger|platform/android-touch-48-adaptation)\.md'),
    'research': re.compile(
        r'(?:builds|engine|engine/experiments|formats|method)/[\w-]+\.md|open-questions\.md|progress\.md|progress/progress-history\.json'
        r'|assessments/(?:semantics\.json|citation-review\.tsv|domains/assessments-[a-z]+\.json)'),
    'tools': re.compile(
        r'progress/(?:tests/test_)?(?:explorer|public_relations)\.py'
        r'|formats/(?:globalres|art_skill_reference|class2_life_reference)\.py'
        r'|drive/(?:extract_video_frames|native_route)\.py|binary/(?:tests/test_)?godot_lsp\.py'
        r'|granny_oracle/README\.md|live/vm-oracles\.md|harness\.sh|drive/(?:look|session|capture_output|shot)\.sh'
        r'|parity/(?:follow_parity|grn_parity|loggia_sweep|replay_diff|swap_walk|verify_parity)\.sh'),
}
MEDIA = {
    'engine': re.compile(r'docs/screenshots/(?:(?:engine|research|tools)-banner\.jpg|(?:backpack-linux|chapel-steps-linux|library-linux|dwarf-(?:android|clearing-windows|dream-windows)|vita3k-(?:menu|opening)|explorer-(?:overview|references|quest|heroes|models|textures|materials|creatures|npcs|equipment))\.png)'),
    'research': re.compile(r'progress/(?:progress\.(?:svg|png)|openheilig-relations\.sqlite\.gz)'),
}
LEGACY = re.compile(rb'(?i)godot[ /`_-]*4[.]7\b|\b4[.]7[.]\d+\b|godotengine.org/en/4[.]7/')
PRIVATE = re.compile(rb'(?i)workflow-reference-\d+|/Users/|smb://|(?:https?://)[^/\s]+:[^/\s]+@|(?:^|\s)(?:AWS_SECRET_ACCESS_KEY|GITHUB_TOKEN|PASSWORD)\s*=\s*[^$\s]')


def allowed(repo, path):
    if not re.fullmatch(r'[A-Za-z0-9._/-]+', path) or any(x in ('', '.', '..', '.git') for x in path.split('/')):
        return False
    if re.search(r'(?:^|[/_.-])(?:private|secrets?|credentials?|dump|trace)(?:[/_.-]|$)', path, re.I):
        return False
    if path in ('engine/generated-equipment-witness-proposal-2026-10-16.md',
                'dlssnr_depth.gd', 'dlssnr_depth.gd.uid'):
        return False
    return path in ('README.md', '.gitignore') or PROFILES[repo].fullmatch(path) or (
        repo in MEDIA and MEDIA[repo].fullmatch(path))


def public_content(repo, path, data):
    # These appendices are local run records, not part of the contributor docs.
    if (repo, path) == ('engine', 'docs/behaviours.json'):
        data = re.sub(rb'"engine/donotpublish/stale-plans/docs/[^"]+\.md"', b'"Private archive"', data)
    if (repo, path) == ('engine', 'docs/parity-ledger.md'):
        data = data.partition(b'\n## Additional private observations before integration')[0].rstrip() + b'\n'
    if (repo, path) == ('engine', 'main.gd'):
        # The local depth experiment needs a private renderer fork, not a public dependency.
        data = data.replace(b'\tif "--dlssnr-depth" in argv:\n'
                            b'\t\tvar depth_feed := load("res://dlssnr_depth.gd")\n'
                            b'\t\tif depth_feed != null:\n\t\t\tadd_child(depth_feed.new(_cam))\n', b'')
        if b'dlssnr_depth.gd' in data:
            raise ValueError('review changed private depth integration')
    if repo == 'research' and path.endswith('.md'):
        # Keep the findings, not links into the private witness archive.
        data = re.sub(rb'\[([^]\n]+)\]\(investigations/[^)\n]*\)', rb'\1', data)
    return data


def current_patch(repo, checkout, private, base, tip, env, private_text):
    """Use a disposable index so excluded paths retain their public-base versions."""
    def run(*args, data=None):
        proc = subprocess.run(['git', '--literal-pathspecs', '-C', checkout, *args], input=data,
                              env=env, capture_output=True, timeout=120)
        if proc.returncode:
            raise ValueError(f'publication {args[0]} failed: {proc.stderr[:300]!r}')
        return proc.stdout

    def tree(rev):
        rows = {}
        for entry in run('ls-tree', '-rz', rev).split(b'\0')[:-1]:
            info, path = entry.split(b'\t', 1)
            mode, _, oid = info.decode().split()
            rows[path.decode()] = (mode, oid)
        return rows

    before, after = tree(base), tree(tip)
    changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    # Retired public plans are deletion-only. Other excluded files stay at base.
    retired = {p for p in before.keys() - after.keys() if repo == 'engine' and re.fullmatch(
        r'docs/(?:development-status|implementation-plan-2026-09-29|production-roadmap|milestone-0\.0\.1(?:-worklist)?|superpowers/plans/[\w-]+)\.md', p)}
    selected = sorted(retired.union(path for path in changed if allowed(repo, path)))
    media = {}
    additions = set(selected) - before.keys()
    pins = private / 'audit/public-assets.sha256'
    approved = {}
    if pins.exists():
        if pins.resolve() != pins:
            raise ValueError('linked publication inventory')
        for line in pins.read_text().splitlines():
            digest, name = line.split('  ', 1)
            if not re.fullmatch('[a-f0-9]{64}', digest) or name in approved:
                raise ValueError('invalid asset inventory')
            approved[name] = digest
    objects = Path(run('rev-parse', '--path-format=absolute', '--git-path', 'objects').decode().strip())
    with tempfile.TemporaryDirectory(dir=private / 'tmp', prefix='release-index-') as tmp:
        env = dict(env, GIT_INDEX_FILE=str(Path(tmp) / 'index'), GIT_OBJECT_DIRECTORY=tmp,
                   GIT_ALTERNATE_OBJECT_DIRECTORIES=str(objects))
        run('read-tree', base)
        entries = []
        for path in selected:
            if path not in after:
                if path in retired:
                    entries.append(f'0 {"0"*40}\t{path}\0')
                    continue
                roots = ('checks/', 'probes/') if repo == 'engine' else ('engine/',)
                moves = [n for n in additions if n.startswith(roots) and Path(n).name == Path(path).name]
                if len(moves) != 1 or not path.startswith(roots):
                    raise ValueError(f'unpaired public deletion: {path}')
                target = moves[0]
                if path.endswith('.gd.uid') and before[path] != after[target]:
                    raise ValueError(f'changed resource identity: {path}')
                if path.endswith('.gd') and before.get(path + '.uid') != after.get(target + '.uid'):
                    raise ValueError(f'mismatched resource move: {path}')
                additions.remove(target)
                entries.append(f'0 {"0"*40}\t{path}\0')
                continue
            mode, oid = after[path]
            if mode not in ('100644', '100755'):
                raise ValueError(f'not a regular file: {path}')
            # Read a clean checkout once; bind bytes to the committed object even with index flags.
            source = checkout / path
            if source.resolve() != source:
                raise ValueError(f'linked publication source: {path}')
            data = source.read_bytes()
            if hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() != oid:
                raise ValueError(f'publication source drift: {path}')
            if repo in MEDIA and MEDIA[repo].fullmatch(path):
                media[path] = hashlib.sha256(data).hexdigest()
                if mode != '100644' or approved.get(f'{repo}/{path}') != media[path]:
                    raise ValueError(f'asset requires exact review: {path}')
            else:
                if len(data) > 2**20 or b'\0' in data:
                    raise ValueError(f'oversize or binary source: {path}')
                data.decode('utf-8')
                public = public_content(repo, path, data)
                if public != data:
                    oid = run('hash-object', '-w', '--stdin', data=public).decode().strip()
                if LEGACY.search(public):
                    raise ValueError(f'obsolete Godot version: {path}')
            entries.append(f'{mode} {oid}\t{path}\0')
        run('update-index', '-z', '--index-info', data=''.join(entries).encode())
        options = ['diff', '--cached', '--no-ext-diff', '--no-textconv', '--no-color', '--full-index',
                   '--src-prefix=a/', '--dst-prefix=b/', '--find-renames=50%', base, '--']
        review = run(*options)
        if not review:
            raise ValueError('no public changes')
        for line in review.splitlines():
            if line.startswith(b'diff --git '):
                current = line.rsplit(b' b/', 1)[1].decode()
            elif line.startswith(b'Binary files ') and current not in media:
                raise ValueError(f'unreviewed binary: {current}')
            elif line.startswith(b'+'):
                # Reserved directory names in exclusion rules and integration detection are not inputs.
                if current == '.gitignore' or (repo == 'engine' and current in (
                        'run.sh', 'tools/run_armalion_checks.sh', 'tools/artifact_lifecycle.py',
                        'tools/test_artifact_lifecycle.py', 'tools/checks_runner.py',
                        'tools/android_build_preview.sh', 'tools/android_build_sideload.sh')):
                    line = line.replace(b'donotpublish', b'')
                if repo == 'tools' and current in ('drive/native_route.py', 'harness.sh'):
                    line = line.replace(b'"m001-oracle"', b'').replace(b'$ROOT/work/m001-oracle/tools', b'').replace(b'$ROOT/work/m001-oracle/engine', b'')
                if private_text.search(line) or PRIVATE.search(line):
                    raise ValueError(f'private addition: {current}')
        patch = run('diff', '--binary', *options[1:])
        digest = hashlib.sha256(f'current\0{repo}\0{base}\0{tip}\0'.encode() + patch).hexdigest()
        report = {'repository': repo, 'base': base, 'tip': tip, 'selected': selected, 'media': media,
                  'held': sorted(changed.difference(selected)), 'sha256': hashlib.sha256(patch).hexdigest()}
        return patch, digest, review, report
