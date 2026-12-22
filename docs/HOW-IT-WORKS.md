# How the NY Address Validator works

This page tells what the results mean and how the tool finds and corrects errors.
Back to the [README](../README.md).

## What "VALID" means

VALID ("Matched, format only") means that the address is in the official New
York State address point data (NYS SAM), and only the format changed: capital
letters, short forms (St, Ave) and the apartment format (FL 2). The house
number, street, city and ZIP are the same as in your file. If the city or ZIP
was added or changed, or the street name is an alias, the result is FIXED
("Corrected") and the details column tells what changed. If the city in your
file is a different place from the city of the ZIP, the result is REVIEW,
because the city or the ZIP can be wrong. A borough name in New York City
("Queens" for JAMAICA), or a town, village or hamlet in that ZIP ("Cheektowaga"
or "Brighton" for a Buffalo or Rochester ZIP), is the same place: FIXED.
VALID does not mean that USPS can deliver mail to the address.
The tool does not check apartment or unit numbers. It copies them to the output.

## How the tool decides

1. Exact match of house number + street + ZIP → VALID.
2. Exact house + street + city, but a different ZIP → FIXED (ZIP corrected).
3. Similar street name in the same ZIP or city, and the house number exists on that street → FIXED if the match is strong and clearly better than the next match. Otherwise REVIEW.
4. The street is correct, but the house number is one typo from a known number → REVIEW only. The tool never changes a house number automatically.
5. Two real streets with different suffixes ("State St" and "State Ave") → REVIEW only.
6. Numbered streets with different numbers ("W 42 St" and "W 24 St") → never FIXED.
7. The street in your file is a real street, but the house number is only on a
   street with a similar name ("Clinton St" and "Clifton St") → REVIEW only. Your
   address can be correct: the house number can be missing from the data.
8. Different directions ("N Main St" and "S Main St"), different one-letter names
   ("Avenue A" and "Avenue B"), or one more word ("Washington Ave" and
   "Washington Ave Ext") → REVIEW only.
9. The house number and street are only in a different town with a similar ZIP
   code → REVIEW only. The tool corrects a ZIP automatically only if the city agrees.
10. The ZIP in your file has the same street, but not your house number, and the
    house number is on that street in a different ZIP → REVIEW only. Your ZIP can
    be correct, and the house number can be wrong (two digits swapped) or missing
    from the data. The tool corrects a ZIP automatically only if the ZIP in your
    file does not have the street.

A wrong automatic fix is worse than a REVIEW row, so the rules are strict.
On the synthetic test set: 95% of typo rows are fixed automatically, and 0 rows are fixed wrongly.

## How the spell check works

The tool does not use a word dictionary. It compares each address with
the official address data. A street name is "correct" when it is in the
data for that ZIP code or city. The steps below are in the order that
the tool uses them. The code is in `program/validator/normalize.py`,
`program/validator/statewide_duckdb.py`, and `program/validator/classify.py`.

### Step 1: Write both sides in the same format

The tool changes your address and the official addresses to the same
simple format (a "key") before it compares them. Many differences are
format differences, not typos, and this step removes them.

| Rule | Example |
|---|---|
| Upper case, no punctuation | `St. Mark's Pl.` becomes `ST MARKS PL` |
| USPS street suffix abbreviations (Publication 28) | `STREET`, `STR`, `STRT` become `ST`; `AVENUE`, `AV`, `AVENU` become `AVE` |
| Direction abbreviations at the start or the end | `WEST 42 ST` becomes `W 42 ST`; `PARK AVENUE SOUTH` becomes `PARK AVE S` |
| Ordinal numbers | `42ND` becomes `42`; `FIFTH` becomes `5` (FIRST to TWELFTH) |
| Common first words | `SAINT` becomes `ST`, `MOUNT` becomes `MT`, `FORT` becomes `FT` |
| House numbers | Leading zeros removed (`0012` becomes `12`); `37-15` and `12A` stay |
| ZIP codes | First 5 digits; a lost leading zero is added (`6390` becomes `06390`) |
| A letter in a ZIP code | A letter that looks like a digit is read as the digit: `O` as `0`, `I` or `l` as `1`, `S` as `5` (`1220O` becomes `12200`). The `reason` column shows it. A ZIP with a different letter is not used |

