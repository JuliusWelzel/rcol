# General Instruments

These are standard questionnaires and assessments commonly used in research studies.

---

## fal

**Fragebogen zur Allgemeinen Leistungsfähigkeit (General Performance Questionnaire)**

A general questionnaire assessing overall performance and capabilities.

```python exec="true"
import pandas as pd
from rcol.instruments import fal

print(f"**Shape:** {fal.df.shape[0]} fields × {fal.df.shape[1]} columns")
print()
print(fal.df[['field_name', 'field_type', 'field_label']].to_markdown(index=False))
```

??? example "Usage Example"
    ```python
    from rcol.instruments import fal

    # View all fields
    print(fal)

    # Get specific columns
    print(fal.df[['field_name', 'field_label']])
    ```

---

## ehi

**Edinburgh Handedness Inventory**

A standardized questionnaire to assess hand dominance (laterality).

```python exec="true"
import pandas as pd
from rcol.instruments import ehi

print(f"**Shape:** {ehi.df.shape[0]} fields × {ehi.df.shape[1]} columns")
print()
print(ehi.df[['field_name', 'field_type', 'field_label']].to_markdown(index=False))
```

??? example "Usage Example"
    ```python
    from rcol.instruments import ehi

    # View all fields
    print(ehi)
    ```

---

## bdi_ii

**Beck Depression Inventory II**

A widely used self-report measure for assessing depression severity.

```python exec="true"
import pandas as pd
from rcol.instruments import bdi_ii

print(f"**Shape:** {bdi_ii.df.shape[0]} fields × {bdi_ii.df.shape[1]} columns")
print()
print(bdi_ii.df[['field_name', 'field_type', 'field_label']].to_markdown(index=False))
```

??? example "Usage Example"
    ```python
    from rcol.instruments import bdi_ii

    # View all fields
    print(bdi_ii)
    ```

---

## moca

**Montreal Cognitive Assessment**

A screening tool for mild cognitive impairment.

!!! warning "Cannot share a project with the RTG MoCA"
    `instruments.moca` and `rtg.moca` have five field names in common, and REDCap field names are project-global. Upload one of them, not both.

```python exec="true"
import pandas as pd
from rcol.instruments import moca

print(f"**Shape:** {moca.df.shape[0]} fields × {moca.df.shape[1]} columns")
print()
print(moca.df[['field_name', 'field_type', 'field_label']].to_markdown(index=False))
```

??? example "Usage Example"
    ```python
    from rcol.instruments import moca

    # View all fields
    print(moca)
    ```

---

## tmt

**Trail Making Test**

A neuropsychological test of visual attention and task switching.

```python exec="true"
import pandas as pd
from rcol.instruments import tmt

print(f"**Shape:** {tmt.df.shape[0]} fields × {tmt.df.shape[1]} columns")
print()
print(tmt.df[['field_name', 'field_type', 'field_label']].to_markdown(index=False))
```

??? example "Usage Example"
    ```python
    from rcol.instruments import tmt

    # View all fields
    print(tmt)
    ```

---

## wnss

**Weinstein's Noise Sensitivity Scale (WNSS-21)**

A questionnaire measuring sensitivity to noise.

```python exec="true"
import pandas as pd
from rcol.instruments import wnss

print(f"**Shape:** {wnss.df.shape[0]} fields × {wnss.df.shape[1]} columns")
print()
print(wnss.df[['field_name', 'field_type', 'field_label']].to_markdown(index=False))
```

??? example "Usage Example"
    ```python
    from rcol.instruments import wnss

    # View all fields
    print(wnss)
    ```
