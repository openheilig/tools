# Development source update — 2026-11-18

This is the November publication inventory. For the December 20 private
worktree see the [local source graph](binary/README.md#local-source-graph),
[native relations](binary/README.md#private-relations) and the
[schema-29 catalogue](formats/README.md#offline-retail-catalogue). Neither
database is a distribution input. The [local sibling update](../../../../tools/SOURCE-UPDATE.md)
tracks the dashboard generator separately.

This update contains authored tool source, not game data, captures, dumps,
decompiler output, analysis databases or a bundled retail runtime.

This is the November 18 inventory. For later additions see the
[capture relay and wrappers](drive/), [workflow helpers](binary/README.md#local-workflow-helpers),
[evidence recovery utilities](system/) and the December 14
[RE progress generator](binary/README.md#re-progress-dashboard). Its optional
binary check is separate from the synthetic tests below.

## Included additions

- `binary/decompile_audit.py`: deterministic text-availability and diagnostic
  auditing of a caller-supplied decompiler corpus. Availability is not semantic,
  type/ABI or native control-flow qualification.
- `binary/reference_source.py`: explicit-database corpus navigation with build,
  source-identity and availability labels. The private database is not included;
  use `--help` and supply your own corpus/database inputs.
- `binary/godot_lsp.py`: a stdio bridge to an owned loopback recovery-mode editor;
  explicit project and runtime directories are required. It does not run gameplay.
- Format-level art/skill, life-profile, script-content and actor/item census
  readers. These inspect caller-owned inputs; they do not qualify runtime parity.
- `formats/audio_compare.py`: explicit WAV comparison, with synthetic-fixture
  regression tests. Numerical agreement is not an audible/native chronology claim.
- `parity/log_check.py`: strict findings-log validation with visible, exact-record
  exceptions for preserved historical anomalies. Altered exception records and
  newly malformed rows fail. Finding ids and physical line numbers are distinct.

Parser/audit regression fixtures are authored synthetic data, not copied retail
artifacts. `--help` and each tool's header define its actual argument contract.

## Kept private

New native observer/capture bundles depend on identity-bound companion manifests
and may replay original instruction bytes. Those bundles, operational phase/model
wrappers and unrelated workstation/NAS utilities are not part of this update.
Existing legacy capture drivers remain experimental: do not execute them as a
read-only health check or assume `TMPDIR` alone isolates their effects.

## Local test entrypoints

Use an explicit existing scratch directory outside your checkouts. With engine,
research and tools checked out as sibling directories, from the tools checkout:

```sh
export TMPDIR=/path/to/private/test-scratch
python3 -B -m unittest discover -s binary/tests -p 'test_*.py'
python3 -B -m unittest discover -s formats/tests -p 'test_*.py'
python3 -B -m unittest discover -s parity/tests -p test_log_check.py
python3 -B parity/log_check.py ../research/log/autoresearch-results.tsv
```

These selected tests use synthetic fixtures and a mocked editor, not native retail
execution. Audio comparisons require an already-installed NumPy; no setup or
network access is performed by these commands.

In the integration checkout, run the workspace, dashboard and storage tests
with the sibling research inputs and private scratch directories available:

```sh
python3 -B -m unittest discover -s workspace/tests
python3 -B -m unittest discover -s progress/tests
python3 -B -m unittest discover -s system/tests
```

Source updates are not a game release. Native reference, supported-build and
publication acceptance remain separate from local parser/component results.
