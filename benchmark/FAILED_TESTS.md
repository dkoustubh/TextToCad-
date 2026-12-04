# FAILED_TESTS.md — Remaining Failures & Unresolved Engineering Assumptions

## 1. Failed / Partial Tests After Improvements

| Test ID | Score | Root Cause | Next Reusable Fix |
| :--- | :---: | :--- | :--- |
| **CAD-002** (L-Shaped Mounting Bracket) | 75.00% | Gemma's `Polygon` + `fillet` + `Circle` script now executes cleanly, but placed 2 of the 4 Ø3 mm holes at `y=30` outside the centered `[-20, +20]` width (`extrude(both=True)`). | Add explicit centered-coordinate reminder (`-W/2..+W/2` when `both=True`) in `GEMMA_CAD_SYSTEM_PROMPT`. |
| **CAD-008** (Conveyor Support Frame) | 74.82% | Now builds all **16 solids** (`604 × 1004 × 758 mm` SHS frame + 4 mounting plates + 12 Ø10 mm cylindrical faces), but only 2 unique hole origins were detected instead of 8. | Verify per-plate `Location` transforms so all 4 top plates sit at distinct `(±X, ±Y)` corners. |
| **CAD-010** (Conveyor Drive Assembly) | 93.79% | Successfully generated a 6-component `Compound` assembly (shaft, Ø89×400 mm roller, 2× Ø100 sprockets, 2× bearing housings with brackets). Flagged `174.5 mm` Y-dimension vs. `100.0 mm` because bearing brackets extend below the sprockets. | Prompt does not specify bracket height or bearing spacing; recorded as an engineering assumption. |
