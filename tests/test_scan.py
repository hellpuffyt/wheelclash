import ntpath
import os
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import Env, digest

from wheelclash.scan import Unusable, find_sites, lexical, scan

needs_links = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need extra rights")


def reasons(report: dict) -> dict[str, str]:
    return {item["what"]: item["reason"] for item in report["not_checked"]}


def test_healthy_environment(env: Env) -> None:
    env.install("one", {"one/__init__.py": "1", "../../../bin/one": "#!"})
    env.install("two", {"two/__init__.py": "2"}, version="2.5")
    report = scan(env.root)
    assert report["packages"] == {"one": "1.0", "two": "2.5"}
    assert report["files"] == 9
    assert (report["exit_code"], report["damage"], report["complete"]) == (0, False, True)
    assert not (report["clashes"] or report["missing"] or report["changed"] or report["notes"])


def test_compiled_files_in_another_folder_do_not_count(env: Env) -> None:
    info = env.install("one", {"a.py": "one", "real.pyc": "shipped without its source"})
    with (info / "RECORD").open("a") as record:
        record.write("../../../../Caches/a.cpython-39.pyc,,\n")
        record.write("__pycache__/a.cpython-312.pyc,sha256=shipped-by-mistake,9\n")
    assert (scan(env.root)["exit_code"], scan(env.root)["files"]) == (0, 5)
    (env.site / "real.pyc").unlink()
    assert scan(env.root)["missing"][0]["files"] == ["real.pyc"]


def test_the_last_install_wins(env: Env) -> None:
    env.install("one", {"cv/a.py": "one", "cv/same.py": "same"})
    env.install("two", {"cv/a.py": "two", "cv/same.py": "same"})
    report = scan(env.root)
    assert report["exit_code"] == 1
    assert report["clashes"] == [
        {
            "packages": ["one", "two"],
            "identical": 1,
            "different": [{"path": "cv/a.py", "on_disk": ["two"]}],
            "damaged": {"one": 1},
        }
    ]
    assert not report["missing"]


def test_winners_can_differ_per_file(env: Env) -> None:
    env.install("one", {"a.py": "one", "b.py": "one"})
    env.install("two", {"a.py": "two", "b.py": "two"})
    (env.site / "a.py").write_text("one")
    clash = scan(env.root)["clashes"][0]
    assert [file["on_disk"] for file in clash["different"]] == [["one"], ["two"]]
    assert clash["damaged"] == {"one": 1, "two": 1}


def test_three_owners_and_content_from_nobody(env: Env) -> None:
    for name in ("one", "two", "three"):
        env.install(name, {"a.py": "x" if name == "three" else "y", "b.py": "same"})
    (env.site / "b.py").write_text("edited")
    clash = scan(env.root)["clashes"][0]
    assert clash["packages"] == ["one", "three", "two"]
    assert clash["different"] == [{"path": "a.py", "on_disk": ["three"]}, {"path": "b.py", "on_disk": []}]
    assert clash["damaged"] == {"one": 2, "two": 2, "three": 1}


def test_an_uninstall_deletes_files_of_the_other_package(env: Env) -> None:
    env.install("one", {"cv/a.py": "one", "cv/b.py": "b", "own.py": "1"})
    env.install("two", {"cv/a.py": "two", "cv/b.py": "b"})
    env.uninstall("two")
    report = scan(env.root)
    assert report["exit_code"] == 1
    # Six: three modules, METADATA, INSTALLER and RECORD. The compiled file does not count.
    assert report["missing"] == [
        {"package": "one", "recorded": 6, "files": ["cv/a.py", "cv/b.py"], "also_claimed_by": []}
    ]


def test_a_gone_shared_file_is_gone_for_both(env: Env) -> None:
    env.install("one", {"a.py": "same"})
    env.install("two", {"a.py": "same"})
    (env.site / "a.py").unlink()
    assert [item["package"] for item in scan(env.root)["missing"]] == ["one", "two"]


def test_identical_files_are_only_a_note(env: Env) -> None:
    env.install("one", {"ns/__init__.py": ""})
    env.install("two", {"ns/__init__.py": ""})
    report = scan(env.root)
    assert report["exit_code"] == 0
    assert report["clashes"][0]["identical"] == 1


