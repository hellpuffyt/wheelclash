# wheelclash

Two Python packages can contain the same file: the last one installed wins without an error, removing
one deletes the other's files too, and `pip check` still says that everything is fine. wheelclash shows
which installed packages did that to each other, and what is broken now.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/after-uninstall-dark.png">
  <img src="docs/images/after-uninstall-light.png" width="760" alt="Terminal: pip check prints No broken requirements found. Then wheelclash prints DAMAGE FOUND: tach 0.35.3 is damaged, 40 of its 49 files are gone, among them tach/__init__.py. Repair: reinstall tach (with pip: --force-reinstall --no-deps). The exit code is 1.">
</picture>

Here `tach` and `dtach` were installed, and then `dtach` was uninstalled. `import tach.cli` fails.

It only reads. It writes nothing, opens no connection, and imports or runs nothing from the environment.
The pictures show real output, drawn by a script. [docs/images](docs/images/README.md) has the commands.

## Install

You need Python 3.10 or later. There are no other dependencies. The package is not on PyPI.

```sh
git clone https://github.com/hellpuffyt/wheelclash.git
cd wheelclash
python3 -m venv .venv
. .venv/bin/activate
pip install .
```

On Windows, use `py` if `python3` is not found, and activate with `.venv\Scripts\activate`.

Then give it any environment. It does not have to be installed there:

```sh
wheelclash /path/to/project/.venv
```

## A 60-second example

Make an environment with two real packages that share files:

```sh
python3 -m venv demo
demo/bin/pip install tach==0.35.3
demo/bin/pip install dtach==0.31.2
wheelclash demo
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/both-installed-dark.png">
  <img src="docs/images/both-installed-light.png" width="760" alt="Terminal output of wheelclash while both packages are installed. dtach 0.31.2 and tach 0.35.3 installed the same 40 files: 17 identical, 23 different, and the files listed are from dtach. tach is damaged: 23 of these files are not its own. Repair: keep one, uninstall the rest, then reinstall the one you keep.">
</picture>

Now uninstall one of them, and the other loses 40 files:

```sh
demo/bin/pip uninstall -y dtach
wheelclash demo
```

```text
DAMAGE FOUND in demo (17 packages, 2113 files)

tach 0.35.3 is damaged: 40 of its 49 files are gone
    ../../../bin/tach
    tach/__init__.py
    tach/__main__.py
    tach/cache/__init__.py
    tach/cache/access.py
    and 35 more
  Repair: reinstall tach (with pip: --force-reinstall --no-deps).

