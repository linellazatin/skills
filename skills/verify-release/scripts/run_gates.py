#!/usr/bin/env python3
"""Run named gates and jobs inside a verify-release base workspace.

Each entry (gate or job) is a named command. Every entry runs with the base
checkout as working directory and the base environment applied, writes
logs/<name>.log and logs/<name>.exit inside the base, and is reported in one
machine-readable JSON summary on stdout. Diagnostics go to stderr.

Exit codes: 0 all entries passed, 1 at least one entry failed or timed out,
2 usage or setup error.
"""
import argparse
import json
import os
import re
import shlex
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def die(code, message):
    print(f"run_gates: {message}", file=sys.stderr)
    sys.exit(code)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="run_gates.py",
        description="Run named gates/jobs inside a verify-release base; one JSON summary on stdout.",
        epilog=(
            "Example:\n"
            "  python3 run_gates.py --base /tmp/vr-base \\\n"
            "    --gate 'validate=npm run validate' \\\n"
            "    --gate 'audit=npm audit --json' --parallel 2 --timeout 1800\n"
            "\n"
            "Entries may also come from --spec FILE with JSON of the form\n"
            "  {\"gates\": [{\"name\": ..., \"command\": ..., \"timeout\": ...}],\n"
            "   \"jobs\":  [...]}."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--base", required=True, help="Base workspace (must contain logs/ or be creatable).")
    parser.add_argument("--gate", action="append", default=[], metavar="NAME=COMMAND",
                        help="Named gate, repeatable. Command is the part after the first '='.")
    parser.add_argument("--jobs", action="append", default=[], metavar="NAME=COMMAND",
                        help="Named live-journey job, repeatable (same runner, separate report namespace).")
    parser.add_argument("--spec", default=None,
                        help="JSON file with 'gates' and/or 'jobs' arrays (command as string or list).")
    parser.add_argument("--parallel", type=int, default=1, help="Concurrent entries (default: 1).")
    parser.add_argument("--timeout", type=float, default=None, help="Per-entry timeout in seconds (default: none).")
    parser.add_argument("--only", action="append", default=[], metavar="NAME",
                        help="Run only these names, repeatable; every name must exist.")
    parser.add_argument("--skip", action="append", default=[], metavar="NAME",
                        help="Skip these names, repeatable; every name must exist.")
    return parser.parse_args(argv)


def split_entry(spec, kind):
    name, sep, command = spec.partition("=")
    if not sep or not name or not command:
        die(2, f"{kind} entry expects NAME=COMMAND, got {spec!r}")
    if not NAME_RE.match(name):
        die(2, f"{kind} name {name!r} must match [A-Za-z0-9._-]+")
    return name, shlex.split(command)


def load_entries(args):
    gates, jobs = [], []
    if args.spec:
        try:
            data = json.loads(Path(args.spec).read_text())
        except (OSError, json.JSONDecodeError) as error:
            die(2, f"cannot read spec {args.spec}: {error}")
        for kind, target in (("gate", gates), ("job", jobs)):
            for item in data.get(kind + "s", []):
                if not isinstance(item, dict) or "name" not in item or "command" not in item:
                    die(2, f"spec {kind} entry needs 'name' and 'command': {item!r}")
                command = item["command"] if isinstance(item["command"], list) else shlex.split(item["command"])
                if not isinstance(command, list) or not command:
                    die(2, f"spec {kind} {item['name']!r}: command must be a string or nonempty list")
                target.append({"name": item["name"], "command": command,
                               "timeout": item.get("timeout", args.timeout)})
    for kind, target, specs in (("gate", gates, args.gate), ("job", jobs, args.jobs)):
        for spec in specs:
            name, command = split_entry(spec, kind)
            target.append({"name": name, "command": command, "timeout": args.timeout})
    return gates, jobs


def apply_filters(gates, jobs, args):
    names = [e["name"] for e in gates + jobs]
    if not names:
        die(2, "no gates or jobs specified")
    for flag, values in (("--only", args.only), ("--skip", args.skip)):
        for value in values:
            if value not in names:
                die(2, f"{flag} name not found: {value}")
    keep = set(names)
    for value in args.skip:
        keep.discard(value)
    if args.only:
        keep &= set(args.only)
    gates[:] = [e for e in gates if e["name"] in keep]
    jobs[:] = [e for e in jobs if e["name"] in keep]


def run_entry(base, checkout, env, entry):
    logs = base / "logs"
    log_path, exit_path = logs / f"{entry['name']}.log", logs / f"{entry['name']}.exit"
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def failure(code, error=None):
        exit_path.write_text(f"{code}\n")
        result = {"exit": code, "log": str(log_path), "exit_file": str(exit_path),
                  "started": started, "finished": now()}
        if error:
            result["error"] = error
        return result

    try:
        timed_out = False
        with open(log_path, "wb") as log:
            proc = subprocess.Popen(entry["command"], cwd=checkout,
                                    env=env, stdout=log, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout=entry["timeout"])
            except subprocess.TimeoutExpired:
                timed_out = True
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    proc.kill()
                code = 124
        result = failure(code)
        if timed_out:
            result["timed_out"] = True
        return result
    except FileNotFoundError as error:
        return failure(127, str(error))
    except Exception as error:
        return failure(126, str(error))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv=None):
    global base_env
    args = parse_args(argv)
    base = Path(args.base)
    if not base.is_dir():
        die(2, f"base directory not found: {base}")
    checkout = base / "checkout"
    if not checkout.is_dir():
        checkout = base
    (base / "logs").mkdir(exist_ok=True)
    env_file = base / "env.json"
    if env_file.is_file():
        try:
            env = {**os.environ, **json.loads(env_file.read_text())["env"]}
        except (json.JSONDecodeError, KeyError, TypeError):
            die(2, f"malformed base env.json: {env_file}")
    else:
        env = dict(os.environ)
    if args.parallel < 1:
        die(2, "--parallel must be at least 1")

    gates, jobs = load_entries(args)
    apply_filters(gates, jobs, args)
    seen = {}
    for entry in gates + jobs:
        if entry["name"] in seen:
            die(2, f"duplicate entry name: {entry['name']}")
        seen[entry["name"]] = True
        if entry["timeout"] is not None and entry["timeout"] <= 0:
            die(2, f"timeout for {entry['name']} must be positive")

    results = {"gates": {}, "jobs": {}}
    with ThreadPoolExecutor(max_workers=max(1, args.parallel)) as pool:
        futures = {
            pool.submit(run_entry, base, checkout, env, entry): (kind, entry)
            for kind, entries in (("gates", gates), ("jobs", jobs)) for entry in entries
        }
        for future in futures:
            kind, entry = futures[future]
            try:
                results[kind][entry["name"]] = future.result()
            except Exception as error:  # runner-level defect, keep summary valid
                results[kind][entry["name"]] = {"exit": 126, "error": str(error),
                                                 "log": None, "exit_file": None,
                                                 "started": None, "finished": now()}

    passed = all(r["exit"] == 0 for group in results.values() for r in group.values())
    summary = {"base": str(base), "status": "pass" if passed else "fail", **results}
    print(json.dumps(summary, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
