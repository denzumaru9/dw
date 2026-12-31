"""Deterministic educational mechanical calculations with explicit SI units."""
from __future__ import annotations

import math


def _finite_number(values: dict, key: str) -> float:
    try:
        value = float(values[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{key} must be a finite number") from exc
    if not math.isfinite(value):
        raise ValueError(f"{key} must be a finite number")
    return value


def calculate_mechanical(operation: str, **values) -> dict:
    """Calculate a small allowlist of SI quantities; never certify a design."""
    if operation == "force":
        mass = _finite_number(values, "mass_kg")
        acceleration = _finite_number(values, "acceleration_m_s2")
        if mass < 0:
            raise ValueError("mass_kg must be non-negative")
        result, unit, formula = mass * acceleration, "N", "F = m*a"
    elif operation == "stress":
        force = _finite_number(values, "force_n")
        area = _finite_number(values, "area_m2")
        if area <= 0:
            raise ValueError("area_m2 must be positive")
        result, unit, formula = force / area, "Pa", "sigma = F/A"
    elif operation == "kinetic_energy":
        mass = _finite_number(values, "mass_kg")
        velocity = _finite_number(values, "velocity_m_s")
        if mass < 0:
            raise ValueError("mass_kg must be non-negative")
        result, unit, formula = 0.5 * mass * velocity ** 2, "J", "E_k = 0.5*m*v^2"
    elif operation == "pressure":
        force = _finite_number(values, "force_n")
        area = _finite_number(values, "area_m2")
        if area <= 0:
            raise ValueError("area_m2 must be positive")
        result, unit, formula = force / area, "Pa", "p = F/A"
    elif operation == "power":
        work = _finite_number(values, "work_j")
        duration = _finite_number(values, "duration_s")
        if duration <= 0:
            raise ValueError("duration_s must be positive")
        result, unit, formula = work / duration, "W", "P = W/t"
    else:
        raise ValueError("Unsupported mechanical operation")
    if not math.isfinite(result):
        raise ValueError("calculation result is not finite")
    return {"operation": operation, "value": result, "unit": unit,
            "formula": formula, "scope": "educational calculation; not certified design"}
