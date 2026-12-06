"""Text tools: labels, embossed or engraved, as editable text objects."""

import os
import shutil
import subprocess

from .. import fc
from ..registry import tool
from ..util import ToolError, resolve, set_value
from ._pd_common import get_body, plane_ref, result

_FONT_DIRS = (
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.local/share/fonts"),
    "/System/Library/Fonts",
    "/Library/Fonts",
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
)
_PREFERRED = ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "NotoSans-Bold.ttf", "NotoSans-Regular.ttf",
              "LiberationSans-Bold.ttf", "arialbd.ttf", "arial.ttf", "Arial.ttf",
              "Helvetica.ttc")  # fmt: skip
_ALIGN = {"left": "Bottom-Left", "center": "Bottom-Center", "right": "Bottom-Right",
          "middle": "Middle-Center"}  # fmt: skip


def find_font(font=None):
    """Path of a font file: an explicit path, a family name, or a sensible default."""
    if font and os.path.isfile(os.path.expanduser(font)):
        return os.path.abspath(os.path.expanduser(font))
    if font and (os.sep in font or font.lower().endswith((".ttf", ".otf"))):
        raise ToolError(f"font file not found: {font}")
    if shutil.which("fc-match"):
        query = font or "sans:bold"
        try:
            found = subprocess.run(
                ["fc-match", "-f", "%{file}", query],
                capture_output=True, text=True, timeout=5, check=False,
            ).stdout.strip()  # fmt: skip
        except (OSError, subprocess.SubprocessError):
            found = ""
        if found.lower().endswith((".ttf", ".otf")) and os.path.isfile(found):
            return found
    wanted = [font.lower()] if font else [name.lower() for name in _PREFERRED]
    fallback = None
    for root in _FONT_DIRS:
        for folder, _, files in os.walk(root):
            for file in files:
                lower = file.lower()
                if not lower.endswith((".ttf", ".otf")):
                    continue
                if any(lower == w or lower.startswith(w.split(".")[0]) for w in wanted):
                    return os.path.join(folder, file)
                fallback = fallback or os.path.join(folder, file)
    if font or fallback is None:
        raise ToolError(f"no font found for {font!r}; pass the full path of a .ttf or .otf file")
    return fallback


def _make_text(body, text, size, font, plane, offset, x, y, align, name, doc):
    import Draft

    if not text.strip():
        raise ToolError("text is empty")
    if align not in _ALIGN:
        raise ToolError(f"align must be one of {sorted(_ALIGN)}")
    if resolve(body, size) <= 0:
        raise ToolError("size must be positive")
    label = Draft.make_shapestring(String=text, FontFile=find_font(font), Size=resolve(body, size))
    label.Label = name
    body.addObject(label)
    set_value(label, "Size", size)
    label.Justification = _ALIGN[align]
    label.MakeFace = True
    support, _ = plane_ref(body, plane, doc)
    label.AttachmentSupport = [(support, "")]
    label.MapMode = "FlatFace"
    numbers = [resolve(body, v) for v in (x, y, offset)]
    label.AttachmentOffset = fc.App.Placement(fc.vec(*numbers), fc.App.Rotation())
    for key, value in zip("xyz", (x, y, offset), strict=True):
        if isinstance(value, str):
            label.setExpression(f".AttachmentOffset.Base.{key}", value)
    return label


@tool("text")
def text_create(
    body: str,
    text: str,
    size: float | str = 8,
    plane: str = "XY",
    offset: float | str = 0,
    x: float | str = 0,
    y: float | str = 0,
    align: str = "left",
    font: str | None = None,
    name: str = "Text",
    doc: str | None = None,
) -> dict:
    """Place flat text outlines in a body, as a profile for pd_pad / pd_pocket.

    size: letter height in mm. plane + offset: where the text lies, like sketch_create
    (plane "XY" with offset "Params.Height" puts it on the top of a part).
    x, y: anchor position on that plane; align: "left", "center", "right" (baseline) or
    "middle" (centered both ways).
    font: a family name ("DejaVu Sans") or the path of a .ttf/.otf file; default is a
    bold sans-serif, which prints best.
    Most of the time pd_text does everything in one call; use text_create when you want
    to pad or pocket the text yourself. The user can edit the text in FreeCAD afterwards.
    """
    b = get_body(body, doc)
    label = _make_text(b, text, size, font, plane, offset, x, y, align, name, doc)
    return {"text": label.Name, "body": b.Name, "font": label.FontFile}


@tool("text")
def pd_text(
    body: str,
    text: str,
    depth: float | str = 0.6,
    size: float | str = 8,
    engrave: bool = True,
    plane: str = "XY",
    offset: float | str = 0,
    x: float | str = 0,
    y: float | str = 0,
    align: str = "left",
    font: str | None = None,
    name: str = "Label",
    doc: str | None = None,
) -> dict:
    """Engrave text into a surface or raise it from the surface, in one call.

    engrave=true cuts the letters `depth` deep into the body below the text plane;
    false adds raised letters of that height above it.
    plane + offset place the text on the surface: for the top of a part use plane "XY"
    and offset = part height. x, y, align, size, font: see text_create.
    For FDM printing: letters at least 6 mm high, depth 0.4 to 0.8 mm; engraved text on
    top or side faces prints cleaner than raised text. Text on the underside (the bed)
    must be mirrored by the caller and is rarely worth it.
    """
    b = get_body(body, doc)
    if b.Tip is None:
        raise ToolError(f"{b.Name} has no solid yet; build the part first, then add text")
    label = _make_text(b, text, size, font, plane, offset, x, y, align, f"{name}_Text", doc)
    feature = b.newObject("PartDesign::Pocket" if engrave else "PartDesign::Pad", name)
    feature.Profile = label
    set_value(feature, "Length", depth)
    label.Visibility = False
    return {**result(feature, b), "text": label.Name, "engraved": engrave}
