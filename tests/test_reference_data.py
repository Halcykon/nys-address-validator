"""Tests for the in-app download of the reference data (no network)."""
import zipfile

import pytest

from validator import reference_data as rd


def test_download_writes_file_and_reports_progress(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"x" * (3 << 20))
    seen = []
    out = rd.download(src.as_uri(), tmp_path / "dl" / "out.bin", "test",
                      lambda text, frac: seen.append((text, frac)))
    assert out.read_bytes() == src.read_bytes()
    assert not (tmp_path / "dl" / "out.bin.part").exists()


def test_download_error_is_readable(tmp_path):
    with pytest.raises(rd.DataError, match="Cannot download test"):
        rd.download((tmp_path / "missing.bin").as_uri(), tmp_path / "o.bin", "test",
                    lambda *a: None)


def test_extract_pad_keeps_bobaadr_and_snd(tmp_path):
    zp = tmp_path / "pad.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("pad26c/bobaadr.txt", "a,b\n1,2\n")
        z.writestr("pad26c/snd26Ccow.txt", "snd")
        z.writestr("pad26c/other.pdf", "pdf")
    bob = rd.extract_pad(zp, tmp_path / "pad")
    assert bob.name == "bobaadr.txt"
    assert sorted(p.name for p in (tmp_path / "pad").iterdir()) == ["bobaadr.txt", "snd26Ccow.txt"]


def test_extract_pad_without_bobaadr_fails(tmp_path):
    zp = tmp_path / "pad.zip"
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("readme.txt", "x")
    with pytest.raises(rd.DataError, match="bobaadr.txt"):
        rd.extract_pad(zp, tmp_path / "pad")


def test_get_pad_needs_nys_database(tmp_path, monkeypatch):
    monkeypatch.setattr(rd, "DB_MAIN", tmp_path / "none.duckdb")
    with pytest.raises(rd.DataError, match="NYS address data first"):
        rd.get_pad(lambda *a: None)
