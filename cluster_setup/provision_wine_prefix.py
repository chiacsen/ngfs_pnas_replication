"""Create a fresh Wine prefix for the GTAP solve, from your own copy of the tested image and your own licence.

Derived from ngfs_pnas cluster_setup/provision_wine_prefix.py at commit
727af0a3ef12e5431fedd32226bc7cdeb24c50f8 (MIT licence, copyright (c) 2026 Justin Johnson).

Usage (on a compute node with apptainer on PATH):

    python -I -B cluster_setup/provision_wine_prefix.py --sif /path/to/wine.sif --licence /path/to/licen.gem \\
        --scratch /path/to/NEW_SCRATCH

NEW_SCRATCH must not exist. It is created owner-only (0700) and becomes the SCRATCH that
setup_stack.sh and gtappy use: the prefix is NEW_SCRATCH/wineprefix and the licence is placed at
NEW_SCRATCH/wineprefix/drive_c/GP/licen.gem. The image is not copied: pass it to setup as
GTAP_SC_WINE_SIF. Logs and report.json go to NEW_SCRATCH/provision/.

Only the image with the tested SHA-256 is accepted, and the image is never pulled or downloaded.
The build is the command that succeeded on MSI: `wineboot -i && wineserver -w` inside the image,
with WINEDEBUG=-all and WINEDLLOVERRIDES=mscoree,mshtml= (no Mono or Gecko installers), under a
private container home. Network independence of the build is NOT verified, and a structural pass
here is not a numerical check: run an annual solve and compare it before relying on the prefix.

Exit codes: 0 structural pass, 1 failure (the new root is kept as evidence), 2 refused before
anything was created.
"""
import argparse
import filecmp
import hashlib
import json
import os
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time

SIF_SHA256 = 'a2b160c76195140ebc47482eb33bb104fc4f2b25949b6f820c888996a7892301'   # the tested image, not configurable
WINE_VERSION = 'wine-11.0'
WINE_ENVIRONMENT = {'WINEDEBUG': '-all', 'WINEDLLOVERRIDES': 'mscoree,mshtml='}
BUILD_COMMAND = 'wineboot -i && wineserver -w'
KNOWN_LINKS = {'c:': '../drive_c', 'z:': '/', 'com1': '/dev/ttyS0', 'com2': '/dev/ttyS1',
               'com3': '/dev/ttyS2', 'com4': '/dev/ttyS3'}
TIMEOUTS = {'version': 120, 'build': 300}
MAX_PREFIX_BYTES, MAX_PREFIX_ENTRIES = 2 * 1024 ** 3, 5000
# Host variables that otherwise reach apptainer or Wine and can change the prefix, home or binds.
STRIPPED_PREFIXES = ('WINE', 'APPTAINER', 'SINGULARITY')
NOT_VERIFIED = ['network independence of the build',
                'numerical behavior: run one annual solve with this prefix and compare it with a reference',
                'licence validity and terms']


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def contains(outer, inner):
    return inner == outer or inner.startswith(outer.rstrip('/') + '/')


def unsupported(path):
    """True if path cannot be carried in an apptainer bind list (`,` `:`) or holds a control character."""
    return any(c in ',:' or ord(c) < 32 or ord(c) == 127 for c in path)


def refuse(message):
    print('REFUSING: %s (nothing created)' % message, flush=True)
    return 2


GROUP_SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


def kill_group(process):
    """SIGKILL every process still in the child's group, reap the child, and wait until the group is empty.

    Raises:
        RuntimeError: if the group still has members after 10 s.
    """
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            process.poll()
            return
        except PermissionError:                                 # macOS: only zombies left; keep reaping until gone
            pass
        if process.poll() is None:                              # reap the leader, which otherwise stays a zombie;
            try:                                                # waitpid too, as poll() yields if wait() holds its lock
                os.waitpid(process.pid, os.WNOHANG)
            except ChildProcessError:
                pass
        time.sleep(0.05)
    raise RuntimeError('process group %d still has members after SIGKILL' % process.pid)


