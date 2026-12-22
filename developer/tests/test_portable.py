"""Tests for the portable Windows version (program/portable/launcher.py, build_zip.py)."""
import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "program"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "portable" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


launcher = _load("launcher")
build_zip = _load("build_zip")


def test_requirements_skip_dev_packages(tmp_path):
    req = tmp_path / "requirements.txt"
    req.write_text("duckdb>=1.1\npytest>=8.0  # tests\n# comment\n\nstreamlit>=1.40\n"
                   "# python-geosupport>=1.0\n")
    assert launcher.app_requirements(req) == ["duckdb>=1.1", "streamlit>=1.40"]


def test_repo_requirements_have_all_imported_packages():
    reqs = " ".join(launcher.app_requirements(ROOT / "requirements.txt")).lower()
    for pkg in launcher.IMPORT_CHECK.removeprefix("import ").split(", "):
        assert pkg in reqs, pkg
    assert "pytest" not in reqs


def test_extract_pad_finds_files_in_any_folder(tmp_path):
    zp = tmp_path / "pad.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("bobaadr.txt", "boro,lhnd\n")
        z.writestr("snd26Ccow.txt", "x")
        z.writestr("SND_metadata.pdf", "pdf")
        z.writestr("dev/other.txt", "x")
    out = tmp_path / "pad"
    out.mkdir()
    (out / "old.txt").write_text("old release")
    bob = launcher.extract_pad(zp, out)
    assert bob == out / "bobaadr.txt"
    assert sorted(p.name for p in out.iterdir()) == ["bobaadr.txt", "snd26Ccow.txt"]


def test_extract_pad_without_bobaadr_fails(tmp_path):
    zp = tmp_path / "pad.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("readme.txt", "x")
    with pytest.raises(launcher.JobError):
        launcher.extract_pad(zp, tmp_path / "pad")


def test_pth_file_enables_site_and_program_folder():
    text = build_zip.pth_text("3.12.10")
    lines = text.splitlines()
    assert lines[0] == "python312.zip"
    assert "..\\program" in lines and "Lib\\site-packages" in lines and "import site" in lines


def test_zip_file_list_has_launchers_and_no_tests():
    files = build_zip.git_files()
    assert "program/portable/launcher.py" in files and "program/portable/setup.html" in files
    assert "1 Start Validator.bat" in files and "2 Update.bat" in files
    assert "program/app.py" in files and "program/retired_files.txt" in files
    assert not any(f.startswith(("developer/", ".github/")) for f in files)


def test_setup_server_rejects_other_sites(monkeypatch):
    server = launcher.ThreadingHTTPServer(("127.0.0.1", 0), launcher.Handler)
    port = server.server_address[1]
    monkeypatch.setattr(launcher, "ALLOWED_HOSTS", {f"127.0.0.1:{port}"})
    monkeypatch.setattr(launcher, "packages_ok", lambda refresh=False: True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(base + "/api/status") as r:
            st = json.load(r)
        assert st["packages"] is True and "job" in st
        with urllib.request.urlopen(base + "/") as r:
            page = r.read()
        assert b"Install the program packages" in page
        assert b"run('update')" not in page  # the program update is in 2 Update.bat
        # A POST without the page's header (for example from another web site) is refused.
        req = urllib.request.Request(base + "/api/job/install", data=b"{}")
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 403
        # A request with a different Host header (DNS rebinding) is refused.
        req = urllib.request.Request(base + "/api/status", headers={"Host": "evil.example:80"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 403
    finally:
        server.shutdown()


def test_pad_from_a_downloaded_file(tmp_path, monkeypatch):
    db = tmp_path / "ny.duckdb"
    db.write_text("x")
    monkeypatch.setattr(launcher, "DB_MAIN", db)
    monkeypatch.setattr(launcher, "PAD_DIR", tmp_path / "pad")
    monkeypatch.setattr(launcher, "need_packages", lambda: None)
    added = []
    monkeypatch.setattr(launcher, "add_pad_files", lambda bob: added.append(bob.name))
    zp = tmp_path / "pad.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("pad26c/bobaadr.txt", "boro,lhnd\n")
        z.writestr("pad26c/snd26Ccow.txt", "x")
    assert launcher.job_pad_file(f'"{zp}"') == "NYC PAD is added."
    assert added == ["bobaadr.txt"] and (tmp_path / "pad" / "snd26Ccow.txt").exists()
    other = tmp_path / "other.csv"
    other.write_text("x")
    with pytest.raises(launcher.JobError, match="PAD zip"):
        launcher.job_pad_file(str(other))
    with pytest.raises(launcher.JobError, match="not found"):
        launcher.job_pad_file(str(tmp_path / "missing.zip"))
