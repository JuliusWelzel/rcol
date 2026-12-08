# Troubleshooting

Common issues and solutions when working with REDCap and `rcol`.

## Installation Issues

### rcol not found after installation

**Symptom:** `ModuleNotFoundError: No module named 'rcol'`

**Solutions:**

1. Ensure you're using the correct Python environment:
   ```bash
   # Check which Python is active
   which python  # Linux/macOS
   where python  # Windows
   ```

2. Reinstall rcol:
   ```bash
   uv add rcol
   # or
   pip install --upgrade rcol
   ```

3. Verify installation:
   ```bash
   python -c "import rcol; print('OK')"
   ```

---

### Dependency conflicts

**Symptom:** Error messages about incompatible package versions

**Solutions:**

1. Create a fresh virtual environment:
   ```bash
   uv venv --python 3.11
   uv add rcol
   ```

2. Or with pip:
   ```bash
   python -m venv .venv --clear
   .venv\Scripts\activate  # Windows
   pip install rcol
   ```

---

## API Issues

### 403 Forbidden Error

**Symptom:** `{"error": "You do not have permissions to use the API"}`

**Causes & Solutions:**

| Cause | Solution |
|-------|----------|
| Token not approved | Wait for admin approval |
| Wrong token | Verify token is copied correctly |
| Insufficient rights | Request additional API permissions |

---

### 401 Unauthorized Error

**Symptom:** `{"error": "Invalid token"}`

**Solutions:**

1. Verify your token is correct (no extra spaces)
2. Check if token was regenerated
3. Request a new token if necessary

---

### SSL Certificate Error

**Symptom:** `SSLCertVerifyError: certificate verify failed`

**Solutions:**

1. Update certifi package:
   ```bash
   pip install --upgrade certifi
   ```

2. If on a corporate network, you may need to install your organization's CA certificate

---

## Upload Issues

### `cannot concatenate object of type ... Instrument`

**Symptom:** an old `upload_instruments.py` stops with
`TypeError: cannot concatenate object of type '<class 'rcol.instrument.Instrument'>'; only Series and DataFrame objs are valid`

**Cause:** since rcol 1.0.0 the instruments are `Instrument` objects. The old recipe ended in REDCap's metadata import, which replaces the whole dictionary and deletes every form not in the payload, so it was removed.

**Solution:** replace the `pd.concat` and the import lines with a list and `rcol.add_instruments`:

```python
import rcol
from rcol.instruments import fal, ehi

project = rcol.connect()
rcol.add_instruments(project, [fal, ehi], plan_only=True)
rcol.add_instruments(project, [fal, ehi])
```

See [Upload Instruments](upload-instruments.md#coming-from-an-old-upload_instrumentspy).

---

### Duplicate field names

**Symptom:** `DuplicateFieldError: field names are project-global and would appear more than once`

**Cause:** REDCap field names are unique across the whole project, so two forms cannot share one. The common cases are `record_id` (rcol drops the copy by itself when the project already has one) and `instruments.moca` together with `rtg.moca`, which share five field names.

**Solution:**

Leave one of the colliding instruments out. Nothing was uploaded when this error appears. To see the full list without risk:

```python
rcol.add_instruments(project, [fal, ehi], plan_only=True)
```

---

### Form already exists

**Symptom:** `FormExistsError: form(s) already exist in the project`

**Solution:** `add_instruments` never replaces a form. If you ran the same upload twice, you are done. To change a form that is already there, edit it in the REDCap Online Designer.

---

### Missing dependency

**Symptom:** `MissingDependencyError: ... needs ['dob']`

**Solution:** the instrument refers to a field that is not in your project or your list. The message names the rcol instrument that provides it (for `[dob]`, `study_participant_information`); add that to the list.

---

### `RcolError: No REDCap value found`

**Solution:** set `REDCAP_API_URL` and `REDCAP_API_TOKEN` in the environment or a `.env` file, or pass them to `rcol.connect(api_url, token)`. The older `RC_API_KEY` and `RC_API_URL` are still read.

---

### Invalid field type

**Symptom:** `{"error": "Invalid field type"}`

**Solution:**

Check that field_type values are valid:

```python
valid_types = [
    "text", "notes", "dropdown", "radio",
    "checkbox", "yesno", "truefalse",
    "file", "slider", "calc", "descriptive"
]

invalid = df[~df["field_type"].isin(valid_types)]
if len(invalid) > 0:
    print("Invalid field types found:")
    print(invalid[["field_name", "field_type"]])
```

---

### Branching logic errors

**Symptom:** Upload succeeds but branching logic doesn't work

**Solution:**

Verify branching logic syntax:

```python
# Check for common issues
for idx, row in df.iterrows():
    logic = row.get("branching_logic", "")
    if logic:
        # Check for smart quotes
        if '"' in logic or '"' in logic:
            print(f"Smart quotes in {row['field_name']}")

        # Check for missing brackets
        if logic.count('[') != logic.count(']'):
            print(f"Unbalanced brackets in {row['field_name']}")
```

---

## Survey Issues

### Survey link not working

**Checklist:**

- [ ] Project has surveys enabled
- [ ] Instrument is enabled as survey
- [ ] Survey status is "Active"
- [ ] Link is the correct type (public vs. participant-specific)

---

### Missing required field marker

**Solution:**

In survey settings, enable "Display required field indicator"

---

### Survey displays incorrectly on mobile

**Solutions:**

1. Use responsive field alignment
2. Test with REDCap's mobile preview
3. Avoid very long field labels

---

## Data Issues

### Exported data has wrong encoding

**Symptom:** Special characters (ä, ö, ü) display incorrectly

**Solution:**

```python
# When reading exported data
df = pd.read_csv("export.csv", encoding="utf-8-sig")

# When uploading
instruments.to_json(orient="records", force_ascii=False)
```

---

### Choices not displaying correctly

**Symptom:** Radio/dropdown choices show raw values

**Solution:**

Verify choice format: `value, label | value, label`

```python
# Correct format
choices = "1, Yes | 2, No | 3, Maybe"

# Common mistakes
wrong1 = "1,Yes | 2,No"      # Missing space after comma
wrong2 = "1, Yes; 2, No"      # Wrong separator (semicolon)
wrong3 = "Yes | No"           # Missing values
```

---

## Getting Help

If you're still stuck:

1. **Check REDCap documentation:** Your institution may have local guides
2. **Contact REDCap admin:** For project-specific issues
3. **Open an issue:** On the [rcol GitHub repository](https://github.com/your-org/rcol)

When reporting issues, include:

- Python version (`python --version`)
- rcol version (`pip show rcol`)
- Full error message
- Minimal code to reproduce the issue