### Step 2: Exact match

If the house number, street key, and ZIP are in the data, the address is
VALID. If the house number, street key, and city are in the data with a
different ZIP, the tool corrects the ZIP. It also looks for the same
house number and street in ZIP codes with the same first 3 digits. An area
with the same first 3 digits has many towns, so this result is FIXED only
if the city in your file agrees with it. If the city is different, or
empty, the result is REVIEW.

### Step 2b: Unit text in the street column

The tool moves unit text from the street column to the unit
(`std_unit`), and the `reason` column shows it. The unit is written in
the USPS form: the short unit word, then the number. The tool uses `#`
only when the input does not say what kind of unit it is.

| In the street column | Street | Unit |
|---|---|---|
| `MAIN ST APT 4B`, `MAIN ST #4B`, `MAIN ST SUITE 200` | `MAIN ST` | `APT 4B`, `# 4B`, `STE 200` |
| `MAIN ST 2ND FLOOR`, `MAIN ST LOT 12`, `MAIN ST BLDING 2, APT 3` | `MAIN ST` | `FL 2`, `LOT 12`, `BLDG 2 APT 3` |
| `APT 4B 123 MAIN ST`, `BLDG C 123 MAIN ST` | `123 MAIN ST` | `APT 4B`, `BLDG C` |
| `MAIN ST 4B`, `MAIN ST REAR` (no unit word, or a word that can be a name) | `MAIN ST` | `# 4B`, `REAR` |

Text that is not a unit does not go into the unit:

| In the street column | Result |
|---|---|
| `SUPER 8 4450 EASTERN BLVD` (a name before the house number) | The name is left out. The `reason` column shows it. |
| `E 29TH ST 10016 316` (a ZIP code in the street) | ZIP `10016`, unit `# 316` |
| `E 29TH ST, NEW YOR809` (a city after a comma) | City `NEW YOR`. The numbers are left out. |

The last row is only for a street that is in the data: the tool removes
the last word only if the rest is a real street of the ZIP or city. So
`AVENUE B`, `STATE ROUTE 9`, and `FRONT ST` stay complete. The tool does
not check that the unit exists.

### The corrected address in USPS form

The corrected address follows USPS Publication 28:

| Part | Rule | Example |
|---|---|---|
| Street name | As the reference data writes it. Only the common suffixes and directions are short | `ROCKY GLEN`, `W 42ND ST` |
| City in New York City | The USPS city for the ZIP code, not the borough | `NEW YORK` (Manhattan), `JAMAICA`, `FLUSHING` (Queens) |
| City spelling | The USPS spelling | `LEROY` becomes `LE ROY` |

If the town of the match is not a town that USPS uses for its ZIP code
(for example `POMONA 10931`, USPS: `HILLBURN`), the result is REVIEW
("2 CHECK BEFORE MAILING"). The NYS data can have the town or the ZIP
wrong, so a person must check it.

A NYC PAD record with no ZIP code or with ZIP 10000 (Central Park) is not
a mailing address. The tool does not use it for "1 OK TO MAIL".

### Step 2c: Another spelling of the same street name

If the street key is not a street of the ZIP or city, the tool compares
a second, stronger form of the name with the streets there. Two names
with the same second form are two spellings of one name, so this is
not a guess about a typo. The result is FIXED, and the reason shows
`(another spelling)`.

