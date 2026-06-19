"""
DASHBOARD MODULE - Integrated Version
========================================
Water Network Risk Predictor with:
  1. Manual .inp file upload (original feature kept)
  2. InfoWorks WS Pro live bridge — auto-detects when InfoWorks exports
     to C:\\InfoWorks_Bridge\\network.inp and analyzes instantly

How to run:
    streamlit run dashboard.py

For InfoWorks auto-sync, also run (in a separate terminal):
    python infoworks_watcher.py
"""

import os
import time
import json
import threading
import streamlit as st
import pandas as pd

import pipeline
import chatgpt_integration

# ──────────────────────────────────────────────────────────────
#  CONFIG
# ──────────────────────────────────────────────────────────────
INFOWORKS_BRIDGE_FILE = r"C:\InfoWorks_Bridge\network.inp"
STATUS_FILE           = "_iw_status.json"   # watcher writes latest status here

# ──────────────────────────────────────────────────────────────
#  PAGE CONFIG
# ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Water Network Risk Predictor",
    page_icon="💧",
    layout="wide",
)

# ──────────────────────────────────────────────────────────────
#  CUSTOM CSS
# ──────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .iw-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 12px;
        font-size: 0.78em;
        font-weight: 600;
        margin-left: 8px;
    }
    .iw-live  { background: #1a3a1a; color: #4ade80; border: 1px solid #4ade80; }
    .iw-idle  { background: #2a2a1a; color: #facc15; border: 1px solid #facc15; }
    .iw-off   { background: #2a1a1a; color: #f87171; border: 1px solid #f87171; }
    .source-banner {
        padding: 10px 16px;
        border-radius: 8px;
        margin-bottom: 16px;
        font-weight: 500;
    }
    .banner-upload   { background:#1a2a3a; border-left: 4px solid #3b82f6; color:#93c5fd; }
    .banner-infoworks{ background:#1a3a2a; border-left: 4px solid #4ade80; color:#86efac; }
    .banner-sample   { background:#2a2a1a; border-left: 4px solid #facc15; color:#fde68a; }
</style>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────────────────────────────
RISK_COLORS = {"HIGH": "#ff4d4d", "MEDIUM": "#ffb84d", "LOW": "#4caf50"}
RISK_EMOJI  = {"HIGH": "🔴",      "MEDIUM": "🟡",       "LOW": "🟢"}


def style_risk_column(df: pd.DataFrame):
    def colorize(val):
        return f"background-color: {RISK_COLORS.get(val, '')}; color: black;"
    styler = df.style
    if hasattr(styler, "map"):
        return styler.map(colorize, subset=["Risk Level"])
    return styler.applymap(colorize, subset=["Risk Level"])


def get_iw_status():
    """Read status file written by infoworks_watcher.py."""
    try:
        if os.path.exists(STATUS_FILE):
            with open(STATUS_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return None


def iw_bridge_file_mtime():
    """Return last-modified time of the InfoWorks bridge file, or None."""
    try:
        if os.path.exists(INFOWORKS_BRIDGE_FILE):
            return os.path.getmtime(INFOWORKS_BRIDGE_FILE)
    except Exception:
        pass
    return None


def run_pipeline_cached(inp_path: str, source_label: str):
    """Run pipeline and store result in session state."""
    with st.spinner("🔍 Parsing network and running rule engine..."):
        try:
            result = pipeline.run_pipeline(inp_path)
            result["_source"] = source_label
            result["_timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S")
            st.session_state["result"] = result
        except Exception as e:
            st.error(f"❌ Failed to analyze network: {e}")
            st.stop()


# ──────────────────────────────────────────────────────────────
#  TITLE
# ──────────────────────────────────────────────────────────────
iw_mtime = iw_bridge_file_mtime()
iw_status = get_iw_status()

title_col, badge_col = st.columns([5, 1])
with title_col:
    st.title("💧 Pre-Simulation Failure Predictor")
    st.caption(
        "Analyze water networks exported from InfoWorks WS Pro — "
        "check for pressure, capacity, and design issues BEFORE running a simulation."
    )
with badge_col:
    if iw_mtime:
        age_mins = (time.time() - iw_mtime) / 60
        if age_mins < 2:
            st.markdown('<span class="iw-badge iw-live">🟢 IW LIVE</span>', unsafe_allow_html=True)
        else:
            st.markdown('<span class="iw-badge iw-idle">🟡 IW IDLE</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="iw-badge iw-off">🔴 IW OFF</span>', unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────
#  SIDEBAR
# ──────────────────────────────────────────────────────────────
st.sidebar.header("Network Input")

# ── Tab-style selector ──
input_mode = st.sidebar.radio(
    "Choose input method:",
    ["📂 Upload .inp file", "🔗 InfoWorks WS Pro (Auto)", "🧪 Sample demo network"],
    index=0,
)

uploaded_file = None
analyze_clicked = False

# ── Mode 1: Manual upload (original feature kept) ──
if input_mode == "📂 Upload .inp file":
    uploaded_file = st.sidebar.file_uploader(
        "Upload a .inp file exported from WS Pro", type=["inp"]
    )
    if uploaded_file:
        st.sidebar.success(f"✅ Ready: {uploaded_file.name}")
    analyze_clicked = st.sidebar.button("🔍 Analyze", type="primary", use_container_width=True)

# ── Mode 2: InfoWorks Auto Bridge ──
elif input_mode == "🔗 InfoWorks WS Pro (Auto)":
    st.sidebar.markdown("**Bridge folder:**")
    st.sidebar.code(r"C:\InfoWorks_Bridge\network.inp")

    if iw_mtime:
        age_mins = (time.time() - iw_mtime) / 60
        if age_mins < 1:
            st.sidebar.success("🟢 File updated just now — ready to analyze!")
        elif age_mins < 60:
            st.sidebar.info(f"🟡 Last export: {age_mins:.0f} min ago")
        else:
            st.sidebar.warning(f"⏰ Last export: {age_mins/60:.1f} hours ago")

        analyze_clicked = st.sidebar.button(
            "🔍 Analyze InfoWorks Export", type="primary", use_container_width=True
        )

        # Auto-analyze: if the file changed since last run, re-run automatically
        last_mtime = st.session_state.get("_last_iw_mtime")
        if last_mtime and iw_mtime != last_mtime:
            st.sidebar.info("♻️ File changed — auto-analyzing...")
            st.session_state["_last_iw_mtime"] = iw_mtime
            run_pipeline_cached(INFOWORKS_BRIDGE_FILE, "InfoWorks WS Pro (Auto)")
            st.rerun()
    else:
        st.sidebar.error("❌ Bridge file not found")
        st.sidebar.markdown("""
**To connect InfoWorks:**
1. In InfoWorks: `Network → Export → Open Data Export Centre`
2. Set export path to:
   `C:\\InfoWorks_Bridge\\network.inp`
3. Click **Produce File**

Also run the watcher script:
```
python infoworks_watcher.py
```
        """)

# ── Mode 3: Sample ──
elif input_mode == "🧪 Sample demo network":
    st.sidebar.info("Using built-in sample network for testing.")
    analyze_clicked = st.sidebar.button("🔍 Analyze Sample", type="primary", use_container_width=True)

# ── OpenAI key ──
st.sidebar.divider()
st.sidebar.header("AI Explanation (Optional)")
api_key_input = st.sidebar.text_input(
    "OpenAI API Key", type="password",
    help="Works without a key — AI explanation step is just skipped.",
)

# ── Auto-refresh toggle ──
st.sidebar.divider()
auto_refresh = st.sidebar.checkbox(
    "🔄 Auto-refresh every 15s (for InfoWorks live sync)",
    value=False,
)
if auto_refresh:
    time.sleep(15)
    st.rerun()

# ──────────────────────────────────────────────────────────────
#  RUN PIPELINE ON CLICK
# ──────────────────────────────────────────────────────────────
if analyze_clicked:
    if input_mode == "📂 Upload .inp file":
        if uploaded_file is None:
            st.warning("⚠️ Please upload a .inp file first.")
            st.stop()
        inp_path = "_uploaded_network.inp"
        with open(inp_path, "wb") as f:
            f.write(uploaded_file.getvalue())
        source_label = f"Uploaded: {uploaded_file.name}"

    elif input_mode == "🔗 InfoWorks WS Pro (Auto)":
        if not os.path.exists(INFOWORKS_BRIDGE_FILE):
            st.error(f"❌ Bridge file not found: `{INFOWORKS_BRIDGE_FILE}`")
            st.stop()
        inp_path = INFOWORKS_BRIDGE_FILE
        source_label = "InfoWorks WS Pro (Auto)"
        st.session_state["_last_iw_mtime"] = iw_mtime

    else:  # sample
        inp_path = "sample_network.inp"
        source_label = "Sample demo network"

    st.session_state["api_key"] = api_key_input
    run_pipeline_cached(inp_path, source_label)

# ──────────────────────────────────────────────────────────────
#  DISPLAY RESULTS
# ──────────────────────────────────────────────────────────────
if "result" in st.session_state:
    result     = st.session_state["result"]
    wn         = result["wn"]
    pipe_res   = result["pipe_results"]
    junc_res   = result["junction_results"]
    source     = result.get("_source", "")
    timestamp  = result.get("_timestamp", "")

    # Source banner
    if "InfoWorks" in source:
        banner_cls = "banner-infoworks"
        banner_icon = "🔗"
    elif "Uploaded" in source:
        banner_cls = "banner-upload"
        banner_icon = "📂"
    else:
        banner_cls = "banner-sample"
        banner_icon = "🧪"

    st.markdown(
        f'<div class="source-banner {banner_cls}">'
        f'{banner_icon} <strong>Source:</strong> {source} &nbsp;|&nbsp; '
        f'<strong>Analyzed:</strong> {timestamp}'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Summary metrics ──
    all_res      = pipe_res + junc_res
    high_count   = sum(1 for r in all_res if r["risk_level"] == "HIGH")
    medium_count = sum(1 for r in all_res if r["risk_level"] == "MEDIUM")
    low_count    = sum(1 for r in all_res if r["risk_level"] == "LOW")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Junctions", len(wn.junction_name_list))
    c2.metric("Pipes",     len(wn.pipe_name_list))
    c3.metric("🔴 High Risk",   high_count)
    c4.metric("🟡 Medium Risk", medium_count)
    c5.metric("🟢 Low Risk",    low_count)

    # ── Data quality notes ──
    if result.get("data_notes"):
        for note in result["data_notes"]:
            st.warning(f"⚠️ {note}")

    st.divider()

    # ── Risk overview table ──
    st.subheader("Risk Overview")
    rows = []
    for r in pipe_res:
        rows.append({
            "ID": r["id"], "Type": "Pipe",
            "Risk Level": r["risk_level"], "Risk Score": r["risk_score"],
            "Key Detail": f"{r['diameter_mm']:.0f}mm dia, {r['estimated_velocity_ms']} m/s",
            "Issues": "; ".join(f["message"] for f in r["flags"]) if r["flags"] else "No issues",
        })
    for r in junc_res:
        if r["estimated_pressure_head_m"] is None:
            detail = "Pressure check unavailable (no source)"
        else:
            detail = f"{r['estimated_pressure_head_m']}m est. pressure head"
        rows.append({
            "ID": r["id"], "Type": "Junction",
            "Risk Level": r["risk_level"], "Risk Score": r["risk_score"],
            "Key Detail": detail,
            "Issues": "; ".join(f["message"] for f in r["flags"]) if r["flags"] else "No issues",
        })

    overview_df = pd.DataFrame(rows)
    risk_order  = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    overview_df["_sort"] = overview_df["Risk Level"].map(risk_order)
    overview_df = overview_df.sort_values("_sort").drop(columns="_sort")

    st.dataframe(style_risk_column(overview_df), use_container_width=True, hide_index=True)

    st.divider()

    # ── Corrective actions ──
    st.subheader("🛠️ Suggested Corrective Actions")
    suggestions = []
    for r in pipe_res:
        if r["risk_level"] == "HIGH" and r.get("diameter_mm"):
            cur_dia  = r["diameter_mm"]
            sug_dia  = (int(cur_dia // 50) + 1) * 50
            suggestions.append(
                f"**{r['id']}**: increase diameter from {cur_dia:.0f}mm → "
                f"**{sug_dia}mm** (velocity {r['estimated_velocity_ms']} m/s)"
            )
    if suggestions:
        for s in suggestions:
            st.warning(s)
    else:
        st.success("✅ No major corrective actions needed — the design looks fine.")

    st.divider()

    # ── Raw feature tables ──
    with st.expander("📋 Pipes Feature Table (raw data)"):
        st.dataframe(result["pipes_df"], use_container_width=True, hide_index=True)

    with st.expander("📋 Junctions Feature Table (raw data)"):
        st.dataframe(result["junctions_df"], use_container_width=True, hide_index=True)

    with st.expander("📄 Raw Engineering Report (sent to AI)"):
        st.text(result["report"])

    st.divider()

    # ── AI Explanation ──
    st.subheader("🤖 AI Explanation (ChatGPT)")
    api_key = st.session_state.get("api_key")
    if not api_key:
        st.info(
            "Enter your OpenAI API key in the sidebar, then click Analyze again "
            "— ChatGPT will explain the findings in plain language."
        )
    else:
        with st.spinner("Asking ChatGPT to explain the findings..."):
            ai_text = chatgpt_integration.get_ai_explanation(
                result["report"], api_key=api_key
            )
        st.markdown(ai_text)

else:
    # ── Welcome screen ──
    st.info("⬅️ Choose an input method in the sidebar and click **Analyze** to get started.")

    st.markdown("---")
    col_a, col_b, col_c = st.columns(3)

    with col_a:
        st.markdown("### 📂 Manual Upload")
        st.markdown(
            "Upload any `.inp` file directly from your computer. "
            "Great for quick checks and one-off analysis."
        )

    with col_b:
        st.markdown("### 🔗 InfoWorks Live Bridge")
        st.markdown(
            "Export from InfoWorks WS Pro to `C:\\InfoWorks_Bridge\\network.inp` "
            "and this dashboard auto-detects and analyzes it instantly."
        )

    with col_c:
        st.markdown("### 🧪 Sample Network")
        st.markdown(
            "Try the built-in demo network to explore what the dashboard "
            "looks like with a real analyzed result."
        )
