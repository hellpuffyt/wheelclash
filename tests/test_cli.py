import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import Env

from wheelclash.cli import main, safe


def test_report_of_a_clash(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    files = {f"cv/{number}.py": "one" for number in range(8)}
    env.install("one", {**files, "same.py": ""})
    env.install("two", {**dict.fromkeys(files, "two"), "same.py": ""}, version="2.0")
    assert main([str(env.root)]) == 1
    text = capsys.readouterr().out
    assert text.startswith("DAMAGE FOUND in ")
    assert "one 1.0 and two 2.0 installed the same 9 files\n  1 identical, 8 different." in text
    assert (
        "    cv/4.py  from two\n    and 3 more\n  one is damaged: 8 of these files are not its own." in text
    )
    assert "keep one" in text


def test_report_after_an_uninstall(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    env.install("one", {"a.py": "one"})
    env.install("two", {"a.py": "two"})
    env.uninstall("two")
    assert main([str(env.root)]) == 1
    text = capsys.readouterr().out
    assert (
        "one 1.0 is damaged: 1 of its 4 files are gone\n    a.py\n  Repair: reinstall one (with pip: " in text
    )


def test_report_without_damage(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    env.install("one", {"a.py": "", "b.py": "b"})
    env.install("two", {"a.py": ""})
    (env.site / "b.py").write_text("edited")
    assert main([str(env.root)]) == 0
    text = capsys.readouterr().out
    assert text.startswith("No damage found")
    assert "one and two share 1 identical file. Uninstalling one deletes them for the rest." in text
    assert "one: 1 file changed size since the install" in text


def test_report_when_something_could_not_be_checked(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    for name in "abcdefgh":
        (env.site / f"{name}-1.0.dist-info").mkdir()
    assert main([str(env.root)]) == 2
    text = capsys.readouterr().out
    assert text.startswith("NOT FULLY CHECKED")
    assert "  a, b, c, d, e, and 3 more: it has no RECORD file" in text
    env.install("one", {"a.py": ""})
    (env.site / "a.py").unlink()
    assert main([str(env.root)]) == 1
    assert "Some things could not be checked" in capsys.readouterr().out


def test_names_cannot_steer_the_terminal(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    evil = "a\x1b[2J\x9b\x7f\u202e.py"
    info = env.install("one", {"a.py": ""})
    (info / "METADATA").write_text(f"Name: {evil}\nVersion: 1\r\x07\n", encoding="utf-8", newline="")
    with (info / "RECORD").open("a", encoding="utf-8") as record:
        record.write(f"{evil},,\n")
    for options in ([], ["--json"]):
        # Windows cannot have a file with this name, so there it is "not checked" instead of gone.
        assert main([str(env.root), *options]) == (2 if sys.platform == "win32" else 1)
        text = capsys.readouterr().out
        assert "u001b" in text or "x1b" in text
        assert all(c.isprintable() or c == "\n" for c in text)
    assert safe("ä 日本") == "ä 日本"


def test_ignore_goes_by_the_place_and_not_the_spelling(env: Env) -> None:
    env.install("alpha", {"alpha/core.py": "a"})
    env.install("beta", {"tests/../alpha/core.py": "b"})
    assert main([str(env.root), "--ignore", "tests/*"]) == 1
    assert main([str(env.root), "--ignore", "alpha/*"]) == 0


def test_ignored_damage_is_a_note(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    env.install("one", {"tests/deep/a.py": "one", "README.md": "one", "one.py": "1", "tests/b.py": "one"})
    env.install("two", {"tests/deep/a.py": "two", "README.md": "two", "tests/b.py": "two"})
    (env.site / "tests" / "b.py").unlink()
    options = [str(env.root), "--ignore", "tests/*"]
    assert main(options) == 1
    assert "1 different" in capsys.readouterr().out
    assert main([*options, "--ignore", "README.md"]) == 0
    text = capsys.readouterr().out
    assert "Ignored as you asked: 3 overwritten or gone: README.md, tests/b.py, tests/deep/a.py" in text
    (env.site / "one.py").unlink()
    assert main([*options, "--ignore", "README.md"]) == 1
    assert "    one.py\n" in capsys.readouterr().out


def test_a_shared_file_that_is_gone_is_not_repaired_by_reinstalling_both(
    env: Env, capsys: pytest.CaptureFixture[str]
) -> None:
    env.install("one", {"a.py": "one"})
    env.install("two", {"a.py": "two"})
    (env.site / "a.py").unlink()
    assert main([str(env.root)]) == 1
    text = capsys.readouterr().out
    assert "two should have some of the same files. Repair: keep one," in text
    assert "reinstall one (" not in text


def test_json(env: Env, capsys: pytest.CaptureFixture[str]) -> None:
    env.install("one", {"é,x.py": "one"})
    env.install("two", {"é,x.py": "two"})
    assert main([str(env.root), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["clashes"][0]["different"] == [{"path": "é,x.py", "on_disk": ["two"]}]
    assert report["exit_code"] == 1


def test_a_wrong_folder_is_not_damage(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path)]) == 2
    assert "no site-packages folder found" in capsys.readouterr().err


def test_a_crash_is_not_damage(
    env: Env, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def crash(*_: object) -> None:
        raise RuntimeError("no")

    monkeypatch.setattr("wheelclash.cli.scan", crash)
    assert main([str(env.root)]) == 2
    assert "could not finish" in capsys.readouterr().err


def test_default_environment(
    env: Env, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("VIRTUAL_ENV", str(env.root))
    assert main([]) == 0
    assert str(env.root) in capsys.readouterr().out.replace("\\\\", "\\")
    monkeypatch.delenv("VIRTUAL_ENV")
    monkeypatch.delenv("CONDA_PREFIX", raising=False)
    main(["--json"])
    assert "pytest" in json.loads(capsys.readouterr().out)["packages"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows reports a closed pipe in another way")
def test_a_reader_that_stops_early(env: Env) -> None:
    env.install("one", {f"{number}.py": "" for number in range(9000)})
    for number in range(9000):
        (env.site / f"{number}.py").unlink()
    command = f'"{sys.executable}" -m wheelclash "{env.root}" --json | head -n 1'
    done = subprocess.run(command, shell=True, capture_output=True, text=True, env=os.environ)
    assert (done.stdout, done.stderr) == ("{\n", "")