Gone means deleted by hand or by uninstalling a package with the same files.
```

(Printed with Python 3.15. The totals in the first line depend on the versions of Python and pip.)

`demo/bin/pip install --force-reinstall --no-deps tach==0.35.3` repairs it. With uv, the same is
`uv pip install --python demo --reinstall-package tach tach==0.35.3`.

## Use

| Call | Purpose |
|---|---|
| `wheelclash` | The active environment (`VIRTUAL_ENV`, then `CONDA_PREFIX`), or else the one wheelclash is installed in |
| `wheelclash PATH` | An environment, its Python program, a `site-packages` folder, or a folder made with `pip install --target` |
| `wheelclash PATH --json` | The whole report. The text shows five files of each list, the JSON shows all |
| `wheelclash PATH --ignore 'tests/*'` | Does not count damage to files whose `RECORD` path matches, and lists them as a note. Repeatable. `*` also matches `/` |

| Exit code | Meaning |
|---|---|
| 0 | No damage, and everything it looks for could be checked |
| 1 | Damage: a file was overwritten with different content, or is gone |
| 2 | No damage found, but something could not be checked. Also for a wrong path or option |

If there is damage and something could not be checked, the code is 1 and the report names both. In the
JSON report these are `damage` and `complete`.

## How it works

Installers write a `RECORD` file for each package, with the name, hash and size of every file. wheelclash
reads all of them and compares them with the disk:

| What it finds | Result |
|---|---|
| A file claimed by several packages, with content that is not from all of them | Damage. Shows whose content is there, by hash, or `nobody` |
| A file that is claimed but gone | Damage |
| A file claimed by several packages, and all agree on the content | Note. Uninstalling one still deletes it for the rest |
| A file of one package with another size than recorded | Note. Usually an edit, or a new code signature on a Mac |
| `__pycache__` and other compiled files without a hash | Ignored. They are made and deleted freely |

It reads `RECORD` itself, because Python's `importlib.metadata` leaves out files that no longer exist.

These count as "not checked" and lead to exit code 2:

- packages without a readable `RECORD` or with one that does not list itself: old formats, and those from Debian, Fedora, Homebrew and others
- packages that conda or another manager installed. A clash with them is reported, but not their other files
- a project that is recorded twice, in two versions
- files outside the environment. They are never opened. With `pip install --target`, pip records commands
  that way
- metadata files that are pipes, or links that lead out of the environment. Links to uv's cache are fine
- shared files without a usable hash, and files that cannot be read

Other folders on Python's path are only mentioned in a note: the source of an editable install, folders
from a `.pth` file, and the base Python of an environment with `--system-site-packages`.

## What it cannot tell

- **Who deleted a file.** After an uninstall the other package's list is gone too. Slimming a container by
  hand looks the same.
- **Whether the damage matters to you.** Two packages can both install a `tests` folder that nobody imports.
  That is reported as damage, because the content is not what one of them installed. The same goes for a
  package that replaces parts of another on purpose. `--ignore` is for these cases.
- **Whether two commands do the same.** pip and uv write different text into the same command, and on Windows
  pip adds the time of the install. Two packages with the same command can then be reported as damage.
- **A shortened `RECORD`.** One that was cut off is noticed only if the cut is before the row for `RECORD`
  itself. pip and uv put that row near the top, so most cuts are not noticed.
- **How to repair a folder made with `pip install --target`.** pip cannot uninstall there, and keeps the first
  copy of a shared file. Make the folder again.
- **What happens at import.** Two packages with different files under the same import name can disturb each
  other without sharing a file. That is not found.
- **Edits** in a file that only one package claims. Only shared files are hashed: another size, such as a
  truncated file, is a note, and an edit of the same size is not seen.
- **Files that no package claims.** They are not looked for.
- **Anything before the install.** It checks what is there, not a requirements file.

On 129 environments that were already on one Mac, with 4,609 packages, it
found none: 120 ended with 0, and 9 with 2, because Homebrew leaves out the `RECORD` files.
One Mac is not a survey.

## Comparison

All four checks were run on the same environments, made with pip 26.3.1 and with uv 0.12.15, in both orders.
[The journal](docs/ENGINEERING_JOURNAL.md#4-real-packages) has the numbers.

| | Existing environment | Overwritten files | Files gone after an uninstall |
|---|---|---|---|
| wheelclash | yes | yes, and whose copy is there | yes |
| `pip check`, `uv pip check` | yes | no. They compare version requirements, which is another job | no |
| [uv's preview warning](https://github.com/astral-sh/uv/pull/13437) `detect-module-conflicts` | no, it warns during an install | only if one command installs both packages | no |
| [`conda doctor`](https://docs.conda.io/projects/conda/en/latest/commands/doctor.html) (source read, not run) | conda environments | changed files of conda packages, not of pip packages | the same |
| [wheel-collision-check](https://github.com/maomao-1937/wheel-collision-check) (README partly read) | no, 2 to 20 wheel files | yes, before the install | no |
| [WheelBerth](https://github.com/Masanori-Spec/wheel-berth) (README partly read) | no, wheel files | yes, before the install | no |
| [check-wheel-contents](https://github.com/jwodder/check-wheel-contents) (README partly read) | no, one wheel at a time, for its author | no | no |

uv's warning comes earlier, which is better when it comes. If you install everything in one uv command,
switch it on. For a conda environment, use `conda doctor` as well.

[detect-shadowed-modules](https://github.com/iloveitaly/detect-shadowed-modules) and
[import-fork](https://github.com/itzjk/import-fork) look for packages that disturb each other without
sharing a file. [ModuleGuard](https://github.com/ZJU-SEC/ModuleGuard) is research code that predicts such
conflicts from package data.

## Tests

```sh
pip install -e '.[dev]'
pytest
python tools/faults.py
```

The tests build small environments, and also install, overwrite, uninstall and repair two tiny wheels with
the real pip and uv, without a network. `tools/faults.py` puts 50 faults into copies of the program, one at a
time, and fails if the tests do not notice one. `tools/real_packages.py` repeats the comparison above.

## More

[Engineering journal](docs/ENGINEERING_JOURNAL.md) · [Contributing](CONTRIBUTING.md) ·
[Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)

## Licence

[MIT](LICENSE)
