# NY Address Validator

A local tool that checks New York State addresses in CSV files.

- It marks each address **VALID** (the address is in the official data).
- It fixes typos and format errors when one fix is clear (**FIXED**).
- It shows up to 3 options when the fix is not clear (**REVIEW**). You choose.
- It marks a street name that only sounds like a real street ("Lucaut Ln"
  for "Lookout Ln") as **REVIEW**. It never fixes these automatically.
- When it finds no good match, it tells you why:
  - **HOUSE_NOT_FOUND**: the street exists, but the house number is not in
    the data. The address can be real (for example, a new building).
  - **NO_SUCH_STREET**: no street with that name, or a similar name, in that
    ZIP or city. This is most likely a bad address.
  - **INCOMPLETE**: no house number, no street, or no ZIP and no city.

The tool cannot say if an address gets mail. Only USPS can say that. The
NYS data has no PO boxes, and it does not have all new buildings.

All work stays on your computer. The tool does not send data to the internet.

## Tested data versions

This tool is tested only with the data releases below. The NYS and NYC
offices can change the file layout, the column names, or the download
links in a new release. If you use a newer release and the build or the
results look wrong, compare it with these releases first.

| Data | Release tested | Size |
|---|---|---|
| NYS Address Points CSV (`NYS_Address_Points_1697399394052367701.csv`) | downloaded 2026-12-11 | 5,626,480 records, 62 columns, x/y in UTM 18N |
| NYC PAD (`bobaadr.txt`, `snd26Ccow.txt`) | 26C, downloaded 2026-12-11 | 1,325,025 address rows, 121,069 street names |

## What "VALID" means

VALID means that the address is in the official New York State address point
data (NYS SAM). VALID does not mean that USPS can deliver mail to the address.
The tool does not check apartment or unit numbers. It copies them to the output.

## Easiest setup: the portable ZIP (recommended)

The portable ZIP has its own small Python. You do not install Python, and
you do not need admin rights. Nothing is installed in Windows.

1. Download the ZIP (about 15 MB):
   https://github.com/Halcykon/nys-address-validator/releases/download/windows-portable/NY-Address-Validator-Windows.zip
2. Right-click the ZIP, click **Extract All**, and extract it to a folder
   in your user folder, for example `C:\Users\<you>\NY Address Validator`.
   Do not start the tool from inside the ZIP.
3. Open the folder and double-click **Start Validator.bat**. A black window
   opens (keep it open), and your browser shows the setup page.
4. On the setup page, click the buttons in this order:
   1. **Install packages**: downloads DuckDB, Streamlit, and the other
      packages from pypi.org (about 150 MB, 1 to 3 minutes).
   2. **Download and build**: downloads the NYS Address Points CSV
      (about 1.6 GB) and builds the database (several minutes). If you
      already have the CSV or .gdb file, paste its path instead.
   3. **Download and add PAD**: adds the NYC data.
5. Click **Open the validator**.

After the setup, **Start Validator.bat** opens the validator directly. To
get new quarterly data or a new version of the tool, double-click
**Setup and Update.bat**, or click the "setup and update page" link in the
validator sidebar. **Update the tool** keeps your data and your packages.

If Windows shows "Windows protected your PC", click **More info**, then
**Run anyway**. If a download button fails on your network, download the
file in the browser (see "Setup" step 3 and "NYC PAD" below) and use the
path box on the setup page.

The sections below are for the normal version, which uses a Python that
is installed on the computer.

## Requirements

- Windows 10 or 11.
- Python 3.10 or newer from python.org. Select "Install for current user". You do not need admin rights.
- About 2 GB of free disk space for the statewide data.
- Admin rights are NOT necessary.

## Setup (one time)

