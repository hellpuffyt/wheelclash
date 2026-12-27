# Engineering journal

Decisions, rejected approaches, mistakes and evidence for version 0.1.0, December 2026.

## 1. Is there room for this tool?

**The problem is reported by many people.**
[pip #4625](https://github.com/pypa/pip/issues/4625) is open since 2017. In February 2024 somebody asked
there how anyone would know that this had happened. [uv #16546](https://github.com/astral-sh/uv/issues/16546)
asks for an error, and [uv #17645](https://github.com/astral-sh/uv/issues/17645) describes `typer` losing its
files when `typer-slim` was removed. The text of
[uv pull request #13437](https://github.com/astral-sh/uv/pull/13437) says: "We regularly get confusing bug
reports". The vote counts are low, and section 5 found no case on one Mac.

**The search for rivals** was repeated on 24 December 2026, before any code was written:

- GitHub repositories, 52 different queries, listed at the end of this file. The first 20 were sent as exact
  phrases, which finds little, so most of them were repeated as separate words.
- GitHub code search, six queries for the logic itself. One of them failed with a server error.
- All 977,093 names on PyPI, filtered by a pattern for clash, collision, clobber, overwrite, conflict,
  doctor, verify and similar words. The descriptions of 18 matches were read.
- Five web searches.

| Project | What was read | Difference |
|---|---|---|
| [uv's preview warning](https://github.com/astral-sh/uv/pull/13437) | description, issue comments, run | Only while one command installs both packages |
| [wheel-collision-check](https://github.com/maomao-1937/wheel-collision-check) | README, partly | 2 to 20 wheel files, before an install |
| [import-fork](https://github.com/itzjk/import-fork) | README, partly | Wheels that compete for an import without sharing a file |
| [ModuleGuard](https://github.com/ZJU-SEC/ModuleGuard) | README, partly | Research code that predicts conflicts from package data |
| [detect-shadowed-modules](https://pypi.org/project/detect-shadowed-modules/) | summary | The same folder name in several places on Python's path |
| [pyverify](https://pypi.org/project/pyverify/) | description | One package against its own list. Needs Distutils2, which is long gone |
| [`conda doctor`](https://github.com/conda/conda/tree/main/conda/plugins/subcommands/doctor/health_checks) | source of the checks for missing and altered files | Reads conda's own lists, so it does not see packages that pip installed. Not run |
| Several "doctor" tools for environments | summaries | Versions, paths, drivers or `.env` files |

None of them reads an existing environment and names the owner of the copy on the disk. "None found" is a
statement about these searches, not about the world. pip or uv could add this to their own `check` command.

**The name** `wheelclash` returned nothing on PyPI or in GitHub repository names on that day.

## 2. Decisions

| Question | Decision |
|---|---|
| `importlib.metadata` or `RECORD` | `RECORD`. `files()` leaves out files that no longer exist, which are half of the question |
| Identical shared files | A note. uv took its first warning back because it fired on too many real packages, and it is still off by default |
| A file that only one package claims, with another size | A note. In section 5 all of these were changed for reasons that have nothing to do with a clash |
| Hash every file | No. Only shared files need it to name a winner. For the rest the size is compared |
| A file that is gone | Damage, even when nobody else claims it, because after an uninstall the other list is gone too. The report says that it cannot tell who deleted it |
| Damage and unchecked things at once | Exit code 1. The report says that it is not complete |
| Packages that conda or a distribution manages | Their `RECORD` counts against other packages. Their own differences are not judged, because the manager has its own list and may leave files out on purpose. Such an environment never gets exit code 0 |
| One project recorded twice | "Not checked". It is a stale record, not a clash of two packages |
| Upper and lower case | The disk is asked by looking up a folder under its swapped name. Nothing is written for that |
| Paths outside the environment | Never opened. A `RECORD` is data and can name any file |
| A file that is itself a link | Followed, because uv's `--link-mode symlink` installs files that way. A linked folder that leads out is not followed |
| Metadata that is a link or a pipe | Not opened if it is a pipe or leads outside. uv's symlink mode links `METADATA` and `.pth` files to its cache, so for these two an outside link is no alarm |
| A `RECORD` that does not list itself | "Not checked": it was probably cut off |
| Harmless or intended overlaps | Exit code 1 stays strict, because a guess by name would be wrong for some. `--ignore` moves chosen paths to the notes |
| Several Python versions in one folder | Refused with a list. Mixing them would make every `bin/pip` a clash |
| Print a repair command | No. The report gives names only. A package name from a stranger does not belong in a line that people paste into a shell |

Left out: repairing, checking before an install, and a forecast of what an uninstall would delete.

## 3. Mistakes

- The first version reported ten packages of Apple's Python as "not checked". Apple keeps compiled files in
  a separate cache folder, outside the environment and not in `__pycache__`. Compiled files without a hash
  are now ignored wherever they are. An independent calculation (section 5) pointed at it.
- The script for section 4 first looked for the wrong words in uv's output. It would have reported "no
  warning" in every case. The words now come from a warning that uv really printed.
- A fault survived in the first run: deleting a line that escaped the DEL character in JSON changed nothing.
  Python's `json` module already does it, so the line was removed. Two more survived because the tests were
  too kind to damaged hashes and to compiled files with a hash. Both tests were made stricter.
- An independent review of the first finished version found four things that contradicted the documents: a
  pipe in the metadata blocked the program, a linked `RECORD` or `METADATA` showed lines of an outside file, a
  `RECORD` cut at a line end gave exit code 0, and outside paths were looked up before they were refused. All
  four have a test and a fault now, but the check for a cut `RECORD` catches only a few cuts, because the row it
  looks for stands near the top. The review also found the wrong repair advice for `--target` folders and
  for shared files that are gone while both packages are installed.
- A second review found that `--ignore 'tests/*'` also hid `tests/../alpha/core.py`, a spelling that uv keeps. The
  pattern is now compared with the place that a row points to.
- `tools/faults.py` did not check that the tests pass without a fault. It does now.
- A mistake in the design would have been to say "reinstall the package that lost". That only turns the
  damage around. The advice is to keep one, remove the rest and then reinstall the one that stays.

## 4. Real packages

`tools/real_packages.py` ran on 24 and 25 December 2026 on a Mac with Apple silicon, Python 3.12, pip 26.3.1 and
uv 0.12.15. Each pair was installed in both orders with each installer, one after the other, then the second
was uninstalled, then the first was reinstalled. After that, uv installed both in one command.

| Pair | Same files | Different | Gone from the one that stays, pip (uv) |
|---|---|---|---|
| tach 0.35.3, dtach 0.31.2 | 40 | 23 | 40 of 49 (50), or 40 of 47 (48) |
| opencv-python, opencv-python-headless, 5.1.0.95 | 57 | 3 | 57 of 65 (66) for either |
| opencv-contrib-python-headless, opencv-python-headless, 5.1.0.95 | 57 | 6 | 57 of 147 (148), or 57 of 65 (66) |
| typer, typer-slim, 0.21.1 | 17 | 0 | 17 of 25 (26), or 17 of 24 (25) |

- When installed one after the other, the copy on the disk was always from the second one.
- Exit codes, over all pairs, orders and installers:

| State | Times | wheelclash | `pip check` | `uv pip check` | `import` |
|---|---|---|---|---|---|
| Both installed, different contents | 15 | 1 | 0 | 0 | works |
| Both installed, identical contents (typer) | 5 | 0, with a note | 0 | 0 | works |
| One uninstalled | 16 | 1 | 0 | 0 | fails in 14, works in 2 |
| The other one reinstalled | 16 | 0 | 0 | 0 | works |

- `import cv2` still worked in two broken cases, both times with 57 of the files of
  `opencv-contrib-python-headless` gone. A test that only imports the package would have missed it.
- uv's preview check was on in every uv install. It never warned when the packages came one after the other
  (8 of 8). In one command it warned for the three pairs with different contents, not for typer.
- `typer-slim` is history: 0.24.0, the latest, contains no copy of typer any more and only depends on it. The
  pair above uses 0.21.1 of both, from the time of the uv issue.

**Other cases, tried once by hand on the same day**

- uv with `--link-mode symlink`: the same 23 files are reported.
- A conda environment made with micromamba (Python 3.12, 27 conda packages): exit code 2, and no false
  damage. After pip put another version of `packaging` over conda's: "recorded twice", exit code 2.
- `pip install --target`: exit code 2 if a package has commands. pip records them outside the target folder.

## 5. Environments that were already there

Read only, on 24 and 25 December 2026: every `site-packages` folder up to eight levels below the home folder of one
Mac, and those of Homebrew. Desktop, Documents and cloud folders were left out, so that nothing would be
downloaded. Nothing in these environments was made for this test.

| | |
|---|---|
| Environments with packages | 129 |
| Packages, files | 4,609 packages with a `RECORD`, 637,501 files |
| Exit code 0 / 1 / 2 | 120 / 0 / 9 |
| With identical shared files | 1 (four small groups of files in one family of packages) |
| With a file that changed its size | 8 |
| Time for all | 28 seconds on the first run, 132 on a busier machine |

- The nine with exit code 2 have packages without a `RECORD`. All nine belong to Homebrew.
- The changed files are pip's own command scripts in seven environments, and signed native code in one bundled
  Python. As an alarm, all of them would have been false.
- **Second opinion.** A separate script, written with `importlib.metadata` and plain path joins, counted
  shared, missing and all files again. It agreed on 128 of 129 environments. The other one is Apple's Python
  (section 3): the 868 extra rows, five of them missing, are compiled files that wheelclash ignores on purpose.

No damage was found, so this measures false alarms and says nothing about how many real cases it would find.
One person's Mac is a small sample. The counting script is not in the repository, because its input is a list of
private paths. The numbers were the same again on 26 December, after the changes from the review.

## 6. Tests

73 tests, run on this Mac on 27 December 2026, on the last commit that changed the program or the tests. One of
the tests uses the real pip and two the real uv, all offline.

```text
Python 3.10.21
73 passed in 4.27s
Python 3.11.4
73 passed in 3.72s
Python 3.12.14
73 passed in 3.02s
Python 3.13.15
73 passed in 3.62s
Python 3.14.7
73 passed in 3.23s
Python 3.15.3
73 passed in 3.42s
```

`tools/faults.py` puts 50 faults into copies of the program, one at a time. All 50 are noticed. Faults that
nobody thought of are not in that list. Coverage was not measured.

## 7. Not proven

- **Windows beyond CI.** The first run there, on 27 December 2026, failed in four tests that were wrong about Windows: two
  about upper and lower case, and two that got a name of 200,000 letters. The program was not changed. Tests with
  symbolic links and pipes are skipped there. The numbers above are from one Mac.
  The remark about `.exe` files in the README comes from pip's source (`distlib/scripts.py`), not from a run.
- **A case-sensitive disk** was only simulated in the tests. This Mac's disk ignores case.
- **Real Debian and Fedora systems** were not tried. Their packages usually lack a `RECORD`, which gives exit
  code 2. Homebrew behaves that way and was tried.
- **The real pairs of section 4 except tach and dtach** were not installed again after the changes from the review.
- **`conda doctor`** was read, not run. A clash between a conda package and a pip package was only tested with
  a made-up environment.
- **Poetry, PDM and other installers** were not tried on purpose. They write the same `RECORD`.
- **How often this fault happens to other people** is not known.

## 8. The queries of section 1

wheelclash; python package file conflict; site-packages conflict; site-packages collision; RECORD
site-packages overwritten; pip file conflicts; installed packages overwrite files python; pip check missing
files; verify installed packages RECORD; python environment integrity; pip verify RECORD hash; clobbered
files pip; duplicate files site-packages; module conflicts python packages; venv doctor; python environment
audit files; wheel collision; namespace clobber python; pip-check files; dist-info RECORD verify;
site-packages overwritten; pip clobber; site-packages duplicate files; python module conflicts packages;
site-packages audit; wheel file collision; namespace package clobber; dist-info RECORD; verify pip installed
hashes; site-packages verify; site-packages doctor; pip debsums; python installed files owner; pip files
overwritten packages; python packages same files; package file ownership python; python shared files
packages environment; pip broken install detect; python environment doctor; virtualenv doctor; venv
integrity; python package integrity installed; pip reinstall broken packages; importlib metadata files
check; module name collision python; import name collision; shadowed packages python; opencv conflict
detect; venv health check; wheel conflict; python env check conflicts files; pip uninstall removes files.
