# How to use the NY Address Validator

Back to the [README](../README.md).

## Check a file

Tip: double-click **3 Make Desktop Shortcut.bat** one time. It puts a
**NY Address Validator** shortcut with an icon on your desktop (no admin
rights). The shortcut does the same as **1 Start Validator.bat**, and you can
drag CSV files onto it too. If you move the folder, run it again.

1. Double-click **1 Start Validator.bat**. Your browser shows a progress bar
   while the validator starts (usually 5-30 seconds), then opens the validator.
   Streamlit does not ask for an email address.
2. Drag one or more CSV files into the drop zone. Or, in step 1, drag the CSV
   files onto **1 Start Validator.bat**: the validator opens with these files.
3. Check the column selections. The tool guesses them from the header names. When a new file has the same column names as an earlier file, the tool uses the columns that you selected for that file.
4. Click **Validate**. The page shows the rows done, the speed (rows per second), and the time left. The run continues if you close the browser tab. To see it again, open http://localhost:8501. Do not close the black Validator window.
5. Make a choice for the REVIEW rows in one of the three tabs:
   - **Review one by one**: your address is next to Match 1-3. Click a choice, or press its key. Each choice saves the row and opens the next row that needs a choice.
     - Keys: **1**, **2**, **3** = Match 1-3 · **4** = keep as entered · **5** = reject · **←** = back · **→** = skip · **Ctrl+Z** = undo the last choice (also for bulk choices).
     - Press **?** (or click **Shortcuts**) to see all keys in a window. **Esc** closes it.
     - A yellow **Check with care** box shows on rows where the house number, street or town changes. Look at these before you press a key.
   - **Bulk choices** for 25 rows or more ask you to confirm first. The window shows the first rows.
   - **Download CSV** and **Download Excel** make the file when you click, so the file always has your newest choices.
     - The keys do not work while the cursor is in a text box. Click an empty area of the page first.
   - **Continue later**: the tool saves your choices on this computer (`data/review_saves`) after each choice. Drop the same files again, click **Validate**, then click **Continue where I stopped**. The saved choices are only for those exact files and columns.
   - **Bulk choices**: the REVIEW rows are in groups of the same problem. Accept Match 1 for a whole group, keep a whole group as entered, or click **Review these**.
   - **All rows (table)**: select a value in the **✏️ Your choice** column, then click **Save my choices**.
6. Click **Download CSV**, or **Prepare Excel file** and then **Download Excel**. The Excel file has separate sheets for REVIEW, HOUSE_NOT_FOUND, NO_SUCH_STREET, and INCOMPLETE rows.

### Save the results to a folder automatically

1. In the sidebar, under **Save results**, paste a folder path, for example `\\server\share\addresses` or `H:\Documents\results`. To get the path, click the address bar in File Explorer and copy it.
2. Turn on **Save the results to this folder after each run**.
3. When a run ends, the tool writes `<input file>_validated_<date>_<time>.csv` to that folder. You do not have to click Download.
4. After you make REVIEW choices, click **💾 Save to my folder**. The tool replaces the file of this run with a file that has your choices.

The tool keeps the folder, the on/off setting, and the column selections in `data\settings.json`. Updates do not change the `data` folder.

## Best input format

The full specification is in [INPUT_FORMAT.md](INPUT_FORMAT.md).
It has the column rules, checks to run before you drop a file, and a
prompt that you can give to an LLM to write a Power Query or SQL
transformation.

Use split columns if you can. They give the best results:

| house_number | street | apt | city | zip |
|---|---|---|---|---|
| 123 | Main St | 4B | Albany | 12207 |

One full-address column also works ("123 Main St Apt 4B, Albany NY 12207").
Put a comma after the street line, and between the city and the state if you
can ("123 Main St, Apt 4B, Albany, NY 12207"). The tool reads an address with
commas by its commas. The state and the ZIP can also be separate parts
("12 Elm St, Troy, NY, 12180"), and "USA" at the end is ignored. For an
address without commas it uses a parser model,
which can put a word of the city into the street.
Keep ZIP codes as text, so that Excel does not remove leading zeros.

## Output columns

**Change the names and order.** In step 4, open *Columns of the output file:
names and order*. Type a new position number to move a column, or type a new
name. Untick *Show in the table* to hide a column in the app's table (it is
still in the files). The app uses your names and order in the table, the CSV,
and the Excel Data sheet, and remembers them for files with the same columns.
*Reset* gives the standard names and order. In the *All rows (table)* tab,
*Show all columns* also shows the columns from your source file.

The tool keeps all your columns and adds these columns:

| Column | Meaning |
|---|---|
| `status` | VALID, FIXED, REVIEW, HOUSE_NOT_FOUND, NO_SUCH_STREET, INCOMPLETE, PO_BOX, OUT_OF_STATE, or EMPTY. After your choices also KEPT or REJECTED |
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
