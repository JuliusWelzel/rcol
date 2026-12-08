"""Tutorial: Creating and Using Custom Instruments with rcol

This tutorial demonstrates how to:
1. Create custom instruments from scratch
2. Modify existing instruments by adding fields
3. Combine built-in and custom instruments
4. Preview, then add everything to REDCap with rcol.add_instruments

Prerequisites:
- Install rcol: pip install rcol
- Set REDCAP_API_URL and REDCAP_API_TOKEN in the environment or a .env file
  (the older RC_API_KEY still works for the token)

rcol.add_instruments keeps every form already in your project and saves a
backup first. It never replaces a form, so a form that is already in the
project (for example "fal" after a first run) stops the upload with a
FormExistsError; change existing forms in the REDCap Online Designer.

Usage:
    python tutorial_custom_instruments.py
"""

import pandas as pd

import rcol
from rcol import Instrument
from rcol.instruments import fal, ehi, moca

# ============================================================================
# 1. Using Built-in Instruments
# ============================================================================
print("Built-in instruments:")
print(f"FAL has {len(fal)} fields")
print(f"EHI has {len(ehi)} fields")
print(f"MoCA has {len(moca)} fields")
print(fal.df.head())  # .df is the instrument as a pandas DataFrame
print()

# ============================================================================
# 2. Creating a Custom Instrument from Scratch
# ============================================================================
custom_fields = pd.DataFrame({
    'field_name': ['custom_field_1', 'custom_field_2', 'custom_field_3'],
    'field_label': ['Custom Field 1', 'Custom Field 2', 'Custom Field 3'],
    'field_type': ['text', 'radio', 'dropdown'],
    'choices': ['', '1, Yes | 0, No', 'A, Choice A | B, Choice B | C, Choice C'],
    'section_header': ['Basic Information', '', 'Additional Options'],
    'field_note': ['Enter text here', 'Select one option', 'Choose from dropdown'],
    # Any of the other REDCap columns can be added the same way:
    # text_validation_type_or_show_slider_number, text_validation_min,
    # text_validation_max, identifier, branching_logic, required_field,
    # custom_alignment, question_number, matrix_group_name, matrix_ranking,
    # field_annotation. Columns you leave out are filled with empty values.
})

# Wrap the table in an Instrument. form_name is set by the Instrument, so it
# needs no column. This form defines no record_id: REDCap takes the first field
# of the project as the record ID, and rcol drops a duplicate record_id row.
custom_instrument = Instrument(
    name='custom_form',
    form_name='custom_form',
    fields=custom_fields.to_dict('records'),
)

print(f"Created custom instrument with {len(custom_instrument)} fields")
print()

# ============================================================================
# 3. Adding Questions to Existing Instruments
# ============================================================================
# Add a new question to FAL instrument
fal_new_question = {
    'field_name': 'fal_like_redcap',
    'field_label': 'Do you like REDCap?',
    'field_type': 'radio',
    'choices': '1, Yes | 0, No',
    'section_header': 'Feedback',
    'field_note': 'Please provide your feedback',
    'required_field': 'y',
}

# An Instrument is immutable: copy its records, append yours, build a new one.
fal_extended = Instrument('fal', 'fal', [*fal.records(), fal_new_question])
print(f"Extended FAL from {len(fal)} to {len(fal_extended)} fields")
print()

# ============================================================================
# 4. Combining Multiple Instruments for Upload
# ============================================================================
# A plain list. No pandas needed, and nothing is stacked into one big table.
# fal_extended replaces fal here; do not list both (same form name).
all_instruments = [fal_extended, ehi, custom_instrument]

print(f"Instruments to add: {[i.form_name for i in all_instruments]}")
print(f"Total fields: {sum(len(i) for i in all_instruments)}")
print()

# moca is imported above only to show len(); it is not uploaded. The MoCA in
# rcol.instruments and the one in rcol.rtg share five field names, so a project
# can hold only one of them.

# ============================================================================
# 5. Previewing, then Uploading to REDCap
# ============================================================================
def confirmed(question: str) -> bool:
    """Ask for a yes. No answer, end of input or Ctrl-C all count as no."""
    try:
        return input(question + " [y/N] ").strip().lower() == "y"
    except (EOFError, KeyboardInterrupt):
        print("\nNo confirmation received.")
        return False


project = rcol.connect()

# plan_only=True runs every check and reads your project, but writes nothing.
print(rcol.add_instruments(project, all_instruments, plan_only=True))
print()

if confirmed("Upload these instruments?"):
    result = rcol.add_instruments(project, all_instruments)
    print(result)
    print(f"Backup of the previous dictionary: {result.project_backup}")
else:
    print("Nothing was uploaded.")