| Spellings that are the same name | Rule |
|---|---|
| `STATE ROUTE 9`, `NY 9`, `NYS RTE 9`, `ST RT 9`, `STATE HWY 9` | State highway forms |
| `COUNTY ROAD 12`, `COUNTY ROUTE 12`, `CR 12`, `CO RD 12` | County highway forms |
| `US HIGHWAY 20`, `US RT 20`, `US 20` | US highway forms |
| `ROUTE 9`, `RT 9` and a highway 9 of each class | No class in your file. If the area has `STATE ROUTE 9` and `COUNTY ROUTE 9`, the house number decides, or the result is REVIEW |
| `THIRTEENTH ST` and `13 ST`; `FORTY SECOND ST`, `FORTY-SECOND ST` and `42 ST` | Numbers as words, 13 to 99 |
| `MTN VIEW DR` and `MOUNTAIN VIEW DR`; `TPKE RD` and `TURNPIKE RD`; `AVE A` and `AVENUE A` | Short forms in each position of the name |
| `VANBUREN ST` and `VAN BUREN ST`; `MAINST`, `MAINSTREET` and `MAIN ST`; `NORTHMAIN ST` and `N MAIN ST` | The same letters with or without spaces |
| `MAIN ST N`, `NO MAIN ST` and `N MAIN ST` | Position and form of the direction |
| `MLK BLVD`, `DR MARTIN LUTHER KING JR BLVD` and `MARTIN LUTHER KING BLVD` | `MLK`, the title `DR`, and `JR` |

A state highway is never read as a county highway with the same
number, and `STATE ROUTE 9` is never `STATE ROUTE 9N`. This check does
not change the keys in the database, so a new build of the reference
data is not necessary.

### Step 3: Typos in the street name (similarity score)

The tool compares your street key with each street in the same ZIP code
or city. It does not compare with streets in other areas. For each pair
it calculates a score from 0 to 1. The score is the larger of these two
measures (library: `rapidfuzz`):

- **Jaro-Winkler similarity.** It counts the letters that the two names
  share in almost the same position, and it lowers the score for letters
  in a different order. It gives extra weight to names that start with
  the same letters, because typos are less frequent at the start of a
  word. This measure finds a missing letter, an extra letter, a wrong
  letter, and two letters in the wrong order (`STAET` and `STATE`).
- **Token sort ratio.** It puts the words of each name in alphabetical
  order and then compares the two texts. This measure finds words in a
  different order (`MAIN ST N` and `N MAIN ST`).

Then the tool applies three rules to the score:

| Situation | Rule | Reason |
|---|---|---|
| Your street has no suffix (`MAIN` and `MAIN ST`) | Score is at least 0.96 | It is safe to add a missing suffix |
| The two suffixes are different (`STATE ST` and `STATE AVE`) | Score is at most 0.90 | These are usually two real streets |
| The numbers are different (`W 42 ST` and `W 24 ST`) | Score is at most 0.85 | These are two different streets |

A street is a candidate only if its score is 0.80 or more **and** your
house number is on that street in the data. The house number check
removes most streets that only look similar.

Some differences are small as text, but they are usually two different
real streets. For these, the score does not decide. The candidate is
always REVIEW, and the `reason` column starts with the cause:

| Situation | Example | Reason starts with |
|---|---|---|
| The street in your file is a real street in that ZIP or city, and the house number is on a similar street | `CLINTON ST` and `CLIFTON ST` | the typed street exists but this house number is on a similar street |
| Different directions | `N MAIN ST` and `S MAIN ST` | the direction is different |
| Different one-letter names | `AVENUE A` and `AVENUE B` | a one-letter part of the street name is different |
| One more whole word | `WASHINGTON AVE` and `WASHINGTON AVE EXT` | the street names differ by a whole word |
| A direction is added or removed, and the area has two streets with that name | `MAIN ST`, where `N MAIN ST` and `S MAIN ST` exist | more than one street has this name with a direction |

In these cases your address can be correct, and the house number can
be missing from the data. The tool shows the similar address as an
option, and you can keep your address ("Keep as entered"). In the
**Bulk choices** tab, these rows are in the group "Another real street
or town".

A missing direction is added automatically only if the area has one
street with that name (`MADISON ST` becomes `N MADISON ST` when there is
no other Madison Street). A missing street type is added automatically
(`MAIN` becomes `MAIN ST`).

### Step 4: Typos in the city, the ZIP, and the house number

- **City.** If the city is not in the data, the tool uses the closest
  known city name with a Jaro-Winkler score of 0.90 or more (`BROOKLN`
  becomes `BROOKLYN`). This lowers the score of the address by 0.02.
