# NY Address Validator

A local tool that checks New York State addresses in CSV files.

- It marks each address **VALID** ("Matched, format only") when the address
  is in the official data and only the format changed (capital letters, short
  forms, apartment format).
- It fixes typos and other errors when one fix is clear (**FIXED**,
  "Corrected"): a street, city or ZIP that changed.
- It shows up to 3 options when the fix is not clear (**REVIEW**). You choose.
- It marks a street name that only sounds like a real street ("Lucaut Ln"
  for "Lookout Ln") as **REVIEW**. It never fixes these automatically.
- When it finds no good match, it tells you why:
  - **HOUSE_NOT_FOUND**: the street exists, but the house number is not in
    the data. The address can be real (for example, a new building).
  - **NO_SUCH_STREET**: no street with that name, or a similar name, in that
    ZIP or city. This is most likely a bad address.
  - **INCOMPLETE**: no house number, no street, or no ZIP and no city.
- Two kinds of rows are not checked, because the reference data does not
  have them:
  - **OUT_OF_STATE**: an address in another state ("..., HOBOKEN NJ 07030").
    It is still deliverable: mail it as written.
  - **PO_BOX**: a PO Box ("PO BOX 12"). It can be a good mailing address.

The tool cannot say if an address gets mail. Only USPS can say that. The
NYS data has no PO boxes, and it does not have all new buildings.

All work stays on your computer. The tool does not send data to the internet.

## What is in this folder

| Name | What it is for |
|---|---|
| **1 Start Validator.bat** | Starts the validator. This is the file that you use every day. |
| **2 Update.bat** | Gets a new version of the tool (choice 1), new address data (choice 2), or repairs the tool (choice 3). |
| **3 Make Desktop Shortcut.bat** | Puts a "NY Address Validator" shortcut on your desktop. Do this one time. |
| **More Tools** | The manual way to load address data from files that you downloaded yourself. Most people do not need it. |
| **data** | Your address database, your settings, and your saved choices. Do not delete it. |
| **docs** | Help pages. |
| **program** | The program files. Do not change them. |
| **developer** | Tests and accuracy tests for developers. You do not need them. |

The tool makes a **python** or **.venv** folder for its Python packages. Do not
delete it.

## Set up (one time)

Use the portable ZIP. It has its own small Python. You do not install Python,
and you do not need admin rights. Nothing is installed in Windows.

1. Download the ZIP (about 15 MB):
   https://github.com/Halcykon/nys-address-validator/releases/download/windows-portable/NY-Address-Validator-Windows.zip
2. Right-click the ZIP, click **Extract All**, and extract it to a folder in
   your user folder, for example `C:\Users\<you>\NY Address Validator`.
   Do not start the tool from inside the ZIP.
3. Open the folder and double-click **1 Start Validator.bat**. A black window
   opens (keep it open), and your browser shows the setup page.
4. On the setup page, click the buttons in this order:
   1. **Install packages**: downloads the program packages (about 150 MB,
      1 to 3 minutes).
   2. **Download and build**: downloads the New York State address data
      (about 1.6 GB) and builds the database (several minutes).
   3. **Download and add PAD**: adds the New York City address data.
5. Click **Open the validator**.
6. Optional: double-click **3 Make Desktop Shortcut.bat**.

If Windows shows "Windows protected your PC", click **More info**, then
**Run anyway**.

If you have a folder from GitHub ("Code", then "Download ZIP") and Python is
installed on the computer, read [docs/MANUAL-SETUP.md](docs/MANUAL-SETUP.md).

## Check a file

1. Double-click **1 Start Validator.bat** (or the desktop shortcut). Your
   browser opens the validator.
2. Drag your CSV file into the page.
3. Check the columns that the tool selected, and click **Validate**.
4. Make a choice for the REVIEW rows.
5. Click **Download CSV** or **Download Excel**.

Close the black window to stop the validator. More details:
[docs/USING.md](docs/USING.md).

## Update

Close the validator first. Then double-click **2 Update.bat** and type a
number:

| Choice | What it does | When |
|---|---|---|
| **1** The program | Gets the newest version of the tool from GitHub. Keeps your data and your saved choices. | When there is a new version. |
| **2** The address data | Opens the setup page. Click **Download and build** and **Download and add PAD**. | Each quarter. |
| **3** Repair | Opens the setup page. Click **Install packages** to install the packages again. | When the tool does not start. |

Git and admin rights are not necessary.

If a download does not work on your network (for example, a certificate
error), download the file in your browser:

- **The program:** download
  https://github.com/Halcykon/nys-address-validator/archive/refs/heads/main.zip
  and drag the ZIP file onto **2 Update.bat**. You do not choose a number.
- **The address data:** on the setup page, open **I already have the CSV or
  .gdb file** and **I already have the PAD zip file**. Each one shows the
  download link. Paste the path of the downloaded file, and click the button.

### A copy from before 22 December 2026

An older copy has **Update Validator.bat** instead of **2 Update.bat**.
Double-click **Update Validator.bat** one time, or drag the main.zip file
(see above) onto it. It moves your copy to the new folders and deletes the
old files. Your **data** folder does not change. Then
double-click **3 Make Desktop Shortcut.bat** again, because the old shortcut
does not work after the update.

## More help

- [docs/USING.md](docs/USING.md): how to use the validator, the input format, and the output columns.
- [docs/INPUT_FORMAT.md](docs/INPUT_FORMAT.md): the best input format, in detail.
- [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md): what the results mean, and how the spell check works.
- [docs/MANUAL-SETUP.md](docs/MANUAL-SETUP.md): setup with your own Python, the NYC data, and problems with the packages.
- [developer/README.md](developer/README.md): for developers.
