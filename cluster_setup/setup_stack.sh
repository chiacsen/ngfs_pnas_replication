#!/bin/bash
# Stage the FIVE pinned shared libraries, micromamba environment, compiled Cython extensions,
# and project configuration for ngfs_pnas_replication without an old ngfs_pnas checkout.
#
# Derived from ngfs_pnas cluster_setup/setup_msi.sh at commit
# 727af0a3ef12e5431fedd32226bc7cdeb24c50f8 (MIT licence, copyright (c) 2026 Justin Johnson).
#
# Usage:
#   NGFS_STACK_ROOT=<stack> BASE_DATA=<base_data> ACCOUNT=<your_account> bash cluster_setup/setup_stack.sh
#   bash cluster_setup/setup_stack.sh --check-lock-only
#
# This script NEVER submits Slurm jobs, never launches model runs, and never clones ngfs_pnas.
# Project definitions and the run files (run_ngfs_pnas.py and its two variants) live in this
# package. The launchers read their machine settings from the project's input/ parameter files, which step 4
# fills, so running them needs no environment variable.
#
# Settings (all from the environment, printed before acting):
#   NGFS_STACK_ROOT (or V)  staged five-library tree                      [$SCRATCH/code_tree]
#   SCRATCH                 scratch root holding wineprefix/ and wine.sif [/scratch.global/$USER]
#   PROJECT                 not a setting: the project directory is the one the launcher uses
#                           (ngfs_pnas_helpers.project_dir_for); a PROJECT that differs is refused
#   BASE_DATA               shared input tree                             [$SCRATCH/base_data]
#   ACCOUNT                 your own Slurm account for project config     [required, no default]
#   PARTITION               Slurm partition for project config            [agsmall]
#   NGFS_SSH_HOST           login host for project config                 [agate]
#   ENV_NAME                micromamba environment name                   [ngfs]
#   MAMBA_ROOT_PREFIX       micromamba root                               [$STACK_ROOT/mamba]
#   GTAP_SC_WINE_SIF        path to tested Wine container                 [$SCRATCH/wine.sif]
#   SC_MAX_CONCURRENT_CHAINS  nonnegative integer (0 = no cap)            [1]
#   NGFS_BOOTSTRAP_PYTHON   Python 3.6+ used before the env exists        [python3]
#   SKIP_RUNTIME_CHECKS     set to 1 to skip Wine/GEMPACK file checks     [0]

set -euo pipefail

CHECK_LOCK_ONLY=0
for a in "$@"; do
  case "$a" in
    --check-lock-only) CHECK_LOCK_ONLY=1 ;;
    -h|--help) sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

TOOLS=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PACKAGE_ROOT=$(cd "$TOOLS/.." && pwd)
LOCK="$TOOLS/REPOSITORIES.lock"

step() { printf '\n=== %s\n' "$1"; }
die()  { printf '\nSTOPPED: %s\n' "$1" >&2; exit 1; }

[ -f "$PACKAGE_ROOT/run_ngfs_pnas.py" ] && [ -f "$PACKAGE_ROOT/input_template/ngfs_pnas_parameters.csv" ] \
  || die "cluster_setup/ must sit inside an ngfs_pnas_replication package (missing run_ngfs_pnas.py or input_template/ngfs_pnas_parameters.csv)"

BOOTSTRAP_PYTHON=${NGFS_BOOTSTRAP_PYTHON:-python3}
command -v "$BOOTSTRAP_PYTHON" >/dev/null 2>&1 \
  || die "no bootstrap Python: '$BOOTSTRAP_PYTHON' is not on PATH. Set NGFS_BOOTSTRAP_PYTHON to Python 3.6 or newer."
"$BOOTSTRAP_PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 6) else 1)' \
  || die "the bootstrap Python $(command -v "$BOOTSTRAP_PYTHON") is $("$BOOTSTRAP_PYTHON" -V 2>&1); setup needs 3.6 or newer."
HELPER_PYTHON="$BOOTSTRAP_PYTHON"

# The project directory is the one run_ngfs_pnas.py itself uses, so setup and run cannot disagree.
DERIVED_PROJECT=$("$BOOTSTRAP_PYTHON" -c 'import sys; sys.path.insert(0, sys.argv[1]); import ngfs_pnas_helpers as h; print(h.project_dir_for(h.PROJECT_NAME))' "$PACKAGE_ROOT") \
  || die "could not work out the project directory from ngfs_pnas_helpers.py"
