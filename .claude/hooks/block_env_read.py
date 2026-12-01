"""PreToolUse hook: stop the agent from reading .env files. `.env.example` stays readable.

A guard against accidents, not a sandbox: a command that never names the file gets through.
"""

import json
import re
import sys
from fnmatch import fnmatch
from pathlib import PureWindowsPath

# `.env` and `.env.<anything>`, but not `.env.example`, `.environ` or `process.env`.
ENV_IN_COMMAND = re.compile(r"(?<!\w)\.env(?!\.example\b)(?![\w-])", re.IGNORECASE)


def is_env_file(path: str) -> bool:
    name = PureWindowsPath(path).name.lower()  # splits on both / and \
    return name != ".env.example" and (name == ".env" or name.startswith(".env."))


def reads_env(tool: str, args: dict) -> bool:
    if tool in ("Bash", "PowerShell"):
        return bool(ENV_IN_COMMAND.search(args.get("command", "")))
    if tool == "Grep":
        # A glob overrides .gitignore, so one that matches .env would search it.
        glob = args.get("glob", "")
        if glob and (fnmatch(".env", PureWindowsPath(glob).name) or ENV_IN_COMMAND.search(glob)):
            return True
    return is_env_file(args.get("file_path") or args.get("path") or "")


def main() -> None:
    event = json.load(sys.stdin)
    if reads_env(event.get("tool_name", ""), event.get("tool_input", {})):
        print("Blocked: reading .env is not allowed. Use .env.example instead.", file=sys.stderr)
        sys.exit(2)  # exit code 2 is what blocks the tool call


if __name__ == "__main__":
    main()
