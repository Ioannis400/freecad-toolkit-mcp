"""Command line: run the server, install the addon, diagnose."""

import argparse
import json
import sys

from . import __version__
from .config import Config


def _cmd_serve(_args) -> int:
    from .server import main as serve

    serve()
    return 0


def _cmd_install(args) -> int:
    from .install import install_addon

    target = install_addon(Config(), link=args.link)
    print(f"Addon installed at {target}\nRestart FreeCAD; the bridge starts automatically.")
    return 0


def _cmd_uninstall(_args) -> int:
    from .install import uninstall_addon

    target = uninstall_addon(Config())
    print(f"Removed {target}" if target else "Addon was not installed.")
    return 0


def _cmd_tools(_args) -> int:
    from .core.registry import load_all

    for spec in load_all().values():
        summary = (spec.fn.__doc__ or "").strip().splitlines()[0]
        print(f"{spec.group:20s} {spec.name:28s} {summary}")
    return 0


def _cmd_doctor(_args) -> int:
    from .session import Session

    config = Config()
    print(f"freecad-toolkit-mcp {__version__}")
    print(f"freecadcmd: {config.freecad_cmd or 'NOT FOUND'}")
    print(f"freecad:    {config.freecad_gui or 'NOT FOUND'}")
    session = Session(config)
    try:
        print(json.dumps(session.status(), indent=2))
    except Exception as exc:
        print(f"connection failed: {exc}")
        return 1
    finally:
        session.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freecad-toolkit-mcp", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("serve", help="run the MCP server on stdio (default)").set_defaults(
        fn=_cmd_serve
    )
    install = sub.add_parser("install-addon", help="install the FreeCAD addon for live GUI mode")
    install.add_argument("--link", action="store_true", help="symlink instead of copy (for dev)")
    install.set_defaults(fn=_cmd_install)
    sub.add_parser("uninstall-addon", help="remove the FreeCAD addon").set_defaults(
        fn=_cmd_uninstall
    )
    sub.add_parser("tools", help="list all tools").set_defaults(fn=_cmd_tools)
    sub.add_parser("doctor", help="check that FreeCAD can be reached").set_defaults(fn=_cmd_doctor)
    args = parser.parse_args(argv)
    return (getattr(args, "fn", None) or _cmd_serve)(args)


if __name__ == "__main__":
    sys.exit(main())
