#!/usr/bin/env python3
"""Gate on the findings log's shape: research/log/autoresearch-results.tsv.

CLAUDE.md states the row contract -- exactly four tab-separated fields, `id`,
`YYYY-MM-DD`, `kebab-case-slug`, one paragraph with no tabs and no newlines --
and says it is "checked rather than trusted".

The historical schema conversion folded extra columns into paragraphs.
Append-only records still contain the named anomalies below; they remain
visible and are never silently normalised by this reader.

What that normalisation could NOT recover is the dates: 492 rows never carried
one, and the repo's first commit imported the whole log at once, so git blame
dates every legacy line to the import. Those dates are inferred from the
nearest dated row and are NOT evidence -- the file's header comment says so,
and nothing here can check it.

The gate fails if any row breaks the contract, or if an id is duplicated or goes
backwards -- except the rows named in LEGACY below. Those were written before
the gate caught them and the log is append-only, so they cannot be repaired;
findings 1682/1683 trace each one. Exceptions require the exact original row
fingerprint and defect; edits to those rows and new defects still fail.
Every row from LEGACY_BOUNDARY onwards gets the full contract.

Usage:  log_check.py [path]        exit 0 pass, 1 fail
"""
import hashlib
from pathlib import Path
import re
import sys

SLUG = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
# The four oldest rows are 0, 0b, 0c, 0d -- one run and three re-runs of it,
# numbered as retail's own patch letters are. Their suffix is history, not a
# typo, so ids sort as (number, suffix) rather than as integers.
ID = re.compile(r'^(\d+)([a-z]?)$')

# Row id -> the one defect it is known to carry (findings 1682/1683 trace them).
LEGACY = {
    '996': 'slug', '1129': 'slug', '1172': 'empty', '1173': 'empty',
    '1150': 'order',
    **{rid: 'slug' for rid in ('1551', '1557', '1589', '1590', '1598', '1613', '1627',
                               '1629', '1631', '1633', '1635', '1637', '1639', '1641')},
}
LEGACY_BOUNDARY = 1682
# Fingerprints cover all four raw fields, excluding the newline. A defect
# category alone must not permit arbitrary edits to a grandfathered record.
LEGACY_SHA256 = {
    '996': '6a0085bfddb8a7846382505b553dbceff9f5af69ce21b586baaa6db3eb35a9b1',
    '1129': '2ad634bfdf86571c0e30de1ec627d30540c5db843663d7247178c34368a43d77',
    '1151': '4bc952b32580233de6b5791a0205362b71198b55a82c3e78520bb91a697fbb18',
    '1150': 'b83a73d560a0a38250078861409f400516fa760eac8cdf3cb55ca53bf954c12b',
    '1172': 'c1686e3903969095a1d7db1fdfb3f686e2267298bf4e1e901119d1b51fc32616',
    '1173': '4e32718d27890ab70ec33adc25f70ba8395b5bd2f31e4048039c96a60c7ddc5c',
    '1551': 'ff873c53ef00787ed2845dd295cba4f2a6722e6a05e00aa3b9de06f4e80a64e4',
    '1557': 'b65fd8cd03f3834d2a2030032b72798c30da12139c2dd830c8b1289d1795564d',
    '1589': 'd50cc9e0ce99533eaf3fa7735a3300c47facabe5c0ec81dbba5116d68c80d2b5',
    '1590': 'fdc752e81d74c1e81f92a56560d6eca79d16f71e13cda13fcdf76c72abe4ece6',
    '1598': '231ac828f23ea467602a8620f14d6d0ce1f180a16d4a1e76c7d9266f7c46e925',
    '1613': 'ee36f35bc1e84a52edd719d7958e631d6d8e01754f04ec6da3eb15052b9ea8df',
    '1627': 'fb55c3979c5b847dc157f38ecfd03d1ae4251575d1c8983efe39cc58c4c36526',
    '1629': '5bee6110bb14f8ee5ca8ca9b47f69bd066bde156a54cb99bff5ff79b50a9edb4',
    '1631': '731f6439cb4bea9ec4c0e9e00f9261cb01a221ea01c2f8b028dfe6116a625a2b',
    '1633': 'e9a0993dd9a0c7f89e42921872c4b7caeb728e5c11cc0dd0a59b6c3e0d674c3d',
    '1635': 'dea05bbc1c09732c5a75fdd89275dd82c3ad97c3b075db4710f2d25aea90e8d4',
    '1637': '6a9857b25f33dc948dac1e76ce94760a2cd571d72a71fd2051665de05593ba46',
    '1639': '69aa557ec1a174e052fef5f8b8aecb16dfa650a2563f18a09eebf9d5a0413cc3',
    '1641': '771b878fd34657043d8df93c061e286cd35e198f0ed29216f45bec6fe7d251a9',
}


def check(path):
    rows = Path(path).read_text(encoding='utf-8').split('\n')
    if rows and rows[-1] == '':
        rows.pop()
    bad, conforming, ids, fail, legacy = [], 0, [], [], []
    intact = set()
    for i, line in enumerate(rows, 1):
        if line.startswith('#'):
            continue
        f = line.split('\t')
        if len(f) != 4:
            bad.append((i, len(f)))
            continue
        conforming += 1
        rid, date, slug, para = f
        m = ID.match(rid)
        if not m:
            fail.append(f'row {i}: id {rid!r} is not a number')
            continue
        ids.append(((int(m.group(1)), m.group(2)), rid, i))
        if rid in LEGACY_SHA256:
            if hashlib.sha256(line.encode('utf-8')).hexdigest() == LEGACY_SHA256[rid]:
                intact.add(rid)
            else:
                fail.append(f'row {i}: legacy id {rid} differs from its original record')
        defects = []
        if not DATE.match(date):
            fail.append(f'row {i}: date {date!r} is not YYYY-MM-DD')
        if not SLUG.match(slug):
            defects.append(('slug', f'row {i} (id {rid}): slug {slug!r} is not kebab-case'))
        if not para.strip():
            defects.append(('empty', f'row {i} (id {rid}): empty paragraph'))
        for kind, message in defects:
            if rid in intact and LEGACY.get(rid) == kind and int(m.group(1)) < LEGACY_BOUNDARY:
                legacy.append(f'row {i}: id {rid} legacy {kind} (findings 1682/1683)')
            else:
                fail.append(message)
        if LEGACY.get(rid) in ('slug', 'empty') and LEGACY[rid] not in [d[0] for d in defects]:
            fail.append(f'row {i}: legacy id {rid} no longer shows its pinned {LEGACY[rid]} defect')
    if bad:
        fail.append(f'{len(bad)} rows are not four fields: {bad[:3]}')

    seen = {}
    for key, rid, line in ids:
        if key in seen:
            fail.append(f'row {line}: id {rid} duplicates row {seen[key]}')
        seen[key] = line
    for (a, ra, _), (b, rb, lb) in zip(ids, ids[1:]):
        if b <= a:
            if (rb == '1150' and ra == '1151'
                    and rb in intact and ra in intact):
                legacy.append(f'row {lb}: id {rb} legacy order after {ra} (findings 1682/1683)')
                continue
            fail.append(f'row {lb}: id {rb} does not follow {ra}')
            break

    print(f'{path}: {len(rows)} rows, {conforming} conforming, {len(bad)} not, '
          f'{len(legacy)} named legacy exceptions')
    for m in legacy:
        print('  LEGACY ' + m)
    for m in fail:
        print('  FAIL ' + m)
    return not fail

if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / 'research/log/autoresearch-results.tsv'
    sys.exit(0 if check(p) else 1)
