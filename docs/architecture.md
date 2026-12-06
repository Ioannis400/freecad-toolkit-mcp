# Architecture

```text
MCP client (Claude, ...)
      │ stdio, MCP
      ▼
server.py ── one proxy per tool, built from the tool's signature and docstring
      │
session.py ── picks GUI or headless, reconnects on failure
      │ XML-RPC on 127.0.0.1, token-protected
      ▼
core/bridge.py ── running INSIDE FreeCAD
      │
core/runner.py ── transaction → tool function → recompute → rollback on new errors
      │
core/tools/*.py ── the tools: plain functions using the FreeCAD API
```

## One bridge, two hosts

The same bridge code serves both modes:

| | Headless | GUI |
|---|---|---|
| Started by | `backends/headless.py` runs `freecadcmd core/worker.py` | the addon's `InitGui.py` when FreeCAD starts |
| Tool code runs on | the worker's main thread | Qt main thread via `core/gui_dispatch.py` |
| Found through | a temp file the worker writes | `~/.config/freecad-toolkit-mcp/bridge.json` |
| Lifetime | dies with the server | lives with the FreeCAD window |

`FCTK_MODE=auto` uses the GUI bridge if it answers, otherwise starts a worker.

## One definition per tool

A tool is defined once, in `core/tools/`. That file is imported twice:

- by the **server** (no FreeCAD available) to read name, signature and docstring.
  `fc.App` is `None` there, which is fine because nothing is called.
- by **FreeCAD** (as package `fctk_core`) to actually run it.

This is why `core/` may only use the standard library and FreeCAD, and why FreeCAD is
reached through `core/fc.py`.

## The envelope

Every call returns one of:

```json
{"ok": true, "result": {...}, "health": {"doc": "Part", "ok": true, "errors": []}}
{"ok": false, "error": {"type": "RolledBack", "message": "...", "caused": [...]}}
```

`health` lists features in an error state and bodies whose solid is invalid. FreeCAD
sometimes reports a feature as valid although the solid is corrupt (a fillet radius that
is too large, for example), so the runner checks the body shape itself.

For mutating tools the runner compares errors before and after. New errors abort the
transaction, so the document is never left broken by a tool call.

## Selections that survive changes

Fillet, chamfer, thickness and draft reference edges and faces by name, and FreeCAD
renames them when the geometry changes. A feature created from a `where` query keeps the
query in a property (`FctkWhere`). `core/reselect.py` evaluates it again after every
recompute and rewrites the references if they no longer match, repeating until nothing
changes because features build on each other.

## Layout

```text
src/freecad_toolkit_mcp/
├── cli.py, server.py, session.py, config.py, install.py   server side
├── instructions.md        workflow rules sent to the client
├── backends/              RPC client, headless spawn, GUI discovery
├── core/                  runs inside FreeCAD
│   ├── registry.py        @tool decorator, list of tool modules
│   ├── runner.py          transaction, recompute, rollback, envelope
│   ├── reselect.py        re-evaluates stored `where` selections
│   ├── bridge.py          XML-RPC server (+ gui_dispatch.py, worker.py)
│   └── tools/             one module per tool group
└── addon/                 files copied into FreeCAD's Mod folder
```
