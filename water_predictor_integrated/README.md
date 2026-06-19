# Water Network Pre-Simulation Risk Predictor — Middleware

This is the "middleware" we discussed — everything from the Parser
through to the Report Generator (Prompt Builder). The ChatGPT API and
Dashboard layers also live in this project, sitting on top of the
core middleware logic.

## What It Does (In Simple Terms)

You build a network in WS Pro (pipes, junctions, demand) and export it
in EPANET format (a `.inp` file). This middleware reads that file and,
without running a simulation, identifies which pipes or junctions are
"risky" — for example, a pipe that's too small, or a junction likely
to fall below the minimum pressure under peak demand.

## What Each File Does

| File | Flow Diagram Block | Purpose |
|---|---|---|
| `parser.py` | **Parser** | Reads the `.inp` file (using the wntr library) |
| `feature_extractor.py` | **Extract Features** | Pulls numbers like diameter, length, elevation, and demand into tables |
| `rule_engine.py` | **Rule Engine** | Checks engineering if-then rules |
| `risk_analyzer.py` | **Risk Analysis** | Converts violations into a numeric score (0-100) and a Low/Medium/High label |
| `report_generator.py` | **Prompt Builder** | Builds a short, clean text report from all the results |
| `pipeline.py` | — | The shared "engine" that runs all the modules above in the correct order (used by both `main.py` and `dashboard.py`) |
| `chatgpt_integration.py` | **ChatGPT API + Suggestions** | Sends the report to ChatGPT to explain, prioritize, and summarize |
| `main.py` | — | Command-line version (prints results to the terminal) |
| `dashboard.py` | **Dashboard** | Streamlit web app that displays everything visually |
| `sample_network.inp` | — | A small demo network for testing (8 junctions, 8 pipes) |

## How to Run

Install all the required libraries once:

```bash
pip install wntr networkx pandas openai streamlit
```

**Command-line version:**
```bash
python3 main.py sample_network.inp
```

**Dashboard (web app) version:**
```bash
streamlit run dashboard.py
```
After running this command, a link will appear in the terminal
(`http://localhost:8501`) — open it in your browser. In the dashboard:
1. Upload your `.inp` file from the sidebar (or select the sample network)
2. Optionally paste in an OpenAI API key
3. Click "Analyze"

The dashboard shows: a summary of total junctions/pipes, a
color-coded risk table (🔴 High / 🟡 Medium / 🟢 Low), suggested
corrective actions, expandable raw feature tables, and ChatGPT's
explanation (if an API key was provided).

To enable the ChatGPT step, set your OpenAI API key (otherwise this
step is skipped automatically, and everything else still works):

```bash
export OPENAI_API_KEY="sk-...."   # get your key from https://platform.openai.com/api-keys
```

To run this with your own WS Pro file, upload it in the dashboard, or
use the command-line version:

```bash
python3 main.py /path/to/your_ws_pro_export.inp
```

(In WS Pro: Explorer panel → right-click the network → Export → EPANET
V2 — use the resulting `.inp` file here.)

## What ChatGPT Does (and Doesn't Do)

`chatgpt_integration.py` only sends our short text report (built by
`report_generator.py`) to ChatGPT — never the full pipe-by-pipe table.
ChatGPT's job is to:
1. Explain the findings in simple language
2. Prioritize the most important issues
3. Write a professional summary (suitable for sharing with a team lead)

ChatGPT is explicitly instructed (in the system prompt) not to invent
any new numbers or change any risk score — only to "translate" what
the middleware already calculated into human language. This
separation is what makes the project enterprise-grade.

If `OPENAI_API_KEY` is not set, this step is skipped gracefully (no
crash) — you can still view the raw report, which is already accurate.

## How We Estimate Risk Without Running a Simulation

This is an important question, since the entire point of the project
is to find issues BEFORE simulation. We do this in two ways:

1. **Velocity Estimate** — Using a simple formula (`V = Flow / Pipe
   Area`), without simulation, we estimate how fast water is moving
   through a pipe. Flow is estimated from the network's topology
   (the total demand "downstream" of that pipe).

2. **Pressure Estimate** — Using the Hazen-Williams formula (a
   standard hydraulics textbook formula — EPANET performs a similar
   calculation internally), we estimate how much "pressure loss"
   occurs due to friction in a pipe, then subtract that loss from the
   source pressure.

This isn't as accurate as running a full simulation (since loops,
multiple sources, etc. are simplified), but it is a genuine
physics-based estimate — calculated purely from design parameters,
without running the full hydraulic solver. That's why this is called
a "pre-simulation predictor."

## Thresholds (Numbers Used in the Rules)

These live at the top of `rule_engine.py` and can be easily adjusted:

- Max safe velocity: **2.0 m/s**
- Min safe velocity (stagnation risk): **0.3 m/s**
- Min pipe diameter: **100mm**
- Min required pressure head: **14m** (~20 psi)
- Flat slope threshold: **0.1%**

These are general industry rules of thumb. For a real project, these
numbers should be confirmed with Ritul or a senior engineer to ensure
they match WS Pro's actual design standards.

## What's in the Sample Network

A small demo network is included with one branch (pipes P7, P8)
deliberately made weak — a small diameter (80mm) carrying a high
demand (30 LPS). When you run `main.py`, the system flags exactly
this branch as HIGH risk — confirming that the predictor is working
correctly.

## 3 Real Bugs Found From an Actual WS Pro File (Fixed)

When testing against an actual WS Pro/Civil 3D export
(`WSPro_Export_1_1.inp`), three real problems were found — all have
been fixed:

1. **BOM character** — Civil 3D plugin exports start with an invisible
   character that confuses the parser, preventing the file from
   loading at all. Fix: `parser.py` now reads the file using
   "utf-8-sig" encoding, which strips this automatically.

2. **Duplicate Pipe IDs** — In that file, all 6 pipes shared the same
   ID, "1"! Previously, only the last pipe would survive, and the
   other 5 would be silently discarded (with no error!). Fix:
   `parser.py` now detects duplicate IDs and renames them to be
   unique (`1`, `1_dup2`, `1_dup3`, ...), printing a warning when this
   happens.

3. **Missing Source (Reservoir/Tank)** — If a file has no source
   defined, every junction was previously shown as a false
   "pressure violation" (MEDIUM risk) — which wasn't a real issue, but
   a side-effect of missing data. Fix: the pressure check is now
   automatically skipped in this case, and a clear "DATA QUALITY
   NOTES" section appears at the top of the report explaining what's
   missing (source, demand, or elevation data) — so results aren't
   misread.

There was also a dashboard bug where, after uploading a file, clicking
"Analyze" would still show results for the sample network. This
happened because the sidebar checkbox retained its previous state.
This has been fixed — an uploaded file now always takes priority, and
the checkbox only appears when no file has been uploaded.

## Next Step

The only remaining piece is Step 10 — an interactive chat box, letting
an engineer ask follow-up questions directly in the dashboard (e.g.,
"why is J7 risky?"). The `ask_followup_question()` function in
`chatgpt_integration.py` is already built for this step — only a
small chat input needs to be added to the dashboard.
