# Paper Materials Pack

This directory collects non-body materials needed for writing the paper and preparing a defense/demo. It does not contain the final paper text, but provides charts, screenshot checklists, appendix tables, principle explanations, and reusable section materials that can be reused directly or with minor edits.

## Contents

1. `01_charts_and_screenshots_checklist.md`
   Lists which page screenshots, system figures, and scenario screenshots to prepare for the paper.

2. `02_system_diagrams_and_flowcharts.md`
   Provides Mermaid diagrams that can be rendered directly: architecture diagram, data flow diagram, semantic translation layer flow, proactive reminder flow, and model adapter layer structure.

3. `03_appendix_tables_and_field_reference.md`
   Tables for data fields, semantic states, scenario presets, proactive reminder policies, and more.

4. `04_principles_and_theory_materials.md`
   Outlines the scope of the theory section, key arguments, and the technical explanations each section should include.

5. `05_defense_presentation_and_recording_script.md`
   Suggested recording order, demo scenarios, and what each scene should show on screen.

## Suggestions

- If Mermaid is supported, you can paste diagrams from `02_system_diagrams_and_flowcharts.md` into a Mermaid-capable editor and export them.
- If your paper requires images, convert Mermaid diagrams to PNG or SVG and insert them.
- Recommended page screenshots (priority):
   - dashboard overview
   - simulator full manual tuning page
   - scenario presets section
   - companion chat page
   - high-risk reminder scenarios
- Suggested breakdown for the theory section in the main text:
   - overall system design principles
   - multimodal data processing principles
   - semantic translation layer principles
   - LLM interaction principles
   - proactive reminders and interaction policy principles

## Scope boundaries

- This directory does not include the final paper body.
- It does not fabricate experimental results or generate fictitious performance metrics.
- The focus is to turn the current system capabilities into materials usable for a paper and a defense/demo.
