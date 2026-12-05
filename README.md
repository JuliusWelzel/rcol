# rcol

[![CI](https://github.com/JuliusWelzel/rcol/actions/workflows/ci.yml/badge.svg)](https://github.com/JuliusWelzel/rcol/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![PyPI version](https://badge.fury.io/py/rcol.svg)](https://badge.fury.io/py/rcol)

rcol (RedCap Uni Oldenburg) is a Python package of ready-made REDCap instruments, with an upload that **adds** them to your project without touching what is already there.

**Tested on:** Windows, Linux, macOS | **Python:** 3.10, 3.11, 3.12, 3.13, 3.14

## Upgrading from 0.x: your old `upload_instruments.py` no longer works

If your script now stops with this error, you are in the right place:

```text
TypeError: cannot concatenate object of type '<class 'rcol.instrument.Instrument'>'; only Series and DataFrame objs are valid
```

In 1.0.0 `fal`, `ehi`, `bdi_ii` and every other instrument are `Instrument` objects, not DataFrames, so `pd.concat([fal, ehi])` raises. That is deliberate, because of what the old recipe did next.

> **What the old recipe did.** The old script sent your instruments to REDCap's metadata import. That call **replaces the project's entire data dictionary**. Every form that was not in the payload was **deleted, together with its data**. Importing two forms and then one left only the one. This was measured against a live REDCap server on 2026-12-05. If you ran the old script against a project that already held other instruments, those instruments are gone from the dictionary; check the Online Designer.

Old (do not use):

<!-- legacy-recipe:start -->
```python
combined = pd.concat([fal, ehi, bdi_ii], ignore_index=True)
rc_project = Project(api_url, RC_API_KEY)
rc_project.import_metadata(combined, import_format="df")   # replaces the whole dictionary
```
<!-- legacy-recipe:end -->

New:

```python
import rcol
from rcol.instruments import fal, ehi, bdi_ii

project = rcol.connect()                                    # reads your token and URL, see below
rcol.add_instruments(project, [fal, ehi, bdi_ii], plan_only=True)   # preview, writes nothing
```

Then, when the plan looks right:

```python
result = rcol.add_instruments(project, [fal, ehi, bdi_ii])          # the real upload
print(result)                                                       # includes a warnings count if there are any
```

`add_instruments` exports your project's current dictionary, adds the new instruments to it, saves a backup file, uploads the union, and then re-reads the project to check that REDCap stored what was sent. Forms already in the project are kept. It refuses production projects, and if anything looks wrong it stops and says "Nothing was uploaded".

**If you have run the old script before**, your project already holds those forms, so the new recipe stops with a `FormExistsError` and changes nothing. That is expected. Take the instruments the project already has out of your list and upload only the new ones; the `plan_only=True` preview tells you which is which before anything is written. rcol never updates an existing form: changing one is a separate job, done in the REDCap Online Designer. Production projects are refused outright, so make changes to a live project in the Online Designer too.

**If the old script already deleted forms**, rcol cannot bring them back. The backups it writes only protect future uploads. Missing instruments have to be rebuilt by hand, or restored from a REDCap-side snapshot if your administrator has one.

Your **token** carries over: `rcol.connect()` still reads `RC_API_KEY`. The **URL does not**: the old scripts hard-coded it, so you must now add `REDCAP_API_URL` to your `.env`. The two-line `.env` is:

```ini
REDCAP_API_URL=https://your-redcap-server/api/
RC_API_KEY=...        # your existing token, still read
```

(Or set `REDCAP_API_TOKEN` instead of `RC_API_KEY`; that is the preferred name.)

Full walkthrough: [Upload Instruments](https://github.com/JuliusWelzel/rcol/blob/main/docs/setup/upload-instruments.md).

## Installation

```bash
pip install rcol
```

## Quick Start

```python
import rcol
from rcol.instruments import fal, ehi, bdi_ii

# Use individual instruments
print(f"FAL has {len(fal)} fields")
print(fal.df.head())             # .df is a pandas DataFrame, for looking at the fields

# Connect: REDCAP_API_URL and REDCAP_API_TOKEN from the environment or a .env file
project = rcol.connect()

# 1. Preview. Runs every check, reads your project, writes nothing.
plan = rcol.add_instruments(project, [fal, ehi, bdi_ii], plan_only=True)
print(plan)

# 2. Upload. Keeps the forms already in the project and saves a backup first.
result = rcol.add_instruments(project, [fal, ehi, bdi_ii])
print(result)
print("backup:", result.project_backup)
```

A `warnings:` line in the printed result means the upload went ahead but rcol noticed something worth a look; `result.warnings` lists each one.

If the upload goes wrong, put the old dictionary back with `rcol.restore_dictionary(project, result.project_backup)`.

## Available Instruments

- `fal`: Fragebogen zur Allgemeinen Leistungsfähigkeit (General Performance Questionnaire)
- `ehi`: Edinburgh Handedness Inventory
- `bdi_ii`: Beck Depression Inventory II
- `moca`: Montreal Cognitive Assessment (`instruments.moca` and `rtg.moca` share five field names and cannot be in the same project)
- `tmt`: Trail Making Test
- `wnss`: Weinstein's Noise Sensitivity Scale (WNSS-21)


## Creating Custom Instruments

Build an `Instrument` from a list of field records. Missing columns are filled in; `form_name` is set from the instrument:

```python
import rcol
from rcol import Instrument
from rcol.instruments import fal

custom_instrument = Instrument(
    name="custom_form",
    form_name="custom_form",
    fields=[
        {"field_name": "custom_field_1", "field_label": "Custom Field 1", "field_type": "text"},
        {"field_name": "custom_field_2", "field_label": "Custom Field 2", "field_type": "radio",
         "choices": "1, Yes | 0, No"},
    ],
)

project = rcol.connect()
rcol.add_instruments(project, [fal, custom_instrument], plan_only=True)  # look first
rcol.add_instruments(project, [fal, custom_instrument])
```

To add a question to a built-in instrument, copy its records and append yours before building the new `Instrument`:

```python
fal_extended = Instrument(
    "fal", "fal",
    [*fal.records(), {"field_name": "fal_like_redcap", "field_label": "Do you like REDCap?",
                      "field_type": "radio", "choices": "1, Yes | 0, No"}],
)
```

A form that is already in the project is never replaced: uploading `fal` twice stops with `FormExistsError`. Change an existing form in the REDCap Online Designer.

**See `tutorial_custom_instruments.py` for a complete guide with all REDCap metadata fields.**

## Running Tutorial Scripts

Two tutorial scripts (plus an RTG variant) are provided in the repository to help you get started:

1. **`tutorial_custom_instruments.py`** - Create custom instruments and extend existing ones
2. **`tutorial_existing_instruments.py`** - Use existing instruments from rcol and the RTG (Research Template Gallery)

To run these tutorials after installing rcol:

```bash
# Install rcol and dependencies
pip install rcol python-dotenv PyCap

# Set up your REDCap API credentials
# Create a .env file with:
# REDCAP_API_URL=https://your-redcap-server/api/
# REDCAP_API_TOKEN=your_api_token_here

# Download the tutorial scripts from the repository
# Then run them:
python tutorial_custom_instruments.py
python tutorial_existing_instruments.py
```

**Note:** The tutorials require valid REDCap API credentials. Set `REDCAP_API_URL` and `REDCAP_API_TOKEN` (the older `RC_API_KEY` still works for the token) or create a `.env` file with them before running the tutorials. Each tutorial previews with `plan_only=True` and asks before it uploads.

## Contributing a New Instrument

1. **Fork this repository**

2. **Add your instrument data** in `src/rcol/instruments.py`:
   ```python
   from rcol.instrument import Instrument

   # Define your instrument fields
   my_instrument_data = [
       {
           "field_name": "record_id",
           "form_name": "my_instrument",
           "field_type": "text",
           "field_label": "Record ID",
           # ... other REDCap metadata fields
       },
       # ... more fields
   ]

   # Wrap the records in an Instrument
   my_instrument = Instrument("my_instrument", "my_instrument", my_instrument_data)
   ```

3. **Run the instrument test suite** to validate your template. The shared tests automatically pick up every `Instrument` exported from `rcol.instruments` and check for required REDCap metadata, non-empty field names, and duplicate protection:

    ```bash
    uv run --with pytest pytest -k instrument
    ```

    If you add custom validation that needs extra assertions, extend `tests/test_templates.py` accordingly.

4. **Preview the documentation (optional).** The MkDocs site renders the instrument tables directly from `rcol.instruments`. To check the output locally:

    ```bash
    uv run --group docs mkdocs serve
    ```

5. **Submit a pull request.** Every PR triggers the GitHub Actions CI workflow, which runs the instrument tests across Windows, Linux, and macOS with Python 3.10-3.14. Make sure the workflow badge stays green before requesting review.

## Development

```bash
# Clone and install for development
git clone https://github.com/JuliusWelzel/rcol.git
cd rcol
uv sync

# Run tests
uv run pytest

# Build package
uv build
```

## Documentation

The documentation site is powered by MkDocs and `mkdocstrings`, so instrumentation
tables are rendered directly from `rcol.instruments` at build time.

```bash
# Serve docs locally
uv run --group docs mkdocs serve

# Build static site
uv run --group docs mkdocs build
```

## License

MIT
