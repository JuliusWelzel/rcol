"""Tutorial: adding selected RTG instruments to a REDCap project.

Set REDCAP_API_URL and REDCAP_API_TOKEN in the environment or a .env file
(the older RC_API_KEY still works for the token), then run:

    python tutorial_existing_instruments_rtg.py

You choose the instruments by name. There is no loop over every RTG
instrument: they depend on each other's fields (most need [dob], which
study_participant_information provides) and rtg.moca cannot share a project
with instruments.moca. See docs/instruments/rtg.md for the list.
"""

import rcol
from rcol.rtg import (
    study_participant_information,
    becks_depression_inventory_ii,
    sf12,
    moca,
)

selected = [study_participant_information, becks_depression_inventory_ii, sf12, moca]

def confirmed(question: str) -> bool:
    """Ask for a yes. No answer, end of input or Ctrl-C all count as no."""
    try:
        return input(question + " [y/N] ").strip().lower() == "y"
    except (EOFError, KeyboardInterrupt):
        print("\nNo confirmation received.")
        return False


project = rcol.connect()

# Preview: runs every check, reads your project, writes nothing.
print(rcol.add_instruments(project, selected, plan_only=True))

# Upload: keeps the forms already in the project and saves a backup first.
if confirmed("Upload these instruments?"):
    print(rcol.add_instruments(project, selected))
else:
    print("Nothing was uploaded.")