1. Copy this folder to your computer, for example to `C:\Users\<you>\ny-address-validator`.
2. Double-click **Start Validator.bat**. On the first start, it installs the Python packages into the `.venv` folder (1-2 minutes). Then your browser opens the tool. The tool uses a small **synthetic** sample database until you do step 3.
3. Get the real statewide data:
   1. Go to the NYS GIS Resource Hub, NYS Address Points page:
      https://gis.ny.gov/streets-addresses
      (About the data: https://gis.ny.gov/streets-addresses-faqs)
   2. The direct statewide download on that page is a file geodatabase
      (.gdb), not a CSV. To get a **CSV**, open the "NYS Address Points"
      dataset on the hub
      (https://data.gis.ny.gov/datasets/dfa176b4cf284539812c05478dc028d2/about),
      click **Download**, and select CSV. To download only the counties
      that you need, apply a filter first
      (https://gis.ny.gov/how-download-filtered-data-nys-gis-resource-hub).
   3. Drag the downloaded CSV file onto **Build Reference.bat**. This makes `data\ny_addresses.duckdb`. It can take several minutes.
      If you have only the .gdb file: unzip it and drag the `.gdb` folder
      onto **Build Reference.bat**. The first time, the build downloads the
      DuckDB spatial extension, so it needs an internet connection.
4. Close the black window and start **Start Validator.bat** again. The sidebar shows the new data and its date.

If some rows in the CSV file are damaged (for example, a stray quote character),
the build skips them and shows how many it skipped, with examples. If the file
has x/y coordinates in meters (UTM zone 18N or Web Mercator), the build changes
them to latitude and longitude.

If the build script cannot find the columns, it shows the column names. Then
give the names yourself, for example:

```
.venv\Scripts\python.exe scripts\build_reference.py file.csv --map house=AddressNumber --map zip=ZipCode
```

5. Optional, for NYC: add the NYC PAD file (see "NYC PAD" below).

Update the data each quarter: do step 3 again. Then do step 5 again,
because step 3 makes a new database file.

### If you see "No module named duckdb"

The packages are not in the `.venv` folder. A `pip install` that you type
in a command window puts them in a different Python. Do these steps:

1. Open a command window in this folder.
2. Type: `.venv\Scripts\python.exe -m pip install -r requirements.txt`
3. Double-click **Start Validator.bat** again.

If step 2 shows "do not match the hashes", type the command again with
`--no-cache-dir` after `install`. If step 2 fails in a different way, delete the `.venv` folder and double-click
**Start Validator.bat**. It makes a new `.venv` folder and installs the packages.
Start Validator.bat also installs the packages again when one of them is missing.

## How to use

1. Double-click **Start Validator.bat**.
2. Drag one or more CSV files into the drop zone.
3. Check the column selections. The tool guesses them from the header names.
4. Click **Validate**.
5. Make a choice for the REVIEW rows in one of the three tabs:
   - **Review one by one**: your address is next to Match 1-3. Select one, then click **Save and next**.
   - **Bulk choices**: the REVIEW rows are in groups of the same problem. Accept Match 1 for a whole group, keep a whole group as entered, or click **Review these**.
   - **All rows (table)**: select a value in the **✏️ Your choice** column, then click **Save my choices**.
6. Click **Download CSV**, or **Prepare Excel file** and then **Download Excel**. The Excel file has separate sheets for REVIEW, HOUSE_NOT_FOUND, NO_SUCH_STREET, and INCOMPLETE rows.

## Best input format

The full specification is in [docs/INPUT_FORMAT.md](docs/INPUT_FORMAT.md).
It has the column rules, checks to run before you drop a file, and a
prompt that you can give to an LLM to write a Power Query or SQL
transformation.

Use split columns if you can. They give the best results:

| house_number | street | apt | city | zip |
|---|---|---|---|---|
| 123 | Main St | 4B | Albany | 12207 |

One full-address column also works ("123 Main St Apt 4B, Albany NY 12207").
Keep ZIP codes as text, so that Excel does not remove leading zeros.

## Output columns

The tool keeps all your columns and adds these columns:

| Column | Meaning |
|---|---|
| `status` | VALID, FIXED, REVIEW, HOUSE_NOT_FOUND, NO_SUCH_STREET, INCOMPLETE, or EMPTY. After your choices also KEPT or REJECTED |
| `input_address` | Your address on one line, as it is in your file |
| `confidence` | 0 to 1 |
| `std_house`, `std_street`, `std_unit`, `std_city`, `std_state`, `std_zip` | The standardized (corrected) address parts |
| `std_address` | The standardized address on one line |
| `county`, `latitude`, `longitude` | From the reference data |
| `bbl`, `bin` | NYC tax lot and building numbers (only with Geosupport) |
| `source` | The data that made the match |
| `reason` | What the tool changed, or why it did not find a match |
| `option_1` .. `option_3` | The candidates for REVIEW rows |

If one of your input columns has one of these names (for example
`status`), the tool renames your column to `input_<name>` (`input_status`).
The values in it do not change.

## How the tool decides

1. Exact match of house number + street + ZIP → VALID.
2. Exact house + street + city, but a different ZIP → FIXED (ZIP corrected).
3. Similar street name in the same ZIP or city, and the house number exists on that street → FIXED if the match is strong and clearly better than the next match. Otherwise REVIEW.
4. The street is correct, but the house number is one typo from a known number → REVIEW only. The tool never changes a house number automatically.
5. Two real streets with different suffixes ("State St" and "State Ave") → REVIEW only.
6. Numbered streets with different numbers ("W 42 St" and "W 24 St") → never FIXED.

A wrong automatic fix is worse than a REVIEW row, so the rules are strict.
On the synthetic test set: 95% of typo rows are fixed automatically, and 0 rows are fixed wrongly.

## NYC PAD (strongly recommended for NYC addresses)

The public NYS Address Points file has almost no addresses in the five
boroughs of New York City. For NYC addresses, the tool uses PAD
(Property Address Directory), the free NYC Planning address file that
Geosupport uses. It needs no installer. With PAD, the tool:

- Accepts a NYC address if the house number is inside a PAD house-number
  range on the same street and the same side of the street. The `source`
  column shows "NYC PAD".
- Accepts NYC street-name aliases from the PAD Street Name Dictionary.
  For example, "6 AVENUE" is AVENUE OF THE AMERICAS, and "CENTER ST" is
  CENTRE STREET. The tool uses an alias only in its own borough.
- Fixes typos in NYC street names, for example "EASTRN PKWY" becomes
  EASTERN PARKWAY (status FIXED). It does this only if the house number
  is in a PAD range on that street, and the match is clearly the best one.
- Never changes a NYC ZIP code automatically. The same street name can be
  two different streets ("EAST 5 STREET" is in Manhattan and in
  Brooklyn), so a ZIP change is always REVIEW.
- Adds the BBL (tax lot) and BIN (building number) to NYC rows.

To add PAD:

1. Do the steps in "Setup" first.
2. In a browser, go to NYC Planning's PAD download page
   (https://www.nyc.gov/content/planning/pages/resources/datasets/pad)
   and download the PAD zip file (Property Address Directory). NYC Open
   Data has the same file: https://data.cityofnewyork.us/download/bc8t-ecyu/application/zip
3. Unzip it. Keep **bobaadr.txt** and the **snd*.txt** file (for example
   snd26Ccow.txt) in the same folder. Drag **bobaadr.txt** onto
   **Add NYC PAD.bat**. The loader finds the snd file in the same folder.
4. Start the validator again. The sidebar shows the PAD file and its date.

PAD has a new release about each quarter. Each time, do steps 2 to 4 again.

**Note:** The PAD loader reads the header row of `bobaadr.txt`. It
needs these columns: `boro`, `lhnd`, `hhnd`, `stname`, `zipcode`, and
`b10sc` (or `scboro` and `sc5`). It uses `block`, `lot`, and `bin` if
they are in the file. If a column is missing, the loader stops and
shows all the column names. Tested on PAD release 26C (December 2026):
1,325,025 address rows and 121,069 street names.

## NYC Geosupport (optional)

NYC rows use the NYS address point data, so Geosupport is not necessary.
If your IT department installs NYC Planning's **Geosupport Desktop Edition**
(64-bit) and you run `.venv\Scripts\python.exe -m pip install python-geosupport`,
the sidebar shows a toggle. Geosupport adds street-name aliases, BBL, and BIN
for NYC addresses.

Geosupport needs an installer with admin rights, because it writes to
Program Files and sets system environment variables (`GEOFILES`, `PATH`).
On a locked computer, ask your IT department to install it.

## For developers

The tests run on GitHub Actions on Windows and Linux at each push to
`main` and each pull request (`.github/workflows/tests.yml`). The
accuracy tests run two times: without and with the PAD tables.

```
pip install -r requirements.txt
python sample/make_sample.py
python scripts/build_reference.py sample/sample_reference.csv --out data/sample.duckdb
python scripts/build_pad.py sample/sample_pad_bobaadr.txt --db data/sample.duckdb
python -m pytest -q
streamlit run app.py
```

The workflow `.github/workflows/portable-zip.yml` builds the portable ZIP
on Windows (`portable/build_zip.py`), tests it (`portable/smoke_test.py`),
and puts it on the `windows-portable` release at each push to `main`.

Project layout:

```
app.py                       Streamlit page
validator/normalize.py       Parse and normalize addresses (USPS abbreviations)
validator/router.py          NYC borough or not
validator/statewide_duckdb.py  Exact and fuzzy match against DuckDB
validator/nyc_pad.py         NYC PAD aliases and house-number ranges
validator/nyc_geosupport.py  Optional Geosupport path
validator/classify.py        Scores -> status rules
validator/pipeline.py        Column mapping and output table
scripts/build_reference.py   Builds the DuckDB file from the NYS file
scripts/build_pad.py         Adds the NYC PAD file to the DuckDB file
scripts/phase0_probes.py     Checks the audit findings against the reference data (changes nothing)
sample/                      Synthetic sample data (not real records)
portable/launcher.py         Portable version: setup page and launcher (standard library only)
portable/setup.html          Portable version: the setup page
portable/build_zip.py        Builds the portable ZIP
tests/                       Unit tests and the accuracy test
```

## Phase 0 probes (accuracy work)

Double-click **Run Phase 0 Probes.bat** (or run `python scripts/phase0_probes.py`).
The script changes nothing. It makes test addresses from the reference
data, runs them through the validator, and writes `phase0_output\phase0_report.html`.
The report has street names, cities, and ZIP codes, and no house numbers.
The file `phase0_details.csv` has the full test addresses. Keep it local.

The probes check these cases:

- A look-alike street has the house number, and the typed street is real
  ("Clinton St" and "Clifton St", "N Main St" and "S Main St").
- The house number is only in a different town with the same first 3 ZIP digits.
- A letter in the ZIP code ("1220O").
- Two spellings of the same street that get different keys ("RT 9" and "STATE ROUTE 9").

## Planned next steps

- Test the PAD loader with the current PAD release.
- Test with the real NYS file. Check the coverage in the counties that you use.
