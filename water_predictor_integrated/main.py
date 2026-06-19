"""
MAIN ORCHESTRATOR (Command Line Version)
===========================================
Runs the full middleware pipeline from the command line:

    Parser -> Extract Features -> Rule Engine -> Risk Analysis ->
    Prompt Builder (Report) -> ChatGPT API -> Suggestions

The actual logic lives in `pipeline.py` (the shared engine); this
file just calls it and prints the results to the terminal.

Usage:
    python3 main.py sample_network.inp

If no filename is given, it defaults to "sample_network.inp".

To enable the ChatGPT step, set your API key first (otherwise this
step is skipped automatically and only the raw report is shown):
    export OPENAI_API_KEY="sk-...."
"""

import sys

import pipeline
import chatgpt_integration


def main(inp_file_path: str):
    result = pipeline.run_pipeline(inp_file_path)

    print(f"[Parser] Network loaded successfully: {inp_file_path}")
    print(f"[Parser]   Junctions  : {len(result['wn'].junction_name_list)}")
    print(f"[Parser]   Pipes      : {len(result['wn'].pipe_name_list)}")
    print(f"[Parser]   Reservoirs : {len(result['wn'].reservoir_name_list)}")

    print("\n[Feature Extractor] Pipes table:")
    print(result["pipes_df"].to_string(index=False))
    print("\n[Feature Extractor] Junctions table:")
    print(result["junctions_df"].to_string(index=False))

    print("\n" + result["report"])

    print("\n" + "=" * 45)
    print("AI EXPLANATION (ChatGPT)")
    print("=" * 45)
    ai_explanation = chatgpt_integration.get_ai_explanation(result["report"])
    print(ai_explanation)

    return result


if __name__ == "__main__":
    inp_path = sys.argv[1] if len(sys.argv) > 1 else "sample_network.inp"
    main(inp_path)
