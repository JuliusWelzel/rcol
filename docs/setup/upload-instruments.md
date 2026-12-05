# Step 5: Upload Instruments

This guide explains how to add `rcol` instruments to your REDCap project with `rcol.add_instruments`.

## Coming from an old `upload_instruments.py`?

If your saved script now fails with this error, this is the page to read:

```text
TypeError: cannot concatenate object of type '<class 'rcol.instrument.Instrument'>'; only Series and DataFrame objs are valid
```

In rcol 1.0.0 the instruments (`fal`, `ehi`, `bdi_ii`, ...) are `Instrument` objects, not DataFrames, so `pd.concat([fal, ehi])` raises. The old recipe is gone on purpose:

!!! danger "What the old script did"
    It sent your instruments to REDCap's metadata import, which **replaces the project's entire data dictionary**. Every form that was not in the payload was **deleted, together with its data**. Measured against a live REDCap server on 2026-12-05: two forms imported, then one, and the other was gone. If you ran the old script against a project that already held other instruments, check the Online Designer for what is missing.

<!-- legacy-recipe:start -->
=== "Old (do not use)"

    ```python
    instruments = pd.concat([fal, ehi, bdi_ii], ignore_index=True)
    rc_project = Project(api_url, RC_API_KEY)
    rc_project.import_metadata(instruments, import_format="df")  # replaces everything
    ```
<!-- legacy-recipe:end -->

=== "New"

    ```python
    import rcol
    from rcol.instruments import fal, ehi, bdi_ii

    project = rcol.connect()
    rcol.add_instruments(project, [fal, ehi, bdi_ii], plan_only=True)  # preview
    rcol.add_instruments(project, [fal, ehi, bdi_ii])                   # upload
    ```

**If you have run the old script before**, your project already holds those forms, so the new recipe stops with a `FormExistsError` and changes nothing. That is expected. Take the instruments the project already has out of your list and upload only the new ones; the `plan_only=True` preview tells you which is which before anything is written. rcol never updates an existing form: changing one is a separate job, done in the REDCap Online Designer. Production projects are refused outright, so make changes to a live project in the Online Designer too.

**If the old script already deleted forms**, rcol cannot bring them back. The backups it writes only protect future uploads. Missing instruments have to be rebuilt by hand, or restored from a REDCap-side snapshot if your administrator has one.

To migrate your script: delete the `pd.concat` and the metadata-import lines, put the instruments in a list, and call `rcol.add_instruments`. Your token carries over, because `rcol.connect()` still reads `RC_API_KEY`, but you must **add** `REDCAP_API_URL` to your `.env`: the old scripts hard-coded the URL. See the note under step 1. Use `fal.df` where you need the DataFrame.

## Prerequisites

- [x] REDCap project with API access ([Steps 1-3](index.md))
- [x] Python environment set up ([Step 4](python-setup.md))

## Basic Upload

### 1. Store Your API Key

You need two values stored locally: your REDCap API URL (`REDCAP_API_URL`) and your API token (`REDCAP_API_TOKEN`). The recommended approach is to save them in a `.env` file. `rcol.connect()` reads them for you.

!!! note "Already have `RC_API_KEY` set?"
    Your **token** carries over: `rcol.connect()` uses `REDCAP_API_TOKEN` when it is set and falls back to `RC_API_KEY`. The **URL does not**: the old docs had you hard-code it in the script, so you must **add** `REDCAP_API_URL` to your `.env`. Without it `rcol.connect()` stops with "No REDCap value found" (nothing is uploaded). The two-line `.env` is:

    ```ini
    REDCAP_API_URL=https://your-redcap-server/api/
    RC_API_KEY=...        # your existing token, still read
    ```

#### Create the `.env` file

Navigate to your project directory (created in [Step 4](python-setup.md)) in your terminal:

=== "Windows"

    ```powershell
    notepad .env
    ```
    This opens a new .env document. Type the following inside
    (replacing the placeholder with your actual token from Step 3):

    ```ini
    REDCAP_API_URL=https://your-redcap-server/api/
    REDCAP_API_TOKEN=YOUR_API_TOKEN_HERE
    ```

    Ask your REDCap administrator for the API URL if you do not have it.

    Save the file and ensure it is named exactly `.env` (not `.env.txt`).

=== "Linux/macOS"

    ```bash
    open -e .env
    ```
    This opens a new .env document. Type the following inside
    (replacing the placeholder with your actual token from Step 3):

    ```ini
    REDCAP_API_URL=https://your-redcap-server/api/
    REDCAP_API_TOKEN=YOUR_API_TOKEN_HERE
    ```

    Ask your REDCap administrator for the API URL if you do not have it.

    Save the file and ensure it is named exactly `.env`.

!!! note "Hidden files"
    Files starting with `.` are hidden by default. To view your `.env` file on Windows, open **File Explorer** and click **View** → **Hidden Items**. On macOS, press `cmd+shift+period` in Finder.

