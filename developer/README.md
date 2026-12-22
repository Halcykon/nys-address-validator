# For developers

The tests run on GitHub Actions on Windows and Linux at each push to
`main` and each pull request (`.github/workflows/tests.yml`). The
accuracy tests run two times: without and with the PAD tables.

Run these commands in the top folder:

```
pip install -r program/requirements.txt
python program/sample/make_sample.py
python program/scripts/build_reference.py program/sample/sample_reference.csv --out data/sample.duckdb
python program/scripts/build_pad.py program/sample/sample_pad_bobaadr.txt --db data/sample.duckdb
python -m pytest -c developer/pytest.ini -q
cd program && streamlit run app.py
```

Streamlit reads its settings from `program/.streamlit/config.toml`, so start
it in the `program` folder.

The workflow `.github/workflows/portable-zip.yml` builds the portable ZIP
on Windows (`program/portable/build_zip.py`), tests it (`program/portable/smoke_test.py`),
and puts it on the `windows-portable` release at each push to `main`.

Folder layout:

```
1 Start Validator.bat        Starts the validator (portable ZIP: the setup page on the first start)
2 Update.bat                 1 = program update, 2 = address data (setup page), 3 = repair packages
3 Make Desktop Shortcut.bat  Desktop shortcut to 1 Start Validator.bat
More Tools/                  Manual data loaders (drag a downloaded file onto them)
data/                        The user's databases, settings and saved choices (not in git)
docs/                        Help pages for users
developer/                   Tests, accuracy probes, HANDOFF.md, dev stand-ins
program/retired_files.txt    Old paths that the update program deletes (see below)
program/app.py                       Streamlit page
program/validator/normalize.py       Parse and normalize addresses (USPS abbreviations)
program/validator/router.py          NYC borough or not
program/validator/statewide_duckdb.py  Exact and fuzzy match against DuckDB
program/validator/nyc_pad.py         NYC PAD aliases and house-number ranges
program/validator/usps.py            USPS tables: NYC city names, city spellings
program/validator/nyc_geosupport.py  Optional Geosupport path
program/validator/classify.py        Scores -> status rules
program/validator/pipeline.py        Column mapping and output table
program/scripts/build_reference.py   Builds the DuckDB file from the NYS file
program/scripts/build_pad.py         Adds the NYC PAD file to the DuckDB file
program/scripts/update_tool.py       The program update (2 Update.bat, choice 1)
program/scripts/phase0_probes.py     Checks the audit findings against the reference data (changes nothing)
program/sample/                      Synthetic sample data (not real records)
program/portable/launcher.py         Setup page and launcher (standard library only)
program/portable/setup.html          The setup page (2 Update.bat, choices 2 and 3)
program/portable/build_zip.py        Builds the portable ZIP
developer/tests/             Unit tests and the accuracy test
```

## Phase 0 probes (accuracy work)

Double-click **developer\Run Accuracy Probes.bat** (or run `python program/scripts/phase0_probes.py`).
**developer\Run Large Accuracy Test.bat** runs the same probes with 3,000 test addresses
for each kind of ordinary error (about 20 minutes on the full NYS data).
**developer\Show Wrong Rows.bat** lists the rows with a wrong address from the last run,
without house numbers. It takes a few seconds.
The script changes nothing. It makes test addresses from the reference
data, runs them through the validator, and writes `developer\phase0_output\phase0_report.html`.
The report has street names, cities, and ZIP codes, and no house numbers.
The file `phase0_details.csv` has the full test addresses. Keep it local.

The probes check these cases:

- A look-alike street has the house number, and the typed street is real
  ("Clinton St" and "Clifton St", "N Main St" and "S Main St").
- The house number is only in a different town with the same first 3 ZIP digits.
- A letter in the ZIP code ("1220O").
- Two spellings of the same street that get different keys ("RT 9" and "STATE ROUTE 9").
- Ordinary errors on real addresses, where the right answer is known (typing
  errors in the street name, a missing street type, a wrong ZIP, a city typo,
  unit text in the street column, one-line input). This is the baseline: how
  many the tool corrects, sends to REVIEW, or gets wrong.

## Moving or renaming a file

The update program copies new files over old ones. It deletes an old file
only if `program/retired_files.txt` names it. When you move or rename a
file or folder, add its old path to that list (a folder ends with `/`).
Keep old entries, so that very old copies are cleaned up too.

## Planned next steps

- Test the PAD loader with the current PAD release.
- Test with the real NYS file. Check the coverage in the counties that you use.
