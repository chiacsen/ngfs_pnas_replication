"""Check declared non-Python prerequisites against expected_inputs.csv or fingerprint base_data.

Derived from ngfs_pnas cluster_setup/verify_data_requirements.py at commit
727af0a3ef12e5431fedd32226bc7cdeb24c50f8 (MIT licence, copyright (c) 2026 Justin Johnson),
adapted for ngfs_pnas_replication so it runs standalone with the standard library only and
requires no old ngfs_pnas checkout.

Modes:

  --expected    check the files listed in a tracked expected-input manifest
                (cluster_setup/expected_inputs.csv) against their recorded SHA-256, under explicit
                --root NAME=DIR arguments. Does not import or build any model. The manifest is
                PARTIAL (385 files): a pass covers those files only.
  --fingerprint digest the metadata (sorted relative path and size) of a base_data directory tree.
                Equal metadata does not prove equal file contents.

    python cluster_setup/verify_data_requirements.py --expected cluster_setup/expected_inputs.csv \\
        --root base_data=<dir> --root runtime=<dir> [--report out.tsv]
    python cluster_setup/verify_data_requirements.py --fingerprint --base-data <dir>
"""

import argparse
import csv
import hashlib
import os
import re
import sys


def file_hashes(path):
    """Read a file once to produce the MD5 and SHA-256 content digests."""
    md5, sha256 = hashlib.md5(), hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b''):
            md5.update(chunk)
            sha256.update(chunk)
    return md5.hexdigest(), sha256.hexdigest()


EXPECTED_COLUMNS = ['root', 'relative_path', 'consumer', 'sha256', 'identity_basis',
                    'source', 'version', 'license', 'access']
PROVENANCE_COLUMNS = ['source', 'version', 'license', 'access']
SHA256 = re.compile(r'^[0-9a-f]{64}$')


