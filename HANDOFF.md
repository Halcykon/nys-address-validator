# Handoff: accuracy work on the NY address validator

Written 14 December 2026 for the next AI model (or person) that continues this
work. Read this file first, then `README.md` ("How the spell check works" and
"How the tool decides"), then the plan page.

- Fork with the work: `f-omni/nys-address-validator` (upstream: `Halcykon/nys-address-validator`)
- Branch: `phase3-spelling-units` (contains Phase 0, 2 and 3). `main` is unchanged.
- Plan page (owner only): https://claude.ai/artifact/YCb9hDFXyqX7FgvMvAmqGr
  Change it with small edits only. Do not publish it again from a local copy.

## 1. Goal and the owner's decisions

Goal: the most accurate and complete tool that finds and corrects errors in
New York addresses.

| # | Decision |
|---|---|
| 1 | "Valid" = the address exists in official location data (NYS SAM address points, NYC PAD). USPS delivery does not matter. |
| 2 | Privacy: from a member file, street names, cities and ZIP codes can leave the computer. A full address line with a house number or a unit cannot. Test addresses that the probes make from the public reference data are not personal data, so their house numbers can be shown. |
| 3 | Wrong-fix target: 1 wrong in 10,000 automatic results (VALID or FIXED). An ambiguous case (CLINTON ST / CLIFTON ST) goes to REVIEW, never to an automatic fix. |
| 4 | Input: one-line addresses and split columns must both work. |
| 5 | Keep the main program light. Small dependencies are acceptable. Anything of 100 MB or more must be a later download. |
| 6 | Units: check them if possible. Not a priority. |

How the owner wants the work done:

- Keep the README section "How the spell check works" equal to the code in every phase.
- Give a download link each time a file is delivered or changed (a zip of the changed files, and the branch ZIP link).
- Do not stop for small confirmations. Go to the next phase.
- Write plainly. The owner runs `.bat` files on Windows and is not a Python developer.

## 2. How the work is tested

The owner's computer has the real database (`data\ny_addresses.duckdb`,
5,623,311 NYS addresses, NYC PAD loaded). The AI sandbox did not have DuckDB,
rapidfuzz, jellyfish or usaddress, and could not install them.

1. The AI changes code on the branch and sends a zip of the changed files.
2. The owner copies the files into `Documents\9. nys-address-validator-main`
   and runs **Run Large Accuracy Test.bat** (about 20 minutes, 3,000 cases for
   each kind of error).
3. The owner sends back `phase0_output_large\phase0_report.html` and
   `phase0_details.csv`. The details file is the most useful: it has each test
   row, the result, the reason and the 3 REVIEW options.

Caution: three times the owner replaced the `validator` folder but not
`scripts\phase0_probes.py`. If the report has no "Highway name written another
way" row and no probe D, the old script was used.

Other ways to test:

- GitHub Actions: `.github/workflows/tests.yml` runs pytest with the real
  libraries on each pull request. Look at the result on the pull request.
- `dev/standins/`: rough replacements for the 4 libraries (sqlite in place of
  DuckDB, pure-Python scorers) for a sandbox without the real ones. They find
  logic errors, not score differences. Never import them in the tool.

```
python3 dev/standins/run/regress.py  dev/standins/shims . /tmp/out          # the repo's own tests
python3 dev/standins/run/regress2.py dev/standins/shims . /tmp/out test_safety_rules
python3 dev/standins/run/regress2.py dev/standins/shims . /tmp/out test_spelling_and_units
python3 dev/standins/run/harness.py  dev/standins/shims . /tmp/out          # the probes on a small database
```

Expected with the stand-ins: all pass, but `pad.test_sounds_alike` fails (the
stand-in for Metaphone is rough). Accuracy line: `auto-fixed 286/300, wrong fixes 0`.

## 3. Measured results on the real data (14 December 2026)

Large test, 47,621 real addresses with one known error each:

| Result | Before Phase 2 rules were complete | Phase 2 | Phase 3 part 1 |
|---|---|---|---|
| Correct (VALID or FIXED) | - | 40,489 | 42,584 |
| Wrong address | - | 5 | 2 |
| REVIEW (option 1 / option 2-3 / not offered) | - | 5,494 / 970 / 467 | 3,461 / 960 / 467 |
| Not found | - | 196 | 147 |

