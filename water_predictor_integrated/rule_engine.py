"""
RULE ENGINE MODULE
====================
This module applies simple engineering "if-then" rules to each pipe
and junction — without running any hydraulic simulation.

In simple terms: this is where engineering judgment gets converted
into conditions. For example: "If a pipe is too small and the flow
through it is too high, flag it as risky."

IMPORTANT NOTE (worth remembering for this project):
These thresholds (MAX_VELOCITY, MIN_PRESSURE, etc.) are commonly used
industry rules of thumb. They are sufficient for a hackathon/POC, but
for a real WS Pro project these should be confirmed with a domain
expert (e.g. Ritul or a senior engineer) to ensure alignment with
actual design codes (e.g., CPHEEO / AWWA standards).

Velocity and pressure are estimated WITHOUT running an actual
simulation:
  - Velocity: via the continuity equation (V = Flow / Pipe Area)
  - Pressure: via the Hazen-Williams formula (a standard hydraulics
    formula — EPANET uses a version of this internally) — this gives
    a genuine physics-based estimate without running the full
    hydraulic solver.
"""

import math

# ---- Thresholds (can be tuned further) ----
MAX_VELOCITY_MS = 2.0        # above this velocity, a pipe is considered undersized
MIN_VELOCITY_MS = 0.3        # below this velocity, stagnation risk
MIN_DIAMETER_MM = 100        # typical minimum for distribution mains
MIN_PRESSURE_HEAD_M = 14     # ~20 psi, common minimum service pressure
FLAT_SLOPE_THRESHOLD = 0.1   # % slope, below this is considered "flat"


def estimate_velocity(flow_lps: float, diameter_mm: float) -> float:
    """
    Estimates velocity using the continuity equation: V = Q / A
    This is calculated purely from design parameters (flow estimate +
    diameter), without running a hydraulic simulation.
    """
    if diameter_mm <= 0:
        return 0.0
    radius_m = (diameter_mm / 1000) / 2
    area_m2 = math.pi * (radius_m ** 2)
    flow_m3s = flow_lps / 1000
    if area_m2 == 0:
        return 0.0
    return flow_m3s / area_m2


def estimate_headloss_hazen_williams(flow_lps: float, length_m: float,
                                      diameter_mm: float,
                                      roughness_c: float = 130) -> float:
    """
    Estimates friction headloss using the Hazen-Williams formula.
    This is a standard hydraulics formula (the same physics EPANET
    uses internally) — it tells us, without running a simulation, how
    much pressure is "lost" to friction as flow passes through a pipe.

        hf = 10.67 * L * (Q/C)^1.852 / D^4.871     [SI units]

    Parameters
    ----------
    flow_lps : estimated flow through the pipe (liters/sec)
    length_m : pipe length (meters)
    diameter_mm : pipe diameter (mm)
    roughness_c : Hazen-Williams roughness coefficient (from the .inp file)
    """
    if flow_lps <= 0 or diameter_mm <= 0 or roughness_c <= 0:
        return 0.0
    Q = flow_lps / 1000        # m3/s
    D = diameter_mm / 1000     # m
    hf = 10.67 * length_m * ((Q / roughness_c) ** 1.852) / (D ** 4.871)
    return hf


def apply_pipe_rules(pipe_row, downstream_demand_lps: float):
    """
    Takes a pipe's features (pipe_row) and its estimated flow
    (downstream_demand_lps) and checks all pipe-level rules.

    Returns
    -------
    flags : list of dict   (details of each violated rule)
    velocity : float       (estimated velocity, m/s)
    """
    flags = []
    velocity = estimate_velocity(downstream_demand_lps, pipe_row["diameter_mm"])

    if pipe_row["diameter_mm"] < MIN_DIAMETER_MM:
        flags.append({
            "rule": "MIN_DIAMETER",
            "severity": "HIGH",
            "message": (
                f"Pipe {pipe_row['pipe_id']} has a diameter "
                f"({pipe_row['diameter_mm']:.0f}mm) below the recommended "
                f"minimum of {MIN_DIAMETER_MM}mm."
            ),
        })

    if velocity > MAX_VELOCITY_MS:
        flags.append({
            "rule": "MAX_VELOCITY",
            "severity": "HIGH",
            "message": (
                f"Pipe {pipe_row['pipe_id']} has an estimated velocity "
                f"({velocity:.2f} m/s) exceeding the safe limit "
                f"({MAX_VELOCITY_MS} m/s) — this pipe may be undersized "
                f"for this demand."
            ),
        })
    elif 0 < velocity < MIN_VELOCITY_MS:
        flags.append({
            "rule": "MIN_VELOCITY",
            "severity": "LOW",
            "message": (
                f"Pipe {pipe_row['pipe_id']} has a very low estimated "
                f"velocity ({velocity:.2f} m/s) — possible water "
                f"stagnation / water quality risk."
            ),
        })

    if abs(pipe_row["slope_percent"]) < FLAT_SLOPE_THRESHOLD:
        flags.append({
            "rule": "FLAT_SLOPE",
            "severity": "LOW",
            "message": (
                f"Pipe {pipe_row['pipe_id']} has a very flat slope "
                f"({pipe_row['slope_percent']:.3f}%) — this can be an "
                f"issue in gravity-fed sections."
            ),
        })

    return flags, velocity


def apply_junction_rules(node_id: str, estimated_available_head: float,
                          node_elevation: float):
    """
    Checks the estimated pressure at a junction.

    estimated_available_head = source head minus the estimated
    friction loss along the path (calculated via Hazen-Williams).
    """
    flags = []
    estimated_pressure_head = estimated_available_head - node_elevation

    if estimated_pressure_head < MIN_PRESSURE_HEAD_M:
        flags.append({
            "rule": "MIN_PRESSURE",
            "severity": "HIGH",
            "message": (
                f"Node {node_id} has an estimated pressure head "
                f"({estimated_pressure_head:.1f}m) below the minimum "
                f"required ({MIN_PRESSURE_HEAD_M}m) — high chance of a "
                f"pressure violation under peak demand."
            ),
        })

    return flags, estimated_pressure_head