- **ZIP.** A ZIP that is different from the ZIP in the data lowers the
  score by 0.02. The tool shows the change in the `reason` column.
- **House number.** If the street is correct (score 0.95 or more) but the
  house number is not on it, the tool looks for known house numbers on
  that street that are one typo away: one digit added, removed, or
  changed (Levenshtein distance 1), or two digits in the wrong order
  (`1243` and `1234`). These are always REVIEW. The tool never changes a
  house number automatically. The options are in the order of the most
  usual typing errors: two digits next to each other swapped, two other
  digits swapped, one digit wrong, one digit missing or added. House
  numbers in your ZIP come before house numbers in a different ZIP of
  the city. If the same house number is at a different place (a similar
  street, a different ZIP, a different town), that address is one of the
  3 options too.

### Step 5: Street names that sound the same

If no street has a similar spelling, the tool looks for a street that
sounds the same (library: `jellyfish`, Metaphone codes). Metaphone
changes each word to a short code for its sound in English, so
`KATHERINE` and `CATHERINE` get the same code. The tool makes the code
from the street name without its suffix. Numbers stay as they are. A
sound-alike match has a score of 0.85, so it is always REVIEW
(`LUCAUT LN` for `LOOKOUT LN`).

### Step 6: NYC street names (PAD)

In New York City, the PAD Street Name Dictionary gives all the official
names of a street. The tool accepts an alias in its own borough
(`6 AVENUE` is `AVENUE OF THE AMERICAS`). It uses the same similarity
score as in step 3 for typos in NYC street names, and a candidate needs
a PAD house-number range that contains the house number.

### Step 7: FIXED or REVIEW

The tool puts the candidates in order of score and then decides:

| Result | Condition |
|---|---|
| FIXED | The best score is 0.92 or more, **and** it is at least 0.04 higher than the next candidate, **and** the house number did not change, **and** none of the REVIEW-only situations in steps 2 and 3 applies |
| REVIEW | A candidate has a score of 0.80 or more, but one of the conditions for FIXED is not true. The tool shows up to 3 options |
| Not found | No candidate has a score of 0.80 or more |

The `reason` column shows each change (for example
`street 'STAET STREET' -> 'STATE STREET'` or `ZIP 10063 -> 10036`), and the
`confidence` column shows the score.

### What the spell check does not do (known limits)

The script `program/scripts/phase0_probes.py` measures these items on the real
data. Work on them is in progress.

- It does not check that an apartment or unit number exists.
- If the street in your file is not in your ZIP or city, and a street
  with a similar name is ("HILL LN" and "HILLTOP LN"), the tool can change
  it automatically. The street in your file can be a real street in a
  different town.
- PO boxes ("PO BOX 12") have the status PO_BOX, and addresses in another
  state have the status OUT_OF_STATE (still deliverable, mailed as written).
  The tool does not check them. Rural
  routes ("RR 2 BOX 5") have the status INCOMPLETE.
- A fraction in the house number ("123 1/2 MAIN ST") and a house number
  without a space ("123MAIN ST") are not read correctly from the street column.

### Measured results (14 December 2026)

Measured with `program/scripts/phase0_probes.py` on the NYS Address Points
(5,623,311 addresses) and PAD 26C. "Before" is the tool without the
REVIEW-only rules 7 to 9 in "How the tool decides". "After" is the tool
with these rules.

| Test | Before | After |
|---|---|---|
| Look-alike streets: changed to the other street automatically | 321 of 344 | 0 of 344 |
| Other town with a similar ZIP code: moved automatically | 100 of 100 | 0 of 100 |
| A letter in the ZIP code: read as a different ZIP | 100 of 100 | 0 of 100 |
| Ordinary errors, 1,633 real addresses with one error: correct | 1,395 | 1,383 |
| Ordinary errors: correct, but the unit was lost | 17 | 0 |
| Ordinary errors: wrong address | 5 | 1 |
| Ordinary errors: REVIEW | 208 | 241 |
| Ordinary errors: not found | 8 | 8 |

The one wrong address after the rules is a record of the reference data
with unit text in its street name ("CAMPING LOOP ROAD SITE A10"). The
tool matched it to "CAMPING LOOP ROAD" at the same house number and ZIP.

