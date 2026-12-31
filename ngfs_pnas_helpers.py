"""NGFS-PNAS project helpers: the startup checks every run makes, and the task selections and
configuration-derived validation of the model run.

Two parts, in this order:

1. Startup checks (written for this package). run_ngfs_pnas.py and its two variants (run_paper_figures.py, run_paper_tables.py) call these, so they agree on one
project layout and one set of refusals:

  - where the project lives (project_dir_for), outside the code, worked out before hazelbean is imported, because
    which hazelbean to import is itself a machine setting;
  - the machine settings (stack_root, base_data_dir), read from <project>/input/ngfs_pnas_machine_parameters.csv,
    seeded from input_template/ with blank values the first time, never from the command line or the environment;
  - the pinned code: the five shared libraries at the commits and trees ngfs_pnas_lock.csv names, each with no
    tracked edits, imported from the stack the settings give, and the locked project files at their sha256;
  - the global production configuration (every scenario row global, the reviewed scenario, stress and
    parameter definitions);
  - the run parameters: true/false rows and the pollination zone-sector inputs, typed and checked;
  - the paper's sources: the checks the paper tasks (ngfs_pnas_tasks) make inside their run guard, so they read only
    this project's own complete output, and the readers of the GDP-table, SI and S.3.6 directories.

This module imports nothing from the shared libraries at import time.

2. Task selections and configuration-derived validation, from ngfs_pnas commit 727af0a3ef12e5431fedd32226bc7cdeb24c50f8
(ngfs_service_runs.py, MIT, copyright (c) 2026 Justin Johnson), with function bodies unchanged.
Task selections and configuration-derived validation for the NGFS service and launcher entry points.

The configuration-derived functions (expected_stitched_filenames, validate_stitched_maps,
configured_seals_scenarios, configured_es_extraction_labels, validate_cmf_templates) derive
launcher decisions from the scenarios CSV and the production configuration. The ES stress
specifications (read_es_stress_specs) and the economic rows derived from them
(economic_scenario_rows) are read here once for the run file and every standalone caller.  Functions that need
gtappy (extraction labels, CMF resolution) import it locally so the module remains importable
without it for basic map/scenario validation.

For the stage run files it holds the task selections (service_selection, only_selection, and the
tree walkers tasks_to_switch_off and tasks_for_only), which a run file sets as p.task_selection and
run_project applies after the build; the input checks a stage makes before it runs
(require_service_inputs, require_export_inputs); the definitions guard
run_project applies before the build (guard_run_definitions); and the single-block tree of the
stage that does not build the science tree: build_bio_results_tree with configure_bio_results and
require_bio_results_complete for the collector.
"""
import csv
import hashlib
import importlib
import os
import shutil
import subprocess
import sys
import tempfile

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCK_PATH = os.path.join(PACKAGE_DIR, 'ngfs_pnas_lock.csv')
TEMPLATE_DIR = os.path.join(PACKAGE_DIR, 'input_template')
PROJECT_NAME = 'ngfs_pnas'
PRODUCTION_SCENARIOS = 'ngfs_pnas_scenarios.csv'
ES_STRESS_SPECS = 'ngfs_pnas_es_stress_specs.csv'
PARAMETERS = 'ngfs_pnas_parameters.csv'
# Editable settings: each file's KEYS are locked (its input_template/ copy is a locked package definition), its
# values are this machine's. Science settings are not here; they stay in the locked definitions.
MACHINE_PARAMETERS = 'ngfs_pnas_machine_parameters.csv'
EDITABLE_PARAMETERS = (MACHINE_PARAMETERS,)
# The bucket the pinned hazelbean (cloud_utils.download_google_cloud_blob) uses for any request without credentials.
DEFAULT_INPUT_BUCKET = 'gtap_invest_seals_2023_04_21'
LIBRARY_MODULES = {'hazelbean_dev': 'hazelbean', 'seals_dev': 'seals', 'gtappy_dev': 'gtappy',
                   'global_invest_dev': 'global_invest', 'gtap_invest_dev': 'gtap_invest'}
# The project's own modules, locked by sha256: run_ngfs_pnas.py (adapted from ngfs_pnas at SOURCE_COMMIT; its docstring
# says how) and this module (its second part from ngfs_service_runs.py at SOURCE_COMMIT).
PROJECT_MODULES = ('run_ngfs_pnas', 'ngfs_pnas_helpers')
SOURCE_COMMIT = '727af0a3ef12e5431fedd32226bc7cdeb24c50f8'
LOCK_KINDS = ('repository', 'definition', 'project_module', 'package_definition')


# ------------------------------------------------------------------------------------------------- project layout

def project_dir_for(project_name, package_dir=PACKAGE_DIR):
    """The project directory for project_name, outside the package, by hazelbean's git-aware rule.

    Inside a git checkout this is hazelbean ProjectFlow's project_name placement (255ec64b
    _infer_project_parent_dir): <repo parent>/projects/<name>, or beside the wrapper when the checkout sits under a
    projects/ tree. A copy with no .git (a staged cluster payload) uses <package parent>/projects/<name>. Computed
    here because it must be known before hazelbean is imported; the launchers pass the result to ProjectFlow
    explicitly, so the two cannot disagree.
    """
    d = os.path.realpath(package_dir)
    repo_root = None
    while True:
        if os.path.exists(os.path.join(d, '.git')):
            repo_root = d
            break
        if os.path.dirname(d) == d:
            break
        d = os.path.dirname(d)
    if repo_root is None:
        parent = os.path.join(os.path.dirname(os.path.realpath(package_dir)), 'projects')
    else:
        parts = repo_root.split(os.sep)
        if os.path.basename(os.path.dirname(repo_root)) == 'projects':
            parent = os.path.dirname(repo_root)
        elif 'projects' in parts:
            parent = os.path.dirname(os.path.dirname(repo_root))
        else:
            parent = os.path.join(os.path.dirname(repo_root), 'projects')
    return os.path.join(parent, project_name)


def read_keyed_csv(path):
    """(ordered keys, {key: value}) of a key,value CSV with a header row; tolerates the BOM the templates carry."""
    with open(path, encoding='utf-8-sig', newline='') as handle:
        rows = list(csv.reader(handle))
    keys, values = [], {}
    for row in rows[1:]:
        if row and row[0].strip():
            keys.append(row[0].strip())
            values[row[0].strip()] = row[1].strip() if len(row) > 1 else ''
    return keys, values


def seed_parameters(project_dir, names=EDITABLE_PARAMETERS, template_dir=TEMPLATE_DIR):
    """Copy each named settings template into <project>/input/ where it is absent. Never overwrites. Returns those copied."""
    copied = []
    for name in names:
        target = os.path.join(project_dir, 'input', name)
        if not os.path.exists(target):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(os.path.join(template_dir, name), 'rb') as reader, open(target, 'xb') as writer:
                shutil.copyfileobj(reader, writer)
            copied.append(target)
    return copied


def read_parameters(project_dir, name, required=(), template_dir=TEMPLATE_DIR):
    """This machine's settings from <project>/input/<name>, seeded from input_template/ the first time.

    The keys must be exactly the template's (a key added or dropped is refused, so a stale or edited copy cannot
    silently change what is read); the values are free. Every key in `required` must be filled.

    Raises:
        SystemExit: naming the file and the keys to fill, or the keys that differ from the template.
    """
    seed_parameters(project_dir, (name,), template_dir)
    path = os.path.join(project_dir, 'input', name)
    template_keys, _ = read_keyed_csv(os.path.join(template_dir, name))
    keys, values = read_keyed_csv(path)
    if keys != template_keys:
        raise SystemExit('REFUSING: %s has keys %s; its template input_template/%s has %s. Edit values only.'
                         % (path, keys, name, template_keys))
    blank = [k for k in required if not values.get(k)]
    if blank:
        raise SystemExit('REFUSING: fill %s in %s (this machine\'s settings; the file was seeded from input_template/%s '
                         'with blank values), then run again.' % (', '.join(blank), path, name))
    return values


def machine_settings(project_dir, required=('stack_root', 'base_data_dir')):
    """This machine's stack_root and base_data_dir; each key in `required` must be an existing absolute directory.

    The full run needs both. Redrawing figures or tables needs only stack_root, because no model data is read.
    """
    values = read_parameters(project_dir, MACHINE_PARAMETERS, required=required)
    for key in required:
        if not os.path.isabs(values[key]) or not os.path.isdir(values[key]):
            raise SystemExit('REFUSING: %s = %r in %s is not an existing absolute directory'
                             % (key, values[key], os.path.join(project_dir, 'input', MACHINE_PARAMETERS)))
    return values


# ------------------------------------------------------------------------------------------------- the pinned code

def read_lock(path=LOCK_PATH):
    """The lock's rows, split into repositories and definitions (project modules and package definitions included), each keyed by name."""
    with open(path, encoding='utf-8', newline='') as handle:
        rows = list(csv.DictReader(handle))
    repositories = {r['name']: r for r in rows if r['kind'] == 'repository'}
    definitions = {r['name']: r for r in rows if r['kind'] in LOCK_KINDS[1:]}
    unknown = sorted({r['kind'] for r in rows} - set(LOCK_KINDS))
    if unknown:
        raise ValueError('%s has unknown row kinds %s' % (path, unknown))
    if set(repositories) != set(LIBRARY_MODULES):
        raise ValueError('%s must pin exactly %s, got %s' % (path, sorted(LIBRARY_MODULES), sorted(repositories)))
    return repositories, definitions


