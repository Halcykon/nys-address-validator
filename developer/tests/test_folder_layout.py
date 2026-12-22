"""The top folder layout: the .bat files point to files that exist, and the
list of retired files does not name a file that this version still has."""
import re
import sys
from pathlib import Path

TOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TOP / "program" / "scripts"))
import update_tool  # noqa: E402

BATS = sorted(TOP.glob("*.bat")) + sorted((TOP / "More Tools").glob("*.bat")) \
    + sorted((TOP / "developer").glob("*.bat"))


def test_top_folder_is_short():
    names = {p.name for p in TOP.iterdir() if not p.name.startswith(".")}
    allowed = {"1 Start Validator.bat", "2 Update.bat", "3 Make Desktop Shortcut.bat",
               "README.md", "More Tools", "data", "docs", "program", "developer",
               "python", "dist", "unzipped"}
    assert names <= allowed, names - allowed


def test_bat_files_name_files_that_exist():
    assert len(BATS) == 8
    for bat in BATS:
        text = bat.read_bytes().decode("ascii")
        assert "\r\n" in text, f"{bat.name} must have Windows line ends"
        base = TOP  # every .bat file changes to the top folder first
        for rel in re.findall(r"program\\[\w\\.]+\.(?:py|csv|txt|html|ico)", text):
            assert (base / rel.replace("\\", "/")).exists(), f"{bat.name}: {rel}"


def test_retired_list_names_only_old_paths():
    entries = update_tool.read_retired(TOP)
    raw = [line for line in (TOP / "program" / "retired_files.txt").read_text().splitlines()
           if line.strip() and not line.startswith("#")]
    assert entries == raw, "an entry is refused by the update program"
    for e in entries:
        assert not (TOP / e.rstrip("/")).exists(), f"{e} still exists in this version"
    assert "Update Validator.bat" in entries and "scripts/" in entries
