"""Portable, isolated unittest proxies for the two synthetic runtime suites."""

from collections import Counter
from concurrent.futures import thread as legacy_thread
from contextlib import contextmanager
import errno
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
from stat import FILE_ATTRIBUTE_REPARSE_POINT, S_ISDIR, S_ISREG
import subprocess
import sys
import tempfile
import threading
from types import CodeType
import unittest
from urllib.parse import urlsplit
from urllib.request import url2pathname

_GROUPS = {'g2a': ('test_f5_integration',
         'IntegrationTests',
         ('test_I01_canonical_anchor_and_pinned_inputs',
          'test_I02_wrapper_delegation_identity_and_error',
          'test_I03_full_incremental_disabled_runtime',
          'test_I04_full_incremental_enabled_runtime',
          'test_I05_auto_and_forced_pulse_runtime',
          'test_I06_fallback_and_error_runtime',
          'test_I07_r1_preserves_valid_q1_and_pulse_reference',
          'test_I08_r1_unknown_and_contradictory_metadata',
          'test_I09_preview_anchor_and_strict_schema',
          'test_I10_preview_clocks_rights_and_gaps',
          'test_I11_composition_and_descriptive_plan',
          'test_I12_period_applicability_warmup_and_insufficiency',
          'test_I13_preview_bounds_determinism_and_mutation',
          'test_I14_no_operational_effects_or_hidden_execution')),
 'g2b': ('test_f5_private',
         'PrivateF5Tests',
         ('test_J01_frozen_policy_and_base_interface',
          'test_J02_default_identity_errors_and_disabled_parity',
          'test_J03_policy_schema_hash_paths_before_effects',
          'test_J04_same_source_object_capture_clock_and_conflict',
          'test_J05_runtime_full_opt_in_parity',
          'test_J06_runtime_auto_and_forced_pulse_parity',
          'test_J07_fallback_and_runtime_error_parity',
          'test_J08_binding_rejects_principal_and_isolates_optional',
          'test_J09_permissions_no_clock_copy_or_quality_read',
          'test_J10_composition_exact_independent_math_and_clocks',
          'test_J11_precision_gaps_warmups_and_module_failures',
          'test_J12_quality_binding_r1_and_pulse_reference_not_invented',
          'test_J13_caps_and_clock_boundaries',
          'test_J14_write_failure_readback_and_determinism',
          'test_J15_privacy_effects_and_authentic_calls',
          'test_J16_guard_effects_and_scope'))}

_ROOT = Path(__file__).absolute().parents[1]
_BOOTSTRAP = "import sys; sys.path.insert(0, 'tests'); from f5_ci_harness import child_main; child_main()"
_ALLOW = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "PATH", "PATHEXT", "COMSPEC", "PROCESSOR_ARCHITECTURE",
          "NUMBER_OF_PROCESSORS", "LOCALAPPDATA"}
_FIXED_ENV = dict(PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", PYTHONUTF8="1",
                  PYTHONIOENCODING="utf-8", PYTHONNOUSERSITE="1")
_TEMP_ENV = ("TMP", "TEMP", "TMPDIR", "SQLITE_TMPDIR")
_MESSAGES = {"g2a": "DEC231_OFFLINE_GUARD", "g2b": "DEC234_OFFLINE_GUARD"}
_PREFIX = {"g2a": "G2A", "g2b": "G2B"}
_PROBES = {"socket.__new__": 2, "socket.connect": 1, "socket.getaddrinfo": 1,
           "subprocess.Popen": 1, "file.denied": 2, "sqlite.denied": 1, "thread.denied": 1}
_SOURCE_MODULES = {"crypto_radar.f5_complement", "crypto_radar.f5_trades", "crypto_radar.f5_integration",
                   "crypto_radar.f5_quality", "crypto_radar.f5_technical", "crypto_radar.f5_planner"}
SOURCE_SUFFIXES = {".py", ".pyc", ".pyd", ".zip"}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_RESULT = "F5_CI_RESULT "
_MAX_LOG = 512*1024
_TRADES_MODULE = "crypto_radar.f5_trades"
_TRADES_PATH = _ROOT / "crypto_radar" / "f5_trades.py"
_TRADES_SHA256 = "21232ed8980eebd0d58fadeec3417bfcd715f0ecedd258473b61b07737ce788b"
SANDBOX = None
READ_ROOTS = ()
_group = None
_ready = False
attempts = Counter()
effects = Counter()
calls = Counter()
runtime = False
fds = {}
raw_open = None
raw_start = None
_trades_initializer = None
_trades_init_count = 0


