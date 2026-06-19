"""
PIPELINE MODULE (Shared Engine)
==================================
This file holds the core middleware pipeline logic in one place:

    Parser -> Extract Features -> Rule Engine -> Risk Analysis -> Report

In simple terms: this logic originally lived directly inside
`main.py`. It has been factored out here so both `main.py` (command
line) and `dashboard.py` (Streamlit web app) can call the same
function — this avoids duplicated code, and if a rule needs to change
in the future, it only needs to be updated in one place.
"""

import networkx as nx

import parser
import feature_extractor
import rule_engine
import risk_analyzer
import report_generator


def run_pipeline(inp_file_path: str) -> dict:
    """
    Runs the full middleware pipeline and returns all results in a
    single dictionary — this same format works whether the caller
    wants to print to the command line or display in the Streamlit
    dashboard.
    """
    # ---------- Parser ----------
    wn = parser.load_network(inp_file_path)

    # ---------- Extract Features ----------
    pipes_df = feature_extractor.extract_pipe_features(wn)
    junctions_df = feature_extractor.extract_junction_features(wn)
    graph = feature_extractor.build_network_graph(wn)
    downstream_demand = feature_extractor.calculate_downstream_demand(wn, graph)

    # ---------- Rule Engine + Risk Analysis (PIPES) ----------
    pipe_results = []
    for _, row in pipes_df.iterrows():
        est_flow = downstream_demand.get(row["pipe_id"], 0)
        flags, velocity = rule_engine.apply_pipe_rules(row, est_flow)
        score = risk_analyzer.calculate_risk_score(flags)
        level = risk_analyzer.risk_level(score)
        pipe_results.append({
            "id": row["pipe_id"],
            "type": "pipe",
            "diameter_mm": row["diameter_mm"],
            "length_m": row["length_m"],
            "estimated_flow_lps": est_flow,
            "estimated_velocity_ms": round(velocity, 2),
            "flags": flags,
            "risk_score": score,
            "risk_level": level,
        })

    # ---------- Rule Engine + Risk Analysis (JUNCTIONS) ----------
    # For each junction, the available pressure head is estimated as:
    # source head minus the estimated friction loss along the path
    # (via the Hazen-Williams formula), without running any simulation.
    #
    # Sources can be reservoirs OR tanks (a tank's "head" = elevation +
    # current water level).
    source_heads = {r: wn.get_node(r).base_head for r in wn.reservoir_name_list}
    for t in wn.tank_name_list:
        tank = wn.get_node(t)
        source_heads[t] = tank.elevation + tank.init_level

    pressure_check_available = len(source_heads) > 0

    data_notes = []
    if not pressure_check_available:
        data_notes.append(
            "Pressure check SKIPPED — this file has no Reservoir or "
            "Tank (source) defined. Without a source, it's impossible "
            "to determine how much pressure would reach each junction. "
            "Check the WS Pro export to confirm the full network "
            "(including the source) was exported, not just a partial "
            "section."
        )

    if junctions_df["base_demand_lps"].abs().sum() == 0:
        data_notes.append(
            "All junctions have zero demand — velocity/capacity checks "
            "will not be meaningful until real demand values are present."
        )

    if junctions_df["elevation_m"].nunique() <= 1:
        data_notes.append(
            "All junctions share the same/zero elevation — slope-based "
            "checks cannot be trusted on this data."
        )

    junction_results = []
    for _, row in junctions_df.iterrows():
        node_id = row["node_id"]

        if not pressure_check_available:
            # No source exists, so showing an incorrect pressure number
            # (like 0.0m) would be misleading — this check is skipped,
            # and flags are left empty.
            junction_results.append({
                "id": node_id,
                "type": "junction",
                "elevation_m": row["elevation_m"],
                "demand_lps": row["base_demand_lps"],
                "estimated_pressure_head_m": None,
                "flags": [],
                "risk_score": 0,
                "risk_level": "LOW",
                "note": "Pressure check skipped (no source found)",
            })
            continue

        best_available_head = None
        for r_name, head in source_heads.items():
            if r_name in graph and node_id in graph and nx.has_path(graph, r_name, node_id):
                path = nx.shortest_path(graph, r_name, node_id, weight="length")
                cumulative_loss = 0.0
                for i in range(len(path) - 1):
                    edge = graph[path[i]][path[i + 1]]
                    pipe_id = edge["pipe_id"]
                    pipe_row = pipes_df[pipes_df["pipe_id"] == pipe_id].iloc[0]
                    est_flow = downstream_demand.get(pipe_id, 0)
                    hf = rule_engine.estimate_headloss_hazen_williams(
                        est_flow, pipe_row["length_m"], pipe_row["diameter_mm"]
                    )
                    cumulative_loss += hf
                available_head = head - cumulative_loss
                if best_available_head is None or available_head < best_available_head:
                    best_available_head = available_head

        if best_available_head is None:
            # No path found from any source/tank (disconnected node) —
            # fall back to the node's own elevation
            best_available_head = row["elevation_m"]

        flags, pressure_head = rule_engine.apply_junction_rules(
            node_id, best_available_head, row["elevation_m"]
        )
        score = risk_analyzer.calculate_risk_score(flags)
        level = risk_analyzer.risk_level(score)
        junction_results.append({
            "id": node_id,
            "type": "junction",
            "elevation_m": row["elevation_m"],
            "demand_lps": row["base_demand_lps"],
            "estimated_pressure_head_m": round(pressure_head, 2),
            "flags": flags,
            "risk_score": score,
            "risk_level": level,
        })

    # ---------- Report Generator (Prompt Builder) ----------
    report = report_generator.generate_report(pipe_results, junction_results, data_notes)

    return {
        "wn": wn,
        "pipes_df": pipes_df,
        "junctions_df": junctions_df,
        "pipe_results": pipe_results,
        "junction_results": junction_results,
        "report": report,
        "data_notes": data_notes,
    }