def run_bounded(argv, env, timeout, log_path):
    """Run argv (no shell) in its own process group, and leave nothing of that group running.

    The group is killed and the child reaped after the child exits (a descendant it left behind included), on
    timeout, and when this process gets SIGTERM, SIGINT or SIGHUP. In that last case the process then dies by
    the same signal. A descendant that leaves the group (setsid) is outside its reach.
    """
    with open(log_path, 'wb') as log:
        process = subprocess.Popen(argv, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)

        def on_signal(signum, frame):
            kill_group(process)
            signal.signal(signum, signal.SIG_DFL)
            os.kill(os.getpid(), signum)

        previous = {s: signal.signal(s, on_signal) for s in GROUP_SIGNALS}
        try:
            try:
                return process.wait(timeout=timeout), False
            except subprocess.TimeoutExpired:
                return None, True
        finally:
            kill_group(process)
            for s, handler in previous.items():
                signal.signal(s, handler)


def home_state(home):
    state = {}
    for relative in ('.wine', os.path.join('.cache', 'wine')):
        path = os.path.join(home, relative)
        st = os.lstat(path) if os.path.lexists(path) else None
        state[relative] = (st.st_mode, st.st_mtime_ns, st.st_ctime_ns) if st else None
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--sif', required=True, help='your local copy of the tested Wine image')
    parser.add_argument('--licence', required=True, help='your own GEMPACK licence file')
    parser.add_argument('--scratch', required=True, help='a NEW directory; becomes SCRATCH for setup_stack.sh')
    args = parser.parse_args(argv)

    # --- Path checks, before anything is created.
    for name in ('sif', 'licence', 'scratch'):
        value = getattr(args, name)
        if not os.path.isabs(value):
            return refuse('--%s must be an absolute path' % name)
        if unsupported(value):
            return refuse('--%s contains , : or a control character, which apptainer bind paths cannot carry' % name)
    if os.path.lexists(args.scratch):                           # a dangling link also counts
        return refuse('--scratch already exists; choose a new directory')
    parent = os.path.realpath(os.path.dirname(args.scratch.rstrip('/')))
    if not os.path.isdir(parent):
        return refuse('the parent of --scratch is not a directory')
    root = os.path.join(parent, os.path.basename(args.scratch.rstrip('/')))
    home = os.path.realpath(os.path.expanduser('~'))
    if contains(os.path.join(home, '.wine'), root) or contains(os.path.join(home, '.cache', 'wine'), root):
        return refuse('--scratch lies inside ~/.wine or ~/.cache/wine')
    for name in ('sif', 'licence'):
        path = getattr(args, name)
        if not (os.path.isfile(path) and os.access(path, os.R_OK)) or os.path.islink(path):
            return refuse('--%s is not a readable regular file' % name)
    if os.path.getsize(args.licence) == 0:
        return refuse('--licence is empty')
    sif = os.path.realpath(args.sif)
    # Checked again after resolution: a symlinked parent can lead into a path the raw value hid.
    for name, resolved in (('sif', sif), ('licence', os.path.realpath(args.licence)), ('scratch', root)):
        if unsupported(resolved):
            return refuse('--%s resolves to a path with , : or a control character' % name)
    if sha256_of(sif) != SIF_SHA256:
        return refuse('--sif is not the tested image (SHA-256 must be %s)' % SIF_SHA256)
    if shutil.which('apptainer') is None:
        return refuse('apptainer is not on PATH')

    # --- Private workspace.
    os.mkdir(root, 0o700)
    os.chmod(root, 0o700)
    work = os.path.join(root, 'provision')
    container_home, logs = os.path.join(work, 'container_home'), os.path.join(work, 'logs')
    for directory in (work, container_home, logs):
        os.mkdir(directory, 0o700)
    prefix = os.path.join(root, 'wineprefix')
    report = {'result': None, 'checks': {}, 'scratch': root, 'prefix': prefix, 'image_sha256': SIF_SHA256,
              'not_verified': NOT_VERIFIED, 'started': time.strftime('%Y-%m-%dT%H:%M:%S%z')}
    try:
        failure = provision(report, sif, args.licence, prefix, container_home, logs, home)
    except Exception as exception:                              # never a false pass
        failure = '%s: %s' % (type(exception).__name__, exception)
    report['result'] = 'FAIL: ' + failure if failure else 'STRUCTURAL PASS (not a numerical check)'
    report['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    with open(os.path.join(work, 'report.json'), 'x') as handle:
        json.dump(report, handle, indent=2)
    print('%s\nreport: %s\nnot verified: %s' % (report['result'], os.path.join(work, 'report.json'), '; '.join(NOT_VERIFIED)), flush=True)
    if not failure:
        here = os.path.dirname(os.path.abspath(__file__))
        print('next: SCRATCH=%s GTAP_SC_WINE_SIF=%s bash %s'
              % (shlex.quote(root), shlex.quote(sif), shlex.quote(os.path.join(here, 'setup_stack.sh'))), flush=True)
    return 1 if failure else 0


def provision(report, sif, licence, prefix, container_home, logs, home):
    checks = report['checks']
    home_before = home_state(home)
    env = {k: v for k, v in os.environ.items() if not k.startswith(STRIPPED_PREFIXES)}
    env.update(WINE_ENVIRONMENT, WINEPREFIX=prefix, APPTAINER_BINDPATH='/' + prefix.strip('/').split('/')[0])
    report['environment'] = {k: env[k] for k in ('WINEPREFIX', 'WINEDEBUG', 'WINEDLLOVERRIDES', 'APPTAINER_BINDPATH')}
    report['stripped_host_variables'] = sorted(k for k in os.environ if k.startswith(STRIPPED_PREFIXES))
    container = ['apptainer', 'exec', '--home', container_home, sif]

    version_log = os.path.join(logs, 'wine_version.log')
    rc, timed_out = run_bounded(container + ['wine', '--version'], env, TIMEOUTS['version'], version_log)
    version = open(version_log, errors='replace').read().strip()
    checks['wine_version'] = {'rc': rc, 'timed_out': timed_out, 'output': version[-200:]}
    if rc != 0 or version != WINE_VERSION:
        return 'wine --version gave %r (rc=%s, timed_out=%s), expected %s' % (version[-80:], rc, timed_out, WINE_VERSION)

    started = time.time()
    rc, timed_out = run_bounded(container + ['sh', '-c', BUILD_COMMAND], env, TIMEOUTS['build'], os.path.join(logs, 'wineboot.log'))
    checks['wineboot'] = {'rc': rc, 'timed_out': timed_out, 'seconds': round(time.time() - started, 1)}
    if rc != 0 or timed_out or not os.path.isdir(os.path.join(prefix, 'drive_c')):
        return 'wineboot failed (rc=%s, timed_out=%s)' % (rc, timed_out)

    with open(os.path.join(prefix, 'system.reg'), errors='replace') as handle:
        arch = next((line.strip() for line in handle if line.startswith('#arch=')), None)
    checks['arch'] = arch
    if arch != '#arch=win64':
        return 'prefix architecture is %r, expected #arch=win64' % arch
    links, entries, size = {}, 0, 0
    for directory, dirnames, filenames in os.walk(prefix):
        for name in dirnames + filenames:
            path = os.path.join(directory, name)
            entries, size = entries + 1, size + os.lstat(path).st_size
            if os.path.islink(path):
                links[os.path.relpath(path, prefix)] = os.readlink(path)
    checks['links'], checks['entries'], checks['bytes'] = links, entries, size
    if links != {os.path.join('dosdevices', k): v for k, v in KNOWN_LINKS.items()}:
        return 'unexpected links in the prefix: %s' % links
    if entries > MAX_PREFIX_ENTRIES or size > MAX_PREFIX_BYTES:
        return 'prefix exceeds %d entries or 2 GB (%d entries, %d bytes)' % (MAX_PREFIX_ENTRIES, entries, size)

    # The licence goes in only after the prefix exists: exclusive, owner-only, never overwriting.
    gp = os.path.join(prefix, 'drive_c', 'GP')
    destination = os.path.join(gp, 'licen.gem')
    if os.path.lexists(destination):
        return 'the new prefix already holds drive_c/GP/licen.gem'
    os.makedirs(gp, mode=0o700, exist_ok=True)
    os.chmod(gp, 0o700)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, 'wb') as target, open(licence, 'rb') as source:
        shutil.copyfileobj(source, target)
    identical = filecmp.cmp(licence, destination, shallow=False)
    checks['licence'] = {'identical_copy': identical, 'mode': oct(stat.S_IMODE(os.stat(destination).st_mode))}
    if not identical:
        return 'the licence copy differs from its source'

    checks['image_unchanged'] = sha256_of(sif) == SIF_SHA256
    checks['real_home_wine_untouched'] = home_state(home) == home_before
    if not checks['image_unchanged']:
        return 'the image changed during provisioning'
    if not checks['real_home_wine_untouched']:
        return '~/.wine or ~/.cache/wine changed during provisioning'
    return None


if __name__ == '__main__':
    sys.exit(main())