def deny(event):
    attempts[event] += 1
    raise PermissionError(_MESSAGES[_group])


def scratch(path):
    return isinstance(path, (str, bytes, os.PathLike)) and Path(os.fsdecode(path)).resolve().is_relative_to(SANDBOX)


def open_fd(path, flags, *args, **kwargs):
    if kwargs.get("dir_fd") is not None:
        deny("file.denied")
    fd = raw_open(path, flags, *args, **kwargs)
    if runtime and scratch(path):
        fds[fd] = os.fstat(fd)
    return fd


def start_worker(thread, *args, **kwargs):
    if not runtime or getattr(thread, "_target", None) is not legacy_thread._worker:
        deny("thread.denied")
    effects["legacy_threads"] += 1
    return raw_start(thread, *args, **kwargs)


def file_open(args):
    path, _, flags = args
    if type(path) is int:
        saved = fds.pop(path, None)
        if not runtime or saved is None or not os.path.samestat(saved, os.fstat(path)):
            deny("file.denied")
        return
    writing = bool(flags & WRITE_FLAGS)
    if scratch(path) and runtime:
        effects["scratch_write_opens" if writing else "scratch_read_opens"] += 1
        return
    if not writing and isinstance(path, (str, bytes)):
        resolved = Path(os.fsdecode(path)).resolve()
        if resolved.suffix.lower() in SOURCE_SUFFIXES and any(resolved.is_relative_to(root) for root in READ_ROOTS):
            return
    deny("file.denied")


def sqlite_open(raw):
    if isinstance(raw, os.PathLike):
        raw = os.fspath(raw)
    if type(raw) is not str:
        deny("sqlite.denied")
    if raw.startswith("file:"):
        uri = urlsplit(raw)
        if uri.netloc or uri.fragment or uri.query != "mode=ro":
            deny("sqlite.denied")
        raw = url2pathname(uri.path)
    if not runtime or not scratch(raw) or Path(raw).name != "historico.sqlite3":
        deny("sqlite.denied")
    effects["sqlite_connects"] += 1


def guard(event, args):
    if event == "open":
        file_open(args)
    if event == "sqlite3.connect":
        sqlite_open(args[0])
    if event in {"sqlite3.enable_load_extension", "sqlite3.load_extension"}:
        deny("sqlite.denied")
    if event in {"os.mkdir", "os.rmdir", "os.remove", "os.rename", "os.chmod", "os.link", "os.symlink"}:
        paths = args[:2] if event in {"os.rename", "os.link", "os.symlink"} else args[:1]
        descriptors = args[2:] if event == "os.rename" else args[-1:]
        if (not runtime or event in {"os.link", "os.symlink"}
                or not all(scratch(path) for path in paths) or any(fd not in (-1, None) for fd in descriptors)):
            deny("file.denied")
        effects["scratch_mutations"] += 1
    if event in {"os.listdir", "os.scandir"} and args[0] is not None:
        path = args[0]
        if not isinstance(path, (str, bytes)):
            deny("file.denied")
        resolved = Path(os.fsdecode(path)).resolve()
        if not (runtime and scratch(resolved)) and not any(resolved.is_relative_to(root) for root in READ_ROOTS):
            deny("file.denied")
    if (event in {"socket.connect", "socket.connect_ex", "socket.bind", "socket.sendto", "socket.sendmsg",
                  "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyname_ex", "socket.gethostbyaddr",
                  "socket.getnameinfo", "subprocess.Popen", "os.system", "os.startfile", "os.exec", "os.spawn",
                  "os.posix_spawn", "os.fork", "os.forkpty", "_winapi.CreateProcess"}
            or event == "socket.__new__" and args[1] in (socket.AF_INET, socket.AF_INET6)):
        deny(event)


def _cpython_311():
    return sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 11)


def _pin_trades_initializer():
    if not _cpython_311():
        return None
    if not S_ISREG(_plain(_TRADES_PATH).st_mode):
        raise RuntimeError("F5_TRADES_SOURCE_INVALID")
    raw = _TRADES_PATH.read_bytes()
    if sha256(raw).hexdigest() != _TRADES_SHA256:
        raise RuntimeError("F5_TRADES_SOURCE_INVALID")
    module = compile(raw, str(_TRADES_PATH), "exec", dont_inherit=True, optimize=0)
    candidates = [code for code in module.co_consts if isinstance(code, CodeType)
                  and code.co_name == "<dictcomp>" and code.co_firstlineno == 9]
    if len(candidates) != 1:
        raise RuntimeError("F5_TRADES_INITIALIZER_INVALID")
    return module, candidates[0]


