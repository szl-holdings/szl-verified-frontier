"""Semantic validation for COFFEE v0.1. Fail-closed: any violation raises.

Units are annotations in v0.1 (all values are SI). A wrong unit is an error;
a missing unit is allowed (SI assumed) and recorded as an assumption.
"""

import math

from .ast_nodes import ProgramFile
from .lexer import KNOWN_UNITS

EXPECTED_UNITS = {
    "density": {"kg/m3"},
    "sound_speed": {"m/s"},
    "loss_factor": set(),      # dimensionless: no unit allowed
    "thickness": {"m"},
    "from": {"Hz"},
    "to": {"Hz"},
    "points": set(),
    "absorption_min": set(),
}


class CoffeeValidationError(Exception):
    """Raised when a parsed program violates physical or reference constraints."""


def _check_unit(prop, unit, where):
    if unit is None:
        return
    allowed = EXPECTED_UNITS.get(prop)
    if allowed is None or unit not in allowed:
        if unit not in KNOWN_UNITS:
            raise CoffeeValidationError("%s: unknown unit %r" % (where, unit))
        raise CoffeeValidationError("%s: unit %r not valid for %r" % (where, unit, prop))


def _require(cond, msg):
    if not cond:
        raise CoffeeValidationError(msg)


def _finite_number(value, where):
    """Reject overflow and non-numeric AST values before any range check."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CoffeeValidationError("%s: value must be a finite number" % where)
    try:
        finite = math.isfinite(value)
        float(value)  # the canonical IR stores every numeric field as binary64
    except (OverflowError, ValueError):
        finite = False
    if not finite:
        raise CoffeeValidationError("%s: value must be a finite binary64 number" % where)


def validate(tree):
    """Validate a parsed ProgramFile. Raises CoffeeValidationError."""
    _require(isinstance(tree, ProgramFile), "validate expects a parsed ProgramFile")
    _require(len(tree.programs) >= 1, "no program declared: nothing to certify")

    for name, m in tree.materials.items():
        where = "material %r" % name
        _require(m.density is not None, where + ": missing density")
        _require(m.sound_speed is not None, where + ": missing sound_speed")
        _check_unit("density", m.density[1], where)
        _check_unit("sound_speed", m.sound_speed[1], where)
        if m.loss_factor is not None and isinstance(m.loss_factor, tuple):
            _check_unit("loss_factor", m.loss_factor[1], where)
        lf = m.loss_factor[0] if isinstance(m.loss_factor, tuple) else m.loss_factor
        _finite_number(m.density[0], where + " density")
        _finite_number(m.sound_speed[0], where + " sound_speed")
        _finite_number(lf, where + " loss_factor")
        _require(m.density[0] > 0, where + ": density must be > 0")
        _require(m.sound_speed[0] > 0, where + ": sound_speed must be > 0")
        _require(0.0 <= lf <= 2.0, where + ": loss_factor must be in [0, 2]")

    for name, s in tree.stacks.items():
        where = "stack %r" % name
        _require(len(s.layers) >= 1, where + ": at least one layer required")
        for idx, layer in enumerate(s.layers):
            lw = where + " layer %d" % idx
            _finite_number(layer.thickness[0], lw + " thickness")
            _require(layer.thickness[0] > 0, lw + ": thickness must be > 0")
            _check_unit("thickness", layer.thickness[1], lw)
            _require(
                layer.material_name in tree.materials,
                lw + ": unknown material %r" % layer.material_name,
            )
        _require(s.backing == "rigid", where + ": v0.1 supports backing: rigid only")

    for name, b in tree.bands.items():
        where = "band %r" % name
        _require(b.f_min is not None, where + ": missing from")
        _require(b.f_max is not None, where + ": missing to")
        _require(b.points is not None, where + ": missing points")
        _check_unit("from", b.f_min[1], where)
        _check_unit("to", b.f_max[1], where)
        _check_unit("points", b.points[1], where)
        _finite_number(b.f_min[0], where + " from")
        _finite_number(b.f_max[0], where + " to")
        _finite_number(b.points[0], where + " points")
        _require(b.f_min[0] > 0, where + ": from must be > 0 Hz")
        _require(b.f_max[0] > b.f_min[0], where + ": to must be > from")
        points = b.points[0]
        _require(
            isinstance(points, int) or points.is_integer(),
            where + ": points must be an integer",
        )
        _require(2 <= b.points[0] <= 100_000, where + ": points must be in [2, 100000]")

    for name, t in tree.targets.items():
        where = "target %r" % name
        _require(t.absorption_min is not None, where + ": missing absorption_min")
        _check_unit("absorption_min", t.absorption_min[1], where)
        _finite_number(t.absorption_min[0], where + " absorption_min")
        _require(
            0.0 < t.absorption_min[0] <= 1.0,
            where + ": absorption_min must be in (0, 1]",
        )

    for name, p in tree.programs.items():
        where = "program %r" % name
        _require(p.medium_name in tree.materials, where + ": unknown medium %r" % p.medium_name)
        _require(p.stack_name in tree.stacks, where + ": unknown stack %r" % p.stack_name)
        _require(p.band_name in tree.bands, where + ": unknown band %r" % p.band_name)
        _require(p.target_name in tree.targets, where + ": unknown target %r" % p.target_name)

    return True