def sha256(path):
    with open(path, 'rb') as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def stack_source_pins(stack_root, repositories):
    """(commit, tree) of each pinned repository, read from the repository itself, never from a record alone.

    Every repository, staged or cloned, is checked the same way with git: its HEAD tree, and no tracked file
    differing from that tree (untracked and ignored files, such as compiled extensions and build logs, are not
    source and are not checked). The commit is HEAD's, except for an archive-built stand-in: when
    RUNTIME_SOURCE_PINS records this repository's HEAD as its standin_local_head, the commit is the original
    commit recorded beside it, and only if the recorded tree is HEAD's tree.

    Raises:
        SystemExit: if a repository has tracked edits, naming the repository, the files and the remedy.
    """
    standins = {}
    pins_path = os.path.join(stack_root, 'RUNTIME_SOURCE_PINS')
    if os.path.isfile(pins_path):
        with open(pins_path, encoding='utf-8') as handle:
            for line in handle:
                fields = line.split()
                if len(fields) == 4 and not line.startswith('#'):
                    name, commit, tree, standin_head = fields
                    standins[name] = (commit, tree, standin_head)
    found = {}
    for name, row in repositories.items():
        repo = os.path.join(stack_root, row['stack_path'])
        if not os.path.isdir(repo):
            raise SystemExit('REFUSING: pinned library %s is missing: expected a checkout of %s at commit %s in %s. '
                             'Remedy: stage the stack with cluster_setup/setup_stack.sh, or fix stack_root.'
                             % (name, row['source'], row['commit'], repo))
        def git(*args):
            return subprocess.run(['git', '--no-optional-locks', '-C', repo, *args], capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(['git', '--no-optional-locks', '-C', repo, 'status', '--porcelain', '-z', '--untracked-files=no'],
                               capture_output=True, text=True, check=True).stdout
        if dirty:
            files = [entry[3:] for entry in dirty.split('\0') if entry]
            raise SystemExit('REFUSING: %s has tracked files that differ from its HEAD tree, so it is not the pinned code: %s%s. '
                             'Expected: commit %s with no tracked changes. Remedy: put those files back to the commit '
                             '(this package never runs edited library code), or stage a clean tree with cluster_setup/setup_stack.sh.'
                             % (repo, files[:10], ' ...' if len(files) > 10 else '', row['commit']))
        head, tree = git('rev-parse', 'HEAD'), git('rev-parse', 'HEAD^{tree}')
        recorded = standins.get(name)
        if recorded and recorded[2] == head and recorded[1] == tree:
            head = recorded[0]
        found[name] = (head, tree)
    return found


def pinned_stack_paths(stack_root, lock_path=LOCK_PATH):
    """The import directory of each pinned library under stack_root, in the order use_pinned_stack puts them first."""
    repositories, _ = read_lock(lock_path)
    return [os.path.join(stack_root, row['stack_path']) for row in repositories.values()]


_PINNED_STACK = []


def use_pinned_stack(stack_root, lock_path=LOCK_PATH):
    """Put the pinned stack on sys.path, check its pins, and check every library imports from it.

    The package directory goes first, so the project modules can only come from this package. Every refusal
    happens before any computation and names what was expected, what was found, where, and the remedy.

    Returns:
        str: the project code directory, which is this package.
    """
    repositories, _ = read_lock(lock_path)
    stack_root = os.path.realpath(stack_root)
    if _PINNED_STACK == [stack_root]:
        return PACKAGE_DIR
    want = {name: (row['commit'], row['tree_or_sha256']) for name, row in repositories.items()}
    got = stack_source_pins(stack_root, repositories)
    wrong = [n for n in want if got.get(n) != want[n]]
    if wrong:
        lines = ['%s in %s: expected commit %s tree %s, found commit %s tree %s'
                 % (n, os.path.join(stack_root, repositories[n]['stack_path']), want[n][0], want[n][1],
                    (got.get(n) or ('?', '?'))[0], (got.get(n) or ('?', '?'))[1]) for n in wrong]
        raise SystemExit('REFUSING: the stack at %s is not at the locked pins (ngfs_pnas_lock.csv):\n  %s\n'
                         'Remedy: check out the locked commit in each repository named, or stage the stack with '
                         'cluster_setup/setup_stack.sh.' % (stack_root, '\n  '.join(lines)))
    for row in reversed(list(repositories.values())):
        sys.path.insert(0, os.path.join(stack_root, row['stack_path']))
    sys.path.insert(0, PACKAGE_DIR)
    outside = {}
    for name, module_name in LIBRARY_MODULES.items():
        path = os.path.realpath(importlib.import_module(module_name).__file__)
        if os.path.commonpath([stack_root, path]) != stack_root:
            outside[module_name] = path
    for module_name in PROJECT_MODULES:
        path = os.path.realpath(importlib.import_module(module_name).__file__)
        if os.path.dirname(path) != os.path.realpath(PACKAGE_DIR):
            outside[module_name] = path
    if outside:
        raise SystemExit('REFUSING: imported outside the pinned stack %s: %s. Remedy: run with no PYTHONPATH and no '
                         'editable installs of these libraries.' % (stack_root, outside))
    _PINNED_STACK[:] = [stack_root]
    return PACKAGE_DIR


def require_pinned_stack(project_name=PROJECT_NAME, required=('stack_root',)):
    """Read this machine's settings for project_name and put the pinned stack first on sys.path, or refuse.

    Called by each run file before it imports any shared library, so a library from anywhere else is never
    imported. Returns (project_dir, settings).
    """
    project_dir = project_dir_for(project_name)
    settings = machine_settings(project_dir, required)
    use_pinned_stack(settings['stack_root'])
    return project_dir, settings


def verify_definition_copies(definitions, package_dir=PACKAGE_DIR):
    """Refuse if any locked definition, project module or settings template differs from its sha256 in the lock.

    These copies are the authority the run is checked against, so they are checked first.
    """
    changed = sorted(name for name, row in definitions.items()
                     if sha256(os.path.join(package_dir, row['stack_path'])) != row['tree_or_sha256'])
    if changed:
        raise SystemExit('REFUSING: locked files differ from their sha256 in ngfs_pnas_lock.csv: %s. A change to the '
                         'science or the code is visible here and is never run as the locked configuration.' % changed)


def stage_project_definitions(project_dir, lock_path=LOCK_PATH, package_dir=PACKAGE_DIR):
    """Seed the project's input/ with every locked ngfs_pnas definition, or refuse before writing any.

    Some pinned library code reads definitions from <project>/input/ directly (the erosion dependency table),
    not through get_path, so the reviewed copies must be there.
    For each locked definition copied from ngfs_pnas (the package's own definitions are not):
      - absent from input/: copied from input_template/;
      - present and byte-equal: reused;
      - the parameters file present and differing only in keys the reviewed copy leaves blank (machine
        keys such as connection settings): kept, because those values are the machine's;
      - present and different in any other way: refused.
    Every file is checked before any is written, so a refusal leaves input/ as it was. input_template/ is
    only read.

    Returns:
        dict: {definition name: 'copied' | 'reused' | 'kept machine values'}.

    Raises:
        SystemExit: if any existing input/ copy conflicts with its reviewed definition.
    """
    _, definitions = read_lock(lock_path)
    verify_definition_copies(definitions, package_dir)
    def keyed(path):
        with open(path, encoding='utf-8-sig', newline='') as handle:
            return {row[0].strip(): row[1].strip() for row in csv.reader(handle) if len(row) > 1}
    plan, conflicts = {}, []
    for name, row in sorted(definitions.items()):
        if row['kind'] != 'definition' or not row['source'].startswith('ngfs_pnas:'):
            continue
        source = os.path.join(package_dir, row['stack_path'])
        target = os.path.join(project_dir, 'input', name)
        if not os.path.exists(target):
            plan[name] = (source, target, 'copied')
        elif sha256(target) == row['tree_or_sha256']:
            plan[name] = (source, target, 'reused')
        elif name == PARAMETERS:
            reviewed, active = keyed(source), keyed(target)
            differ = sorted(k for k in set(reviewed) | set(active) if reviewed.get(k) and active.get(k) != reviewed[k])
            extra = sorted(set(active) - set(reviewed))
            if differ or extra:
                conflicts.append('%s differs from the reviewed parameters in %s' % (target, differ + extra))
            else:
                plan[name] = (source, target, 'kept machine values')
        else:
            conflicts.append('%s differs from the reviewed input_template/%s' % (target, row['stack_path']))
    if conflicts:
        raise SystemExit('REFUSING to stage definitions; nothing written:\n  ' + '\n  '.join(conflicts))
    for name, (source, target, action) in plan.items():
        if action == 'copied':
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(source, 'rb') as reader, open(target, 'xb') as writer:
                shutil.copyfileobj(reader, writer)
    return {name: action for name, (_, _, action) in plan.items()}


def require_global_definitions(code_dir, project_dir, lock_path=LOCK_PATH, package_dir=PACKAGE_DIR):
    """Refuse anything but the reviewed global production configuration. Returns the files checked.

    Resolution is the project's own (project input/ first, then this package's input_template/).
    """
    _, definitions = read_lock(lock_path)
    verify_definition_copies(definitions, package_dir)
    scope = configured_run_scope(code_dir, project_dir)
    if scope != 'production':
        raise SystemExit("REFUSING: run_scope is %r; this package runs the global production configuration only. "
                         "The small diagnostic is not a target of this package." % scope)
    scenarios_path = resolve_scenarios_csv(code_dir, project_dir)
    if os.path.basename(scenarios_path) != PRODUCTION_SCENARIOS:
        raise SystemExit('REFUSING: the scenarios file is %s, not %s' % (scenarios_path, PRODUCTION_SCENARIOS))
    with open(scenarios_path, encoding='utf-8-sig', newline='') as handle:
        aois = sorted({row['aoi'] for row in csv.DictReader(handle)})
    if aois != ['global']:
        raise SystemExit('REFUSING: %s has aoi %s; every row must be global' % (scenarios_path, aois))
    checked = {}
    for name, path in ((PRODUCTION_SCENARIOS, scenarios_path),
                       (ES_STRESS_SPECS, resolve_scenarios_csv(code_dir, project_dir, ES_STRESS_SPECS))):
        if sha256(path) != definitions[name]['tree_or_sha256']:
            raise SystemExit('REFUSING: %s differs from the reviewed input_template/%s' % (path, name))
        checked[name] = path
    # Parameters carry per-machine keys, blank in the reviewed copy. Every key the copy fills must match.
    def keyed(path):
        with open(path, encoding='utf-8-sig', newline='') as handle:
            return {row[0].strip(): row[1].strip() for row in csv.reader(handle) if len(row) > 1}
    reviewed = keyed(os.path.join(package_dir, definitions[PARAMETERS]['stack_path']))
    active_path = resolve_scenarios_csv(code_dir, project_dir, PARAMETERS)
    active = keyed(active_path)
    differ = sorted(k for k, v in reviewed.items() if v and active.get(k) != v)
    if differ:
        raise SystemExit('REFUSING: %s differs from the reviewed parameters in %s' % (active_path, differ))
    checked[PARAMETERS] = active_path
    return checked


def locked_definition_path(name, lock_path=LOCK_PATH, package_dir=PACKAGE_DIR):
    """The path of a locked package definition (for example region_groups.json), after every locked file is checked."""
    _, definitions = read_lock(lock_path)
    if definitions.get(name, {}).get('kind') != 'package_definition':
        raise SystemExit('REFUSING: %s does not lock %s' % (lock_path, name))
    verify_definition_copies(definitions, package_dir)
    return os.path.join(package_dir, definitions[name]['stack_path'])


# ------------------------------------------------------------------------------------------------- run parameters
# Typing and checks of project parameters that hydrate as text, called from run_ngfs_pnas.configure_es_shocks.

POLLINATION_ZONE_SECTOR_KEYS = (
    'pollination_zone_sector_values_enabled', 'pollination_zone_sector_production_dir',
    'pollination_zone_sector_production_year', 'pollination_zone_sector_dollar_year',
    'pollination_zone_sector_cpi_path', 'pollination_price_years', 'pollination_blend_coffee_dependence',
    'pollination_crop_sector_correspondence_path', 'pollination_zone_labels_path', 'region_boundary_path')


def parameter_flag(p, key):
    """A true/false row of the parameters CSV, which hydrates as text."""
    value = getattr(p, key)
    if isinstance(value, bool):
        return value
    if str(value).strip().lower() in ('true', 'false'):
        return str(value).strip().lower() == 'true'
    raise ValueError('%s must be true or false in the project parameters, got %r' % (key, value))


def configure_pollination_zone_sector_values(p):
    """Type and check the parameters the pollination zone-sector table is built from."""
    missing = [key for key in POLLINATION_ZONE_SECTOR_KEYS
               if getattr(p, key, None) is None or str(getattr(p, key)).strip() in ('', 'nan')]
    if missing:
        raise ValueError('the project parameters lack %s; a project input/ copy of ngfs_pnas_parameters.csv '
                         'older than input_template/ needs these rows' % ', '.join(missing))
    p.pollination_zone_sector_values_enabled = parameter_flag(p, 'pollination_zone_sector_values_enabled')
    p.pollination_blend_coffee_dependence = parameter_flag(p, 'pollination_blend_coffee_dependence')
    if not p.pollination_zone_sector_values_enabled and p.es_shock_variable_by_service.get('pollination') == 'aoall':
        raise ValueError('pollination is routed to aoall, which needs the zone-sector table; '
                         'set pollination_zone_sector_values_enabled to true')
    # Hydration reads every *year* row as a list of years; these two name exactly one.
    for key in ('pollination_zone_sector_production_year', 'pollination_zone_sector_dollar_year'):
        value = getattr(p, key)
        if isinstance(value, list) and len(value) == 1:
            value = value[0]
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError('%s must be one year, got %r' % (key, getattr(p, key)))
        setattr(p, key, value)
    years = p.pollination_price_years
    if not isinstance(years, list) or not years or not all(isinstance(y, int) for y in years):
        raise ValueError('pollination_price_years must be a list of years, got %r' % (years,))
    p.pollination_zone_sector_production_dir = p.get_path(str(p.pollination_zone_sector_production_dir))
    if not os.path.isdir(p.pollination_zone_sector_production_dir):
        raise ValueError('pollination_zone_sector_production_dir is not a directory: %s'
                         % p.pollination_zone_sector_production_dir)


# ------------------------------------------------------------------------------------------------- the paper's sources
# The checks ngfs_pnas_tasks' paper tasks make inside their run guard: what they read must be this project's own
# output (or base_data), complete, and named by the library's own rules. Library and table modules are imported
# inside each function, so this module still imports nothing from the shared libraries at import time.

PAPER_DATA_SOURCES = ('computed', 'supplied')
COMPUTED_TARGET = 'retained_stress_clean_arm'


def paper_data_source(p):
    """p.paper_data_source, refused unless it is one of PAPER_DATA_SOURCES."""
    source = getattr(p, 'paper_data_source', None)
    if source not in PAPER_DATA_SOURCES:
        raise SystemExit('REFUSING: p.paper_data_source must be one of %s, got %r' % (PAPER_DATA_SOURCES, source))
    return source


def computed_chain_dirs(p, scenarios=None):
    """{scenario: (just_es dir, just_es_clean dir)} of this project's 20 chains (or those of `scenarios`), named by the
    library's own rule.

    Each directory is <gtap_runs>/<aggregation>/<gtappy_utils.scenario_identifier(...)> over the economic rows
    (p.economic_scenarios_df, or configured_economic_rows for a report-only entry), so the ES-only stress chains keep
    the bare label gtap_runs gives their first pass. A scenario with no row, more than one row, or no such pass is
    refused.
    """
    import ngfs_pnas_gdp_tables
    from gtappy import gtappy_utils
    frame = getattr(p, 'economic_scenarios_df', None)
    if frame is None:   # report-only entries do not run configure_es_shocks
        frame = configured_economic_rows(PACKAGE_DIR, p.project_dir)
    labels = frame['counterfactual_label'].astype(str).str.strip()
    out = {}
    for scenario in scenarios or ngfs_pnas_gdp_tables.SCENARIOS_ALL_10:
        matches = frame[labels == scenario]
        if len(matches) != 1:
            raise SystemExit('REFUSING: %d economic scenario rows for %s, expected exactly 1; the GDP tables cannot '
                             'name its chains' % (len(matches), scenario))
        shock_config = matches['shock_config'].iloc[0]
        names = []
        for solve_pass in ('just_es', 'just_es_clean'):
            identifier = gtappy_utils.scenario_identifier(scenario, shock_config, solve_pass)
            if identifier is None:
                raise SystemExit('REFUSING: %s runs no %s pass (shock_config %r); the GDP tables need both ES chains'
                                 % (scenario, solve_pass, shock_config))
            names.append(os.path.join(p.gtap_runs_dir, p.aggregation_label, identifier))
        out[scenario] = tuple(names)
    return out


def configure_computed_sources(p, scenarios=None):
    """Point the GDP extraction at this project's own baseline and 20 chains (or those of `scenarios`), and nothing
    outside the project.

    Each of the 21 directories, and every entry already under it, must be a regular in-project path resolving
    inside this project: symbolic links (including nested links) and outside paths are refused before traversal.

    The base-year GDP is the baseline's own base-year SUM file where the baseline wrote one; otherwise this
    project's first current_policies just_es year, whose sha256 is recorded when the task runs (it is this run's
    own file, so there is no earlier value to compare it with).
    """
    import ngfs_pnas_gdp_tables
    project = os.path.realpath(p.project_dir)
    root = os.path.realpath(os.path.join(p.gtap_runs_dir, p.aggregation_label))
    if os.path.commonpath([root, project]) != project:
        raise SystemExit('REFUSING: the gtap_runs directory %s is outside this project %s' % (root, project))
    chains = computed_chain_dirs(p, scenarios)
    for name in [os.path.join(root, 'baseline_ignore_dependencies')] + [d for pair in chains.values() for d in pair]:
        refuse_outside_project(name, project)
    p.paper_results_target = COMPUTED_TARGET
    p.paper_results_specification = COMPUTED_TARGET
    p.paper_results_baseline_dir = os.path.join(root, 'baseline_ignore_dependencies')
    p.paper_results_just_es_dirs = {s: d[0] for s, d in chains.items()}
    p.paper_results_just_es_clean_dirs = {s: d[1] for s, d in chains.items()}
    base_year = ngfs_pnas_gdp_tables.BASE_YEAR
    own = os.path.join(p.paper_results_baseline_dir, str(base_year + 1), 'baseline_ignore_dependencies-SUM_Y%d.har' % base_year)
    reference = os.path.join(root, 'current_policies_just_es', str(base_year + 1), 'current_policies_just_es-SUM_Y%d.har' % base_year)
    if os.path.isfile(own) or not os.path.isfile(reference):
        p.paper_results_baseline_base_gdp_path, p.paper_results_baseline_base_gdp_sha256 = None, None
    else:
        p.paper_results_baseline_base_gdp_path = reference
        p.paper_results_baseline_base_gdp_sha256 = ngfs_pnas_gdp_tables.sha256_file(reference)
    return p


def refuse_outside_project(path, project):
    """Refuse `path`, any link along it under `project`, or any entry under it that is a symlink or leaves `project`.

    Computed economic outputs must be regular in-project files and directories (never symbolic links, including nested
    links). `path` and its ancestors under `project` are checked before any traversal so an outside or linked root is
    never walked. A missing future output directory inside `project` passes.
    """
    project_real = os.path.realpath(project)
    if os.path.islink(path):
        raise SystemExit('REFUSING: computed output path %s is a symbolic link (resolves to %s); links are not allowed under %s'
                         % (path, os.path.realpath(path), project_real))
    path_real = os.path.realpath(path)
    if os.path.commonpath([path_real, project_real]) != project_real:
        raise SystemExit('REFUSING: %s resolves to %s, outside this project %s'
                         % (path, path_real, project_real))
    # Reject any symlinked ancestor component between project and path before traversal
    cur = os.path.abspath(path)
    while True:
        if os.path.islink(cur):
            raise SystemExit('REFUSING: computed output ancestor %s is a symbolic link (resolves to %s); links are not allowed under %s'
                             % (cur, os.path.realpath(cur), project_real))
        if os.path.realpath(cur) == project_real:
            break
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    if not os.path.exists(path):
        return
    for parent, dirnames, filenames in os.walk(path, followlinks=False):
        for name in sorted(dirnames) + sorted(filenames):
            entry = os.path.join(parent, name)
            if os.path.islink(entry):
                raise SystemExit('REFUSING: computed output entry %s is a symbolic link (resolves to %s); links are not allowed under %s'
                                 % (entry, os.path.realpath(entry), project_real))
            entry_real = os.path.realpath(entry)
            if os.path.commonpath([entry_real, project_real]) != project_real:
                raise SystemExit('REFUSING: %s resolves to %s, outside this project %s'
                                 % (entry, entry_real, project_real))


def configure_s3_6_sources(p, lcov_path, map_dir):
    """Resolve paper_s3_6_data's inputs strictly inside this project: the 2050 LCOV and one stitched map per scenario."""
    import glob as _glob
    project = os.path.realpath(p.project_dir)
    interm = os.path.realpath(getattr(p, 'intermediate_dir', os.path.join(p.project_dir, 'intermediate')))
    if os.path.commonpath([interm, project]) != project:
        raise SystemExit('REFUSING: intermediate_dir %s is outside this project %s' % (interm, project))
    lcov_path = os.path.realpath(lcov_path)
    if os.path.commonpath([lcov_path, project]) != project:
        raise SystemExit('REFUSING: LCOV_extended.csv %s is outside this project %s' % (lcov_path, project))
    if not os.path.isfile(lcov_path):
        raise SystemExit('REFUSING: missing own-run climate-only LCOV_extended.csv at %s' % lcov_path)

    seals_dir = os.path.realpath(map_dir)
    if os.path.commonpath([seals_dir, project]) != project:
        raise SystemExit('REFUSING: stitched SEALS directory %s is outside this project %s' % (seals_dir, project))
    resolved = {}
    for scen in ('current_policies', 'net_zero'):
        matches = sorted(_glob.glob(os.path.join(seals_dir, f'lulc_esa_seals7_*_magpie_{scen}_2050.tif')))
        if len(matches) != 1:
            raise SystemExit(
                'REFUSING: expected 1 own-run 2050 stitched SEALS map for %s under %s, found %d'
                % (scen, seals_dir, len(matches))
            )
        real_map = os.path.realpath(matches[0])
        if os.path.commonpath([real_map, project]) != project:
            raise SystemExit(
                'REFUSING: stitched SEALS map %s resolves outside this project %s' % (matches[0], project)
            )
        resolved[scen] = real_map
    p.paper_s3_6_lcov_path = lcov_path
    p.paper_s3_6_cp_map_path = resolved['current_policies']
    p.paper_s3_6_nz_map_path = resolved['net_zero']
    return p


def configure_si_data_sources(p, just_cc_levels_dir, gtap_root, sum_y2023_har_paths, annual_just_es_dir, scenarios_csv_path):
    """Resolve paper_si_data's inputs strictly inside this project, with base_data for MAgPIE (never old archives)."""
    project = os.path.realpath(p.project_dir)
    interm = os.path.realpath(getattr(p, 'intermediate_dir', os.path.join(p.project_dir, 'intermediate')))
    if os.path.commonpath([interm, project]) != project:
        raise SystemExit('REFUSING: intermediate_dir %s is outside this project %s' % (interm, project))

    just_cc_levels = os.path.realpath(just_cc_levels_dir)
    if os.path.commonpath([just_cc_levels, project]) != project or not os.path.isdir(just_cc_levels):
        raise SystemExit('REFUSING: missing own-run combined_afeall_just_cc levels dir: %s' % just_cc_levels)

    gtap_root = os.path.realpath(gtap_root)
    if os.path.commonpath([gtap_root, project]) != project:
        raise SystemExit('REFUSING: gtap_runs dir %s is outside this project %s' % (gtap_root, project))
    sum_base, sum_cp = (os.path.realpath(x) for x in sum_y2023_har_paths)
    sum_har = sum_base if os.path.isfile(sum_base) else sum_cp
    if os.path.commonpath([sum_har, project]) != project or not os.path.isfile(sum_har):
        raise SystemExit('REFUSING: missing own-run 2023 SUM_Y2023.har under %s (no frozen weight fallback)' % gtap_root)

    annual_es = os.path.realpath(annual_just_es_dir)
    if os.path.commonpath([annual_es, project]) != project or not os.path.isdir(annual_es):
        raise SystemExit('REFUSING: missing own-run annual_afeall_inputs_just_es dir: %s' % annual_es)

    scenarios_csv = os.path.realpath(scenarios_csv_path)
    if os.path.commonpath([scenarios_csv, project]) != project or not os.path.isfile(scenarios_csv):
        raise SystemExit('REFUSING: missing staged scenarios CSV for S.3.5: %s' % scenarios_csv)

    base_data_dir = getattr(p, 'base_data_dir', None)
    if not base_data_dir or not os.path.isdir(base_data_dir):
        raise SystemExit('REFUSING: missing base_data_dir for S.3.5 MAgPIE inputs: %r' % (base_data_dir,))

    p.paper_si_just_cc_levels_dir = just_cc_levels
    p.paper_si_sum_y2023_har_path = sum_har
    p.paper_si_annual_just_es_dir = annual_es
    p.paper_si_scenarios_csv_path = scenarios_csv
    return p


def task_dir(p, name):
    """The directory of task `name` in this project: the one the tree gave it, else intermediate/<name>.

    The figure-only and table-only runs build only their own task, so the full run's directories are found by name.
    """
    return getattr(p, name + '_dir', None) or os.path.join(p.project_dir, 'intermediate', name)


def gdp_tables_dir_for(p):
    """The seven GDP tables the figures and tables read, or None for the tables supplied in paper_figures/data.

    For 'computed', this project's paper_gdp_tables output, which must exist. For 'supplied', the bundled tables,
    unless the caller names a paper_gdp_tables extraction in p.supplied_gdp_tables_dir; the renderers check its
    manifest target, so an extraction is never drawn under the other specification's name.
    """
    if p.paper_data_source == 'supplied':
        return getattr(p, 'supplied_gdp_tables_dir', None)
    gdp_dir = task_dir(p, 'paper_gdp_tables')
    if not gdp_dir or not os.path.isfile(os.path.join(gdp_dir, 'paper_gdp_tables_manifest.json')):
        raise SystemExit('REFUSING: no paper_gdp_tables output at %s; run the paper_gdp_tables task first' % gdp_dir)
    return gdp_dir


def sector_tables_dirs_for(p):
    """This project's paper_s6_tables and paper_s7_s8_tables directories for 'computed', each refused without its
    manifest; (None, None) for 'supplied', which has no S6-S8."""
    if p.paper_data_source == 'supplied':
        return None, None
    dirs = []
    for name in ('paper_s6_tables', 'paper_s7_s8_tables'):
        directory = task_dir(p, name)
        if not directory or not os.path.isfile(os.path.join(directory, name + '_manifest.json')):
            raise SystemExit('REFUSING: no %s output at %s; run the %s task first' % (name, directory, name))
        dirs.append(directory)
    return tuple(dirs)


def s3_6_data_dir_for(p):
    """This project's paper_s3_6_data directory for 'computed', or None if not yet generated.

    Missing S.3.6 data stays absent (never the bundled display grid); a directory without its manifest is refused.
    """
    if getattr(p, 'paper_data_source', None) != 'computed':
        return None
    s3_6_dir = task_dir(p, 'paper_s3_6_data')
    if not s3_6_dir or not os.path.exists(s3_6_dir):
        return None
    if not os.path.isfile(os.path.join(s3_6_dir, 'paper_s3_6_data_manifest.json')):
        raise SystemExit('REFUSING: incomplete paper_s3_6_data directory without manifest: %s' % s3_6_dir)
    return s3_6_dir


def si_data_dir_for(p):
    """This project's paper_si_data directory for 'computed', or None if not yet generated."""
    if getattr(p, 'paper_data_source', None) != 'computed':
        return None
    si_dir = task_dir(p, 'paper_si_data')
    if not si_dir or not os.path.exists(si_dir):
        return None
    if not os.path.isfile(os.path.join(si_dir, 'paper_si_data_manifest.json')):
        raise SystemExit('REFUSING: incomplete paper_si_data directory without manifest: %s' % si_dir)
    return si_dir


# ---------------------------------------------------------------------------
#  Configuration-derived validation (stdlib only, no hazelbean / run_ngfs_pnas)
# ---------------------------------------------------------------------------

# WHICH SCENARIOS FILE A PROJECT RUNS. The project's run_scope parameter names it, so every stage --
# the first leg, the orchestrator, the SEALS workers, the services, the solves and the extraction --
# reads the same rows from the one project, and no stage can fall back to another file. The project's
# setup writes it once, and a project keeps the scope it was set up with. 'small' is the existing
# pared test file: South Africa as the spatial area, every annual economic chain unchanged.
RUN_SCOPE_SCENARIOS = {'production': 'ngfs_pnas_scenarios.csv', 'small': 'ngfs_pnas_scenarios_test.csv'}
PARAMETERS_FILENAME = 'ngfs_pnas_parameters.csv'


def configured_run_scope(code_dir, project_dir=None):
    """The project's run_scope: its input/ parameters first, then the template. Blank is 'production'.

    Raises:
        ValueError: if the value names no known scope.
    """
    path = resolve_scenarios_csv(code_dir, project_dir, PARAMETERS_FILENAME)
    value = ''
    if os.path.isfile(path):
        with open(path, encoding='utf-8-sig', newline='') as handle:
            for row in csv.reader(handle):
                if len(row) > 1 and row[0].strip() == 'run_scope':
                    value = row[1].strip()
    scope = value or 'production'
    if scope not in RUN_SCOPE_SCENARIOS:
        raise ValueError('run_scope %r in %s is not one of %s' % (value, path, ', '.join(RUN_SCOPE_SCENARIOS)))
    return scope


def configured_scenarios_filename(code_dir, project_dir=None):
    """The scenarios filename the project's run_scope selects."""
    return RUN_SCOPE_SCENARIOS[configured_run_scope(code_dir, project_dir)]


def stage_run_inputs(code_dir, run_project_dir, target_project_dir):
    """Copy a run project's own input/ scenarios, stress and parameter files into another project.

    So a gate built in a scratch project reads the rows the run will read, not the templates: each
    file the run project holds in input/ wins over input_template/ there, and must win here too.

    Returns:
        dict: {filename: the source copied, or 'input_template' when the run project has no copy}.

    Raises:
        ValueError: if the target already holds a different copy of one of the files.
    """
    import shutil
    staged = {}
    for name in (configured_scenarios_filename(code_dir, run_project_dir), ES_STRESS_SPECS_FILENAME, PARAMETERS_FILENAME):
        source = os.path.join(run_project_dir, 'input', name)
        if not os.path.isfile(source):
            staged[name] = 'input_template'
            continue
        target = os.path.join(target_project_dir, 'input', name)
        if os.path.exists(target):
            with open(source, 'rb') as a, open(target, 'rb') as b:
                if a.read() != b.read():
                    raise ValueError('refusing to replace %s with the run project copy %s' % (target, source))
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)
        staged[name] = source
    return staged


