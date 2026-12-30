"""Start the Windows app, optionally fast-forwarding a dedicated Git checkout."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


APP_DIR = Path(__file__).resolve().parent


def run_git(*args, check=True, network=False):
    # Discard fetch output so a Git child process cannot hold its pipes open
    # after the startup timeout.
    output = subprocess.DEVNULL if network else subprocess.PIPE
    return subprocess.run(
        ["git", "-C", str(APP_DIR), *args],
        stdin=subprocess.DEVNULL,
        stdout=output,
        stderr=output,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=8 if network else 5,
        check=check,
    )


def report_update(message):
    if sys.stderr is not None:
        print(f"ScheduleBuilder update: {message}", file=sys.stderr)


def update_from_origin():
    if not (APP_DIR / ".git").exists() or not shutil.which("git"):
        return

    try:
        enabled = run_git("config", "--local", "--bool", "--get", "schedulebuilder.autoupdate", check=False)
        if enabled.stdout.strip() != "true":
            return
        if run_git("branch", "--show-current").stdout.strip() != "master":
            report_update("Skipped because this checkout is on a different branch.")
            return
        if run_git("status", "--porcelain", "--untracked-files=no").stdout.strip():
            report_update("Skipped because this checkout has local changes to tracked files.")
            return

        run_git(
            "-c", "credential.interactive=false",
            "-c", "http.lowSpeedLimit=1",
            "-c", "http.lowSpeedTime=5",
            "fetch", "--no-tags", "--no-recurse-submodules", "origin",
            "refs/heads/master:refs/remotes/origin/master",
            network=True,
        )
        result = run_git(
            "merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", "refs/remotes/origin/master"
        )
        if result.stdout.strip():
            report_update(result.stdout.strip())
    except (OSError, subprocess.SubprocessError) as error:
        detail = getattr(error, "stderr", None)
        report_update(f"Opening the installed copy. {detail.strip() if detail else error}")


def main():
    update_from_origin()

    # Import the GUI after updating so it uses the newly checked-out files.
    from schedule_builder.gui import main as run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