Large test with the rules (**developer\Run Large Accuracy Test.bat**, 47,621 real
addresses with one error, 17 kinds of error):

| Result | Rows |
|---|---|
| Correct (VALID or FIXED) | 40,489 |
| Wrong address | 5 |
| REVIEW, the right answer is option 1 | 5,494 |
| REVIEW, the right answer is option 2 or 3 | 970 |
| REVIEW, the right answer is not an option | 467 |
| Not found | 196 |

The wrong-fix rate is 5 of 40,494 automatic results (1.2 in 10,000; the
upper limit of the 95% interval is 2.9 in 10,000). All 5 are in one kind
of error: two digits of the house number swapped. For the 16 other kinds
of error together, there are 0 wrong results in 40,489 automatic results.
**developer\Show Wrong Rows.bat** lists the wrong rows without house numbers.

In all 5 rows, the street is one street in two ZIP codes of one city,
and the swapped house number exists in the other ZIP. The tool read
this as a wrong ZIP. Rule 10 in "How the tool decides" is for this case.

Large test with steps 2b and 2c and a first form of rule 10 (the same
47,621 addresses):

| Result | Before | After |
|---|---|---|
| Correct (VALID or FIXED) | 40,489 | 42,584 |
| Wrong address | 5 | 2 |
| REVIEW | 6,931 | 4,888 |
| Not found | 196 | 147 |
| Unit text in the street column: correct | 1,484 of 3,000 | 3,000 of 3,000 |
| A space removed: correct | 2,390 of 3,000 | 2,981 of 3,000 |

The first form of rule 10 corrected the ZIP if the house number was
outside the house numbers of the ZIP in the file. The 2 wrong rows are
this case ("561 CRESCENT AVENUE, BUFFALO 14214" typed as 651: the house
651 is in 14216). Rule 10 is now as written above.

Large test with rule 10 as written above, the new order of the REVIEW
options and one-line addresses read by their commas (48,479 addresses:
the same 47,621, and 858 of two new kinds of error):

| Result | Count |
|---|---|
| Correct (VALID or FIXED) | 43,427 |
| Wrong address | 1 |
| REVIEW, the right answer is option 1 | 4,791 |
| REVIEW, the right answer is option 2 or 3 | 105 |
| REVIEW, the right answer is not an option | 11 |
| Not found | 144 |

The 1 wrong row is a test address that is real: house 440 was typed as
404, and 404 is an address in NYC PAD, so VALID is the correct result.
Without that row there are 0 wrong results in 43,427. The upper limit of
the 95% interval is about 0.9 in 10,000, which supports the target of 1
in 10,000 for these kinds of error.

- A swapped house number (3,000 rows): the right number is option 1 in
  2,964 rows and option 2 or 3 in 35. Before, it was not an option in 437.
- Cost of rule 10: 49 rows with a wrong ZIP are now REVIEW, because the
  wrong ZIP has the same street.
- One-line addresses without an error: 3,000 of 3,000 are VALID
  (before: 2,989).

Known limit, from probe D: if a house number is not in the data and the
street name has a typing error, the tool can choose a similar street that
has the number. This occurred in 7 of 3,000 such test addresses
("13 SHERIDNA AVENUE": Sheridan Avenue does not have house 13, Sherman
Avenue has it, and the tool chose Sherman Avenue). If only the house
number is not in the data, 0 of 3,000 were wrong. A rule for this case is
the next change.

## Tested data versions

This tool is tested only with the data releases below. The NYS and NYC
offices can change the file layout, the column names, or the download
links in a new release. If you use a newer release and the build or the
results look wrong, compare it with these releases first.

| Data | Release tested | Size |
|---|---|---|
| NYS Address Points CSV (`NYS_Address_Points_1697399394052367701.csv`) | downloaded 2026-12-11 | 5,626,480 records, 62 columns, x/y in UTM 18N |
| NYC PAD (`bobaadr.txt`, `snd26Ccow.txt`) | 26C, downloaded 2026-12-11 | 1,325,025 address rows, 121,069 street names |
