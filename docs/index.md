# rcol Documentation

Welcome to **rcol** (REDCap Uni Oldenburg) — a Python package of ready-made REDCap instruments that you can add to a project without overwriting what is already in it.

## Features

- ✅ **Pre-built instruments** — 31 ready-to-use REDCap instruments
- ✅ **Additive upload** — `rcol.add_instruments` keeps the forms already in your project and saves a backup first
- ✅ **Preview first** — `plan_only=True` shows what would happen and writes nothing
- ✅ **Validated** — Tested for REDCap compatibility

## Getting Started (Recommended)

If you’re new to REDCap at Uni Oldenburg, start here:

**[→ Getting Started](getting-started.md)**

## Quick Start

### Installation

```bash
uv add rcol
```

### Basic Usage

```python
import rcol
from rcol.instruments import fal, ehi, bdi_ii

# Connects with REDCAP_API_URL and REDCAP_API_TOKEN (environment or .env)
project = rcol.connect()

# View a single instrument as a table
print(fal.df)

# Preview: runs every check, writes nothing
print(rcol.add_instruments(project, [fal, ehi, bdi_ii], plan_only=True))

```

Then, when the plan looks right:

```python
# Upload: keeps existing forms, saves a backup first
result = rcol.add_instruments(project, [fal, ehi, bdi_ii])
print(result)  # shows "warnings: N (see result.warnings)" when there are any
```

!!! warning "Upgrading from 0.x?"
    Instruments are now `Instrument` objects, so the old `pd.concat([fal, ehi])` recipe raises `TypeError: cannot concatenate object of type ... Instrument`. It was removed because the metadata import it ended with deleted every form not in the payload. See [how to migrate](setup/upload-instruments.md#coming-from-an-old-upload_instrumentspy).

## Available Instruments

### General Instruments

| Instrument | Description |
|------------|-------------|
| `fal` | Fragebogen zur Allgemeinen Leistungsfähigkeit |
| `ehi` | Edinburgh Handedness Inventory |
| `bdi_ii` | Beck Depression Inventory II |
| `moca` | Montreal Cognitive Assessment |
| `tmt` | Trail Making Test |
| `wnss` | Weinstein's Noise Sensitivity Scale |

### RTG Instruments

Specialized instruments from the Research Training Group study:

| Instrument | Description |
|------------|-------------|
| `study_participant_information` | Basic demographic information |
| `becks_depression_inventory_ii` | Depression screening |
| `sf12` | SF-12 Health Survey |
| `moca` | Montreal Cognitive Assessment (RTG version). Cannot share a project with `instruments.moca`: five field names collide |
| And many more... | [View all RTG instruments](instruments/rtg.md) |


## Next Steps

- [View all instruments](instruments/index.md) — Browse available templates
- [Setup Guide](setup/index.md) — Complete REDCap setup walkthrough
- [Upload Instruments](setup/upload-instruments.md) — Upload to your project
