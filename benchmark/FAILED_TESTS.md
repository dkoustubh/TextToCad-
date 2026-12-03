# FAILED_TESTS.md — Remaining Failures & Unresolved Engineering Assumptions

## 1. Failed / Partial Tests After Improvements

| Test ID | Score | Root Cause | Next Reusable Fix |
| :--- | :---: | :--- | :--- |
| **CAD-002** (L-Shaped Mounting Bracket) | 75.00% | Gemma used `BuildSketch` + `Polyline` (which belongs to `BuildLine` in `build123d` 0.11) and `part.add()`, failing all 3 repairs and falling back to `reinforced_l_bracket` (missing the 4× Ø3 mm holes). | Add a `BuildPart.add` alias and `BuildLine` example in `GEMMA_CAD_SYSTEM_PROMPT`. |
| **CAD-008** (Conveyor Support Frame) | 63.00% | Gemma generated `NameError: name 'leg_geom' is not defined` inside a list comprehension in its 16-member `Compound` script and fell back to a single solid box. | Add a `Compound` structural-frame pattern example in `GEMMA_CAD_SYSTEM_PROMPT` and increase self-repair context clarity. |
| **CAD-010** (Conveyor Drive Assembly) | 93.79% | Successfully generated a 6-component `Compound` assembly (shaft, Ø89×400 mm roller, 2× Ø100 sprockets, 2× bearing housings with brackets). Flagged `174.5 mm` Y-dimension vs. `100.0 mm` because bearing brackets extend below the sprockets. | Prompt does not specify bracket height or bearing spacing; recorded as an engineering assumption. |
