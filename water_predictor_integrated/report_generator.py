"""
REPORT GENERATOR MODULE  (this is the "Prompt Builder")
==========================================================
Takes the risk analysis for all pipes/junctions and builds a compact,
clean engineering report (plain text). This short report is what
later gets sent to ChatGPT — the full raw data (e.g., a table of
10,000 pipes) is never sent, only this summary.

In simple terms: this is the "write the summary" step — converting a
large number of numbers/flags into a few clear, readable lines that
ChatGPT can easily understand and explain.
"""


def generate_report(pipe_results: list, junction_results: list, data_notes: list = None) -> str:
    """
    Builds a text report from pipe_results and junction_results (list
    of dict). data_notes (optional) contains data-quality issues
    found in the file (e.g., missing source, all demands zero, etc.)
    — these are shown clearly at the top of the report so results
    aren't misread.
    """
    all_results = pipe_results + junction_results
    high_risk = [r for r in all_results if r["risk_level"] == "HIGH"]
    medium_risk = [r for r in all_results if r["risk_level"] == "MEDIUM"]
    low_risk = [r for r in all_results if r["risk_level"] == "LOW"]

    lines = []
    lines.append("WATER NETWORK PRE-SIMULATION RISK REPORT")
    lines.append("=" * 45)
    lines.append("")

    if data_notes:
        lines.append("-- DATA QUALITY NOTES (read this first) --")
        for note in data_notes:
            lines.append(f"    ! {note}")
        lines.append("")

    lines.append(f"Total elements checked : {len(all_results)}")
    lines.append(f"HIGH risk elements     : {len(high_risk)}")
    lines.append(f"MEDIUM risk elements   : {len(medium_risk)}")
    lines.append(f"LOW risk elements      : {len(low_risk)}")
    lines.append("")

    if high_risk:
        lines.append("-- HIGH RISK FINDINGS --")
        for item in high_risk:
            lines.append(f"[{item['id']}] ({item['type']}) Risk Score: {item['risk_score']}/100")
            for flag in item["flags"]:
                lines.append(f"    - {flag['message']}")
        lines.append("")

    if medium_risk:
        lines.append("-- MEDIUM RISK FINDINGS --")
        for item in medium_risk:
            lines.append(f"[{item['id']}] ({item['type']}) Risk Score: {item['risk_score']}/100")
            for flag in item["flags"]:
                lines.append(f"    - {flag['message']}")
        lines.append("")

    lines.append("-- SUGGESTED CORRECTIVE ACTIONS --")
    suggestions = build_suggestions(pipe_results)
    if suggestions:
        for s in suggestions:
            lines.append(f"    - {s}")
    else:
        lines.append("    - No major corrective action needed.")

    return "\n".join(lines)


def build_suggestions(pipe_results: list) -> list:
    """
    Builds simple corrective-action suggestions for HIGH risk pipes
    (e.g., suggesting a diameter increase to the next standard size).
    """
    suggestions = []
    for item in pipe_results:
        if item["risk_level"] == "HIGH":
            current_dia = item.get("diameter_mm")
            if current_dia:
                # round up to the next standard size (50mm steps)
                suggested_dia = (int(current_dia // 50) + 1) * 50
                suggestions.append(
                    f"{item['id']}: consider increasing diameter from "
                    f"{current_dia:.0f}mm to {suggested_dia}mm "
                    f"(estimated velocity {item['estimated_velocity_ms']} m/s)."
                )
    return suggestions
