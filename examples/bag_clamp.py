"""Example: a hinged bag clamp that prints in one piece.

Two slim arms that taper towards the tip, teeth hidden on the inside, rounded corners,
a captive pin hinge (the pin flares at both ends so it cannot slide
out) and a snap hook. The side view is drawn on the XY plane and extruded along Z, so
the clamp prints lying on its side without support.

The clamp is modelled closed and latched, where the fit is checked, then the upper arm
is swung open around the hinge for printing so that nothing fuses.

The profile is made of fixed numbers: call build() again for another size.

    build(call, length=110, width=12)
"""

import math

GAP = 0.25  # between the tooth lines when latched; bag foil is 0.1 to 0.2 mm
ARM, ARM_TIP = 5.0, 3.2  # arm thickness at the hinge and at the tip
TOOTH, PITCH = 1.0, 4.0
PIN, PLAY, RING = 2.5, 0.4, 2.2  # pin radius, hinge play, socket wall
FLARE = 1.0  # the pin grows by this much at both ends, at 45 degrees
OPEN_TO = 112  # the socket is open from the arm line up to this angle (degrees)
PRINT_ANGLE = 10
BULGE = 1.2  # how far the outer contours arch outwards
EDGE = 0.8  # rounding of the long outer edges


def _teeth(length, base):
    """Zigzag from x=12 to near the end: [[x, y], ...] dipping TOOTH below `base`."""
    count = int((length - 12 - 8) // PITCH)
    points = [[12.0, base]]
    for i in range(count):
        points += [[12 + PITCH * (i + 0.5), base - TOOTH], [12 + PITCH * (i + 1), base]]
    return points


def _arch(call, sketch, start, end):
    """Arc from `start` counter-clockwise to `end`, bulging BULGE to the right of the chord."""
    (x1, y1), (x2, y2) = start, end
    chord = math.hypot(x2 - x1, y2 - y1)
    radius = (chord**2 / 4 + BULGE**2) / (2 * BULGE)
    back = radius - BULGE  # from the chord's middle to the center, to the left of the chord
    cx = (x1 + x2) / 2 - (y2 - y1) / chord * back
    cy = (y1 + y2) / 2 + (x2 - x1) / chord * back
    a1 = math.degrees(math.atan2(y1 - cy, x1 - cx))
    a2 = math.degrees(math.atan2(y2 - cy, x2 - cx))
    if a2 < a1:
        a2 += 360
    call("sketch_add_arc", sketch=sketch, cx=cx, cy=cy, radius=radius, start_angle=a1, end_angle=a2)


def build(call, length=110, width=12, lower="Lower", upper="Upper", soft_edges=True):
    socket, outer = PIN + PLAY, PIN + PLAY + RING
    low_top, up_bottom = -GAP / 2, GAP / 2
    low_bottom_tip = low_top - ARM_TIP
    arm_start = socket + FLARE + 0.4

    # lower arm with the hinge socket
    call("pd_body", name=lower)
    call("sketch_create", body=lower, name="RingSketch")
    call("sketch_add_circle", sketch="RingSketch", cx=0, cy=0, diameter=2 * outer)
    call("pd_pad", sketch="RingSketch", length=width, name="Ring")
    call("sketch_create", body=lower, name="LowerArmSketch")
    outline = [[arm_start, low_top], *_teeth(length, low_top)]
    outline += [[length - 1, low_top], [length, low_top - 1], [length, low_bottom_tip]]
    outline.insert(0, [0, -outer])
    call("sketch_add_polyline", sketch="LowerArmSketch", points=outline, pin=True, closed=False)
    # the underside leaves the ring tangentially and rises to the tip in one long arc
    rise = low_bottom_tip + outer
    radius = (length**2 + rise**2) / (2 * rise)
    call(
        "sketch_add_arc",
        sketch="LowerArmSketch",
        cx=0,
        cy=radius - outer,
        radius=radius,
        start_angle=270,
        end_angle=270 + math.degrees(math.asin(length / radius)),
    )
    call("pd_pad", sketch="LowerArmSketch", length=width, name="LowerArm")
    call("sketch_create", body=lower, name="SocketSketch")
    call("sketch_add_circle", sketch="SocketSketch", cx=0, cy=0, diameter=2 * socket)
    call("pd_pocket", sketch="SocketSketch", through_all=True, reversed=True, name="Socket")
    # opening in the ring for the upper arm's neck, wide enough to swing open
    reach = outer + 1
    call("sketch_create", body=lower, name="OpeningSketch")
    wedge = [[0, low_top], [reach, low_top], [reach, reach]]
    wedge += [[reach / math.tan(math.radians(OPEN_TO)), reach]]
    call("sketch_add_polyline", sketch="OpeningSketch", points=wedge, pin=True)
    call("pd_pocket", sketch="OpeningSketch", through_all=True, reversed=True, name="Opening")
    inner = {"kind": "circle", "x_min": -socket - 0.1, "x_max": socket + 0.1,
             "y_min": -socket - 0.1, "y_max": socket + 0.1}  # fmt: skip
    call("pd_chamfer", body=lower, size=FLARE, where={**inner, "z": 0}, name="SocketFlare1")
    call("pd_chamfer", body=lower, size=FLARE, where={**inner, "z": width}, name="SocketFlare2")

    # upper arm: pin, neck, toothed arm and snap hook
    call("pd_body", name=upper)
    call("sketch_create", body=upper, plane="XZ", name="PinSketch")
    pin = [[0, 0], [PIN + FLARE, 0], [PIN, FLARE], [PIN, width - FLARE]]
    pin += [[PIN + FLARE, width], [0, width]]
    call("sketch_add_polyline", sketch="PinSketch", points=pin, pin=True)
    call("pd_revolution", sketch="PinSketch", axis="v", name="Pin")
    call("sketch_create", body=upper, name="UpperArmSketch")
    top, top_tip = up_bottom + ARM, up_bottom + ARM_TIP
    catch = low_bottom_tip - 0.2  # the hook's nub sits just under the lower arm
    leg_in, leg_out = length + 0.4, length + 2.2
    outline = [[0, up_bottom], *_teeth(length, up_bottom)]
    outline += [[leg_in, up_bottom], [leg_in, catch], [length - 0.8, catch]]
    outline += [[length - 0.8, catch - 0.4], [leg_in, catch - 1.6], [leg_in, catch - 4.5]]
    outline += [[leg_out, catch - 4.5], [leg_out, top_tip]]
    outline = [[outer + 1.5, top], [outer + 1.5, PIN - 0.2], [0, PIN - 0.2], *outline]
    call("sketch_add_polyline", sketch="UpperArmSketch", points=outline, pin=True, closed=False)
    _arch(call, "UpperArmSketch", outline[-1], outline[0])  # the back, arched
    call("pd_pad", sketch="UpperArmSketch", length=width, name="UpperArm")

    # round the corners of the side view; the hook's catch stays sharp so it holds
    _round(call, upper, outer + 1.5, top, 1.8, "UpperShoulder")
    _round(call, upper, outer + 1.5, PIN - 0.2, 0.8, "NeckRelief")
    _round(call, upper, leg_out, top_tip, 2, "HookShoulder")
    _round(call, upper, leg_out, catch - 4.5, 1, "HookTip")

    # soften the long outer edges: rounded on top, chamfered on the bed side so the
    # first layers print cleanly. Both run on along the rounded corners by themselves.
    for body in (lower, upper) if soft_edges else ():
        long_arc = {"kind": "circle", "length_min": length / 2}
        call("pd_fillet", body=body, radius=EDGE, where={**long_arc, "z": width}, name="SoftTop")
        call("pd_chamfer", body=body, size=0.8, where={**long_arc, "z": 0}, name="SoftBottom")


def _round(call, body, x, y, radius, name):
    """Fillet the profile corner at (x, y): the edge that runs along Z through it."""
    box = {"x_min": x - 0.01, "x_max": x + 0.01, "y_min": y - 0.01, "y_max": y + 0.01}
    call("pd_fillet", body=body, radius=radius, where={"parallel": "z", **box}, name=name)


def lay_out_for_printing(call, upper="Upper"):
    """Swing the upper arm open around the hinge so the print does not fuse."""
    call("part_place", obj=upper, axis="z", angle=PRINT_ANGLE)
