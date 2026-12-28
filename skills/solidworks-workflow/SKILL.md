---
name: solidworks-workflow
description: Use for general SOLIDWORKS work, including part modeling, assemblies and mates, drawings, design changes, interference checks, CNC manufacturability checks, and CAD exports via MCP or native Windows COM API.
---

# SOLIDWORKS Workflow

Use this skill for SOLIDWORKS work across projects (compatible with Antigravity, Codex, and Claude Code). Prefer the connected SOLIDWORKS MCP server for standard inspection, health checks, assembly queries, dimensions, drawings, and exports. Drop down to direct Python `win32com.client` COM automation when you need custom sketch/feature edits, batch mate repair, or procedural geometry (see [references/com-api-playbook.md](references/com-api-playbook.md)).

## 1. Work from the Design Source

- **Verify the active target first:** Check the active document, exact file path, configuration, units (meters/radians in API vs `mm`/`deg` in engineering specs), and document type before making any edit.
- **Inspect before editing:** Read the feature tree, dimensions, mates, component transforms, and geometry from the live CAD model via MCP or COM. Treat user screenshots as visual references and design inputs, never as a substitute for reading exact CAD coordinates.
- **Protect original files & references:**
  - Apply only the requested change. Preserve out-of-scope features, configurations, component references, and mates.
  - When branching a design variant (e.g., adding a sensor mount or resizing a module), save a **new assembly and dedicated variant parts** rather than mutating the original assembly's shared parts.
  - **Never overwrite an open referenced part** with `NewDocument` + `SaveAs` over its existing file path while an assembly references it — this changes SOLIDWORKS's internal file ID and causes suppressed-file popups. Always edit existing sketches/features in-place.

## 2. Assemblies, Mates & Kinematics

- **Rigid vs. Flexible subassemblies:** Newly inserted subassemblies default to **Rigid (`Solving = 0`)**. If mechanisms, wheels, or rotating stages must articulate inside a parent assembly, switch those subassembly instances to **Flexible (`Solving = 1`)** (`set_subassembly_flexible` MCP tool or `CompConfigProperties5`) and confirm top-level mates attach only to stationary base parts.
- **Avoid over-defined mates:**
  - When adding planar `Coincident` or `Distance` mates alongside `Concentric` mates, prefer `align = 2` (`swMateAlignCLOSEST`) or add planar constraints before concentric ones.
  - Delete mates reliably with `doc.EditDelete()` after selecting the mate (`"MATE"`), not `DeleteSelection2(0)`.
- **Check both Features AND Mates:** Always run a full health check (`check_model_health`) across **every feature and subfeature** (not just `MateGroup`). A red error icon on a component in an assembly often comes from a dangling sketch plane or chamfer inside the part itself.
- **Recovering dangling part features:** If editing a base sketch breaks downstream face IDs, re-attach dangling sketch planes via `Extension.ChangeSketchPlane(1)` (`swThisConfiguration`), remove dangling sketch relations via `RelationManager.GetRelations(1)` (`swDangling`), and recreate affected edge chamfers/fillets cleanly.

## 3. Sketches, Geometry & Manufacturing Hygiene

- **Exact 3D-to-Sketch coordinate mapping:** Never assume `y_sketch == z_model` (on `Top Plane`, `y_sketch = -z_model`). Always project model coordinates through `sk.ModelToSketchTransform.ArrayData` (column-major) and verify the resulting cylindrical/planar face positions after rebuild (`< 0.01 mm` alignment error).
- **Involute spur gears:** Verify tooth orientation visually after generation — teeth must taper outward (tooth-space angle `theta_b = half_space_ang - inv_pa; ang = theta_b + inv_a`), and pitch center distance must match `C = m * (z1 + z2) / 2`.
- **CNC & fastener best practices:**
  - Prefer SOLIDWORKS Toolbox fasteners (`socket head cap screw`, `socket countersunk head screw`, `hex flange nut`) over custom-modeled bolts unless a custom length/spec is required.
  - Add internal corner fillets matched to standard endmill radii (e.g., `R2.0 mm` for `Ø4 mm` endmill) and break sharp entry edges on relief pockets while preserving adequate wall thickness to gear roots and mounting holes.
  - Maintain explicit clearances between rotating sweeps, stationary brackets, fasteners, and sensor air gaps.

## 4. Verify Every Change (Quantitative + Visual)

- **Rebuild & health check:** Run `ForceRebuild3(False)` after edits, then verify `0` feature errors, `0` warnings, and `0` mate errors (`check_model_health`).
- **Interference audit:** Run `check_interferences` (`InterferenceDetectionManager`, `TreatCoincidenceAsInterference = False`) on modified assemblies. Distinguish intentional fits (circlips seated in shaft grooves, cosmetic fastener threads) from real structural collisions.
- **Visual verification loop:** Capture orthographic views (`*Top`, `*Bottom`, `*Front`, `*Isometric`) via `capture_view` or `SaveBMP` and visually inspect the rendered images. Quantitative checks plus visual inspection catch mirrored hole patterns, grazing clearances, inverted gear teeth, and missing cutouts immediately.
- **Clean save:** Save modified parts before saving their parent assembly (`Save3(1, err, warn)`), skipping read-only Toolbox (`SOLIDWORKS Data`) and temp files. State clearly which native files or exports were created or modified.

## Project References

- For Python `win32com.client` COM signatures, `VARIANT` wrappers, and SOLIDWORKS 2024 quirks, read [references/com-api-playbook.md](references/com-api-playbook.md).
- When a project has its own context file, read it only for work on that project and keep project-specific dimensions separate from this general skill.