def _matches_trades_initializer(frame, pin, group, count):
    if pin is None or group not in _GROUPS or count != 0:
        return False
    module, expression = pin
    code, parent = frame.f_code, frame.f_back
    filename = str(_TRADES_PATH)
    return (frame.f_globals.get("__name__") == _TRADES_MODULE
            and code.co_name == "<dictcomp>" and code.co_firstlineno == 9
            and code.co_filename == filename and code == expression
            and parent is not None and parent.f_globals is frame.f_globals
            and parent.f_code.co_name == "<module>" and parent.f_code.co_filename == filename
            and parent.f_code == module and any(code is const for const in parent.f_code.co_consts))


def _profile_is_active(process, threads):
    return process is profile and threads is profile


def profile(frame, event, _):
    global _trades_init_count
    if event != "call":
        return
    module = frame.f_globals.get("__name__", "")
    name = frame.f_code.co_name
    if name == "get_json" and module.startswith("crypto_radar"):
        calls["network_get_json"] += 1
        raise AssertionError("UNAUTHORIZED_PROVIDER")
    if (module in {"crypto_radar.f5_book", "crypto_radar.f5_slow", "crypto_radar.f5_recompose",
                   "crypto_radar.f5_quota_sim"} or module == _TRADES_MODULE and name != "<module>"):
        if module == _TRADES_MODULE and _cpython_311() and _matches_trades_initializer(
                frame, _trades_initializer, _group, _trades_init_count):
            _trades_init_count += 1
            return
        calls["prohibited_f5"] += 1
        raise AssertionError("UNAUTHORIZED_F5")
    if module == "crypto_radar.f5_complement" and name in {"basis_context", "profile_context"}:
        calls["prohibited_f5"] += 1
        raise AssertionError("UNAUTHORIZED_F5")
    if _group == "g2b" and (module, name) in {("crypto_radar.f5_planner", "plan"), ("crypto_radar.f5_integration", "preview_f5")}:
        calls["prohibited_f5"] += 1
        raise AssertionError("UNAUTHORIZED_F5_COMPOSITION")
    observed = {
        "crypto_radar.f5_private": {"collect_f5_private", "_bind", "_series", "_quality", "_write_sidecar"},
        "crypto_radar.f5_integration": {"preview_f5", "quality_checked", "collect_f5_local"},
        "crypto_radar.f5_quality": {"quality_snapshot"},
        "crypto_radar.f5_planner": {"plan"},
        "crypto_radar.f5_technical": {"technical_snapshot"},
        "crypto_radar.f5_complement": {"technical_context"},
        "crypto_radar.incremental_delivery": {"collect_incremental_report", "collect_pulse"},
        "crypto_radar.private_delivery": {"collect_report"},
        "crypto_radar.report": {"_build_report_core", "summarize"},
        "test_incremental_delivery": {"sqlite_projection"},
    }
    if (module != "crypto_radar.f5_private" or _group == "g2b") and name in observed.get(module, ()):
        calls[module + "." + name] += 1


def require_child(group):
    if not _ready or group != _group or not sys.dont_write_bytecode:
        raise RuntimeError("F5_ISOLATED_CHILD_REQUIRED")


def call_snapshot():
    require_child(_group)
    return dict(calls)


def effect_snapshot():
    require_child(_group)
    return dict(effects)


def _workers():
    return [thread for thread in threading.enumerate() if getattr(thread, "_target", None) is legacy_thread._worker]


@contextmanager
def runtime_section():
    require_child(_group)
    global runtime
    if runtime:
        raise RuntimeError("F5_NESTED_RUNTIME")
    runtime = True
    try:
        yield
    finally:
        runtime = False
        for fd, identity in list(fds.items()):
            try:
                still_owned = os.path.samestat(identity, os.fstat(fd))
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
                still_owned = False
            if not still_owned:
                del fds[fd]
        if _workers() or fds:
            raise RuntimeError("F5_RESIDUAL_RUNTIME")


