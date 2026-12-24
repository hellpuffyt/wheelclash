# Contributing

## Set up

You need Python 3.10 or later.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## Check your change

```sh
ruff check . && ruff format --check . && mypy
pytest
python tools/faults.py
```

The tests take a few seconds. `tools/faults.py` breaks a copy of the program in many ways, one at a
time, and fails if the tests do not notice. If you change a line that it names, update it there too.

`python tools/real_packages.py FOLDER` repeats the comparison with real packages from PyPI. It downloads
about 100 MB on a Mac with Apple silicon, and needs uv.

## Ground rules

- The program only reads. It never writes, connects, or runs or imports anything from the environment.
- It never says "no damage" about something it could not check.
- A false alarm is a bug. Identical shared files are normal and stay notes.
- No dependencies at run time.

[docs/ENGINEERING_JOURNAL.md](docs/ENGINEERING_JOURNAL.md) records what was tried and rejected.
