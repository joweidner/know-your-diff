"""Install or remove Proctor Local in one Git clone. Requires Python 3.9+."""

import argparse
from pathlib import Path
import os
import re
import stat
import subprocess
import sys


SOURCE = Path(__file__).resolve().parent
SKILL = Path("skills/proctor-local")
AGENTS = {"codex": ".agents", "claude": ".claude"}
IGNORE = b"# Proctor Local (private to this checkout)\n/.gitignore\n/SKILL.md\n"


def git(*args):
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *args],
        stdout=subprocess.PIPE, check=True,
    ).stdout.rstrip(b"\n")


def git_directory(option):
    return Path(os.fsdecode(git("rev-parse", "--path-format=absolute", option)))


def check_path(path):
    # Never follow a project-provided link while installing or removing files.
    for parent in path.parents:
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise SystemExit(f"Unsafe installation directory: {parent}")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SystemExit(f"Expected a regular file: {path}")


def installed_files(root, common, agents, remove):
    targets = {}
    for agent in agents:
        folder = root / AGENTS[agent] / SKILL
        ignore = folder / ".gitignore"
        skill = folder / "SKILL.md"
        check_path(ignore)
        check_path(skill)
        if remove and not ignore.exists():
            continue
        if git("ls-files", "-z", "--", str(folder.relative_to(root))):
            raise SystemExit(f"Refusing to modify a tracked skill directory: {folder}")
        if not remove and folder.exists() and not ignore.exists():
            raise SystemExit(f"An existing skill occupies {folder}.")
        targets[ignore] = IGNORE
        targets[skill] = (SOURCE / SKILL / "SKILL.md").read_bytes()

    # Install the hook last so an interrupted setup cannot activate a missing helper.
    for name in ("proctor-local.py", "pre-commit"):
        targets[common / "hooks" / name] = (SOURCE / "hooks" / name).read_bytes()
    for target, content in targets.items():
        check_path(target)
        if target.exists() and target.read_bytes() != content:
            raise SystemExit(f"File already exists with different contents: {target}")
    return targets


def install(targets):
    created = []
    folders = []
    try:
        for target, data in targets.items():
            if target.exists():
                if target.name == "pre-commit" and not os.access(target, os.X_OK):
                    raise SystemExit(f"The existing hook is disabled: {target}")
                continue
            for parent in reversed(target.parents):
                if not parent.exists():
                    parent.mkdir()
                    folders.append(parent)
            with target.open("xb") as stream:
                created.append(target)
                stream.write(data)
            if target.name == "pre-commit":
                target.chmod(stat.S_IRWXU)
                if not os.access(target, os.X_OK):
                    raise SystemExit(f"Git cannot execute {target}.")
    except BaseException:
        for target in reversed(created):
            target.unlink(missing_ok=True)
        for folder in reversed(folders):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        raise


def uninstall(targets, git_dir):
    marker = git_dir / "proctor-local.pass"
    check_path(marker)
    if marker.exists() and not re.fullmatch(rb"proctor-local-v1 [0-9a-f]{64}\n", marker.read_bytes()):
        raise SystemExit(f"Unexpected pass file: {marker}")
    for path in reversed(targets):
        path.unlink(missing_ok=True)
        if path.name == ".gitignore":
            # Keep any user-created files and their containing directory.
            if path.parent.is_dir() and not any(path.parent.iterdir()):
                path.parent.rmdir()
    marker.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="root of the target checkout")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--agent", choices=["codex", "claude", "both"], default="codex")
    options.add_argument("--uninstall", action="store_true", help="remove the installed files")
    args = parser.parse_args()

    root = args.repo.resolve(strict=True)
    os.chdir(root)
    if (root / ".git").is_symlink() or git_directory("--show-toplevel") != root:
        raise SystemExit("Choose the root of a Git checkout with a regular Git directory.")
    configured = subprocess.run(["git", "config", "--get", "core.hooksPath"],
                                stdout=subprocess.DEVNULL)
    if configured.returncode != 1:
        raise SystemExit("Cannot manage hooks here. Check the custom core.hooksPath setting.")

    common = git_directory("--git-common-dir")
    git_dir = git_directory("--absolute-git-dir")
    agents = list(AGENTS) if args.uninstall or args.agent == "both" else [args.agent]
    targets = installed_files(root, common, agents, args.uninstall)
    if args.uninstall:
        uninstall(targets, git_dir)
        print(f"Removed the Proctor Local hook and matching skill files from {root}.")
    else:
        install(targets)
        print(f"Proctor Local is enabled for {root}.")
        print("Git shares the hook across linked worktrees. Skills live in this checkout.")
        if "codex" in agents:
            print("Codex: $proctor-local")
        if "claude" in agents:
            print("Claude Code: /proctor-local")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Could not finish setup. {error}")
