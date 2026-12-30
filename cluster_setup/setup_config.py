"""Create or update a project's working configuration from this package's input_template/.

Derived from ngfs_pnas cluster_setup/setup_config.py at commit
727af0a3ef12e5431fedd32226bc7cdeb24c50f8 (MIT licence, copyright (c) 2026 Justin Johnson),
adapted to read package-owned input_template/ without requiring an old ngfs_pnas checkout.

WHAT THIS SOLVES. A fresh project seeds input/ from input_template/, and the tracked template ships
machine-specific keys BLANK on purpose (ssh host, slurm account, environment paths). A run that
starts without them fails at the solve dispatch. Worse, an input/ created by an older template is
never refreshed: ProjectFlow copies only missing files.

WHAT IT DOES NOT DO. It never deletes input/ and never overwrites a value you already set. Existing
values are preserved; missing keys are added blank; keys the template no longer has are kept and
reported rather than dropped.

    python cluster_setup/setup_config.py --project <dir> [--set key=value ...] [--check]

    --check            report only; write nothing. Exit 1 if any required key is unset.
    --conflicts-only   write nothing; exit 1 if a --set value would replace a different value the
                       project already holds. setup_stack.sh runs this before changing anything.
"""

import argparse
import csv
import os
import sys

PACKAGE_ROOT_VARIABLE = 'NGFS_REPLICATION_ROOT'


def is_replication_package(root):
    """A replication package root holds input_template/ngfs_pnas_parameters.csv and run_ngfs_pnas.py."""
    return (os.path.isfile(os.path.join(root, 'run_ngfs_pnas.py'))
            and os.path.isfile(os.path.join(root, 'input_template', 'ngfs_pnas_parameters.csv')))


def package_root():
    """The ngfs_pnas_replication package root holding input_template/ and run_ngfs_pnas.py.

    - NGFS_REPLICATION_ROOT, when set, is used and must be a valid replication package root.
    - Otherwise, the parent directory of cluster_setup/.
    """
    root = os.environ.get(PACKAGE_ROOT_VARIABLE)
    if root is not None:
        if not root:
            raise SystemExit(
                '%s is set but empty. Unset it to use the package holding cluster_setup/, or name '
                'an ngfs_pnas_replication checkout.' % PACKAGE_ROOT_VARIABLE
            )
        root = os.path.realpath(root)
        if not is_replication_package(root):
            raise SystemExit(
                '%s=%s is not an ngfs_pnas_replication package: it lacks '
                'run_ngfs_pnas.py and input_template/ngfs_pnas_parameters.csv.'
                % (PACKAGE_ROOT_VARIABLE, root)
            )
        return root
    parent = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    if is_replication_package(parent):
        return parent
    raise SystemExit(
        'Set %s to the ngfs_pnas_replication checkout (the directory holding '
        'run_ngfs_pnas.py and input_template/). These tools are not inside one.'
        % PACKAGE_ROOT_VARIABLE
    )


# Keys with no defensible default. A run that reaches the solve dispatch without these fails, so
# they are reported as MISSING rather than written blank and forgotten. sc_env_dir and sc_proj_data
# are not required: blank, the policy chains solve one after another inside the job; set, each chain
# is submitted as its own Slurm job (gtap_invest_tasks.can_fan_out_chains).
REQUIRED_FOR_CLUSTER_SOLVE = (
    'sc_ssh_host', 'sc_scratch', 'sc_slurm_account', 'sc_slurm_partition', 'sc_base_data_dir',
)
# Keys that must be non-blank for any run, cluster or not.
ALWAYS_REQUIRED = ('preferred_modality', 'modality_rank', 'region_correspondence_label')
# The launcher's machine settings: only these two are needed; its other keys are optional and may stay blank.
MACHINE_REQUIRED = ('stack_root', 'base_data_dir')


def read_keyed_csv(path):
    """Return (ordered keys, {key: value}). Tolerates the BOM the templates carry."""
    if not os.path.exists(path):
        return [], {}
    with open(path, encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.reader(handle))
    keys, values = [], {}
    for row in rows[1:] if rows else []:
        if not row or not row[0].strip():
            continue
        key = row[0].strip()
        keys.append(key)
        values[key] = (row[1].strip() if len(row) > 1 else '')
    return keys, values


