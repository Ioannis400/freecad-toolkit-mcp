# freecad-toolkit-mcp

MCP server for FreeCAD. An AI assistant uses it to build and edit parametric parts
through tool calls.

## Features

- Tools for sketches, PartDesign features, solids, measuring, print checks and export
- Dimensions live in a spreadsheet; every tool accepts expressions such as
  `"Params.Width - 2*Params.Wall"`
- Each tool call is one undo step and is rolled back if it breaks the model
- Edges and faces are selected by query (`where={"z": "Params.Wall"}`); the query is
  evaluated again after every change
- Runs headless or in the open FreeCAD window

## Requirements

- FreeCAD 1.1 on Linux
- Python 3.10+
- [uv](https://docs.astral.sh/uv/)

## Installation

```bash
git clone https://github.com/Ioannis400/freecad-toolkit-mcp
cd freecad-toolkit-mcp
uv venv && uv pip install -e .
```

Register the server in the MCP client. Claude Code:

```bash
claude mcp add freecad-toolkit -- /path/to/freecad-toolkit-mcp/.venv/bin/freecad-toolkit-mcp
```

## Usage

| Mode | Setup | Behaviour |
|---|---|---|
| headless | none | the server starts `freecadcmd` in the background |
| GUI | `freecad-toolkit-mcp install-addon`, then restart FreeCAD | tools run in the open window |

The server uses the window if FreeCAD is open with the addon, otherwise headless.

```bash
.venv/bin/freecad-toolkit-mcp doctor   # check the FreeCAD connection
.venv/bin/freecad-toolkit-mcp tools    # list all tools
```

Optional skill for Claude Code with the modelling workflow:

```bash
cp -r skills/freecad-parametric-part ~/.claude/skills/
```

## Configuration

Environment variables, all optional.

| Variable | Default | Meaning |
|---|---|---|
| `FCTK_MODE` | `auto` | `auto`, `gui` or `headless` |
| `FCTK_TOOLSETS` | all | tool groups to expose, e.g. `params,sketch,partdesign` |
| `FCTK_TIMEOUT` | `300` | seconds per tool call |
| `FCTK_FREECAD_CMD` | from `PATH` | path to `freecadcmd` |
| `FCTK_FREECAD_GUI` | from `PATH` | path to `freecad` |

## Documentation

- [Tool reference](docs/tools.md)
- [Architecture](docs/architecture.md)
- [Adding a tool](docs/adding-a-tool.md)
- [Roadmap](docs/roadmap.md)
- [Examples](examples)
- [Skill for the AI](skills/freecad-parametric-part/SKILL.md)

## Security

`run_python` executes arbitrary Python inside FreeCAD. The bridge listens on `127.0.0.1`
only and requires a random per-session token. Do not expose the port.

## License

[MIT](LICENSE)
