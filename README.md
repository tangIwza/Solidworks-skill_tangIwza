# SolidWorks Workflow Skill and MCP

A general SOLIDWORKS workflow skill for Codex, packaged with a Windows stdio MCP adapter and the upstream `haunchen/solidworks-mcp` server source.

The MCP runs on the Windows computer that has SOLIDWORKS installed. Codex sends it local stdio requests, and the adapter attaches to the active SOLIDWORKS application when a tool runs.

## Requirements

- Windows 10 or 11
- SOLIDWORKS installed on the Windows host
- Python 3.10 or newer
- Git
- Codex Desktop or Codex CLI

The upstream MCP project says SOLIDWORKS 2021 is the tested version. The local stdio adapter was also used with SOLIDWORKS 2024. Check your SOLIDWORKS version if a COM call behaves differently.

## Quick start

Clone the repository and create the MCP environment.

```powershell
git clone https://github.com/tangIwza/Solidworks-skill_tangIwza.git
cd Solidworks-skill_tangIwza
py -3 -m venv mcp\.venv
mcp\.venv\Scripts\python.exe -m pip install -r mcp\requirements-codex.txt
```

Add the local MCP process to `%USERPROFILE%\.codex\config.toml`. Replace the example paths with the full path where you cloned this repository.

```toml
[mcp_servers.solidworks]
command = 'C:\Users\YOUR_NAME\Solidworks-skill_tangIwza\mcp\.venv\Scripts\python.exe'
args = ['C:\Users\YOUR_NAME\Solidworks-skill_tangIwza\mcp\codex_stdio.py']
```

Install the skill into your Codex skills folder.

```powershell
$skillPath = Join-Path $env:USERPROFILE '.codex\skills\solidworks-workflow'
New-Item -ItemType Directory -Force -Path $skillPath | Out-Null
Copy-Item -Recurse -Force '.\skills\solidworks-workflow\*' $skillPath
```

Restart Codex. Keep SOLIDWORKS open when you want the MCP to operate on a document. The MCP can discover its tools before SOLIDWORKS is open, and connects to the running application when a tool call needs it.

## What's included

- `skills/solidworks-workflow/SKILL.md` provides general guidance for parts, assemblies, mates, drawings, edits, and exports.
- `mcp/` contains the upstream SolidWorks MCP project and the `codex_stdio.py` adapter for a local Codex stdio connection.
- `mcp/requirements-codex.txt` installs the upstream requirements and pins the MCP package version used by the adapter.
- `mcp/LICENSE` retains the upstream MIT license and its attribution.

The bundled upstream server includes tools for opening and listing documents, inspecting features and mates, creating drawing views, adding annotations, and exporting drawings.

## Security and scope

The Codex adapter uses local stdio and does not expose an HTTP service. It operates on the active SOLIDWORKS application on the same Windows computer.

The upstream HTTP server has no authentication. If you run `mcp/src/server.py` directly in HTTP mode, keep it on a trusted LAN and configure firewall access appropriately. Do not expose it to the public internet.

The repository contains the skill and MCP source. It does not contain SOLIDWORKS models, drawings, material from the user's Delta robot, local credentials, or machine-specific configuration.

## License

The skill, packaging files, and Codex stdio adapter in this repository are MIT licensed. The bundled MCP source retains its upstream license in `mcp/LICENSE`.