def write_keyed_csv(path, keys, values):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['key', 'value'])
        for key in keys:
            writer.writerow([key, values.get(key, '')])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project', required=True, help='project directory (created if absent)')
    parser.add_argument('--set', action='append', default=[], metavar='key=value',
                        help='set a machine-specific value; repeatable')
    parser.add_argument('--check', action='store_true', help='report only, write nothing')
    parser.add_argument('--conflicts-only', action='store_true',
                        help='write nothing; exit 1 if a --set value differs from one the project already holds')
    parser.add_argument('--parameters-name', default='ngfs_pnas_parameters.csv')
    args = parser.parse_args(argv)

    template_path = os.path.join(package_root(), 'input_template', args.parameters_name)
    if not os.path.exists(template_path):
        sys.exit('no template at %s' % template_path)
    working_path = os.path.join(args.project, 'input', args.parameters_name)

    template_keys, template_values = read_keyed_csv(template_path)
    existing_keys, existing_values = read_keyed_csv(working_path)

    overrides = {}
    for item in args.set:
        if '=' not in item:
            sys.exit('--set expects key=value, got %r' % item)
        key, value = item.split('=', 1)
        overrides[key.strip()] = value.strip()

    unknown = sorted(set(overrides) - set(template_keys) - set(existing_keys))
    if unknown:
        sys.exit('--set names key(s) no template or existing config has: %s' % unknown)

    if args.conflicts_only:
        conflicts = sorted(
            key for key, value in overrides.items()
            if existing_values.get(key, '') not in ('', value)
        )
        for key in conflicts:
            print('  %s: the project holds %r, this setup gives %r' % (key, existing_values[key], overrides[key]))
        if conflicts:
            print('  CONFLICT in %s: nothing was written' % working_path)
            return 1
        print('  no conflict with %s' % (working_path if existing_keys else 'a project that has no configuration yet'))
        return 0

    retired = [k for k in existing_keys if k not in template_keys]
    merged_keys = list(template_keys) + retired

    merged, newly_added, preserved, updated = {}, [], [], []
    for key in merged_keys:
        if key in overrides:
            merged[key] = overrides[key]
            if existing_values.get(key, '') not in ('', overrides[key]):
                updated.append(key)
        elif key in existing_values:
            merged[key] = existing_values[key]
            if existing_values[key]:
                preserved.append(key)
        else:
            merged[key] = template_values.get(key, '')
            if key not in existing_values:
                newly_added.append(key)

    # The model's parameters need the cluster keys; the machine settings need MACHINE_REQUIRED; any other file every key.
    if args.parameters_name == 'ngfs_pnas_parameters.csv':
        required = ALWAYS_REQUIRED + REQUIRED_FOR_CLUSTER_SOLVE
    elif args.parameters_name == 'ngfs_pnas_machine_parameters.csv':
        required = MACHINE_REQUIRED
    else:
        required = tuple(template_keys)
    missing = [k for k in required if not merged.get(k)]

    print('  template : %s (%d keys)' % (template_path, len(template_keys)))
    print('  working  : %s (%s)' % (working_path,
                                   'exists, %d keys' % len(existing_keys) if existing_keys
                                   else 'does not exist yet'))
    print('  preserved from the existing file : %d' % len(preserved))
    print('  set from --set                   : %d %s' % (len(overrides), sorted(overrides) or ''))
    if updated:
        print('    (overwrote a previous value for: %s)' % sorted(updated))
    print('  NEWLY REQUIRED by the template   : %d %s' % (len(newly_added), newly_added or ''))
    if retired:
        print('  no longer in the template, KEPT  : %s' % retired)
    print('  still MISSING a value            : %d %s' % (len(missing), missing or ''))

    if args.check:
        if missing:
            print('  CHECK FAILED: supply the missing keys with --set')
            return 1
        print('  CHECK PASSED')
        return 0

    write_keyed_csv(working_path, merged_keys, merged)
    print('  wrote %s' % working_path)
    print('  input/ was NOT deleted; %d existing value(s) kept as they were' % len(preserved))
    if missing:
        print('  INCOMPLETE: %d key(s) still need a value before a run can solve.' % len(missing))
        print('  Supply them with:  python %s --project %s %s'
              % (os.path.abspath(__file__), args.project, ' '.join('--set %s=...' % k for k in missing)))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