if [ -n "${PROJECT:-}" ] && [ "$PROJECT" != "$DERIVED_PROJECT" ]; then
  die "PROJECT is $PROJECT, but run_ngfs_pnas.py uses $DERIVED_PROJECT (beside this package). Unset PROJECT."
fi
PROJECT=$DERIVED_PROJECT

[ -f "$LOCK" ] || die "missing $LOCK beside setup_stack.sh"

# Validate REPOSITORIES.lock: exactly the five pinned shared libraries, each with a full 40-char commit, and each
# row naming the same repository, branch and commit as ngfs_pnas_lock.csv, which the run itself checks at startup.
"$HELPER_PYTHON" - "$LOCK" "$PACKAGE_ROOT/ngfs_pnas_lock.csv" <<'LOCKCHECK' || die "$LOCK is malformed or disagrees with ngfs_pnas_lock.csv (above). Nothing was changed."
import csv, re, sys
expected = {
    'hazelbean_dev',
    'seals_dev',
    'gtappy_dev',
    'global_invest_dev',
    'gtap_invest_dev',
}
seen = []
problems = []
for line in open(sys.argv[1], encoding='utf-8'):
    fields = line.split()
    if not fields or fields[0].startswith('#'):
        continue
    if len(fields) != 5:
        problems.append('%s: expected 5 fields, got %d' % (fields[0], len(fields)))
        continue
    name, repo, branch, commit, vis = fields
    seen.append(name)
    if name == 'ngfs_pnas':
        problems.append('ngfs_pnas row is forbidden in self-contained REPOSITORIES.lock')
    if not re.fullmatch('[0-9a-f]{40}', commit):
        problems.append('%s: %s is not a full 40-character commit' % (name, commit))
    if vis not in ('public', 'private'):
        problems.append('%s: visibility must be public or private, got %s' % (name, vis))
if len(seen) != len(set(seen)):
    problems.append('duplicate repository rows in REPOSITORIES.lock')
if set(seen) != expected:
    problems.append('expected repositories %s, got %s' % (sorted(expected), sorted(seen)))
rows = {}
for line in open(sys.argv[1], encoding='utf-8'):
    fields = line.split()
    if len(fields) == 5 and not fields[0].startswith('#'):
        rows[fields[0]] = fields
with open(sys.argv[2], encoding='utf-8', newline='') as handle:
    locked = [row for row in csv.DictReader(handle) if row['kind'] == 'repository']
locked_names = [row['name'] for row in locked]
if len(locked_names) != len(set(locked_names)) or set(locked_names) != expected:
    problems.append('ngfs_pnas_lock.csv must have one repository row for each of %s, got %s'
                    % (sorted(expected), sorted(locked_names)))
for row in locked:
    mine = rows.get(row['name'])
    if mine is None:
        continue
    for label, here, there in (('repository', mine[1], row['source']), ('branch', mine[2], row['branch']),
                               ('commit', mine[3], row['commit'])):
        if here != there:
            problems.append('%s: %s is %s here but %s in ngfs_pnas_lock.csv' % (row['name'], label, here, there))
if problems:
    sys.exit('; '.join(problems))
LOCKCHECK

if [ "$CHECK_LOCK_ONLY" = 1 ]; then
  echo "OK: $LOCK pins the five shared libraries with 40-character commits, matching ngfs_pnas_lock.csv"
  exit 0
fi

# environment.lock.txt carries linux-64 build strings. Refuse non-Linux/x86_64 hosts before
# downloading micromamba, cloning, or mutating any directory.
OS_NAME=$(uname -s)
ARCH_NAME=$(uname -m)
if [ "$OS_NAME" != "Linux" ] || [ "$ARCH_NAME" != "x86_64" ]; then
  die "setup_stack.sh requires Linux x86_64 (environment.lock.txt pins linux-64 builds); detected $OS_NAME $ARCH_NAME. Nothing was changed. Use --check-lock-only for portable lock checks."
fi

devstack_path() {
  case "$1" in
    hazelbean_dev)     echo hazelbean/hazelbean_dev ;;
    seals_dev)         echo seals/seals_dev ;;
    gtappy_dev)        echo gtappy/gtappy_dev ;;
    global_invest_dev) echo global_invest/global_invest_dev ;;
    gtap_invest_dev)   echo gtap_invest/gtap_invest_dev ;;
    *) die "no stack path for lock entry '$1'" ;;
  esac
}