def read_expected_manifest(path):
    """Read and validate an expected-input manifest. Raises ValueError naming every fault."""
    with open(path, encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in EXPECTED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError('manifest %s lacks columns: %s' % (path, ', '.join(missing)))
        numbered = [(reader.line_num, row) for row in reader]
    if not numbered:
        raise ValueError('manifest %s has no data rows; an empty manifest checks nothing' % path)
    faults, seen, rows = [], set(), []
    for number, row in numbered:
        if None in row or any(row[c] is None for c in EXPECTED_COLUMNS):
            faults.append('line %d: expected %d fields, got %d'
                          % (number, len(reader.fieldnames),
                             sum(v is not None for k, v in row.items() if k is not None)
                             + len(row.get(None) or [])))
            continue
        rows.append(row)
        root, rel, sha = row['root'].strip(), row['relative_path'], row['sha256'].strip()
        if not root:
            faults.append('line %d: empty root' % number)
        parts = rel.split('/')
        if (not rel or rel != rel.strip() or '\\' in rel or rel.startswith('/')
                or re.match(r'^[A-Za-z]:', rel) or any(part in ('', '.', '..') for part in parts)):
            faults.append('line %d: relative_path must be a plain relative path with forward '
                          'slashes, got %r' % (number, rel))
        if sha and not SHA256.match(sha):
            faults.append('line %d: sha256 must be 64 lowercase hex characters or blank, got %r'
                          % (number, sha))
        if (root, rel) in seen:
            faults.append('line %d: duplicate row for %s/%s' % (number, root, rel))
        seen.add((root, rel))
    if faults:
        raise ValueError('manifest %s is invalid:\n  ' % path + '\n  '.join(faults))
    return rows


def resolve_exact_case(root_dir, relative_path, listings):
    """The file at relative_path under root_dir, matching every component's case exactly, or None.

    A case-insensitive filesystem (macOS) would open BaseScen.har for BASESCEN.har, which then
    fails on Linux. Each component is compared against the directory listing instead.
    """
    current = root_dir
    for part in relative_path.split('/'):
        if current not in listings:
            try:
                listings[current] = set(os.listdir(current))
            except OSError:
                listings[current] = set()
        if part not in listings[current]:
            return None
        current = os.path.join(current, part)
    return current if os.path.isfile(current) else None


def check_expected(manifest_path, root_args, report_path=None):
    """Check every manifest row. Returns 0 only when every row is present and its hash matches."""
    try:
        rows = read_expected_manifest(manifest_path)
    except (OSError, ValueError) as error:
        print('ERROR: %s' % error, file=sys.stderr)
        return 2
    roots = {}
    for item in root_args:
        name, sep, directory = item.partition('=')
        if not sep or not name or not directory:
            print('ERROR: --root takes NAME=DIR, got %r' % item, file=sys.stderr)
            return 2
        if name in roots:
            print('ERROR: --root %s given twice' % name, file=sys.stderr)
            return 2
        roots[name] = directory
    needed = sorted({row['root'].strip() for row in rows})
    absent = [name for name in needed if name not in roots]
    if absent:
        print('ERROR: the manifest needs --root %s; pass each as NAME=DIR'
              % ', '.join('%s=<dir>' % name for name in absent), file=sys.stderr)
        return 2
    for name in needed:
        if not os.path.isdir(roots[name]):
            print('ERROR: root %s=%s is not a directory' % (name, roots[name]), file=sys.stderr)
            return 2

    print('  PARTIAL expected-input manifest: %s' % manifest_path)
    print('  It lists %d files. A pass shows these files have the recorded content and nothing'
          % len(rows))
    print('  more. It is not a full input inventory, does not verify how the data were obtained,')
    print('  and does not establish source, version, licence or access.')
    listings, results = {}, []
    for row in rows:
        root, rel, expected = row['root'].strip(), row['relative_path'], row['sha256'].strip()
        resolved = resolve_exact_case(roots[root], rel, listings)
        observed = ''
        if resolved is None:
            status = 'missing'
        elif not expected:
            status = 'unmeasured'
        else:
            observed = file_hashes(resolved)[1]
            status = 'ok' if observed == expected else 'mismatch'
        gaps = [c for c in PROVENANCE_COLUMNS if not row[c].strip()]
        results.append((root, rel, status, expected, observed, ' '.join(gaps)))

    counts = {s: sum(1 for r in results if r[2] == s) for s in ('ok', 'missing', 'mismatch', 'unmeasured')}
    print('  content: %d ok, %d missing, %d mismatch, %d unmeasured (no recorded hash)'
          % (counts['ok'], counts['missing'], counts['mismatch'], counts['unmeasured']))
    for root, rel, status, expected, observed, _ in results:
        if status != 'ok':
            print('    %-10s %s/%s' % (status.upper(), root, rel))
    lacking = sum(1 for r in results if r[5])
    print('  provenance: %d of %d rows lack source, version, licence or access metadata. A content'
          % (lacking, len(results)))
    print('  match does not fill these in.')

    if report_path:
        try:
            with open(report_path, 'x', encoding='utf-8', newline='') as handle:
                writer = csv.writer(handle, delimiter='\t')
                writer.writerow(['root', 'relative_path', 'status', 'sha256_expected',
                                 'sha256_observed', 'provenance_missing'])
                writer.writerows(results)
        except FileExistsError:
            print('ERROR: report %s already exists; not overwritten' % report_path, file=sys.stderr)
            return 2
        print('  report -> %s' % report_path)
    return 0 if counts['ok'] == len(results) else 1


def fingerprint_tree(base_data):
    """Metadata-only digest over sorted (relative path, size) under base_data."""
    if not os.path.isdir(base_data):
        print('ERROR: base_data %s is not a directory' % base_data, file=sys.stderr)
        return 2
    base = os.path.normpath(base_data)
    digest, count, total = hashlib.sha256(), 0, 0
    for root, dirs, files in os.walk(base):
        dirs.sort()
        for name in sorted(files):
            full = os.path.join(root, name)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            digest.update(os.path.relpath(full, base).encode('utf-8', 'surrogateescape'))
            digest.update(b'\0%d\0' % size)
            count += 1
            total += size
    print('  base_data fingerprint (metadata only; equal metadata does not prove equal contents)')
    print('    root   : %s' % base)
    print('    files  : %d' % count)
    print('    bytes  : %d (%.1f GB)' % (total, total / 1e9))
    print('    sha256 : %s   (over sorted relative path + size)' % digest.hexdigest())
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--expected', default=None,
                        help='check the files in this expected-input manifest; needs --root')
    parser.add_argument('--root', action='append', default=[], metavar='NAME=DIR',
                        help='a manifest root, e.g. base_data=/path; repeat for each root')
    parser.add_argument('--report', default=None,
                        help='with --expected, write a per-row TSV here (never overwritten)')
    parser.add_argument('--fingerprint', action='store_true',
                        help='fingerprint a base_data tree (metadata only: relative path + size)')
    parser.add_argument('--base-data', default=None,
                        help='with --fingerprint, the base_data directory to walk')
    args = parser.parse_args(argv)

    if args.expected:
        if args.fingerprint or args.base_data:
            parser.error('--expected takes --root and --report only')
        return check_expected(args.expected, args.root, args.report)
    if args.fingerprint:
        if args.root or args.report:
            parser.error('--fingerprint takes --base-data only')
        if not args.base_data:
            parser.error('--fingerprint requires --base-data')
        return fingerprint_tree(args.base_data)
    parser.error('choose --expected <csv> --root NAME=DIR or --fingerprint --base-data <dir>')


if __name__ == '__main__':
    sys.exit(main())
