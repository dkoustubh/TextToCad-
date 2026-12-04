# HOD_PRESENTATION_NOTES.md — Verbal Presentation Guide

Use these ready-to-speak scripts when presenting the OmniCAD AI Mechanical CAD platform to your HOD and senior management.

---

## 1. 30-Second Explanation (Elevator Pitch)

> "Over the last few months, we upgraded our Text-to-3D CAD prototype into a conversational AI Mechanical CAD Designer for ATS Conveyors. Previously, a user had to type exact dimensions and CAD instructions, and complex prompts often failed. Today, even a non-technical manager can type *'Create an industrial metal mounting plate'* or *'Create a conveyor roller'* with no dimensions at all—the system infers sensible engineering defaults, generates a real OpenCascade 3D solid, lets you refine it conversationally like *'Add four mounting holes'* or *'Make it 10 mm thick'* with full Undo/Redo, and exports a verified ISO STEP file ready for Autodesk Inventor."

---

## 2. 2-Minute Explanation (Evolution & Key Improvements)

> "Let me briefly show how far the project has come since the initial prototype in August:
>
> **In Version 1 (August)**, we had a basic FastAPI and Three.js viewer where Gemma generated raw Python scripts. It required exact dimensions, had no reusable conveyor library, no undo/redo, and a 4-second LLM timeout that caused complex parts to fail.
>
> **In Version 2 (September through yesterday)**, we built the Windows Autodesk Inventor bridge on port 8001, added Fast FEA stress checks, a 17-tool MCP server, 2D drawing analysis, and ran a rigorous 30-run benchmark across 10 industrial parts. That benchmark exposed two critical bugs—a `NoneType` error in Gemma 4 31B's response parser and Python `exec()` scope issues—and fixing them raised our benchmark score from **53.26% to 94.03%**.
>
> **In Version 3 (today)**, we focused on management demo readiness: we added a **20-category parametric conveyor component library**, a **Mechanical Intent Engine** that fills in provisional defaults when no dimensions are given, **conversational editing** (*'Add four mounting holes'*, *'Round the edges'*, *'Undo'*), a real **Feature Tree**, **Material Appearance Presets**, and **5 offline-ready demo models**. Our automated test suite now has **71 passing tests**."

---

## 3. 5-Minute Explanation (Architecture, Performance, Business Value & Roadmap)

> "Let's walk through how the system works and what it means for ATS Conveyors:
>
> **1. Architecture:** When a user types a request, our system uses a dual-path AI architecture. Simple, dimension-free requests go through our `MechanicalIntentEngine` and 20-category parametric library—giving instant, reliable geometry with all assumed dimensions clearly labeled. Detailed engineering prompts go to our local **Gemma 4 31B** GPU server with a 3-retry OpenCascade self-repair loop. Everything runs locally on ATS infrastructure, so no proprietary CAD IP leaves our network.
>
> **2. Real CAD Geometry & Validation:** Unlike image generators, OmniCAD generates genuine B-Rep solids using `build123d` and **OpenCascade 7.9**, validates every solid with `BRepCheck_Analyzer`, and verifies ISO-10303 STEP re-importability. Users can also adjust dimensions in under 50 milliseconds using zero-LLM parametric sliders, or switch material appearances between Steel, Aluminum, Stainless, and Painted.
>
> **3. Measurable Performance:** Across 30 standardized benchmark runs, we improved from **53.26% to 94.03%**, with 7 out of 10 components—including sprockets, conveyor rollers, bearing housings, guide brackets, stepped shafts, and flanges—passing 100% of attempts.
>
> **4. Business Value & Honest Limitations:** For ATS Conveyors, this enables rapid conceptual 3D prototyping for sales and engineering, reduces repetitive modeling of brackets, rollers, and frames, and integrates with Autodesk Inventor. To be completely transparent: provisional defaults are for conceptual design and still require engineering sign-off before manufacturing, and live Windows Inventor COM automation still needs final testing on our Windows CAD workstation (`192.168.11.150`).
>
> **5. Next Steps:** Our short-term roadmap focuses on live Windows Inventor verification, expanding the conveyor assembly library, and adding OCR for scanned PDF engineering drawings."