SCRATCH=${SCRATCH:-/scratch.global/$USER}
STACK_ROOT=${NGFS_STACK_ROOT:-${V:-$SCRATCH/code_tree}}
BASE_DATA=${BASE_DATA:-$SCRATCH/base_data}
ACCOUNT=${ACCOUNT:-}
PARTITION=${PARTITION:-agsmall}
SSH_HOST=${NGFS_SSH_HOST:-agate}
ENV_NAME=${ENV_NAME:-ngfs}
export MAMBA_ROOT_PREFIX=${MAMBA_ROOT_PREFIX:-$STACK_ROOT/mamba}
ENV_DIR="$MAMBA_ROOT_PREFIX/envs/$ENV_NAME"
WINE_IMAGE=${GTAP_SC_WINE_SIF:-$SCRATCH/wine.sif}
SKIP_RUNTIME_CHECKS=${SKIP_RUNTIME_CHECKS:-0}

[ -n "$ACCOUNT" ] || die "ACCOUNT is required: set it to your own Slurm account (there is no default)"
[[ "$ACCOUNT" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "ACCOUNT must be a Slurm account name, got '$ACCOUNT'"

[[ "$ENV_NAME" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || die "ENV_NAME must be letters, digits, . _ -, got '$ENV_NAME'"
[[ "$SSH_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9._@-]*$ ]] || die "NGFS_SSH_HOST must be a host name, got '$SSH_HOST'"
if [ -n "${SC_MAX_CONCURRENT_CHAINS+x}" ] && ! [[ "$SC_MAX_CONCURRENT_CHAINS" =~ ^(0|[1-9][0-9]*)$ ]]; then
  die "SC_MAX_CONCURRENT_CHAINS must be a nonnegative integer, got '$SC_MAX_CONCURRENT_CHAINS'"
fi

step "Settings"
cat <<EOF
  package    : $PACKAGE_ROOT
  stack root : $STACK_ROOT
  project    : $PROJECT
  base_data  : $BASE_DATA
  scratch    : $SCRATCH
  env        : $ENV_DIR
  slurm      : account $ACCOUNT, partition $PARTITION
  ssh host   : $SSH_HOST
EOF

# Check external prerequisites before cloning or building.
[ -d "$BASE_DATA" ] || die "BASE_DATA is not a directory: $BASE_DATA"
if [ "$SKIP_RUNTIME_CHECKS" != 1 ]; then
  EXE="$BASE_DATA/gtappy/cge_releases/gtapv7-aez-rd/mod/gtapv7-aez-rd.exe"
  [ -r "$EXE" ] && [ -s "$EXE" ] || die "missing or empty GEMPACK executable: $EXE"
  [ -r "$WINE_IMAGE" ] && [ -s "$WINE_IMAGE" ] || die "missing Wine container: $WINE_IMAGE (set GTAP_SC_WINE_SIF)"
  # Only the tested image: the same SHA-256 that provision_wine_prefix.py builds the prefix with.
  "$HELPER_PYTHON" - "$TOOLS" "$WINE_IMAGE" <<'SIFCHECK' || die "$WINE_IMAGE is not the tested Wine container (above). Nothing was changed."
import sys
sys.path.insert(0, sys.argv[1])
from provision_wine_prefix import SIF_SHA256, sha256_of
found = sha256_of(sys.argv[2])
if found != SIF_SHA256:
    sys.exit('SHA-256 is %s, expected %s' % (found, SIF_SHA256))
SIFCHECK
  LICENCE="$SCRATCH/wineprefix/drive_c/GP/licen.gem"
  [ -r "$LICENCE" ] && [ -s "$LICENCE" ] || die "missing GEMPACK licence in Wine prefix: $LICENCE"
fi

# Refuse symlinks inside PROJECT/input before changing anything.
"$HELPER_PYTHON" - "$PROJECT" <<'NOLINKS' || die "PROJECT/input contains a symlink (above). Nothing was changed."
import os, sys
project = sys.argv[1]
links = [p for p in (project, os.path.join(project, 'input')) if os.path.islink(p)]
if not links and os.path.isdir(os.path.join(project, 'input')):
    for directory, subdirectories, files in os.walk(os.path.join(project, 'input')):
        links += [os.path.join(directory, n) for n in subdirectories + files if os.path.islink(os.path.join(directory, n))]
if links:
    sys.exit('symlink: ' + ', '.join(sorted(links)))
NOLINKS

MACHINE_SETTINGS=(
  --set sc_base_data_dir="$BASE_DATA"
  --set sc_env_dir="$ENV_DIR"
  --set sc_proj_data="$ENV_DIR/share/proj"
  --set sc_scratch="$SCRATCH"
  --set sc_ssh_host="$SSH_HOST"
  --set sc_slurm_account="$ACCOUNT"
  --set sc_slurm_partition="$PARTITION"
)
LAUNCHER_SETTINGS=(--parameters-name ngfs_pnas_machine_parameters.csv --set stack_root="$STACK_ROOT" --set base_data_dir="$BASE_DATA")
"$HELPER_PYTHON" "$TOOLS/setup_config.py" --project "$PROJECT" --conflicts-only "${MACHINE_SETTINGS[@]}" \
  || die "PROJECT $PROJECT already holds different machine settings. Pass matching settings."
"$HELPER_PYTHON" "$TOOLS/setup_config.py" --project "$PROJECT" --conflicts-only "${LAUNCHER_SETTINGS[@]}" \
  || die "PROJECT $PROJECT already holds a different stack_root or base_data_dir. Pass matching settings."

step "1/5  the five pinned shared libraries"
# Pre-flight all pre-existing repositories BEFORE cloning or touching the network.
# Never switch HEAD in place on a pre-existing repository: it may be a live shared checkout
# used by another model. Only freshly created deployments owned by this invocation run checkout.
missing_private=0
while read -r name repo branch commit vis; do
  dest="$STACK_ROOT/$(devstack_path "$name")"
  if [ -d "$dest" ] && [ ! -d "$dest/.git" ] && [ -n "$(ls -A "$dest" 2>/dev/null)" ]; then
    die "$dest exists but is not a git checkout. Point NGFS_STACK_ROOT at a clean tree."
  fi
  if [ -d "$dest/.git" ]; then
    if [ -n "$(git -C "$dest" status --porcelain)" ]; then
      die "$dest has uncommitted changes. Refusing to modify a pre-existing repository; use an owner-approved deployment already at the pinned commit."
    fi
    actual_head=$(git -C "$dest" rev-parse HEAD) \
      || die "could not read HEAD of pre-existing repository $dest"
    if [ "$actual_head" != "$commit" ]; then
      die "$dest is a pre-existing repository at $actual_head, not the pinned commit $commit. Refusing to switch HEAD in place; use an owner-approved deployment already at the pinned commit (do not create a second developer clone or worktree of a shared repository)."
    fi
  elif [ "$vis" = private ]; then
    missing_private=1
  fi
done < <(grep -vE '^\s*(#|$)' "$LOCK")

if [ "$missing_private" = 1 ] && [ -z "${GITHUB_TOKEN:-}" ]; then
  echo "  private repositories require a read-only GitHub token (not stored)"
  read -rsp "  token: " GITHUB_TOKEN; echo
  [ -n "$GITHUB_TOKEN" ] || die "no token given, and private repositories are missing"
fi
CREDFILE=$(mktemp); chmod 600 "$CREDFILE"
trap 'rm -f "$CREDFILE"' EXIT
if [ -n "${GITHUB_TOKEN:-}" ]; then
  printf 'https://x-access-token:%s@github.com\n' "$GITHUB_TOKEN" > "$CREDFILE"
fi
GIT_CRED=(-c "credential.helper=store --file=$CREDFILE")

while read -r name repo branch commit vis; do
  dest="$STACK_ROOT/$(devstack_path "$name")"
  if [ -d "$dest/.git" ]; then
    echo "  have  $name at $commit (pre-existing)"
  else
    mkdir -p "$(dirname "$dest")"
    echo "  clone $name"
    if [ "$vis" = private ] && [ -n "${GITHUB_TOKEN:-}" ]; then
      git "${GIT_CRED[@]}" clone -q "https://github.com/$repo.git" "$dest" \
        || die "could not clone $repo. Check token access and whether commit $commit is published."
    else
      git clone -q "https://github.com/$repo.git" "$dest" \
        || die "could not clone $repo."
    fi
    if ! git -C "$dest" cat-file -e "${commit}^{commit}" 2>/dev/null; then
      git -C "$dest" fetch -q origin "$commit" \
        || die "$name cannot fetch locked commit $commit (unpublished candidate commits must be published before remote cloning)"
    fi
    git -C "$dest" checkout -q "$commit" 2>/dev/null \
      || die "$name has no commit $commit"
    echo "        at $commit"
  fi
done < <(grep -vE '^\s*(#|$)' "$LOCK")

step "2/5  micromamba and linux-64 environment"
MM=$(command -v micromamba || true)
if [ -z "$MM" ]; then
  [ -x "$STACK_ROOT/bin/micromamba" ] || ( mkdir -p "$STACK_ROOT" && cd "$STACK_ROOT" && curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj bin/micromamba )
  MM="$STACK_ROOT/bin/micromamba"
fi
if "$MM" env list | awk '{print $1}' | grep -qx "$ENV_NAME"; then
  echo "  have $ENV_NAME"
else
  "$MM" create -y -n "$ENV_NAME" -c conda-forge --file "$TOOLS/environment.lock.txt" \
    || die "environment did not resolve (environment.lock.txt carries linux-64 build strings)"
fi
eval "$("$MM" shell hook -s bash)"
micromamba activate "$ENV_NAME"
[ "$(cd "$CONDA_PREFIX" && pwd -P)" = "$(cd "$ENV_DIR" && pwd -P)" ] \
  || die "activated environment is $CONDA_PREFIX, expected $ENV_DIR"
# The environment must hold exactly the locked packages (name, version, build), whether it was just created or
# already existed under ENV_NAME. Reads ENV_DIR/conda-meta/*.json only, with the bootstrap Python in isolated mode,
# before any build or settings write. Conda metadata does not prove binary integrity or the absence of pip installs.
"$BOOTSTRAP_PYTHON" -I -S - "$TOOLS/environment.lock.txt" "$ENV_DIR/conda-meta" <<'ENVCHECK' \
  || die "environment $ENV_DIR does not match environment.lock.txt (above). Remove it or choose another ENV_NAME; nothing was built."
import json, os, sys
lock_path, meta_dir = sys.argv[1], sys.argv[2]

def explicit_identity(line):
    # name=version=build, or an explicit package URL .../name-version-build.conda|.tar.bz2[#hash]
    if '://' in line or line.startswith('file:'):
        stem = line.split('#', 1)[0].rstrip('/').rsplit('/', 1)[-1]
        for ext in ('.conda', '.tar.bz2'):
            if stem.endswith(ext):
                parts = stem[:-len(ext)].rsplit('-', 2)
                return tuple(parts) if len(parts) == 3 and all(parts) else None
        return None
    parts = line.split('=')
    return tuple(parts) if len(parts) == 3 and all(parts) else None

locked, problems = {}, []
for n, raw in enumerate(open(lock_path, encoding='utf-8'), 1):
    line = raw.split('  #', 1)[0].strip() if '://' not in raw else raw.strip()
    if not line or line.startswith('#') or line.startswith('@'):
        continue
    ident = explicit_identity(line)
    if ident is None:
        problems.append('lock line %d is not name=version=build or an explicit package URL: %r' % (n, raw.strip()))
    elif ident[0] in locked:
        problems.append('lock names %s twice' % ident[0])
    else:
        locked[ident[0]] = ident
if not os.path.isdir(meta_dir):
    sys.exit('no conda-meta directory at %s' % meta_dir)
installed, malformed = {}, []
for name in sorted(os.listdir(meta_dir)):
    if not name.endswith('.json'):
        continue
    try:
        with open(os.path.join(meta_dir, name), encoding='utf-8') as f:
            record = json.load(f)
        ident = tuple(str(record[k]) for k in ('name', 'version', 'build'))
    except (ValueError, KeyError, TypeError, OSError) as error:
        malformed.append('%s: %s' % (name, error.__class__.__name__))
        continue
    if not all(ident) or name != '%s-%s-%s.json' % ident:
        malformed.append('%s: record says %s' % (name, '='.join(ident)))
    elif ident[0] in installed:
        malformed.append('%s: second record for %s' % (name, ident[0]))
    else:
        installed[ident[0]] = ident
missing = sorted(set(locked) - set(installed))
extra = sorted(set(installed) - set(locked))
differ = sorted(k for k in set(locked) & set(installed) if locked[k] != installed[k])
for label, items in (('lock problem', problems), ('malformed or duplicate record', malformed),
                     ('missing', missing), ('not in the lock', ['='.join(installed[k]) for k in extra]),
                     ('differs', ['%s: installed %s, locked %s' % (k, '='.join(installed[k][1:]), '='.join(locked[k][1:])) for k in differ])):
    for item in items:
        print('  %s: %s' % (label, item), file=sys.stderr)
if problems or malformed or missing or extra or differ or not locked:
    sys.exit('environment check REFUSED: %d lock problems, %d malformed, %d missing, %d extra, %d differ'
             % (len(problems), len(malformed), len(missing), len(extra), len(differ)))
print('  environment matches environment.lock.txt: %d packages (name, version, build)' % len(locked))
ENVCHECK
HELPER_PYTHON=$(command -v python)
echo "  python: $HELPER_PYTHON ($("$HELPER_PYTHON" -V 2>&1))"

step "3/5  hazelbean and SEALS Cython extensions"
export PYTHONPATH="$STACK_ROOT/hazelbean/hazelbean_dev:$STACK_ROOT/gtappy/gtappy_dev:$STACK_ROOT/seals/seals_dev:$STACK_ROOT/global_invest/global_invest_dev:$STACK_ROOT/gtap_invest/gtap_invest_dev:$PACKAGE_ROOT"
export PROJ_DATA="$CONDA_PREFIX/share/proj"
export GDAL_NUM_THREADS=1
for source in "$STACK_ROOT/hazelbean/hazelbean_dev" "$STACK_ROOT/seals/seals_dev"; do
  (cd "$source" && "$HELPER_PYTHON" setup.py build_ext --inplace) \
    || die "Cython extension build failed in $source (a C compiler is required)"
done
NGFS_STACK_ROOT="$STACK_ROOT" "$HELPER_PYTHON" - <<'PYCODE' || die "compiled extension resolves outside NGFS_STACK_ROOT"
import importlib, os
root = os.path.realpath(os.environ['NGFS_STACK_ROOT'])
for name in ('hazelbean.calculation_core.cython_functions', 'seals.seals_cython_functions'):
    module = importlib.import_module(name)
    path = os.path.realpath(module.__file__)
    if os.path.commonpath([root, path]) != root:
        raise RuntimeError('%s resolves outside %s: %s' % (name, root, path))
    print('  %s -> %s' % (name, path))
PYCODE

ENVFILE="$STACK_ROOT/ngfs_env.sh"
{
  echo '# source this before running run_ngfs_pnas.py (the environment only; settings are in the project input/)'
  printf 'eval "$(%q shell hook -s bash)"; micromamba activate %q\n' "$MM" "$ENV_NAME"
  printf 'export PYTHONPATH=%q\n' "$PYTHONPATH"
  printf 'export PROJ_DATA=%q\n' "$CONDA_PREFIX/share/proj"
  echo 'export GDAL_NUM_THREADS=1'
  printf 'export GTAP_SC_WINE_SIF=%q\n' "$WINE_IMAGE"
} > "$ENVFILE"
echo "  wrote $ENVFILE"

step "4/5  project configuration"
"$HELPER_PYTHON" "$TOOLS/setup_config.py" --project "$PROJECT" \
  "${MACHINE_SETTINGS[@]}" \
  --set run_scope=production \
  --set sc_gdal_num_threads=1 \
  --set sc_max_concurrent_chains="${SC_MAX_CONCURRENT_CHAINS:-1}"
"$HELPER_PYTHON" "$TOOLS/setup_config.py" --project "$PROJECT" "${LAUNCHER_SETTINGS[@]}"

step "5/5  code manifest (STAGED_OK)"
manifest_repositories=()
while read -r name repo branch commit vis; do
  case "$name" in ''|'#'*) continue ;; esac
  manifest_repositories+=("$(devstack_path "$name")")
done < "$LOCK"
"$HELPER_PYTHON" "$TOOLS/write_code_manifest.py" "$STACK_ROOT" "${manifest_repositories[@]}"

step "ready (no job submitted)"
cat <<EOF
Five pinned shared libraries and environment are staged at $STACK_ROOT.
Project $PROJECT is configured; its launcher settings are in
  $PROJECT/input/ngfs_pnas_machine_parameters.csv

To run the project (after sourcing $ENVFILE):
  cd $PACKAGE_ROOT
  python run_ngfs_pnas.py
EOF