def resolve_scenarios_csv(code_dir, project_dir=None, filename=None):
    """Return the active scenarios CSV: project input/ first, then code input_template/.

    Without a filename, the scenarios file the project's run_scope selects.
    """
    if filename is None:
        filename = configured_scenarios_filename(code_dir, project_dir)
    if project_dir:
        candidate = os.path.join(project_dir, 'input', filename)
        if os.path.isfile(candidate):
            return candidate
    return os.path.join(code_dir, 'input_template', filename)


def _read_scenarios(scenarios_csv_path):
    with open(scenarios_csv_path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


ES_STRESS_SPECS_FILENAME = 'ngfs_pnas_es_stress_specs.csv'
ES_STRESS_SPEC_COLUMNS = ('source_scenario', 'label', 'retained', 'onset_year', 'clean_source', 'clean_label')


def resolve_es_stress_specs_csv(code_dir, project_dir=None):
    """The active ES stress specifications: project input/ first, then code input_template/."""
    return resolve_scenarios_csv(code_dir, project_dir, ES_STRESS_SPECS_FILENAME)


def read_es_stress_specs(path):
    """Read the ES stress specifications, one dict per row with retained a float and onset_year an int.

    The columns must be exactly ES_STRESS_SPEC_COLUMNS and every row complete. Whether the specs fit
    the scenarios is decided by gtap_invest_functions.derive_economic_scenarios, not here.
    """
    with open(path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        columns = tuple(reader.fieldnames or ())
        rows = list(reader)
    if columns != ES_STRESS_SPEC_COLUMNS:
        raise ValueError('%s: columns must be exactly %s, got %s' % (path, list(ES_STRESS_SPEC_COLUMNS), list(columns)))
    if not rows:
        raise ValueError('%s holds no ES stress specification' % path)
    specs = []
    for line, row in enumerate(rows, start=2):
        if None in row or any(value is None or not value.strip() for value in row.values()):
            raise ValueError('%s line %d: every column needs exactly one value' % (path, line))
        spec = {column: row[column].strip() for column in ES_STRESS_SPEC_COLUMNS}
        for column in ('retained', 'onset_year'):
            try:
                spec[column] = float(spec[column])
            except ValueError:
                raise ValueError('%s line %d: %s is not a number: %r' % (path, line, column, row[column])) from None
        if not spec['onset_year'].is_integer():
            raise ValueError('%s line %d: onset_year must be a whole year, got %r' % (path, line, row['onset_year']))
        spec['onset_year'] = int(spec['onset_year'])
        specs.append(spec)
    return specs


def mapped_stress_spec(specs, physical_labels):
    """The one ES stress whose label is a physical scenario row: the stress with maps of its own.

    NGFS-PNAS reports one such stress (es20) through the physical erosion output and the single-label
    provision attributes; the other stresses are ES-only economic chains. Raises unless exactly one.
    """
    labels = {str(label) for label in physical_labels}
    mapped = [spec for spec in specs if spec['label'] in labels]
    if len(mapped) != 1:
        raise ValueError('exactly one ES stress must be a physical scenario row, got %s'
                         % [spec['label'] for spec in mapped])
    return mapped[0]


def es_first_pass_template(cmf_template_prefix):
    """The CMF template a new stress chain's first (just_es) pass uses."""
    from gtappy.gtappy_tasks import cmf_template_for_pass
    return cmf_template_for_pass(cmf_template_prefix, 'just_es')


def economic_scenario_rows(scenarios_csv_path, stress_specs_csv_path, cmf_template_prefix):
    """The economic scenario rows: the physical CSV plus one ES-only chain per new stress label.

    The same derivation the run file publishes as p.economic_scenarios_df, for callers that read
    the CSVs directly. Returns a pandas DataFrame of strings.
    """
    import pandas as pd
    from gtap_invest.gtap_invest_functions import derive_economic_scenarios
    physical = pd.read_csv(scenarios_csv_path, encoding='utf-8-sig', keep_default_na=False, dtype=str)
    specs = read_es_stress_specs(stress_specs_csv_path)
    mapped_stress_spec(specs, physical['counterfactual_label'])
    return derive_economic_scenarios(physical, specs, es_first_pass_template(cmf_template_prefix))


def production_cmf_template_prefix():
    """The ES CMF template prefix the production caller sets (run_ngfs_pnas.configure_production_caller)."""
    from types import SimpleNamespace
    from run_ngfs_pnas import configure_production_caller
    return configure_production_caller(SimpleNamespace()).cmf_template_prefix


def configured_economic_rows(code_dir, project_dir):
    """The economic rows of a project: its resolved scenarios and stress CSVs, production template prefix."""
    return economic_scenario_rows(resolve_scenarios_csv(code_dir, project_dir),
                                  resolve_es_stress_specs_csv(code_dir, project_dir),
                                  production_cmf_template_prefix())


def configured_solution_paths(rows, solve_pass, runs_dir):
    """{identifier: [.sl4 path per year]} for every row whose shock_config runs solve_pass.

    Named by scenario_identifier, in the row's own aggregation and years, exactly where
    solve_scenario_chain writes them. Rows without a counterfactual label (the base-year initial) have
    no chain and are left out.
    """
    from gtappy.gtappy_utils import scenario_identifier
    paths = {}
    for row in rows:
        label = str(row.get('counterfactual_label', '') or '').strip()
        if not label or label == 'nan':
            continue
        identifier = scenario_identifier(label, row.get('shock_config', ''), solve_pass)
        if identifier is None:
            continue
        years = str(row.get('years', '') or '').split()
        if not years:
            raise ValueError('%s configures %s but lists no years: its chain has no solution to expect'
                             % (label, solve_pass))
        aggregation = str(row['aggregation_label']).strip()
        paths[identifier] = [os.path.join(runs_dir, aggregation, identifier, year, '%s_Y%s.sl4' % (identifier, year))
                             for year in years]
    return paths


ES_PASSES = ('just_es', 'just_es_clean')

def configured_es_passes(rows):
    """The ES passes any configured row runs, in solve order. Read from shock_config, never assumed."""
    tokens = {value for row in rows for value in str(row.get('shock_config', '') or '').split()}
    return tuple(solve_pass for solve_pass in ES_PASSES if solve_pass in tokens)

def annual_input_problems(project_dir, rows):
    """For each configured ES pass, a problem if its annual afeall directory is missing or holds no HAR.

    Returns:
        tuple: `(counts, problems)`, counts as {pass: number of HARs found}.
    """
    counts, problems = {}, []
    for solve_pass in configured_es_passes(rows):
        directory = os.path.join(project_dir, 'intermediate', 'annual_afeall_inputs_' + solve_pass)
        n = sum(name.endswith('.har') for _, _, names in os.walk(directory) for name in names)
        counts[solve_pass] = n
        if not os.path.isdir(directory):
            problems.append('no %s' % directory)
        elif n == 0:
            problems.append('%s holds no HAR' % directory)
    return counts, problems


def _scenario_rows(scenarios_csv_path, stress_specs_csv_path=None, cmf_template_prefix=None):
    """The physical rows, or the economic rows when a stress specification CSV is supplied."""
    if stress_specs_csv_path is None:
        return _read_scenarios(scenarios_csv_path)
    if not cmf_template_prefix:
        raise ValueError('deriving the economic rows needs the ES CMF template prefix')
    return economic_scenario_rows(scenarios_csv_path, stress_specs_csv_path,
                                  cmf_template_prefix).to_dict('records')


_REQUIRED_COLUMNS = (
    'scenario_label', 'scenario_type', 'counterfactual_label',
    'lulc_src_label', 'lulc_simplification_label', 'exogenous_label',
    'climate_label', 'model_label', 'shock_config',
)


def expected_stitched_filenames(scenarios_csv_path):
    """Derive expected stitched-map filenames from the scenarios CSV.

    Uses the same selection as seals_main.stitched_lulc_simplified_scenarios:
    rows where scenario_type != 'baseline', iterated over seals_years.  The filename
    pattern matches SEALS line 2594 of the pinned source:

        lulc_{lulc_src}_{lulc_simp}_{exog}_{climate}_{model}_{counterfactual}_{year}.tif

    Raises on empty CSV or missing required columns.  When seals_years is empty for a
    non-baseline row with a counterfactual, falls back to the years column (matching
    seals_utils.assign_df_row_to_object_attributes:586-607).
    """
    rows = _read_scenarios(scenarios_csv_path)
    if not rows:
        raise ValueError('scenarios CSV is empty: %s' % scenarios_csv_path)
    missing_cols = [c for c in _REQUIRED_COLUMNS if c not in rows[0]]
    if missing_cols:
        raise ValueError('scenarios CSV missing columns %s: %s' % (missing_cols, scenarios_csv_path))
    filenames = []
    for row in rows:
        if row.get('scenario_type', '').strip() == 'baseline':
            continue
        seals_years = [y.strip() for y in row.get('seals_years', '').split() if y.strip()]
        if not seals_years:
            # SEALS fallback: use the years column when seals_years is empty
            seals_years = [y.strip() for y in row.get('years', '').split() if y.strip()]
        cf = row.get('counterfactual_label', '').strip()
        if not cf:
            continue
        for year in seals_years:
            name = 'lulc_%s_%s_%s_%s_%s_%s_%s.tif' % (
                row['lulc_src_label'].strip(),
                row['lulc_simplification_label'].strip(),
                row['exogenous_label'].strip(),
                row['climate_label'].strip(),
                row['model_label'].strip(),
                cf, year)
            filenames.append(name)
    return sorted(set(filenames))


def validate_stitched_maps(project_dir, scenarios_csv_path):
    """Check that all expected stitched maps exist and are nonempty.

    Raises ValueError when the CSV produces no expected maps (baseline-only or empty
    years/counterfactual on every non-baseline row).  Returns (expected, missing) as
    sorted lists of filenames.
    """
    stitch_dir = os.path.join(project_dir, 'intermediate', 'stitched_lulc_simplified_scenarios')
    expected = expected_stitched_filenames(scenarios_csv_path)
    if not expected:
        raise ValueError('scenarios CSV yields no expected stitched maps: %s' % scenarios_csv_path)
    missing = []
    for name in expected:
        path = os.path.join(stitch_dir, name)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            missing.append(name)
    return expected, missing


def configured_seals_scenarios(scenarios_csv_path):
    """Scenario labels to fan SEALS allocation out for.

    Returns non-baseline-family labels: rows where scenario_type does not start with
    'baseline'.  Baseline-family rows (baseline, baseline_ignore_dependencies, etc.) are
    carried as passengers in each per-scenario pared CSV and do not need dedicated jobs.
    """
    rows = _read_scenarios(scenarios_csv_path)
    return [row['scenario_label'].strip() for row in rows
            if not row.get('scenario_type', '').strip().startswith('baseline')]


def configured_es_extraction_labels(scenarios_csv_path, stress_specs_csv_path=None, cmf_template_prefix=None):
    """ES-pass solve labels that need extraction, named by scenario_identifier.

    Uses gtappy_utils.scenario_identifier to match the naming the CMF writer, shock builder
    and solver use: the first pass in shock_config is unsuffixed, later ones are suffixed.
    With a stress specification CSV (and the ES template prefix) the economic rows are used.
    """
    from gtappy.gtappy_utils import scenario_identifier
    rows = _scenario_rows(scenarios_csv_path, stress_specs_csv_path, cmf_template_prefix)
    labels = []
    for row in rows:
        cf = row.get('counterfactual_label', '').strip()
        if not cf:
            continue
        shock_config = row.get('shock_config', '').strip()
        for config in shock_config.split():
            if config.startswith('just_es'):
                ident = scenario_identifier(cf, shock_config, config)
                if ident is not None:
                    labels.append(ident)
    return sorted(labels)


def validate_cmf_templates(scenarios_csv_path, cmf_template_prefix, cmf_base_dir,
                           cmf_template_paths=None, es_headers=('FISH', 'PLVF', 'PLOS', 'PLOC', 'PLPF', 'PLGR', 'TMBR'),
                           stress_specs_csv_path=None):
    """Resolve and validate CMF templates for every active ES pass in the scenarios CSV.

    Uses gtappy_tasks.cmf_template_path (project override, then base_dir fallback) and
    cmf_template_for_pass to derive template names from the scenarios CSV rows.  Each
    resolved ES template is checked for the expected shock headers.

    Returns a dict {template_name: resolved_path} for all resolved templates.
    Raises FileNotFoundError for missing templates, ValueError for missing headers.
    With a stress specification CSV the economic rows are validated, new stress chains included.
    """
    from types import SimpleNamespace
    from gtappy.gtappy_tasks import cmf_template_path, cmf_template_for_pass
    p = SimpleNamespace(cmf_template_paths=cmf_template_paths or {})
    rows = _scenario_rows(scenarios_csv_path, stress_specs_csv_path, cmf_template_prefix)
    resolved = {}
    for row in rows:
        cmf_template = row.get('cmf_template', '').strip()
        if not cmf_template:
            continue
        # Baseline templates (baseline_ignore_dependencies) have no ES passes
        shock_config = row.get('shock_config', '').strip()
        configs = shock_config.split()
        # Resolve the row's own cmf_template (e.g. policy, policy_noclimate, baseline_ignore_dependencies)
        if cmf_template not in resolved:
            resolved[cmf_template] = cmf_template_path(p, cmf_base_dir, cmf_template)
        # Resolve ES-pass templates
        for config in configs:
            if config.startswith('just_es') or config == 'cc_es':
                tname = cmf_template_for_pass(cmf_template_prefix, config)
                if tname not in resolved:
                    resolved[tname] = cmf_template_path(p, cmf_base_dir, tname)
    # Header checks on ES templates
    for tname, path in resolved.items():
        if cmf_template_prefix in tname:
            with open(path) as fh:
                text = fh.read()
            for h in es_headers:
                count = text.count('header "%s"' % h)
                if count != 1:
                    raise ValueError('%s: header "%s" appears %d times (expected 1) in %s' % (tname, h, count, path))
    return resolved


# ---------------------------------------------------------------------------
#  The definitions a project's ES outputs and solutions were computed from
# ---------------------------------------------------------------------------

DEFINITIONS_RECORD = 'ngfs_run_definitions.json'
# Outputs that depend on the scenario and stress definitions and that a rerun reuses when they exist:
# the ES service outputs, the export, both passes' assembly and annual inputs, and the solutions.
DEFINITION_DEPENDENT_OUTPUTS = ('es_shocks', 'es_shock_export', 'combined_afeall_just_es', 'combined_afeall_just_es_clean',
                                'annual_afeall_inputs_just_es', 'annual_afeall_inputs_just_es_clean', 'gtap_runs')


def _definitions_fingerprint(code_dir, project_dir, erosion_damage_alpha=0.08):
    """SHA-256 of the AUTHORITATIVE full definitions: the scenarios file the project's run_scope
    selects and the ES stress specifications, each the project input/ copy first. A non-reference erosion
    damage coefficient is recorded too; the reference 0.08 adds nothing, so existing records stay valid."""
    import hashlib
    files = {'scenarios': resolve_scenarios_csv(code_dir, project_dir),
             'es_stress_specs': resolve_es_stress_specs_csv(code_dir, project_dir)}
    fingerprint = {}
    for name, path in files.items():
        with open(path, 'rb') as handle:
            fingerprint[name] = dict(path=path, sha256=hashlib.sha256(handle.read()).hexdigest())
    if float(erosion_damage_alpha) != 0.08:
        value = repr(float(erosion_damage_alpha))
        fingerprint['erosion_damage_alpha'] = dict(value=value, sha256=hashlib.sha256(value.encode()).hexdigest())
    return fingerprint


def _existing_definition_dependent_outputs(project_dir):
    intermediate = os.path.join(project_dir, 'intermediate')
    return [name for name in DEFINITION_DEPENDENT_OUTPUTS
            if os.path.isdir(os.path.join(intermediate, name)) and os.listdir(os.path.join(intermediate, name))]


def _check_caller_scenarios(code_dir, project_dir, scenario_definitions_filename, source_path):
    """The supported contract for the scenarios file a caller runs with:
      - the authoritative one, the file the project's run_scope selects; or
      - a pared worker file (cluster_setup/stages/run_ngfs_pnas_seals_scenario.py) whose economic_scenarios_source_path is
        the authoritative file and every one of whose rows is a row of it.
    Anything else would compute from definitions the record does not cover, and is refused."""
    if not scenario_definitions_filename or scenario_definitions_filename == configured_scenarios_filename(code_dir, project_dir):
        return
    import pandas as pd
    authoritative = resolve_scenarios_csv(code_dir, project_dir)
    if not source_path or os.path.realpath(source_path) != os.path.realpath(authoritative):
        raise SystemExit('REFUSING: this run reads %s, which is not the scenarios file the project records (%s), '
                         'and names no authoritative source. Only a pared worker of the recorded file is supported.'
                         % (scenario_definitions_filename, authoritative))
    pared = pd.read_csv(resolve_scenarios_csv(code_dir, project_dir, scenario_definitions_filename), encoding='utf-8-sig', dtype=str)
    full = pd.read_csv(authoritative, encoding='utf-8-sig', dtype=str)
    if list(pared.columns) != list(full.columns):
        raise SystemExit('REFUSING: %s does not have the columns of %s' % (scenario_definitions_filename, authoritative))
    full_rows = {tuple(row) for row in full.fillna('').itertuples(index=False)}
    stray = [row for row in pared.fillna('').itertuples(index=False) if tuple(row) not in full_rows]
    if stray:
        raise SystemExit('REFUSING: %s holds %d row(s) that are not rows of %s' % (scenario_definitions_filename, len(stray), authoritative))


def guard_run_definitions(code_dir, project_dir, scenario_definitions_filename=None, source_path=None,
                          erosion_damage_alpha=0.08):
    """Refuse to reuse ES outputs or solutions computed from other definitions. Returns the record.

    The library reuses an existing level afeall CSV, and gtappy an existing solution, whatever
    definitions produced them, so a changed retained fraction or clean_source under the same label,
    or a changed scenario row, would otherwise resume onto stale results. The record,
    intermediate/ngfs_run_definitions.json, holds the fingerprint of the authoritative definitions:
      - recorded and equal: the run continues;
      - recorded and different: refused, naming what changed. Use a new project;
      - not recorded, and definition-dependent outputs already exist: refused, because the
        definitions they came from are unknown. Use a new project;
      - not recorded and nothing computed yet: recorded. The record is created atomically and never
        overwritten: concurrent first callers each compare against the one record that wins.
    The caller's own scenarios file must meet _check_caller_scenarios. Nothing is deleted.
    """
    import json
    import tempfile
    _check_caller_scenarios(code_dir, project_dir, scenario_definitions_filename, source_path)
    current = _definitions_fingerprint(code_dir, project_dir, erosion_damage_alpha)
    record_path = os.path.join(project_dir, 'intermediate', DEFINITIONS_RECORD)

    def compare(recorded):
        names = sorted(set(current) | set(recorded.get('definitions', {})))
        changed = [name for name in names if recorded.get('definitions', {}).get(name, {}).get('sha256')
                   != current.get(name, {}).get('sha256')]
        if changed:
            raise SystemExit('REFUSING: the %s changed since this project computed its ES outputs and solutions '
                             '(recorded in %s). They would be reused under the new definitions. Use a new project.'
                             % (' and '.join(changed), record_path))
        return recorded

    def read_record():
        with open(record_path) as handle:
            return json.load(handle)

    if os.path.isfile(record_path):
        return compare(read_record())
    existing = _existing_definition_dependent_outputs(project_dir)
    if existing:
        raise SystemExit('REFUSING: %s already holds %s but no record of the definitions they came from. Their '
                         'provenance is unknown: use a new project.' % (project_dir, ', '.join(existing)))
    record = dict(definitions=current)
    os.makedirs(os.path.dirname(record_path), exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=os.path.dirname(record_path), prefix='.ngfs_run_definitions.')
    try:
        with os.fdopen(handle, 'w') as out:
            json.dump(record, out, indent=2)
        try:
            os.link(temporary, record_path)              # atomic, and fails if the record exists
        except FileExistsError:
            return compare(read_record())  # another first caller recorded it
    finally:
        os.unlink(temporary)
    return record


# ---------------------------------------------------------------------------
#  A variant that keeps some of the production rows (run_ngfs_pnas_current_policies.py)
# ---------------------------------------------------------------------------

# The 2023 initial solve, the baseline, Current Policies, and noclimate (the land maps of its clean arm).
CURRENT_POLICIES_ROWS = ('baseline_ignore_dependencies_initial', 'baseline_ignore_dependencies', 'current_policies', 'noclimate')
# Tasks that need all ten scenarios: the paper's.
ALL_SCENARIO_TASKS = ('paper_gdp_tables', 'paper_si_data', 'paper_s3_6_data', 'paper_figures', 'paper_tables',
                      'paper_s6_tables', 'paper_s7_s8_tables')
RELEASE_PREFIX = 'gtappy/cge_releases/gtapv7-aez-rd/'


def keep_scenario_rows(p):
    """Keep only p.scenario_rows_kept in the tables the tasks read, after refusing anything that is not production.

    Called by run_project just before execute when a variant sets p.scenario_rows_kept, so every production check
    and all configuration have already run on the full rows. Refuses, before any task runs: a changed production
    choice, a switched-off prerequisite task, a kept row whose values differ from the production scenarios file, and
    missing licensed inputs (require_solver_inputs). The ES stress specifications stay configured: their shocks are
    exported, but their chains are not solved. Records what was kept in p.scenario_rows_record.
    """
    labels = tuple(p.scenario_rows_kept)
    choices = dict(base_year_lcov_source='release_database', paper_data_source='computed', erosion_damage_alpha=0.08,
                   clean_es_scenario='noclimate')
    changed = {k: getattr(p, k, None) for k, v in choices.items() if getattr(p, k, None) != v}
    if changed or 'noclimate' not in labels or 'baseline_ignore_dependencies' not in labels:
        raise SystemExit('REFUSING: production choices changed %s, or the kept rows %s lack the baseline or noclimate'
                         % (changed, list(labels)))
    running = require_tasks_running(p, ALL_SCENARIO_TASKS)
    with open(p.scenario_definitions_path, encoding='utf-8-sig', newline='') as handle:
        file_rows = {row['scenario_label']: row for row in csv.DictReader(handle)}
    if os.path.basename(p.scenario_definitions_path) != PRODUCTION_SCENARIOS or list(p.scenarios_df['scenario_label']) != list(file_rows):
        raise SystemExit('REFUSING: the scenarios in memory are not the production file %s' % p.scenario_definitions_path)
    kept = p.scenarios_df[p.scenarios_df['scenario_label'].isin(labels)]
    economic = p.economic_scenarios_df[p.economic_scenarios_df['scenario_label'].isin(labels)]
    if tuple(kept['scenario_label']) != labels or tuple(economic['scenario_label']) != labels:
        raise SystemExit('REFUSING: kept rows %s and economic rows %s, expected %s, in the production order'
                         % (list(kept['scenario_label']), list(economic['scenario_label']), list(labels)))
    for _, row in kept.iterrows():
        for column, text in file_rows[row['scenario_label']].items():
            if not _same_value(row.get(column), text):
                raise SystemExit('REFUSING: %s %s is %r in memory, %r in the file' % (row['scenario_label'], column, row.get(column), text))
    p.scenario_rows_record = dict(
        kept_rows=list(labels), running_tasks=running,
        dropped_rows=[s for s in p.scenarios_df['scenario_label'] if s not in labels],
        dropped_economic_rows=[s for s in p.economic_scenarios_df['scenario_label'] if s not in labels],
        stress_shocks_exported_not_solved=[spec['label'] for spec in p.es_provision_specs],
        inputs_checked=require_solver_inputs(p.base_data_dir))
    p.scenarios_df, p.economic_scenarios_df = kept.copy(), economic.copy()
    p.es_shock_scenarios = [s for s in p.es_shock_scenarios if s in labels]
    p.es_shock_required_scenarios = [s for s in p.es_shock_required_scenarios
                                     if s in labels or s in p.scenario_rows_record['stress_shocks_exported_not_solved']]
    return p.scenario_rows_record


def _same_value(value, text):
    if value is None or (isinstance(value, float) and value != value):
        value = ''
    value = ' '.join(str(v) for v in value) if isinstance(value, (list, tuple)) else str(value)
    if value.strip() == text.strip():
        return True
    try:
        return float(value) == float(text)
    except ValueError:
        return False


def require_tasks_running(p, skipped):
    """Refuse unless exactly the tree minus `skipped` runs and all five ES services are included. Returns the names.

    A prerequisite switched off (p.tasks_to_skip, p.task_selection, include_es) would leave a later task reading
    outputs this project never made, so it is refused here rather than found missing later.
    """
    absent = [s for s in SEAM_TABLES if s not in set(getattr(p, 'include_es', None) or [])]
    names, running = [], []
    def walk(task):
        names.append(task.name)
        if getattr(task, 'run', 1):
            running.append(task.name)
        for child in getattr(task, 'children', []) or []:
            walk(child)
    for child in p.task_tree.children:
        walk(child)
    off = [n for n in names if n not in skipped and n not in running]
    on = [n for n in running if n in skipped]
    if absent or off or on or len(names) != len(set(names)) or not set(skipped) <= set(names):
        raise SystemExit('REFUSING: services not included %s; prerequisite task(s) switched off %s; all-scenario task(s) '
                         'set to run %s' % (absent, off, on))
    return running


INPUT_MANIFEST_PATH = os.path.join(PACKAGE_DIR, 'cluster_setup', 'expected_inputs.csv')


def load_input_verifier():
    """cluster_setup/verify_data_requirements.py, the manifest's validator, loaded as a module."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('verify_data_requirements', os.path.join(PACKAGE_DIR, 'cluster_setup', 'verify_data_requirements.py'))
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    return verifier


# ------------------------------------------------------------------------------------ the current base data store

# Where hazelbean develop (588cd22, base_data_processing.URLS['public']) reads the base data store: openly over HTTPS,
# no credentials. The store's latest release changes over time, so it is only a candidate source: a file is taken from
# it only when its catalogue lists exactly the sha256 locked in cluster_setup/expected_inputs.csv.
BASE_DATA_STORE_URL = 'https://data.teemlabs.org'


def _store_request(url, stream=False):
    """GET url from the base data store; raises on a transport error or an HTTP error status."""
    import requests
    response = requests.get(url, stream=stream, timeout=(5, 120 if stream else 30))
    response.raise_for_status()
    return response


def _describe_store_error(error):
    """An error as its class and HTTP status only: never its text, which can carry a URL query or a header."""
    status = getattr(getattr(error, 'response', None), 'status_code', None)
    return type(error).__name__ + (', HTTP %s' % status if isinstance(status, int) else '')


def inspect_base_data_store(wanted, url=BASE_DATA_STORE_URL):
    """For each (relative_path, locked sha256) in wanted, what the store's latest release offers, without downloading data.

    Returns (release_id or None, {relative_path: (status, detail)}). status is 'exact' (detail: dict of the catalogued
    file's size, version and release) or a refusal: 'unreachable', 'not_catalogued' (the latest release does not list
    the path; this does not prove the file exists nowhere), 'not_public', 'not_single_file', or 'different_version'
    (the catalogue lists other bytes; not proof of a scientific difference, but the locked bytes are required).
    """
    try:
        release_id = _store_request(url + '/_release/latest.json').json()['release']
        datasets = _store_request('%s/_release/%s.json' % (url, release_id)).json()['datasets']
    except Exception as e:
        return None, {path: ('unreachable', 'the release list could not be read (%s)' % _describe_store_error(e)) for path, _ in wanted}
    result = {}
    for relative_path, expected in wanted:
        listed = datasets.get(relative_path)
        if listed is None:
            result[relative_path] = ('not_catalogued', 'release %s does not list this path' % release_id)
            continue
        if listed.get('tier', 'public') != 'public':
            result[relative_path] = ('not_public', 'listed on the %s tier' % listed.get('tier'))
            continue
        try:
            entry = _store_request('%s/_catalogue/%s/%s.json' % (url, relative_path, listed['release'])).json()
            files = entry['files']
        except Exception as e:
            result[relative_path] = ('unreachable', 'its catalogue entry could not be read (%s)' % _describe_store_error(e))
            continue
        if len(files) != 1 or files[0].get('ref_path') != relative_path or relative_path.endswith('.vrt'):
            result[relative_path] = ('not_single_file', 'catalogued as %d files' % len(files))
        elif files[0].get('sha256') != expected:
            result[relative_path] = ('different_version', 'release %s catalogues sha256 %s (version %s of release %s)'
                                     % (release_id, files[0].get('sha256'), entry.get('version'), entry.get('release')))
        else:
            result[relative_path] = ('exact', dict(size=int(files[0]['size']), version=entry.get('version'), release=entry.get('release')))
    return release_id, result


class _StoreTransferMismatch(RuntimeError):
    """Our own size or sha256 check failed; its message holds only counts and hashes, so it is passed on as it is."""


def fetch_from_base_data_store(relative_path, expected, size, destination_dir, url=BASE_DATA_STORE_URL):
    """Download one catalogued file into destination_dir/relative_path, kept only when its size and sha256 are the locked ones.

    The bytes go to a unique temporary file beside the destination and are moved into place only after both checks, so
    a failed or concurrent download never leaves a file that looks whole. Returns the path, or raises RuntimeError
    naming the failure without the underlying error's text.
    """
    target = os.path.join(destination_dir, *relative_path.split('/'))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    handle, partial = tempfile.mkstemp(dir=os.path.dirname(target), prefix=os.path.basename(target) + '.partial-')
    try:
        digest, received = hashlib.sha256(), 0
        with os.fdopen(handle, 'wb') as out:
            response = _store_request('%s/%s' % (url, relative_path), stream=True)
            try:
                for chunk in response.iter_content(chunk_size=8 * 1024 * 1024):
                    out.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
            finally:
                response.close()
        if received != size or digest.hexdigest() != expected:
            raise _StoreTransferMismatch('received %d of %d bytes with sha256 %s, not the locked %s'
                                         % (received, size, digest.hexdigest(), expected))
        os.replace(partial, target)
        return target
    except _StoreTransferMismatch:
        raise
    except Exception as e:
        raise RuntimeError('the transfer failed (%s)' % _describe_store_error(e)) from None
    finally:
        try:
            os.remove(partial)
        except FileNotFoundError:
            pass


def prepare_base_data_inputs(p):
    """Before anything reads base_data, check every base_data row of the locked input manifest by exact case and sha256.

    A missing input is taken from the current base data store when its catalogue lists the locked sha256, otherwise
    through the pinned p.get_path route, and is kept only on a sha256 match. Inputs the store cannot provide exactly
    are tried first, so a run that cannot be completed stops before any large store download. The licensed GTAP
    release and the MAgPIE land-use NetCDFs are never requested: they are staged by hand. Changed bytes stop the run
    and are never overwritten. The manifest lists the inputs identified so far, not necessarily every file a run reads.
    """
    lock_row = read_lock()[1].get('expected_inputs.csv')
    if lock_row is None or lock_row['stack_path'] != 'cluster_setup/expected_inputs.csv':
        raise SystemExit('REFUSING: ngfs_pnas_lock.csv does not lock cluster_setup/expected_inputs.csv.')
    verify_definition_copies({'expected_inputs.csv': lock_row})
    verifier = load_input_verifier()
    rows = [r for r in verifier.read_expected_manifest(INPUT_MANIFEST_PATH) if r['root'].strip() == 'base_data']
    unhashed = [r['relative_path'] for r in rows if not r['sha256'].strip()]
    if not rows or unhashed:
        raise SystemExit('REFUSING: %s lists no base_data inputs, or some without a sha256: %s' % (INPUT_MANIFEST_PATH, unhashed))
    listings, changed, manual, missing = {}, [], [], []
    for row in rows:
        relative_path, expected = row['relative_path'], row['sha256'].strip()
        target = os.path.join(p.base_data_dir, *relative_path.split('/'))
        found = verifier.resolve_exact_case(p.base_data_dir, relative_path, listings)
        if found or os.path.exists(target):   # a name differing only in case exists only on a case-insensitive disk
            if not found or verifier.file_hashes(found)[1] != expected:
                changed.append(relative_path)
        elif relative_path.startswith(RELEASE_PREFIX) or (relative_path.startswith('iams/cell.land_') and relative_path.endswith('.nc')):
            manual.append('%s (sha256 %s)' % (relative_path, expected))
        else:
            missing.append((relative_path, expected, target))
    if changed:
        raise SystemExit('REFUSING: these inputs under %s differ from their sha256 or letter case in %s and were not overwritten: %s'
                         % (p.base_data_dir, INPUT_MANIFEST_PATH, changed))
    if manual:
        raise SystemExit('REFUSING: stage these licensed or provider-delivered inputs under %s by hand (docs/setup.md); they are '
                         'never downloaded:\n  %s' % (p.base_data_dir, '\n  '.join(manual)))
    staging_dir = os.path.join(p.base_data_dir, '_incoming_ngfs_pnas')
    if not missing:
        return p

    def keep(received, target):
        if received != target:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.replace(received, target)

    # 1. Configured shared roots, read locally for every missing input: no network, and one absent file never stops
    # another from being cached. A shared copy is read only; other bytes there are reported and left alone.
    notes, still_missing = {}, []
    for relative_path, expected, target in missing:
        copied = copy_from_shared_roots(relative_path, expected, getattr(p, 'shared_data_dirs', None) or [], staging_dir, verifier)
        if copied[0]:
            keep(copied[0], target)
        else:
            notes[relative_path] = copied[1]
            still_missing.append((relative_path, expected, target))
    if not still_missing:
        return p
    missing = still_missing

    # 2. What the current store offers, catalogue only.
    release_id, offers = inspect_base_data_store([(path, expected) for path, expected, _ in missing])
    print ('Base data store %s, release %s: %s' % (BASE_DATA_STORE_URL, release_id or 'unread', ', '.join(
        '%d %s' % (n, s) for s, n in sorted(_count([offers[path][0] for path, _, _ in missing]).items()))))

    # 3. The pinned get_path route (legacy bucket) is probed at most until it fails once in this run: one failure
    # stands for the rest, since each call costs a network check and a bucket request.
    pinned = {'open': True}

    def try_pinned(relative_path, expected):
        if not pinned['open']:
            return None, 'not tried after an earlier failure in this run'
        try:
            p.get_path(relative_path, possible_dirs=[p.base_data_dir], download_destination_dir=staging_dir)
        except NameError:
            pass
        received = (verifier.resolve_exact_case(staging_dir, relative_path, {})
                    or verifier.resolve_exact_case(p.base_data_dir, relative_path, {}))
        actual = received and verifier.file_hashes(received)[1]
        if actual == expected:
            return received, None
        pinned['open'] = False
        if received:
            os.replace(received, received + '.rejected_' + actual[:12])
            return None, 'gave sha256 %s, set aside unused' % actual
        return None, 'found nothing'

    failures = []   # (relative_path, expected, target, reason)
    exact = [m for m in missing if offers[m[0]][0] == 'exact']
    for relative_path, expected, target in [m for m in missing if offers[m[0]][0] != 'exact']:
        status, detail = offers[relative_path]
        received, pinned_note = try_pinned(relative_path, expected)
        if received:
            keep(received, target)
        else:
            failures.append((relative_path, expected, target, 'store %s (%s); pinned route %s' % (status, detail, pinned_note)))
    # 4. Store downloads only when everything else is in hand, so a run that cannot complete stops before them.
    started = 0
    if not failures:
        for relative_path, expected, target in exact:
            started += 1
            try:
                keep(fetch_from_base_data_store(relative_path, expected, offers[relative_path][1]['size'], staging_dir), target)
                continue
            except RuntimeError as e:
                store_note = 'listed with the locked sha256, but %s' % e
            received, pinned_note = try_pinned(relative_path, expected)
            if received:
                keep(received, target)
                continue
            failures.append((relative_path, expected, target, 'store %s; pinned route %s' % (store_note, pinned_note)))
            break
    if failures:
        raise SystemExit(_summarize_input_failures(p, failures, notes, len(exact) - started, offers))
    return p


def copy_from_shared_roots(relative_path, expected, shared_roots, staging_dir, verifier):
    """Copy relative_path from the first configured shared root holding it with the locked sha256, into staging_dir.

    Returns (path in staging_dir, None), or (None, note) when no root holds the locked bytes. The shared copy is only read.
    """
    seen = []
    for root in shared_roots:
        if not os.path.isdir(root):
            continue
        found = verifier.resolve_exact_case(root, relative_path, {})
        if not found:
            continue
        actual = verifier.file_hashes(found)[1]
        if actual != expected:
            seen.append('sha256 %s' % actual[:12])
            continue
        target = os.path.join(staging_dir, *relative_path.split('/'))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        handle, partial = tempfile.mkstemp(dir=os.path.dirname(target), prefix=os.path.basename(target) + '.partial-')
        try:
            with os.fdopen(handle, 'wb') as out, open(found, 'rb') as source:
                shutil.copyfileobj(source, out, 8 * 1024 * 1024)
            if verifier.file_hashes(partial)[1] != expected:   # the copy itself is checked, not only the source
                seen.append('copy did not match')
                continue
            os.replace(partial, target)
            return target, None
        finally:
            try:
                os.remove(partial)
            except FileNotFoundError:
                pass
    return None, ('shared roots hold other bytes (%s)' % ', '.join(seen)) if seen else None


def _summarize_input_failures(p, failures, notes, not_started, offers, examples=10):
    """A refusal message bounded in length: counts by cause, then the first few inputs in full."""
    lines = []
    for relative_path, expected, target, reason in failures[:examples]:
        shared = notes.get(relative_path)
        lines.append('base_data/%s with sha256 %s: %s%s. Place it at %s.'
                     % (relative_path, expected, reason, '; ' + shared if shared else '', target))
    counts = _count([offers[f[0]][0] for f in failures])
    return ('REFUSING: could not obtain %d input(s) (by current store status: %s). Searched %s and shared data roots %s '
            'first; nothing was overwritten; %d store download(s) not started. %s:\n  %s'
            % (len(failures), ', '.join('%d %s' % (n, s) for s, n in sorted(counts.items())), p.base_data_dir,
               getattr(p, 'shared_data_dirs', None) or 'none', not_started,
               'First %d' % examples if len(failures) > examples else 'All', '\n  '.join(lines)))


def _count(values):
    counts = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def require_solver_inputs(base_data_dir):
    """Refuse unless the licensed GTAP-AEZ release files listed in cluster_setup/expected_inputs.csv are present with
    their sha256 and, inside a Slurm job, the Wine container and GEMPACK licence file the in-job solve uses exist.

    The container and licence paths are gtappy_utils._run_sc_in_job's; for them only existence is checked (the
    licence is never opened). Outside a Slurm job the solve backend checks its own. Returns what was checked.
    """
    verifier = load_input_verifier()
    rows = [r for r in verifier.read_expected_manifest(INPUT_MANIFEST_PATH)
            if r['root'].strip() == 'base_data' and r['relative_path'].startswith(RELEASE_PREFIX)]
    listings, bad = {}, []
    for row in rows:
        path = verifier.resolve_exact_case(base_data_dir, row['relative_path'], listings)
        if path is None or (row['sha256'].strip() and verifier.file_hashes(path)[1] != row['sha256'].strip()):
            bad.append(row['relative_path'])
    if bad or not rows:
        raise SystemExit('REFUSING: the licensed GTAP-AEZ release under %s is missing or differs from the tested files: %s. '
                         'Obtain it under your GTAP licence and check it with cluster_setup/verify_data_requirements.py '
                         '(docs/setup.md, sections 2 and 3).' % (base_data_dir, bad))
    checked = dict(release_files=[r['relative_path'] for r in rows])
    if os.environ.get('SLURM_JOB_ID'):
        from gtappy import gtappy_utils
        scratch = (gtappy_utils._modality_conn('science_cluster').get('disk_prefix') or '').rstrip('/')
        found = dict(wine_container=os.environ.get('GTAP_SC_WINE_SIF', '%s/wine.sif' % scratch),
                     gempack_licence_file=os.path.join(scratch, 'wineprefix', 'drive_c', 'GP', 'licen.gem'))
        absent = sorted(k for k, v in found.items() if not scratch or not os.path.isfile(v))
        if absent:
            raise SystemExit('REFUSING: the in-job GTAP solve needs %s (sc_scratch %r). Fill sc_scratch and provision the '
                             'Wine prefix with your own GEMPACK licence (docs/setup.md step 1).' % (absent, scratch))
        checked.update(found)
    return checked


# ---------------------------------------------------------------------------
#  Task selection (deferred run_ngfs_pnas import)
# ---------------------------------------------------------------------------

# Deferred imports: set as module-level names on first use so tests can monkeypatch them.
run_project = build_task_tree = create_project = None


def _ensure_run_imports():
    global run_project, build_task_tree, create_project
    if run_project is not None or build_task_tree is not None or create_project is not None:
        return
    from run_ngfs_pnas import run_project as _rp, build_task_tree as _bt, create_project as _cp
    run_project, build_task_tree, create_project = _rp, _bt, _cp


# On although complete: their bodies publish paths a service reads; their guards make them free.
# NOT the stitching: its per-map guard is not safe against a second writer, and the seams find the
# maps through the task's published directory, which needs no body to run.
KEEP_ON = ('project_aoi', 'fine_processed_inputs', 'coarse_change', 'gtap_econ_run_luc_vector', 'es_shocks')


SEAM_TABLES = ('pollination', 'erosion', 'timber_provision', 'terrestrial_carbon', 'fisheries')


def tasks_for_only(p, names):
    """Everything off except the named tasks and the parents that publish what they read."""
    off, on = [], []
    keep = KEEP_ON + tuple(names)
    def walk(task):
        name = getattr(task, 'name', None) or task.function.__name__
        (on if name in keep else off).append(name)
        for c in getattr(task, 'children', []) or []:
            walk(c)
    for c in getattr(p.task_tree, 'children', []) or []:
        walk(c)
    missing = [n for n in names if n not in on]
    if missing:
        raise SystemExit('not in the built tree: %s' % missing)
    return off, on


def tasks_to_switch_off(p, service):
    off, on = [], []
    def walk(task, keep):
        name = getattr(task, 'name', None) or task.function.__name__
        mine = getattr(task, 'es_service', None) == service
        keep_here = keep or name in KEEP_ON or mine
        (on if keep_here else off).append(name)
        for c in getattr(task, 'children', []) or []:
            walk(c, keep_here and name != 'es_shocks')
    for c in getattr(p.task_tree, 'children', []) or []:
        walk(c, False)
    return off, on


def service_selection(service):
    """The task_selection of a one-service run: the full tree with everything but that seam switched off."""
    def select(p):
        off, on = tasks_to_switch_off(p, service)
        if not [name for name in on if name not in KEEP_ON]:
            raise SystemExit('no task in the tree is labelled ' + service)
        return off
    return select


def only_selection(names):
    """The task_selection of a run of the named tasks (and the parents that publish what they read)."""
    def select(p):
        return tasks_for_only(p, tuple(names))[0]
    return select


def require_service_inputs(p, service):
    """A spatial service reads the stitched maps: refuse before anything runs if any is missing."""
    if service == 'fisheries':
        return
    code_dir = os.path.dirname(os.path.abspath(__file__))
    expected, missing = validate_stitched_maps(p.project_dir, resolve_scenarios_csv(code_dir, p.project_dir))
    if missing:
        raise SystemExit(
            'stitched maps incomplete in the project: %d of %d missing in %s\n  first missing: %s'
            % (len(missing), len(expected),
               os.path.join(p.project_dir, 'intermediate', 'stitched_lulc_simplified_scenarios'), missing[0]))


def require_export_inputs(p):
    es_dir = os.path.join(p.project_dir, 'intermediate', 'es_shocks')
    missing = [service for service in SEAM_TABLES
               if not os.path.isfile(os.path.join(es_dir, service + '_interpolated.csv'))]
    if missing:
        raise SystemExit('REFUSING export: missing seam tables: ' + ', '.join(missing))


# ---------------------------------------------------------------------------
#  Biophysical results: gtap_invest's bio_results collector, alone, with completeness checks
# ---------------------------------------------------------------------------

BIO_RESULTS_DIR_ENV = 'NGFS_BIO_RESULTS_DIR'
BASELINE_TYPES = ('baseline', 'baseline_ignore_dependencies')     # the assembler skips these rows


def bio_results_destination(project_dir):
    """Where the collection goes: NGFS_BIO_RESULTS_DIR when set, else intermediate/bio_results."""
    chosen = os.environ.get(BIO_RESULTS_DIR_ENV)
    if chosen:
        return os.path.abspath(chosen)
    return os.path.join(project_dir, 'intermediate', 'bio_results')


def expected_bio_results(code_dir, project_dir):
    """What bio_results must collect for this project's configuration, and what is missing.

    Everything is derived from the configured rows, never from the files on disk:
    - the runtime definitions, in the project's input/: parameters, the scenarios file its run_scope
      selects, and the ES stress specifications. Each is required BEFORE the configuration helpers
      run, because those fall back to input_template/ and would check another configuration;
    - one exported table per service any physical row lists in include_es, in es_shock_export/;
    - for 'just_cc' and every ES pass gtap_invest configures (configured_es_passes), every non-baseline
      row of pass_scenario_rows and every year it lists: the assembler's bare-label
      combined_afeall_<label>_<year>.csv and .har, as combined_afeall_cc_es writes them.

    Returns:
        tuple: `(expected, problems)`. expected holds 'scenarios_path', 'es_shock_dir', 'services',
        'pass_dirs' {pass: dir}, 'copies' [(source path, path relative to the destination)].
    """
    import hazelbean as hb
    import pandas as pd
    from gtap_invest import gtap_invest_tasks
    from types import SimpleNamespace

    problems = []
    input_dir = os.path.join(project_dir, 'input')
    parameters_path = os.path.join(input_dir, PARAMETERS_FILENAME)
    if not os.path.isfile(parameters_path) or os.path.getsize(parameters_path) == 0:
        problems.append('missing runtime definitions: %s' % parameters_path)
        return None, problems
    scenarios_path = os.path.join(input_dir, configured_scenarios_filename(code_dir, project_dir))
    specs_path = os.path.join(input_dir, ES_STRESS_SPECS_FILENAME)
    for path in (scenarios_path, specs_path):
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            problems.append('missing runtime definitions: %s' % path)
    if problems:
        return None, problems

    physical = pd.read_csv(scenarios_path, encoding='utf-8-sig')
    rows = SimpleNamespace(scenarios_df=physical, economic_scenarios_df=configured_economic_rows(code_dir, project_dir))
    intermediate = os.path.join(project_dir, 'intermediate')
    es_shock_dir = os.path.join(intermediate, 'es_shock_export')
    copies = [(scenarios_path, os.path.basename(scenarios_path))]

    services = []
    for value in physical['include_es'].dropna():
        for service in hb.parse_attribute_value(rows, 'include_es', value) or []:
            if service not in services:
                services.append(service)
    unknown = [service for service in services if service not in SEAM_TABLES]
    if unknown:
        problems.append('include_es names services with no seam table: %s' % unknown)
    if not services:
        problems.append('no physical row lists a service in include_es')
    for service in services:
        name = service + '_interpolated.csv'
        copies.append((os.path.join(es_shock_dir, name), 'es_shock/' + name))

    pass_dirs = {}
    for solve_pass in ('just_cc',) + tuple(gtap_invest_tasks.configured_es_passes(rows)):
        pass_dir = os.path.join(intermediate, 'combined_afeall_' + solve_pass)
        pass_dirs[solve_pass] = pass_dir
        before = len(copies)
        for _, row in gtap_invest_tasks.pass_scenario_rows(rows, solve_pass).iterrows():
            if str(row['scenario_type']).strip() in BASELINE_TYPES:
                continue
            label = str(row['counterfactual_label']).strip()
            years = hb.parse_attribute_value(rows, 'years', row['years'])
            for year in (years if isinstance(years, list) else [years]):
                for suffix in ('csv', 'har'):
                    name = 'combined_afeall_%s_%d.%s' % (label, int(year), suffix)
                    copies.append((os.path.join(pass_dir, 'combined_afeall', name), 'afeall/%s/%s' % (solve_pass, name)))
        if len(copies) == before:
            problems.append('pass %s is configured but no row gives it an assembled file to collect' % solve_pass)

    # Absent and zero-byte are both refused. A header-only CSV (a zero shock) or a HAR of zeros has bytes.
    problems += ['missing input: %s' % source for source, _ in copies if not os.path.isfile(source)]
    problems += ['empty input (0 bytes): %s' % source for source, _ in copies
                 if os.path.isfile(source) and os.path.getsize(source) == 0]
    return {'scenarios_path': scenarios_path, 'es_shock_dir': es_shock_dir, 'services': services,
            'pass_dirs': pass_dirs, 'copies': copies}, problems


def refuse_bio_results_destination(destination, project_dir, expected, base_data_dir):
    """A problem if the destination exists, or lies inside base_data, the inputs or a directory it reads from.

    Compared by realpath, so a path reached through a symbolic link to one of them is refused too."""
    if os.path.lexists(destination):
        return 'destination exists: %s. Choose a new path with %s' % (destination, BIO_RESULTS_DIR_ENV)
    real = os.path.realpath(destination)
    protected = ([base_data_dir, os.path.join(project_dir, 'input'), expected['es_shock_dir']]
                 + list(expected['pass_dirs'].values()))
    for directory in protected:
        directory = os.path.realpath(directory)
        if real == directory or real.startswith(directory + os.sep):
            return 'destination %s is inside %s, which bio_results reads' % (destination, directory)
    if real == os.path.realpath(project_dir):
        return 'destination is the project root'
    return None


def check_bio_results(destination, expected):
    """Problems with a finished collection: a missing manifest row, a copy that differs from its source,
    or a long table whose rows are not the per-service rows."""
    import filecmp
    import pandas as pd
    manifest_path = os.path.join(destination, 'bio_results_manifest.csv')
    if not os.path.isfile(manifest_path):
        return ['no manifest at %s' % manifest_path]
    listed = set(pd.read_csv(manifest_path, encoding='utf-8-sig')['relative_path'])
    problems = []
    for source, relative in expected['copies']:
        copy = os.path.join(destination, relative)
        if relative not in listed:
            problems.append('not in the manifest: %s' % relative)
        elif not os.path.isfile(copy) or not filecmp.cmp(source, copy, shallow=False):
            problems.append('copy differs from its source: %s' % relative)
    long_path = os.path.join(destination, 'es_shocks_long.csv')
    if 'es_shocks_long.csv' not in listed or not os.path.isfile(long_path):
        problems.append('no es_shocks_long.csv')
    else:
        tables = [source for source, relative in expected['copies'] if relative.startswith('es_shock/')]
        n_rows = sum(len(pd.read_csv(source, encoding='utf-8-sig')) for source in tables)
        if len(pd.read_csv(long_path, encoding='utf-8-sig')) != n_rows:
            problems.append('es_shocks_long.csv does not hold the %d per-service rows' % n_rows)
    return problems


def build_bio_results_tree(p):
    """Only gtap_invest's bio_results, in p.bio_results_destination, after the shared paths it reads."""
    from gtap_invest import gtap_invest_initialize_project, gtap_invest_tasks
    gtap_invest_initialize_project.publish_shared_paths(p)
    p.bio_results_task = p.add_task(gtap_invest_tasks.bio_results, task_dir=p.bio_results_destination)
    p.bio_results_task.task_dir_override = True      # ProjectFlow keeps an explicit task_dir only with this


def configure_bio_results(p):
    """Refuse an incomplete project or an unsafe destination, then set only the collector's paths on p.

    Returns the expected collection (expected_bio_results), which require_bio_results_complete checks
    afterwards. Not a solver archive: annual inputs, CMFs and the per-pass fisheries, pollination and
    timber aoall HARs are not collected.
    """
    code_dir = os.path.dirname(os.path.abspath(__file__))
    expected, problems = expected_bio_results(code_dir, p.project_dir)
    destination = bio_results_destination(p.project_dir)
    if expected is not None:
        refusal = refuse_bio_results_destination(destination, p.project_dir, expected, p.base_data_dir)
        if refusal:
            problems.insert(0, refusal)
    if problems:
        raise SystemExit('REFUSING bio_results: %d problem(s)\n  %s' % (len(problems), '\n  '.join(problems[:20])))
    p.bio_results_destination = destination
    p.scenario_definitions_path = expected['scenarios_path']
    p.es_shock_dir = expected['es_shock_dir']
    for solve_pass, pass_dir in expected['pass_dirs'].items():
        setattr(p, 'combined_afeall_%s_dir' % solve_pass, pass_dir)
    return expected


def require_bio_results_complete(destination, expected):
    """After the collection: every expected copy is present and equal, or the run fails."""
    problems = check_bio_results(destination, expected)
    if problems:
        raise SystemExit('bio_results INCOMPLETE in %s: %d problem(s)\n  %s'
                         % (destination, len(problems), '\n  '.join(problems[:20])))
    print('bio_results complete: %d expected copies in %s' % (len(expected['copies']), destination))
    return destination