def test_a_changed_file_of_one_owner_is_only_a_note(env: Env) -> None:
    env.install("one", {"a.py": "one"})
    (env.site / "a.py").write_text("longer")
    report = scan(env.root)
    assert report["changed"] == [{"package": "one", "recorded": 4, "files": ["a.py"], "also_claimed_by": []}]
    assert report["exit_code"] == 0


def test_a_folder_in_the_place_of_a_file_is_a_missing_file(env: Env) -> None:
    env.install("one", {"thing": "a file"})
    (env.site / "thing").unlink()
    env.install("two", {"thing/a.py": "in a folder"})
    assert scan(env.root)["missing"][0]["files"] == ["thing"]


@pytest.mark.parametrize("fold", [True, False])
def test_names_that_differ_only_in_case(env: Env, fold: bool) -> None:
    if sys.platform == "win32" and not fold:
        pytest.skip("Windows itself gives both names the same spelling")
    env.install("crypto", {"crypto/a.py": "small"})
    env.install("pycryptodome", {"Crypto/a.py": "large"})
    assert len(scan(env.root, fold=fold)["clashes"]) == int(fold)


def test_the_disk_is_asked_about_case(env: Env) -> None:
    env.install("crypto", {"crypto/a.py": "small"})
    env.install("pycryptodome", {"Crypto/a.py": "large"})
    one_file = (env.site / "crypto" / "a.py").read_text() == "large"
    assert len(scan(env.root)["clashes"]) == int(one_file)


def test_every_hash_of_the_standard_works(env: Env) -> None:
    for name, algorithm in (("one", "sha384"), ("two", "sha512")):
        info = env.install(name, {"a.py": name})
        record = (info / "RECORD").read_text()
        (info / "RECORD").write_text(record.replace(digest(name.encode()), digest(name.encode(), algorithm)))
    assert scan(env.root)["clashes"][0]["damaged"] == {"one": 1}


@pytest.mark.parametrize("bad", ["", "md5=1B2M2Y8AsgTpgAmY7PhCfg", "sha256=short", "sha256=shor", "sha256=é"])
def test_a_shared_file_without_a_usable_hash_is_not_judged(env: Env, bad: str) -> None:
    info = env.install("one", {"a.py": "one"})
    record = (info / "RECORD").read_text()
    (info / "RECORD").write_text(record.replace(digest(b"one"), bad), encoding="utf-8")
    env.install("two", {"a.py": "two"})
    report = scan(env.root)
    assert report["exit_code"] == 2
    assert reasons(report) == {"a.py": "a shared file has no usable hash"}


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (None, "it has no RECORD file"),
        (b"", "its RECORD file is empty or damaged"),
        (b",sha256=x,1\n", "its RECORD file is empty or damaged"),
        (b"a.py,,\n", "its RECORD file is incomplete: it does not list itself"),
        (b"a\0b,,\n", "its RECORD file is empty or damaged"),
        (b"caf\xe9.py,,\n", "its RECORD file cannot be read"),
        (b"a" * 200_000 + b",,\n", "its RECORD file cannot be read"),
    ],
    ids=["absent", "empty", "no name", "without itself", "zero byte", "not UTF-8", "long line"],
)
def test_a_bad_record_is_reported(env: Env, content: bytes | None, reason: str) -> None:
    info = env.install("one", {"a.py": "one"})
    (info / "RECORD").unlink()
    if content is not None:
        (info / "RECORD").write_bytes(content)
    report = scan(env.root)
    # The csv module of some versions refuses a zero byte itself.
    allowed = {reason, "its RECORD file cannot be read"} if content and b"\0" in content else {reason}
    assert report["exit_code"] == 2 and reasons(report)["one"] in allowed


def test_damage_wins_over_not_checked(env: Env) -> None:
    env.install("one", {"a.py": "one"})
    env.install("two", {"a.py": "two"})
    (env.site / "old-1.0-py3.12.egg-info").mkdir()
    report = scan(env.root)
    assert (report["exit_code"], report["complete"]) == (1, False)
    assert reasons(report) == {"old": "installed in an old format without a RECORD file"}


