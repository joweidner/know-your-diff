"""Quiz a frozen index snapshot and check the same snapshot at commit time."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def git(*args):
    # Keep Git's GIT_INDEX_FILE. A path-limited commit can use a temporary index.
    return subprocess.run(
        ["git", "--no-pager", "--no-replace-objects", "-c", "core.fsmonitor=false", *args],
        check=True, stdout=subprocess.PIPE, input=b"",
    ).stdout.rstrip(b"\n")


def snapshot():
    tree = git("write-tree").decode("ascii")
    head = subprocess.run(
        ["git", "--no-replace-objects", "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],
        stdout=subprocess.PIPE, check=False,
    )
    if head.returncode == 0:
        parent = head.stdout.strip().decode("ascii")
        base = git("rev-parse", "--verify", parent + "^{tree}").decode("ascii")
    else:
        # A broken HEAD must not silently turn into an initial commit.
        branch = os.fsdecode(git("symbolic-ref", "--quiet", "HEAD"))
        present = subprocess.run(["git", "show-ref", "--verify", "--quiet", branch])
        if head.returncode != 1 or present.returncode != 1:
            raise SystemExit("Proctor could not verify the current commit.")
        parent = "unborn"
        base = git("hash-object", "-t", "tree", "-w", "--stdin").decode("ascii")
    digest = hashlib.sha256(f"proctor-local-v1 {parent} {tree}".encode("ascii")).hexdigest()
    return base, tree, digest


def read_pass(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SystemExit("Proctor requires a regular pass file in Git's private directory.")
    try:
        with path.open("rb") as stream:
            return stream.read(128)
    except FileNotFoundError:
        return b""


def save_pass(path, record):
    # Replace atomically, without dereferencing any existing destination link.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".proctor-", delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(record)
            out.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("review", help="show the exact pending patch and its review ID")
    commands.add_parser("check", help="enforce the quiz for the proposed commit")
    commands.add_parser("pass", help="record a completed quiz").add_argument("review_id")
    args = parser.parse_args()

    base, tree, review_id = snapshot()
    if base == tree:
        if args.action == "pass":
            raise SystemExit("No staged changes to approve.")
        if args.action == "review":
            print("No staged changes to quiz.")
        return

    if args.action == "review":
        print(f"Review ID {review_id}", flush=True)
        subprocess.run(
            ["git", "--no-pager", "--no-replace-objects", "diff", "--no-color",
             "--no-relative", "--no-ext-diff", "--no-textconv", "--ignore-submodules=none",
             "--submodule=short", "--stat", "--patch", base, tree, "--"],
            check=True,
        )
        return

    marker = Path(os.fsdecode(git("rev-parse", "--absolute-git-dir"))) / "proctor-local.pass"
    previous = read_pass(marker)
    record = f"proctor-local-v1 {review_id}\n".encode("ascii")
    if args.action == "pass":
        if args.review_id != review_id:
            raise SystemExit("HEAD or the staged files changed. Review the new snapshot first.")
        if previous and not re.fullmatch(rb"proctor-local-v1 [0-9a-f]{64}\n", previous):
            raise SystemExit("Proctor found an unfamiliar file at its pass location.")
        save_pass(marker, record)
        print(f"Quiz passed for {review_id[:12]}.")
    elif previous != record:
        raise SystemExit(
            "Proctor blocked this commit. Quiz the staged changes with $proctor-local "
            "in Codex or /proctor-local in Claude Code, then retry. "
            "For a partial commit, stage exactly the intended files first."
        )


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Proctor could not verify this snapshot. {error}")