def _plain(path):
    if path.resolve(strict=True) != path:
        raise RuntimeError("F5_SCRATCH_ALIAS")
    meta = path.lstat()
    if getattr(meta, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError("F5_SCRATCH_REPARSE")
    return meta


def _remove_tree(directory, owned):
    if not directory.is_relative_to(owned) or not owned.is_relative_to(SANDBOX) or owned == SANDBOX:
        raise RuntimeError("F5_CLEANUP_OUT_OF_SCOPE")
    if not S_ISDIR(_plain(directory).st_mode):
        raise RuntimeError("F5_CLEANUP_INVALID_DIRECTORY")
    for path in directory.iterdir():
        mode = _plain(path).st_mode
        if S_ISDIR(mode):
            _remove_tree(path, owned)
        elif S_ISREG(mode):
            path.unlink()
        else:
            raise RuntimeError("F5_CLEANUP_INVALID_ENTRY")
    directory.rmdir()


@contextmanager
def TemporaryDirectory(*, dir):
    """Use a path-only cleanup under the original dir_fd restrictions."""
    require_child(_group)
    if not runtime or Path(dir) != SANDBOX or not S_ISDIR(_plain(SANDBOX).st_mode):
        raise RuntimeError("F5_SCRATCH_RUNTIME_REQUIRED")
    child = Path(tempfile.mkdtemp(dir=SANDBOX))
    if child.parent != SANDBOX or not S_ISDIR(_plain(child).st_mode):
        raise RuntimeError("F5_SCRATCH_INVALID")
    try:
        yield str(child)
    finally:
        _remove_tree(child, child)


def _probe():
    for operation in (
        lambda: socket.socket(socket.AF_INET), lambda: socket.socket(socket.AF_INET6),
        lambda: sys.audit("socket.connect", None, ("127.0.0.1", 9)),
        lambda: sys.audit("socket.getaddrinfo", "localhost", 0, 0, 0, 0),
        lambda: subprocess.Popen([sys.executable, "-B", "-c", "raise SystemExit(99)"]),
        lambda: open(_ROOT / "probe.out", "xb"),
        lambda: open(_ROOT.parent / "outside-fixture.json", "rb"),
        lambda: sqlite3.connect(":memory:"),
        lambda: threading.Thread(target=lambda: None).start(),
    ):
        try:
            operation()
        except PermissionError as exc:
            if str(exc) != _MESSAGES[_group]:
                raise
        else:
            raise RuntimeError("F5_NEGATIVE_PROBE_ALLOWED")
    if attempts != _PROBES:
        raise RuntimeError("F5_PROBES_DIVERGENT")
    return attempts.copy()


def _scratch_control():
    beginning = effects.copy()
    try:
        with TemporaryDirectory(dir=SANDBOX):
            raise AssertionError("F5_OUTSIDE_RUNTIME_ALLOWED")
    except RuntimeError as exc:
        if str(exc) != "F5_SCRATCH_RUNTIME_REQUIRED" or effects != beginning:
            raise
    with runtime_section(), TemporaryDirectory(dir=SANDBOX) as directory:
        nested = Path(directory) / "nested"
        nested.mkdir()
        file = nested / "data"
        file.write_bytes(b"synthetic")
        if file.read_bytes() != b"synthetic":
            raise RuntimeError("F5_SCRATCH_READBACK")
    if Path(directory).exists():
        raise RuntimeError("F5_SCRATCH_NOT_REMOVED")
    return dict(effects - beginning)


class _Results(unittest.TextTestResult):
    def __init__(self, *args):
        super().__init__(*args)
        self.ids = []
        self.subcases = 0

    def startTest(self, test):
        self.ids.append(test.id())
        super().startTest(test)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is None:
            self.subcases += 1
            self.stream.writeln(f"  PASS SUBCASE {subtest}")


def _ids(group):
    module, klass, methods = _GROUPS[group]
    return [f"{module}.{klass}.{name}" for name in methods]


def _allowlist(group):
    return _SOURCE_MODULES | ({"crypto_radar.f5_private"} if group == "g2b" else set())


def _modules():
    return sorted(name for name in sys.modules if name.startswith("crypto_radar.f5_"))


def _child_environment(path):
    env = {key: value for key, value in os.environ.items() if key.upper() in _ALLOW}
    env.update(_FIXED_ENV)
    env.update(dict.fromkeys(_TEMP_ENV, str(path)))
    return env


def _trusted_roots():
    base = Path(sys.base_prefix).resolve(strict=True)
    prefix = Path(sys.prefix).resolve(strict=True)
    roots = [_ROOT, base]
    if prefix != base:
        # Venvs may symlink their Python binary to the base installation.
        executable = Path(sys.executable).absolute()
        if not executable.is_relative_to(prefix) or not executable.resolve().is_relative_to(base) and not (
                executable.resolve().is_relative_to(prefix)):
            raise RuntimeError("F5_UNTRUSTED_INTERPRETER")
        if prefix.is_relative_to(_ROOT) or prefix.is_relative_to(SANDBOX) or not (prefix/"pyvenv.cfg").is_file():
            raise RuntimeError("F5_UNTRUSTED_PREFIX")
        roots.append(prefix)
    return tuple(roots)


def _store_injection_is_inert(executable, base, local, version, no_user_site, site_enabled, user_path_present):
    """Recognize the installed Store launcher without trusting its injected value."""
    if not local or no_user_site != 1 or site_enabled is not False or user_path_present:
        return False
    release = f"PythonSoftwareFoundation.Python.{version[0]}.{version[1]}"
    publisher = "qbz5n2kfra8p0"
    return (executable == Path(local)/"Microsoft"/"WindowsApps"/f"{release}_{publisher}"/"python.exe"
            and base.parent.name == "WindowsApps"
            and re.fullmatch(re.escape(release)+r"_\d+(?:\.\d+){3}_[A-Za-z0-9]+__"+publisher, base.name) is not None)


def _remove_inert_store_userbase():
    # The Store can add PYTHONUSERBASE after CreateProcess. With the user site
    # disabled, remove this one proven-inert entry before installing any test
    # hooks or importing the target suite. It is never forwarded to a child.
    injected = "PYTHONUSERBASE" in os.environ
    if injected and os.name == "nt":
        site = sys.modules.get("site")
        user_site = getattr(site, "USER_SITE", None)
        if _store_injection_is_inert(
            Path(sys.executable), Path(sys.base_prefix), os.environ.get("LOCALAPPDATA"),
            sys.version_info, sys.flags.no_user_site, getattr(site, "ENABLE_USER_SITE", None),
            user_site is not None and any(Path(path).absolute() == Path(user_site).absolute() for path in sys.path),
        ):
            del os.environ["PYTHONUSERBASE"]
    return injected and "PYTHONUSERBASE" not in os.environ


def child_main():
    global SANDBOX, READ_ROOTS, _group, _ready, raw_open, raw_start, _trades_initializer
    launch = dict(argc=len(sys.argv) == 3, group=len(sys.argv) == 3 and sys.argv[1] in _GROUPS,
                  initial_group_empty=_group is None, debug=__debug__, no_bytecode=sys.dont_write_bytecode,
                  cwd=Path.cwd().resolve() == _ROOT, no_domain_imports=not _modules(),
                  argv=sys.orig_argv[1:] == ["-B", "-u", "-c", _BOOTSTRAP, *sys.argv[1:]])
    print("F5_BOOTSTRAP_LAUNCH " + json.dumps(launch, sort_keys=True), flush=True)
    if not all(launch.values()):
        raise RuntimeError("F5_INVALID_CHILD")
    _group = sys.argv[1]
    SANDBOX = Path(sys.argv[2])
    removed_store_entry = _remove_inert_store_userbase()
    actual_env = dict(os.environ)
    # Some POSIX builds set this themselves during locale coercion, before Python code.
    if os.name == "posix" and actual_env.get("LC_CTYPE") in ("C.UTF-8", "C.utf8", "UTF-8"):
        del actual_env["LC_CTYPE"]
    try:
        directory = S_ISDIR(_plain(SANDBOX).st_mode) if SANDBOX.is_absolute() else False
    except (OSError, RuntimeError):
        directory = False
    outside = directory and not SANDBOX.is_relative_to(_ROOT)
    gates = dict(absolute=SANDBOX.is_absolute(), plain_directory=directory, outside_checkout=outside,
                 empty=outside and not any(SANDBOX.iterdir()),
                 environment_equal=actual_env == _child_environment(SANDBOX),
                 user_site_disabled=sys.flags.no_user_site == 1)
    print("F5_BOOTSTRAP_ENV " + json.dumps({"group": _group, "gates": gates,
          "store_runtime_entry_removed": removed_store_entry}, sort_keys=True), flush=True)
    if not all(gates.values()):
        raise RuntimeError("F5_INVALID_CHILD_ENVIRONMENT")
    READ_ROOTS = _trusted_roots()
    raw_open, raw_start = os.open, threading.Thread.start
    os.open = open_fd
    threading.Thread.start = start_worker
    sys.addaudithook(guard)
    probes = _probe()
    print(sys.version, sys.platform, flush=True)
    print("BLOCKED LOCAL PROBES", dict(probes), flush=True)
    _ready = True
    control = _scratch_control()
    # The controls are reported separately; suite counters describe test behavior.
    effects.clear()
    module, name, _ = _GROUPS[_group]
    _trades_initializer = _pin_trades_initializer()
    threading.setprofile(profile)
    sys.setprofile(profile)
    profile_before = _profile_is_active(sys.getprofile(), threading.getprofile())
    try:
        if not profile_before:
            raise RuntimeError("F5_PROFILER_INACTIVE")
        suite = unittest.TestLoader().loadTestsFromTestCase(getattr(import_module(module), name))
        result = unittest.TextTestRunner(resultclass=_Results, verbosity=2).run(suite)
    finally:
        profile_after = _profile_is_active(sys.getprofile(), threading.getprofile())
        sys.setprofile(None)
        threading.setprofile(None)
        print("F5_PROFILER " + json.dumps(dict(group=_group, before=profile_before, after=profile_after,
              trades_init_count=_trades_init_count), sort_keys=True), flush=True)
    imported = _modules()
    unexpected = dict(attempts - probes)
    trades = sys.modules.get(_TRADES_MODULE)
    bases = vars(trades).get("_BASES") if trades is not None else None
    trades_initialized = type(bases) is dict and bases == {
        f"BINANCE:{asset}USDT": asset for asset in ("BTC", "ETH", "PENDLE", "FET")
    }
    for key, data in (("CALLS", calls), ("EFFECTS", effects), ("IMPORTS", imported)):
        print(_PREFIX[_group] + "_" + key + " " + json.dumps(data, sort_keys=True), flush=True)
    print("UNEXPECTED EVENTS", unexpected, flush=True)
    summary = dict(group=_group, pid=os.getpid(), ids=result.ids, count=result.testsRun, subcases=result.subcases,
                   fail=len(result.failures), error=len(result.errors), skip=len(result.skipped),
                   unexpected=unexpected, probes=dict(probes), scratch_control=control,
                   calls=dict(calls), effects=dict(effects), imports=imported, runtime_clean=not runtime,
                   fds_clean=not fds, threads_clean=not _workers(),
                   trades_initialized=trades_initialized, trades_init_count=_trades_init_count,
                   profile_intact=profile_before and profile_after,
                   expected_failures=len(result.expectedFailures), unexpected_successes=len(result.unexpectedSuccesses))
    print(_RESULT + json.dumps(summary, sort_keys=True), flush=True)
    _validate_summary(_group, summary)


def _validate_summary(group, result):
    nil = ("fail", "error", "skip", "expected_failures", "unexpected_successes")
    if (type(result) is not dict or result.get("group") != group or result.get("ids") != _ids(group)
            or type(result.get("count")) is not int or result["count"] != len(_ids(group))
            or type(result.get("subcases")) is not int or result["subcases"] <= 0
            or type(result.get("pid")) is not int or result["pid"] <= 0
            or any(type(result.get(k)) is not int or result[k] != 0 for k in nil)
            or result.get("unexpected") != {} or result.get("probes") != _PROBES
            or not all(result.get(k) is True for k in ("runtime_clean", "fds_clean", "threads_clean",
                                                       "profile_intact", "trades_initialized"))
            or type(result.get("trades_init_count")) is not int
            or result["trades_init_count"] != int(_cpython_311())
            or type(result.get("imports")) is not list
            or not all(type(name) is str and name in _allowlist(group) for name in result["imports"])):
        raise ValueError("F5_CHILD_RESULT_INVALID")
    for kind in ("calls", "effects", "scratch_control"):
        counter = result.get(kind)
        if type(counter) is not dict or not counter or any(type(n) is not int or n < 0 for n in counter.values()):
            raise ValueError("F5_CHILD_COUNTERS_INVALID")
    if (any(result["calls"].get(k, 0) for k in ("network_get_json", "prohibited_f5"))
            or any(result["calls"].get(k, 0) <= 0 for k in
                   ("crypto_radar.report._build_report_core", "test_incremental_delivery.sqlite_projection"))
            or any(result["effects"].get(k, 0) <= 0 for k in ("legacy_threads", "sqlite_connects"))
            or any(result["scratch_control"].get(k, 0) <= 0 for k in
                   ("scratch_write_opens", "scratch_read_opens", "scratch_mutations"))):
        raise ValueError("F5_CHILD_COUNTERS_INVALID")
    return result


def _checked_result(group, raw, returncode, *, timed_out=False):
    if timed_out:
        raise ValueError("F5_CHILD_TIMEOUT")
    if len(raw) > _MAX_LOG:
        raise ValueError("F5_CHILD_LOG_LIMIT")
    text = raw.decode("utf-8", errors="strict")
    candidates = [line[len(_RESULT):] for line in text.splitlines() if line.startswith(_RESULT)]
    if returncode != 0:
        raise ValueError("F5_CHILD_EXIT")
    if len(candidates) != 1 or not text.rstrip().endswith(_RESULT + candidates[0]):
        raise ValueError("F5_CHILD_MISSING_OR_DUPLICATE_RESULT")
    return _validate_summary(group, json.loads(candidates[0]))


def _echo(raw, scratch_dir):
    if len(raw) > _MAX_LOG:
        print("F5_CHILD_LOG_LIMIT", flush=True)
        return
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        print("F5_CHILD_LOG_INVALID_UTF8", flush=True)
        return
    for path, marker in ((scratch_dir, "<scratch>"), (_ROOT, "<checkout>"), (Path(sys.base_prefix), "<python>")):
        for value in {str(path), path.as_posix()}:
            text = text.replace(value, marker)
    text = re.sub(r"(?:gh[pousr]_[a-zA-Z0-9]{25,}|github_pat_[a-zA-Z0-9_]{30,}|"
                  r"sk-(?:proj-)?[a-zA-Z0-9_-]{25,}|AKIA[0-9A-Z]{16})", "<redacted>", text)
    print(text, end="" if text.endswith("\n") else "\n", flush=True)


class _IsolatedProxy(unittest.TestCase):
    def __init__(self, group):
        super().__init__("runTest")
        self.group = group

    def id(self):
        return f"{_GROUPS[self.group][0]}.isolated_{self.group}"

    __str__ = id

    def runTest(self):
        if _ready:
            raise RuntimeError("F5_PROXY_IN_CHILD")
        executable = Path(sys.executable).absolute()
        if not executable.is_file():
            raise RuntimeError("F5_PYTHON_MISSING")
        temp = Path(tempfile.gettempdir()).resolve(strict=True)
        if temp.is_relative_to(_ROOT):
            raise RuntimeError("F5_SCRATCH_IN_CHECKOUT")
        with tempfile.TemporaryDirectory(prefix=f"f5-{self.group}-", dir=temp) as directory:
            path = Path(directory)
            if path.parent != temp or not S_ISDIR(_plain(path).st_mode) or any(path.iterdir()):
                raise RuntimeError("F5_INVALID_SCRATCH")
            try:
                completed = subprocess.run(
                    [str(executable), "-B", "-u", "-c", _BOOTSTRAP, self.group, str(path)],
                    cwd=_ROOT, env=_child_environment(path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    executable=str(executable), timeout=120, shell=False, check=False,
                )
            except subprocess.TimeoutExpired as exc:
                _echo(exc.output or b"", path)
                _checked_result(self.group, b"", None, timed_out=True)
                raise
            _echo(completed.stdout, path)
            result = _checked_result(self.group, completed.stdout, completed.returncode)
            if any(path.iterdir()):
                raise RuntimeError("F5_CHILD_SCRATCH_RESIDUE")
            print("F5_CI_PROXY " + json.dumps({"id": self.id(), "group": self.group, "pid": result["pid"],
                                               "exit_code": completed.returncode, "scratch_empty": True,
                                               "log_bytes": len(completed.stdout)}, sort_keys=True), flush=True)
        if path.exists():
            raise RuntimeError("F5_PARENT_CLEANUP_FAILURE")


def _discovered_ids(suite):
    for case in suite:
        if isinstance(case, unittest.TestSuite):
            yield from _discovered_ids(case)
        else:
            yield case.id()


def isolated_suite(group, standard_tests):
    if _ready or group not in _GROUPS or list(_discovered_ids(standard_tests)) != _ids(group):
        raise ValueError("F5_DISCOVERY_DIVERGENT")
    return unittest.TestSuite([_IsolatedProxy(group)])
