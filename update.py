#!/usr/bin/env python3
"""Update and redeploy the stack.

Default: deploy the submodule commits pinned by the deployment repo.
--latest: deploy the newest commit on each submodule's tracked branch.
"""
import argparse
import fcntl
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".last-deployed"


def run(*cmd, capture=False):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # never hang in cron
    result = subprocess.run(cmd, cwd=ROOT, env=env, check=True,
                            text=True, capture_output=capture)
    return result.stdout if capture else None


def current_version():
    return (run("git", "rev-parse", "HEAD", capture=True)
            + run("git", "submodule", "status", "--recursive", capture=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--latest", action="store_true",
                        help="follow submodule branches instead of pinned commits")
    parser.add_argument("--force", action="store_true",
                        help="redeploy even if nothing changed")
    args = parser.parse_args()

    if (ROOT / ".pause").exists() and not args.force:
        return  # a test game is running

    with open(ROOT / ".update.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another update is already running.")
            return

        run("git", "pull", "--ff-only")
        run("git", "submodule", "sync", "--recursive")
        update = ["git", "submodule", "update", "--init", "--recursive"]
        if args.latest:
            update.append("--remote")
        run(*update)

        version = current_version()
        if not args.force and STATE.exists() and STATE.read_text() == version:
            return  # nothing new

        print(f"Deploying:\n{version}", flush=True)
        run("docker", "compose", "up", "-d", "--build")
        run("docker", "compose", "restart", "web")
        STATE.write_text(version)  # only after success, so failures retry


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"Failed ({e.returncode}): {' '.join(e.cmd)}\n{e.stderr or ''}")
