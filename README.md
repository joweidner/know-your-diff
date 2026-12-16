# Proctor Local

Before a normal Git commit, explain the staged change in your own words. Codex or Claude Code asks one question at a time and revisits anything you missed. Git checks that you passed for exactly the code it is about to commit.

## Enable it in one repository

Use macOS or Linux with Git 2.31+ and Python 3.9+ on your PATH. From this folder, run the installer with the root of your target checkout.

```sh
python3 -I install.py "/path/to/your/repository"
```

The default is Codex. Add `--agent claude` for Claude Code or `--agent both` for both. The installer stops if a different pre-commit hook, a custom `core.hooksPath`, or conflicting skill files are present. Repeating the same install is safe.

## Use it

1. Stage the changes you want to commit. For partial staging, review the selection with `git diff --cached`.
2. In that checkout, ask Codex to **“Use $proctor-local to quiz me on the staged changes”** or type `/proctor-local` in Claude Code. If the skill is missing, reopen the project. You can also ask the agent to read the installed `SKILL.md` directly.
3. Answer in your own words. You might be asked to trace an input, explain a tradeoff or predict how a test would fail. Once you pass, commit as usual. If you already asked the agent to commit, it can retry for you.

A terminal commit without a matching pass stops and prints the skill name. The terminal runs the check, and the interview happens in your coding agent. Stage the full intended change before the quiz, particularly if you usually commit with `-a` or a list of paths.

## What runs and what gets stored

- The installer adds [a small shell hook](hooks/pre-commit) and [a Python helper](hooks/proctor-local.py) under Git's hooks directory. It copies [the quiz instructions](skills/proctor-local/SKILL.md) into `.agents/skills/proctor-local/` or `.claude/skills/proctor-local/`. A scoped `.gitignore` keeps those local files out of normal staging. Agent permissions, Git configuration and global settings stay under your control.
- The helper captures Git's proposed tree, compares it with the current commit and shows the resulting patch to the agent. It checks the original review ID again before recording a pass. A changed parent or changed index requires another review. Unstaged edits leave a pass valid. A commit with no staged content changes needs no quiz.
- The only quiz record is a fingerprint in the worktree's private Git directory, `proctor-local.pass`. The scripts use local Git and the Python standard library. The conversation and patch follow your coding agent's usual data handling. The helper keeps no answers or history.
- Linked worktrees share Git hooks. Run the installer in each checkout where you want the skill available. Each worktree has its own pass record.

This is a personal learning aid. The agent grades the answers and can write the pass. Anyone with local write access can also change the record or bypass a local hook. The check covers ordinary commits that run Git's pre-commit hook. It does not enforce pushes, server-side merges or other people's clones.

## Remove it

From this folder, run the following command with the same checkout path.

```sh
python3 -I install.py --uninstall "/path/to/your/repository"
```

This removes the shared hook and helper, the current checkout's matching skill files and its pass. Run removal in any other linked checkout to clear its local copies. If you edited the installed files, the installer stops so you can preserve your edits.

## Verify the code

Run `python3 -I tests/test_proctor.py -v` for integration tests in disposable Git repositories. The tests use local Git identities and never push.

Adapted from [Proctor 0.0.9](https://github.com/b6h5-dev/proctor-skill/tree/f684579215c2da2258842dc85ca437cfeecc7b56) under the [MIT license](LICENSE).
