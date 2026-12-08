# Instrument Reference

This section contains all REDCap instrument templates bundled with `rcol`. Each one is an `Instrument` object that holds its fields in the REDCap data-dictionary format. Pass it to `rcol.add_instruments` to add it to your REDCap project; use `.df` to look at the fields as a `pandas.DataFrame`.

## Categories

| Category | Description | Link |
|----------|-------------|------|
| **General Instruments** | Standard questionnaires and assessments commonly used in research studies | [View instruments](general.md) |
| **RTG Instruments** | Specialized instruments from the Research Training Group (RTG) study | [View instruments](rtg.md) |

## Quick Usage

```python
# Import general instruments
from rcol.instruments import fal, ehi, bdi_ii

# Import RTG instruments
from rcol.rtg import study_participant_information, sf12

# Look at the fields
print(fal.df)

# Add several instruments to a project (forms already there are kept)
import rcol
project = rcol.connect()
rcol.add_instruments(project, [fal, ehi], plan_only=True)  # preview
rcol.add_instruments(project, [fal, ehi])                   # upload
```

!!! warning "`pd.concat([fal, ehi])` no longer works"
    Instruments are not DataFrames. The old recipe ended in a metadata import that deleted every form not in the payload. See [how to migrate](../setup/upload-instruments.md#coming-from-an-old-upload_instrumentspy).

!!! warning "Two MoCA instruments"
    `instruments.moca` and `rtg.moca` share five field names, and REDCap field names are project-global, so they cannot be in the same project. Choose one.

## DataFrame Structure

`instrument.df` contains the following columns (REDCap metadata format):

| Column | Description |
|--------|-------------|
| `field_name` | Unique identifier for the field |
| `form_name` | Name of the instrument/form |
| `section_header` | Section header text (if any) |
| `field_type` | Type of field (text, radio, dropdown, etc.) |
| `field_label` | Question text shown to participants |
| `choices` | Answer choices for radio/dropdown fields |
| `field_note` | Additional notes shown below the field |
| `text_validation_type_or_show_slider_number` | Validation type |
| `text_validation_min` | Minimum value for validation |
| `text_validation_max` | Maximum value for validation |
| `branching_logic` | Conditional display logic |
| `required_field` | Whether the field is required |
