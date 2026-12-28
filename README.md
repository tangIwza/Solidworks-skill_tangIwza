# SolidWorks Workflow Skill and MCP

A battle-tested SOLIDWORKS workflow skill and Windows stdio MCP server for **Antigravity**, **Codex**, and **Claude Code**, built on top of `haunchen/solidworks-mcp` with added assembly diagnostics, interference detection, flexible subassembly toggling, dimension editing, and a SOLIDWORKS 2024 Python COM API playbook.

The MCP runs on the Windows PC that has SOLIDWORKS installed, communicates over local stdio, and attaches on demand to the active SOLIDWORKS application whenever a tool runs.

## Requirements

- Windows 10 or 11 (64-bit)
- SOLIDWORKS installed on the Windows host (verified on SOLIDWORKS 2024; upstream tested on 2021)
- Python 3.10 or newer
- Git
- Antigravity, Codex Desktop/CLI, or Claude Code

## Quick Start

Clone the repository and create the MCP virtual environment:

```powershell
git clone https://github.com/tangIwza/Solidworks-skill_tangIwza.git
cd Solidworks-skill_tangIwza
py -3 -m venv mcp\.venv
mcp\.venv\Scripts\python.exe -m pip install -r mcp\requirements-codex.txt
```

### Antigravity Setup

Add the server to `%USERPROFILE%\.gemini\config\mcp_config.json`:

```json
{
  "mcpServers": {
    "solidworks-mcp": {
      "command": "C:\\path\\to\\Solidworks-skill_tangIwza\\mcp\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\path\\to\\Solidworks-skill_tangIwza\\mcp\\codex_stdio.py"
      ]
    }
  }
}
```

Install the skill into `%USERPROFILE%\.gemini\config\skills\solidworks-workflow`:

```powershell
$skillPath = Join-Path $env:USERPROFILE '.gemini\config\skills\solidworks-workflow'
New-Item -ItemType Directory -Force -Path $skillPath | Out-Null
Copy-Item -Recurse -Force '.\skills\solidworks-workflow\*' $skillPath
```

### Codex Setup

Add the server to `%USERPROFILE%\.codex\config.toml`:

```toml
[mcp_servers.solidworks]
command = 'C:\path\to\Solidworks-skill_tangIwza\mcp\.venv\Scripts\python.exe'
args = ['C:\path\to\Solidworks-skill_tangIwza\mcp\codex_stdio.py']
```

Install the skill into `%USERPROFILE%\.codex\skills\solidworks-workflow`:

```powershell
$skillPath = Join-Path $env:USERPROFILE '.codex\skills\solidworks-workflow'
New-Item -ItemType Directory -Force -Path $skillPath | Out-Null
Copy-Item -Recurse -Force '.\skills\solidworks-workflow\*' $skillPath
```

## What's Included

### Skill & COM Playbook (`skills/solidworks-workflow/`)
- `SKILL.md` — End-to-end engineering workflow for parts, assemblies, mates, Rigid/Flexible subassemblies, CNC relief pockets, visual verification loops, and safe file management.
- `references/com-api-playbook.md` — SOLIDWORKS 2024 Python `win32com.client` reference: mandatory `VARIANT` wrappers, property vs. method cheat sheet, exact column-major `ModelToSketchTransform` projection, `CompConfigProperties5` flexible toggle, full feature+mate health audit, and interference detection snippets.

### MCP Server (`mcp/`)
- **File operations (`file_ops.py`):** `open_document`, `close_document`, `list_open_documents`
- **Assembly & Feature inspection (`assembly.py`):** `read_assembly_mates`, `get_feature_tree`
- **Diagnostics, Kinematics & Editing (`diagnostics.py`):**
  - `check_model_health` — Full feature + subfeature + `MateGroup` error and warning audit
  - `check_interferences` — Assembly `InterferenceDetectionManager` with exact overlap volume in `mm³`
  - `list_assembly_components` — Lists components with paths, configs, fixed/suppressed state, and `rigid`/`flexible` solving mode
  - `set_subassembly_flexible` — Toggles subassembly instances between Flexible and Rigid + rebuilds
  - `get_dimensions` / `set_dimension` — Read display dimensions (`mm`/`deg`) and edit + verify readback
  - `rebuild_document` / `save_document` — Force/standard rebuild and single or `save_all` (parts before assemblies, skipping read-only Toolbox/temp files)
- **Drawings, Annotations & Exports (`drawing.py`, `annotation.py`, `export.py`):** `create_drawing`, `insert_standard_views`, `insert_standard_views_aligned`, `insert_custom_view`, `insert_section_view`, `insert_detail_view`, `insert_model_dimensions`, `auto_add_reference_dimensions`, `add_dimension`, `probe_drawing_edges`, `insert_bom_table`, `insert_balloon`, `capture_view`, `capture_drawing`, `save_drawing`, `save_as_pdf`

## Security and Scope

The local stdio adapter (`mcp/codex_stdio.py`) does not expose any network port and operates strictly on the active SOLIDWORKS desktop session on the same Windows host. If you run `mcp/src/server.py` directly in HTTP mode, keep it on a trusted LAN only.

This repository contains only general-purpose skill, playbook, and MCP server code — no project CAD models, credentials, or machine-specific paths.

## License

The skill, playbook, packaging files, diagnostics tools, and stdio adapter are MIT licensed. The bundled upstream MCP source retains its MIT license in `mcp/LICENSE`.