**Alternative: Set as an environment variable (temporary, lasts only for the current terminal session)**

=== "Windows (PowerShell)"

    ```powershell
    $env:REDCAP_API_URL = "https://your-redcap-server/api/"
    $env:REDCAP_API_TOKEN = "YOUR_API_TOKEN_HERE"
    ```

=== "Windows (Command Prompt)"

    ```cmd
    set REDCAP_API_URL=https://your-redcap-server/api/
    set REDCAP_API_TOKEN=YOUR_API_TOKEN_HERE
    ```

=== "Linux/macOS"

    ```bash
    export REDCAP_API_URL="https://your-redcap-server/api/"
    export REDCAP_API_TOKEN="YOUR_API_TOKEN_HERE"
    ```

#### Keep your API key private with `.gitignore`

It is important that your API token remains private. If you use Git, create a `.gitignore` file so your `.env` is never uploaded:

=== "Windows"

    ```powershell
    notepad .gitignore
    # Type the following inside the .gitignore file:
    ```

    ```text
    .env
    ```

    Save the file to your project directory.

=== "Linux/macOS"

    ```bash
    open -e .gitignore
    # Type the following inside the .gitignore file:
    ```

    ```text
    .env
    ```

    Save the file to your project directory.

!!! warning "Security"
    Never commit `.env` files or API keys to version control.

### 2. Set Up Visual Studio Code

We recommend using **Visual Studio Code (VS Code)** to edit and run your Python scripts.

