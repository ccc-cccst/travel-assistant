"""Install, inspect or run ShortTrip with the verified eleven-city profile."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from .install import DATABASE, DEFAULT_INSTALL, PROJECT, SOURCE, checked_file, install, verify_profile


def configuration(installation):
    installation = installation.resolve()
    profile = installation / "sandbox_profiles" / SOURCE["profile"]
    verify_profile(profile)
    catalog = checked_file(installation, "catalog_v1_1_20261022/catalog.sqlite3", SOURCE["catalog_sha256"])
    return {
        "CHINATRAVEL_PROFILE": "expanded11",
        "CHINATRAVEL_DATABASE_ROOT": str(profile / DATABASE),
        "CT_SANDBOX_PROFILE_ROOT": str(profile),
        "CT_CATALOG_PATH": str(catalog),
        "CT_DYNAMIC_MODE": "snapshot",
        "CT_FLIGHT_REFERENCE_ROOT": str(installation / "observations/flight_20261116"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_INSTALL)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("install", help="Import the pinned upstream zip")
    setup.add_argument("archive", type=Path)
    commands.add_parser("info", help="Verify evidence and show selected paths")
    tool = commands.add_parser("tool", help="Run a read-only sandbox query")
    tool.add_argument("name", choices=(
        "catalog_list", "catalog_search", "catalog_entity", "catalog_preflight",
        "reference_search", "intercity_search", "goto",
    ))
    tool.add_argument("arguments", help="JSON object or path to a JSON file")
    run = commands.add_parser("run", help="Run an existing Python entry with this profile")
    run.add_argument("python_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    if args.command == "install":
        result = install(args.archive, args.data)
    else:
        env = configuration(args.data)
        if args.command == "info":
            result = env
        elif args.command == "run":
            command = args.python_args
            if command[:1] == ["--"]:
                command = command[1:]
            if not command:
                parser.error("run expects Python arguments after --")
            return subprocess.call([sys.executable, "-X", "utf8", *command],
                                   cwd=PROJECT, env={**os.environ, **env})
        else:
            os.environ.update(env)
            from .sandbox_adapter import Sandbox

            raw = args.arguments
            if not raw.lstrip().startswith("{"):
                raw = Path(raw).read_text(encoding="utf-8-sig")
            arguments = json.loads(raw)
            if not isinstance(arguments, dict):
                parser.error("tool arguments must be a JSON object")
            result = getattr(Sandbox("G3"), args.name)(**arguments)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