Small test (1,633 addresses): baseline 5 wrong of 1,417 automatic results;
Phase 2: 1 wrong (a quirk in the reference data, `CAMPING LOOP ROAD SITE A10`).

Look-alike probes (A1 to A4): before Phase 2, 321 of 344 look-alike streets
were changed automatically, 100 of 100 were moved to another town, 100 of 100
ZIP codes with a letter were misread. After Phase 2: 0, 0 and 0.

Wrong-fix rate now: 2 of 42,586 = 0.47 in 10,000. The upper limit of the 95%
interval is about 1.7 in 10,000. To show 1 in 10,000 you need 0 wrong in about
38,400 automatic results.

## 4. State of the code

**Proved on the real data:** Phase 2 safety rules (holds), unit text taken out
of the street column, the second spelling check (`same_spelling`), ZIP reading.

**Written, checked only with the stand-ins, NOT yet run on the real data**
(commit "Phase 3, part 2"):

- Strict ZIP rule: no automatic ZIP correction if the typed ZIP has the street
  (`_zip_hold`). Aim: remove the last 2 wrong rows. Expected cost: some "ZIP
  wrong digit" and "ZIP swapped" rows go from correct to REVIEW. Measure it.
- Order of the REVIEW options for a house number (`_house_variants`,
  `HELD_SCORE = 0.85`, typed ZIP first, one option keeps the typed house number).
- `_parse_commas`: a one-line address with commas is read by its commas.
- NOT_FOUND always has a reason. `name_hold` no longer holds `OLD TURNPIKE` / `OLD TURNPIKE RD`.
- Probe D (the house number is not in the data: VALID or FIXED is wrong);
  two spellings of one street are not a finding; option columns in the details file.

First task: get the owner's large test for this commit, and read the result of
the GitHub Actions run on the pull request.

Where things are:

| File | Contents |
|---|---|
| `validator/normalize.py` | keys, ZIP reading, units (`split_unit`, `unit_label`), second spelling check, `_parse_commas` |
| `validator/statewide_duckdb.py` | the search steps, `name_hold`, `_zip_hold`, `fuzzy()`, PAD |
| `validator/classify.py` | `Candidate.hold`, the `HOLD_*` texts, `decide()` |
| `validator/pipeline.py`, `validator/choices.py` | output columns, REVIEW groups |
| `scripts/phase0_probes.py` | probes A to D and the report |
| `scripts/phase0_wrong_rows.py` | a page with the wrong rows from the details file |
| `tests/test_safety_rules.py`, `tests/test_spelling_and_units.py`, `tests/test_phase0_probes.py` | tests for this work |

Rules of the design that must stay:

- The tool never changes a house number automatically. Always REVIEW.
- A candidate with a `hold` is REVIEW at any score. The hold text is the reason.
- No `:` in a hold text (the reason column is split at `:`).
- The second spelling check works on the keys that are in the database. No new database build is necessary. Keep it so, or tell the owner to build again.
- In DuckDB, do not call `con.register()` after `.fetchone()`. Use `fetchall()` (see `first_row()` in the probes). This stopped the owner's first run.
- `STATE ROUTE 9` and `COUNTY ROUTE 9` are different streets. `9` and `9N` are different.

## 5. What to do next

1. Phase 3, remaining:
   - PO Box and rural-route rows get their own status (changes `app.py` too).
   - Fractions (`123 1/2`) and joined house numbers (`123MAIN ST`).
   - A city typo in a row without a ZIP (93 of 3,000 not found: 74 "ZIP and city not found", 19 "no similar street").
2. REVIEW rows with "low match score" (1,377 rows in the last details file: 714
   with two typos, 218 with a typo in the street type). Part of Phase 5.
3. Phase 4: load NYS Streets segments (house-number ranges, left and right,
   odd/even) and the alternate street name table `AltStreetName_Tbl` (join on
   `NYSStreetID`). Both are CC0. Use: "the street is real, is this number
   possible", and second names of routes.
4. Phase 5: candidate search with a delete index (SymSpell method), scoring of
   each part with edit costs and frequency. Calibrate with probe D.
5. Phase 6: save the reviewers' choices in a correction dictionary; set the
   automatic-fix level from the test set.

Not accepted yet by the owner (offered only): a GitHub workflow that builds the
full NYS database and runs the probes; an export from real member runs of a
pattern file without house numbers.

Outside the scope: USPS CASS/DPV. libpostal is too heavy for decision 5.