1. **Download** [Visual Studio Code](https://code.visualstudio.com/) and install it
2. **Open your project folder**: Click **File** → **Open Folder** → navigate to the `redcap-project` directory created in [Step 4](python-setup.md) → **Select Folder**
3. **Install the Python extension**:
    - Click **Extensions** in the left sidebar (or press ++ctrl+shift+x++)
    - Search for `Python`
    - Install the one published by **Microsoft**
4. **Select your Python interpreter**:
    - Open the Command Palette: click the top search bar and choose **Show and Run Commands** (or press ++ctrl+shift+p++)
    - Type `Python: Select Interpreter`
    - Select the version that includes `(.venv)`, e.g. `Python 3.x.x ('.venv')`

### 3. Read This Before You Upload

!!! warning "What `add_instruments` does, and what it will not do"
    REDCap's own metadata import **replaces the whole data dictionary and deletes every form that is not in the payload**. `rcol.add_instruments` is built around that fact. It exports your project's current dictionary, adds your new instruments to it, saves a backup, uploads the combined dictionary, and then re-reads the project to check that REDCap stored what was sent. Forms already in the project are kept.

    - **Existing forms are never replaced.** If a form of that name is already in the project, you get a `FormExistsError` and nothing is uploaded. Edit an existing form in the REDCap Online Designer instead.
    - **Field names are project-global.** REDCap does not allow the same field name in two forms. `instruments.moca` and `rtg.moca` share five field names, so **they cannot be in the same project**. Pick one.
    - **`[dob]` and other dependencies.** Many RTG instruments refer to fields such as `[dob]` in their branching logic. Upload `study_participant_information` with them, or have it in the project already, otherwise you get a `MissingDependencyError`.
    - **Production projects are refused.** Make changes to a live project in the Online Designer.
    - **A backup is written first.** By default it goes to the current folder as `redcap_dictionary_<timestamp>.json`. If something goes wrong, `rcol.restore_dictionary(project, path)` puts it back.

    Always run with `plan_only=True` first.

### 4. Create the Upload Script

In VS Code, click **File** → **New File** and save it as `upload_instruments.py`. Paste the following code and save:

```python title="upload_instruments.py"
import rcol
from rcol.instruments import fal, ehi, bdi_ii

instruments = [fal, ehi, bdi_ii]

# Connects with REDCAP_API_URL and REDCAP_API_TOKEN from your .env file
# (the older RC_API_KEY still works for the token; the URL must be set).
project = rcol.connect()

# Step 1: preview. Runs every check and reads your project; writes nothing.
plan = rcol.add_instruments(project, instruments, plan_only=True)
print(plan)

# Step 2: only when the plan looks right, upload. No answer counts as no.
try:
    go = input("Upload these instruments? [y/N] ").strip().lower() == "y"
except (EOFError, KeyboardInterrupt):
    go = False

if go:
    result = rcol.add_instruments(project, instruments)
    print(result)
    print(f"Backup of the previous dictionary: {result.project_backup}")
else:
    print("Nothing was uploaded.")
```

If the printed result has a `warnings:` line, the upload went ahead but rcol noticed something worth a look (for example a field name starting with `redcap_`). `print(*result.warnings, sep="\n")` lists them.

### 5. Run the Script

Navigate back to your terminal and run:

=== "Using uv"

    ```bash
    uv run python upload_instruments.py
    ```

=== "Using pip/venv"

    ```bash
    python upload_instruments.py
    ```

The preview prints what would happen, for example:

```text
Plan only, nothing uploaded.
  forms kept:   (your existing forms)
  forms added:  fal, edinburgh_handedness, bdi_ii
  fields:       2 -> 150
  dropped:      record_id
  backup:       (none written)
```

(The numbers depend on your project.) `dropped: record_id` appears when the project already has a record-ID field: `fal` brings its own `record_id` row, which is left out and listed under `dropped`. If the project is empty, nothing is dropped and the first field of the first instrument in your list becomes the record ID (`fal` starts with `record_id`, so list it first). `forms kept` lists what was already there and stays untouched.

After the real upload it prints the same summary, starting with `Uploaded.`, and the path of the backup file.

### 6. Verify in REDCap

1. Log in to REDCap
2. Open your project
3. Go to **Online Designer**
4. You should see your uploaded instruments

## Upload Selected Instruments

To upload only specific instruments, change the list you pass to `rcol.add_instruments`.

!!! tip "Finding available instruments"
    To see all instruments available in `rcol`, check the [Instruments documentation](../instruments/index.md) or run the following in Python:

    ```python
    import rcol.instruments
    import rcol.rtg
    print(dir(rcol.instruments))
    print(dir(rcol.rtg))
    ```

Example with selected RTG instruments:

```python title="upload_selected.py"
import rcol
from rcol.rtg import (
    study_participant_information,
    becks_depression_inventory_ii,
    sf12,
    moca,
)

project = rcol.connect()

# study_participant_information provides [dob], which the others depend on.
selected = [
    study_participant_information,
    becks_depression_inventory_ii,
    sf12,
    moca,   # this is rtg.moca; do not add instruments.moca to the same project
]

print(rcol.add_instruments(project, selected, plan_only=True))

# No answer, end of input or Ctrl-C all count as no.
try:
    go = input("Upload? [y/N] ").strip().lower() == "y"
except (EOFError, KeyboardInterrupt):
    go = False

if go:
    print(rcol.add_instruments(project, selected))
else:
    print("Nothing was uploaded.")
```

!!! note "Uploading every RTG instrument at once"
    There is no supported "upload them all" loop. The 25 RTG instruments depend on each other's fields, and `rtg.moca` clashes with `instruments.moca`. Choose the instruments your study needs and list them.

## Handling Existing Instruments

You do not need to do anything special to protect forms that are already in your project: `add_instruments` keeps them (see the warning in [step 3](#3-read-this-before-you-upload)). Two things are still worth knowing.

### Back Up Your Dictionary Yourself

`add_instruments` writes a backup before every upload. To take one at any other time:

```python
import rcol

project = rcol.connect()
path = rcol.backup_dictionary(project, "backups")
print(f"Backup saved: {path}")
```

The file is JSON and holds every field with all 18 REDCap columns, so it can be restored exactly. Restoring runs the same safeguards as an upload: a file that is not a data dictionary is refused, so is a production project, and rcol re-reads the project afterwards to confirm REDCap stored what was sent.

!!! warning "Restoring replaces the dictionary"
    `restore_dictionary` puts the backed-up dictionary back as it was. Forms added since the backup are **removed again, with their data**. Use it to undo an upload, not to merge. Never keep it in a script you run repeatedly.

To restore, run this once, on its own, with the path of the backup you mean:

```python
import rcol

project = rcol.connect()
rcol.restore_dictionary(project, "backups/redcap_dictionary_YYYYMMDDTHHMMSSffffff.json")  # edit this path
```

### Export and Review

```python
# View current project structure
metadata = project.export_metadata(format_type="df")
print("Current instruments:")
print(metadata["form_name"].unique())
```

## What's Next?

After uploading your instruments, enable them as surveys:

**[→ Step 6: Enable Survey Mode](survey-mode.md)**

## Troubleshooting

??? question "Error: 'The field_name column contains duplicate values'"
    - Check that you're not uploading duplicate instruments
    - Each field_name must be unique across all instruments
    - Field names are project-global, so two instruments cannot share one. Run `rcol.add_instruments(..., plan_only=True)` to see which names collide

??? question "Error: 'You do not have API Import/Update privileges'"
    - Contact your REDCap administrator
    - Request Import/Update permissions for your API token

??? question "Only some fields were uploaded"
    - `add_instruments` re-reads the project after uploading and raises `VerificationError` listing every cell REDCap stored differently
    - Verify field_type values are valid REDCap types
    - Look for special characters in field_label or choices

??? question "FormExistsError"
    - A form with that name is already in the project; `add_instruments` never replaces a form
    - Edit that form in the Online Designer, or rename the new one with `instrument.rename_form("new_name")`

??? question "MissingDependencyError"
    - An instrument refers to a field (such as `[dob]`) that is not in the project or your list
    - The message names the rcol instrument that provides it; add that instrument to your list

??? question "ProjectStatusError"
    - The project is in production, or longitudinal, or the token cannot read project info
    - rcol only writes to development projects; use the Online Designer for a live one
