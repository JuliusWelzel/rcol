"""Tutorial: Using Existing Instruments from rcol

This tutorial demonstrates how to:
1. Import and use existing instruments from the rcol package
2. Pick instruments from the rtg (Research Template Gallery) module
3. Preview an upload with plan_only=True
4. Add the instruments to a REDCap project without replacing what is there

Prerequisites:
- Install rcol: pip install rcol
- Set REDCAP_API_URL and REDCAP_API_TOKEN in the environment or in a .env file
  (the older RC_API_KEY still works for the token)

Usage:
    python tutorial_existing_instruments.py

rcol.add_instruments keeps every form already in your project and saves a
backup of the old dictionary first. It never replaces a form: running this
tutorial twice against the same project stops the second time with a
FormExistsError, which is expected.
"""

import rcol
from rcol.instruments import fal, ehi, bdi_ii
from rcol.rtg import study_participant_information, sf12

# ============================================================================
# 1. Using Individual Instruments
# ============================================================================
print("Individual instruments from rcol.instruments:")
print(f"  - FAL: {len(fal)} fields")
print(f"  - EHI: {len(ehi)} fields")
print(f"  - BDI-II: {len(bdi_ii)} fields")
print()
print(fal.df[["field_name", "field_type", "field_label"]].head())  # .df is a DataFrame
print()

# ============================================================================
# 2. Choosing RTG (Research Template Gallery) Instruments
# ============================================================================
# Name the instruments your study needs. There is deliberately no "upload all
# of them" loop: the RTG instruments depend on each other (most need the
# [dob] field from study_participant_information), and rtg.moca shares five
# field names with instruments.moca, so the two can never be in one project.
# See docs/instruments/rtg.md for the full list.
rtg_choice = [study_participant_information, sf12]
print("Chosen RTG instruments:")
for instrument in rtg_choice:
    print(f"  - {instrument.name}: {len(instrument)} fields")
print()

# ============================================================================
# 3. Preview, then upload
# ============================================================================
to_upload = [fal, ehi, bdi_ii, *rtg_choice]

def confirmed(question: str) -> bool:
    """Ask for a yes. No answer, end of input or Ctrl-C all count as no."""
    try:
        return input(question + " [y/N] ").strip().lower() == "y"
    except (EOFError, KeyboardInterrupt):
        print("\nNo confirmation received.")
        return False


project = rcol.connect()

# plan_only=True runs every check and reads your project, but writes nothing.
plan = rcol.add_instruments(project, to_upload, plan_only=True)
print(plan)
print()

if confirmed("Upload these instruments?"):
    result = rcol.add_instruments(project, to_upload)
    print(result)
    print(f"Backup of the previous dictionary: {result.project_backup}")
    print("To undo: rcol.restore_dictionary(project, <backup path>)")
else:
    print("Nothing was uploaded.")