def test_a_managed_package_counts_only_against_others(env: Env) -> None:
    env.install("base", {"a.py": "conda", "b.py": "b"}, installer="conda")
    (env.site / "b.py").unlink()
    report = scan(env.root)
    assert (report["exit_code"], report["missing"]) == (2, [])
    assert "managed by conda" in reasons(report)["base"]
    env.install("other", {"a.py": "pip"})
    assert scan(env.root)["clashes"][0]["damaged"] == {"base": 1}


def test_conda_environments_are_never_fully_checked(env: Env) -> None:
    env.install("one", {"a.py": "one"})
    (env.root / "conda-meta").mkdir()
    assert scan(env.root)["exit_code"] == 2


def test_one_project_recorded_twice_does_not_clash_with_itself(env: Env) -> None:
    env.install("one.X", {"a.py": "old", "gone.py": ""}, version="1.0")
    env.install("one_x", {"a.py": "new"}, version="2.0")
    (env.site / "gone.py").unlink()
    report = scan(env.root)
    assert (report["exit_code"], report["clashes"], report["missing"]) == (2, [], [])
    assert "recorded twice, as 1.0 and 2.0" in reasons(report)["one_x"]


def test_files_outside_the_environment_are_not_opened(
    env: Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = []
    real = os.path.realpath
    monkeypatch.setattr(
        "os.path.realpath", lambda path, **more: asked.append(str(path)) or real(path, **more)
    )
    (tmp_path / "secret").write_text("x")
    info = env.install("one", {"a.py": "one"})
    with (info / "RECORD").open("a") as record:
        record.write(
            f"../../../../secret,,\n{(tmp_path / 'secret').as_posix()},,\n"
            "../../../../env2/x,,\n//server/share/x.py,,\n"
        )
    report = scan(env.root)
    assert (report["exit_code"], report["missing"]) == (2, [])
    assert reasons(report) == {"one": "files listed outside the environment: 4"}
    # They are not even looked up: on Windows that could contact a server.
    assert not [path for path in asked if "server" in path or "env2" in path or path == str(tmp_path)]


@pytest.mark.parametrize(
    "row", [r"\\server\share\x.py", "//server/share/x.py", r"D:\x.py", r"..\..\..\..\x.py"]
)
def test_windows_paths_that_lead_outside(row: str) -> None:
    assert not lexical(r"C:\env\Lib\site-packages", row, ntpath).startswith("C:\\env\\")
    assert lexical(r"C:\env\Lib\site-packages", "../../Scripts/x.exe", ntpath) == r"C:\env\Scripts\x.exe"


@needs_links
def test_a_linked_folder_that_leads_out_is_not_followed(env: Env, tmp_path: Path) -> None:
    env.install("one", {"a.py": "one"})
    (tmp_path / "away").mkdir()
    (env.site / "link").symlink_to(tmp_path / "away")
    with (env.site / "one-1.0.dist-info" / "RECORD").open("a") as record:
        record.write("link/x.py,,\n")
    assert reasons(scan(env.root)) == {"one": "files listed outside the environment: 1"}


@needs_links
def test_links_inside_the_environment(env: Env, tmp_path: Path) -> None:
    env.install("one", {"a.py": "one"})
    env.install("two", {"a.py": "two"})
    (env.root / "lib64").symlink_to("lib")
    (tmp_path / "other").symlink_to(env.root)
    assert scan(tmp_path / "other")["files"] == 7
    # uv can install links to its cache instead of files.
    (tmp_path / "cached").write_text("one")
    (env.site / "a.py").unlink()
    (env.site / "a.py").symlink_to(tmp_path / "cached")
    assert scan(env.root)["clashes"][0]["damaged"] == {"two": 1}
    (tmp_path / "cached").unlink()
    assert len(scan(env.root)["missing"]) == 2


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes")
def test_a_pipe_does_not_block_the_scan(env: Env) -> None:
    env.install("one", {"a.py": "one"})
    env.install("two", {"a.py": "one"})
    (env.site / "a.py").unlink()
    os.mkfifo(env.site / "a.py")
    assert reasons(scan(env.root)) == {"a.py": "a file could not be read"}


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes")
@pytest.mark.parametrize(
    "name", ["RECORD", "METADATA", "INSTALLER", "direct_url.json", "x.pth", "pyvenv.cfg"]
)
def test_a_pipe_in_the_metadata_does_not_block_the_scan(env: Env, name: str) -> None:
    info = env.install("one", {"a.py": "one"})
    path = {"x.pth": env.site, "pyvenv.cfg": env.root}.get(name, info) / name
    path.unlink(missing_ok=True)
    os.mkfifo(path)
    code = f"import sys; from wheelclash.cli import main; sys.exit(main([{str(env.root)!r}]))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=20)
    assert done.returncode == 2
    assert f"{name} is not a regular file" in done.stdout


@needs_links
@pytest.mark.parametrize(
    "name", ["RECORD", "METADATA", "INSTALLER", "direct_url.json", "x.pth", "pyvenv.cfg"]
)
def test_metadata_linked_from_outside_is_not_opened(env: Env, tmp_path: Path, name: str) -> None:
    info = env.install("one", {"a.py": "one"})
    (tmp_path / "secret").write_text("Name: TOKEN\nTOKEN,,\none-1.0.dist-info/RECORD,,\n")
    path = {"x.pth": env.site, "pyvenv.cfg": env.root}.get(name, info) / name
    path.unlink(missing_ok=True)
    path.symlink_to(tmp_path / "secret")
    report = scan(env.root)
    assert "TOKEN" not in str(report)
    # uv links these two to its cache. The folder has the name, and a .pth file is only good for a note.
    assert report["exit_code"] == (0 if name in ("METADATA", "x.pth") else 2)
    assert report["packages"] == ({} if name == "RECORD" else {"one": "1.0"})


def test_folders_and_a_byte_order_mark_in_a_record(env: Env) -> None:
    info = env.install("one", {"d/a.py": "one"})
    record = (info / "RECORD").read_text(encoding="utf-8")
    (info / "RECORD").write_text(f"{record}d/,,\nd,,\n", encoding="utf-8-sig")
    report = scan(env.root)
    assert (report["exit_code"], report["missing"]) == (0, [])


def test_notes_about_things_elsewhere(env: Env) -> None:
    (env.root / "pyvenv.cfg").write_text("home = /usr\ninclude-system-site-packages = true\n")
    info = env.install("dev", {"paths.pth": "/some/folder\n", "code.pth": "import x\n"})
    (info / "direct_url.json").write_text('{"dir_info": {"editable": true}, "url": "file:///x"}')
    (env.site / "~ld-1.0.dist-info").mkdir()
    report = scan(env.root)
    assert report["exit_code"] == 0
    assert [note.split()[0] for note in report["notes"]] == ["This", "dev", "paths.pth", "~ld-1.0.dist-info"]


def test_ways_to_name_an_environment(env: Env) -> None:
    program = env.root / "bin" / "python"
    program.parent.mkdir()
    program.write_text("")
    expected = [Path(os.path.realpath(env.site))]
    assert find_sites(env.root) == find_sites(program) == find_sites(env.site) == expected
    for bad in (env.root / "bin", env.root / "nothing"):
        with pytest.raises(Unusable):
            find_sites(bad)


def test_windows_layout(tmp_path: Path) -> None:
    site = tmp_path / "Lib" / "site-packages"
    site.mkdir(parents=True)
    assert find_sites(tmp_path) == [Path(os.path.realpath(site))]


def test_a_target_folder(env: Env) -> None:
    env.install("one", {"a.py": "one", "bin/one": "#!"})
    folder = env.site.rename(env.root / "vendored")
    assert scan(folder)["exit_code"] == 0
    (folder / "a.py").unlink()
    assert scan(folder)["exit_code"] == 1


def test_several_python_versions_are_not_mixed(env: Env) -> None:
    other = env.root / "lib" / "python3.13" / "site-packages"
    other.mkdir(parents=True)
    with pytest.raises(Unusable, match=r"python3\.12, python3\.13"):
        find_sites(env.root)
    assert find_sites(env.root, "python3.13") == [Path(os.path.realpath(other))]


def test_nothing_is_written(env: Env) -> None:
    env.install("one", {"a.py": "one"})
    env.install("two", {"a.py": "two"})

    def state() -> list[tuple[str, int, int]]:
        paths = sorted(env.root.rglob("*"))
        return [(str(path), path.stat().st_size, path.stat().st_mtime_ns) for path in paths]

    before = state()
    scan(env.root)
    assert state() == before
