# REDCap Setup Guide

This guide walks you through setting up REDCap at the University of Oldenburg and using `rcol` to manage your instruments.

## Overview

Setting up a REDCap project involves these steps:

| Step | Description | Link |
|:----:|-------------|------|
| **1** | **Get an Account** — Register for a REDCap account at the University of Oldenburg | [Registration Guide](account.md) |
| **2** | **Create a Project** — Request a new REDCap project from your administrator | [Project Setup](project.md) |
| **3** | **Get API Access** — Request API credentials to enable programmatic access | [API Setup](api-key.md) |
| **4** | **Setup Python** — Install Python and the required packages | [Python Setup](python-setup.md) |
| **5** | **Upload Instruments** — Use rcol to upload instrument templates to your project | [Upload Guide](upload-instruments.md) |
| **6** | **Enable Surveys** — Configure your instruments as participant surveys | [Survey Mode](survey-mode.md) |

## Quick Start

If you already have a REDCap account with API access, you can quickly upload instruments:

```python
import rcol
from rcol.instruments import fal, ehi

# REDCAP_API_URL and REDCAP_API_TOKEN from the environment or a .env file
project = rcol.connect()

# Preview first: reads your project, writes nothing
print(rcol.add_instruments(project, [fal, ehi], plan_only=True))

```

Then, when the plan looks right:

```python
# Upload. Forms already in the project are kept.
result = rcol.add_instruments(project, [fal, ehi])
print(result)  # shows "warnings: N (see result.warnings)" when there are any
```

!!! warning "Old scripts"
    A script from before 1.0.0 that does `pd.concat([fal, ehi])` now fails, and that is intentional: the metadata import it called replaced the whole project dictionary. See [Upload Instruments](upload-instruments.md#coming-from-an-old-upload_instrumentspy).

## Contributing: pre-commit hooks

Run `pre-commit install` once after cloning to enable the commit hooks. The hygiene hooks (trailing whitespace, end-of-file, YAML, merge-conflict and large-file checks) can fail a commit. The `rcol-check` hook runs `rcol.check()` over the bundled instruments and prints a report, but it only reports and never blocks a commit. The hook needs `uv`; without it the hook is skipped silently rather than blocking.

## Need Help?

If you encounter issues during setup:

1. Check the [Troubleshooting](troubleshooting.md) page
2. Contact the REDCap administrator at your institution
3. Open an issue on the [rcol GitHub repository](https://github.com/your-org/rcol)
