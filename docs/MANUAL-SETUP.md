# Setup without the portable ZIP, and the NYC data

Most people use the portable ZIP (see the [README](../README.md)). This page is
for a folder from GitHub ("Code", then "Download ZIP"), which uses a Python
that is installed on the computer. It also has the details about the NYC data.

## Requirements

- Windows 10 or 11.
- Python 3.10 or newer from python.org. Select "Install for current user". You do not need admin rights.
- About 2 GB of free disk space for the statewide data.
- Admin rights are NOT necessary.

## Setup (one time)

1. Copy this folder to your computer, for example to `C:\Users\<you>\ny-address-validator`.
2. Double-click **1 Start Validator.bat**. On the first start, it installs the Python packages into the `.venv` folder (1-2 minutes). Then your browser opens the tool. The tool uses a small **synthetic** sample database until you do step 3.
3. Get the real statewide data. The easy way: double-click **2 Update.bat**
   and choose **2**. The setup page opens. Click **Download and build**, then
   **Download and add PAD**. The manual way:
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
   3. Drag the downloaded CSV file onto **More Tools\Load NYS Address Data.bat**. This makes `data\ny_addresses.duckdb`. It can take several minutes.
      If you have only the .gdb file: unzip it and drag the `.gdb` folder
      onto **More Tools\Load NYS Address Data.bat**. The first time, the build downloads the
      DuckDB spatial extension, so it needs an internet connection.
4. Close the black window and start **1 Start Validator.bat** again. The sidebar shows the new data and its date.

If some rows in the CSV file are damaged (for example, a stray quote character),
the build skips them and shows how many it skipped, with examples. If the file
has x/y coordinates in meters (UTM zone 18N or Web Mercator), the build changes
them to latitude and longitude.

If the build script cannot find the columns, it shows the column names. Then
give the names yourself, for example:

```
.venv\Scripts\python.exe program\scripts\build_reference.py file.csv --map house=AddressNumber --map zip=ZipCode
```

5. Optional, for NYC: add the NYC PAD file (see "NYC PAD" below).

Update the data each quarter: do step 3 again. Then do step 5 again,
because step 3 makes a new database file.

### If you see "No module named duckdb"

The packages are not in the `.venv` folder. A `pip install` that you type
in a command window puts them in a different Python. Do these steps:

1. Open a command window in this folder.
2. Type: `.venv\Scripts\python.exe -m pip install -r program\requirements.txt`
3. Double-click **1 Start Validator.bat** again.

If step 2 shows "do not match the hashes", type the command again with
`--no-cache-dir` after `install`. If step 2 fails in a different way, delete the `.venv` folder and double-click
**1 Start Validator.bat**. It makes a new `.venv` folder and installs the packages.
1 Start Validator.bat also installs the packages again when one of them is missing.
You can also double-click **2 Update.bat** and choose **3** (Repair).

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

The easy way: double-click **2 Update.bat**, choose **2**, and click
**Download and add PAD** on the setup page. The manual way:

1. Do the steps in "Setup" first.
2. In a browser, go to NYC Planning's PAD download page
   (https://www.nyc.gov/content/planning/pages/resources/datasets/pad)
   and download the PAD zip file (Property Address Directory). NYC Open
   Data has the same file: https://data.cityofnewyork.us/download/bc8t-ecyu/application/zip
3. Unzip it. Keep **bobaadr.txt** and the **snd*.txt** file (for example
   snd26Ccow.txt) in the same folder. Drag **bobaadr.txt** onto
   **More Tools\Load NYC Address Data.bat**. The loader finds the snd file in the same folder.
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
