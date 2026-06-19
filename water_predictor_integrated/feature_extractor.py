"""
FEATURE EXTRACTOR MODULE
=========================
This module extracts key engineering numbers (features) from the
network object produced by the parser, and builds two clean pandas
tables:
  1. Pipes table     -> diameter, length, roughness, slope
  2. Junctions table -> elevation, demand

It also builds the network's "graph" (using networkx), which lets us
determine how much total demand sits "downstream" of any given pipe —
used later in the Rule Engine to estimate flow.

In simple terms: this is the "organize raw data into clean tables"
step. No engineering judgment happens here — only numbers are
extracted.
"""

import pandas as pd
import networkx as nx


def extract_pipe_features(wn) -> pd.DataFrame:
    """
    For each pipe, extracts: length, diameter, roughness, start/end
    node, elevation difference, and slope.

    Note: wntr stores diameter in meters; here it is converted to mm
    since engineers typically think in millimeters.
    """
    rows = []
    for pipe_name in wn.pipe_name_list:
        pipe = wn.get_link(pipe_name)
        start_node = wn.get_node(pipe.start_node_name)
        end_node = wn.get_node(pipe.end_node_name)

        # Reservoirs don't have an "elevation" attribute, they have
        # "base_head" instead
        start_elev = getattr(start_node, "elevation", None)
        if start_elev is None:
            start_elev = getattr(start_node, "base_head", 0)

        end_elev = getattr(end_node, "elevation", None)
        if end_elev is None:
            end_elev = getattr(end_node, "base_head", 0)

        length = pipe.length
        elevation_diff = end_elev - start_elev
        slope_percent = (elevation_diff / length) * 100 if length else 0

        rows.append({
            "pipe_id": pipe_name,
            "start_node": pipe.start_node_name,
            "end_node": pipe.end_node_name,
            "length_m": length,
            "diameter_mm": pipe.diameter * 1000,
            "roughness": pipe.roughness,
            "start_elevation_m": start_elev,
            "end_elevation_m": end_elev,
            "slope_percent": round(slope_percent, 3),
        })

    return pd.DataFrame(rows)


def extract_junction_features(wn) -> pd.DataFrame:
    """
    For each junction, extracts elevation and base demand.
    wntr stores demand in m3/s; here it is converted to LPS
    (liters/sec).
    """
    rows = []
    for node_name in wn.junction_name_list:
        node = wn.get_node(node_name)
        base_demand_m3s = node.base_demand or 0
        rows.append({
            "node_id": node_name,
            "elevation_m": node.elevation,
            "base_demand_lps": round(base_demand_m3s * 1000, 3),
        })

    return pd.DataFrame(rows)


def build_network_graph(wn) -> nx.DiGraph:
    """
    Builds a directed graph of the network. Each pipe is an "edge"
    pointing from start_node to end_node. This lets us determine
    which pipe leads to which node, and what lies downstream of it.
    """
    G = nx.DiGraph()
    for pipe_name in wn.pipe_name_list:
        pipe = wn.get_link(pipe_name)
        G.add_edge(
            pipe.start_node_name,
            pipe.end_node_name,
            pipe_id=pipe_name,
            length=pipe.length,
        )
    return G


def calculate_downstream_demand(wn, graph: nx.DiGraph) -> dict:
    """
    For each pipe, calculates the total demand "downstream" of it
    (everything that pipe ultimately supplies water to). This tells
    us how much flow needs to pass through that pipe — without
    running any simulation, just from the network topology.

    Returns
    -------
    dict : { pipe_id : total_downstream_demand_in_LPS }
    """
    demand_map = {}
    for node_name in wn.junction_name_list:
        node = wn.get_node(node_name)
        demand_map[node_name] = node.base_demand or 0  # m3/s

    downstream_demand = {}
    for pipe_name in wn.pipe_name_list:
        pipe = wn.get_link(pipe_name)
        end_node = pipe.end_node_name

        if end_node in graph:
            reachable_nodes = nx.descendants(graph, end_node) | {end_node}
        else:
            reachable_nodes = {end_node}

        total_demand_m3s = sum(demand_map.get(n, 0) for n in reachable_nodes)
        downstream_demand[pipe_name] = round(total_demand_m3s * 1000, 3)  # LPS

    return downstream_demand
