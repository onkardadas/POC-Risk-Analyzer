"""
InfoWorks WS Pro → Dashboard Bridge (Watcher Script)
======================================================
Run this in a separate terminal alongside your Streamlit dashboard:

    python infoworks_watcher.py

What it does:
  - Watches C:\\InfoWorks_Bridge\\network.inp for new/changed files
  - Writes a _iw_status.json file the dashboard reads
  - Prints analysis summary to the console

Install: pip install watchdog
"""

import os
import re
import sys
import time
import json
from datetime import datetime

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError:
    print("ERROR: watchdog not installed. Run: pip install watchdog")
    sys.exit(1)

# ─────────────────────────────────────────────
WATCH_FOLDER = r"C:\InfoWorks_Bridge"
WATCH_FILE   = "network.inp"
STATUS_FILE  = os.path.join(os.path.dirname(__file__), "_iw_status.json")
# ─────────────────────────────────────────────


# ══════════════════════════════════════════════
#  QUICK INP ANALYZER (no wntr needed here)
# ══════════════════════════════════════════════
def quick_analyze(filepath):
    """Fast structural check of .inp file — no heavy dependencies."""
    errors = []; warnings = []; risks = []
    sections = {}
    current_section = None

    try:
        with open(filepath, "r", encoding="utf-8-sig", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith(";"):
                    continue
                if line.startswith("["):
                    current_section = line.strip("[]").upper()
                    sections[current_section] = []
                elif current_section:
                    sections[current_section].append(line)
    except Exception as e:
        return {"errors": [f"Cannot read file: {e}"], "warnings": [], "risks": [],
                "summary": {}, "severity": "CRITICAL"}

    junctions  = {}; reservoirs = {}; tanks = {}
    pipes      = {}; pumps = {}; valves = {}

    for line in sections.get("JUNCTIONS", []):
        parts = line.split()
        if len(parts) >= 2:
            try: junctions[parts[0]] = {"elev": float(parts[1]), "demand": float(parts[2]) if len(parts)>2 else 0}
            except ValueError: errors.append(f"❌ Junction '{parts[0]}': bad numeric value")

    for line in sections.get("RESERVOIRS", []):
        parts = line.split()
        if len(parts) >= 2:
            try: reservoirs[parts[0]] = {"head": float(parts[1])}
            except ValueError: errors.append(f"❌ Reservoir '{parts[0]}': bad head value")

    for line in sections.get("TANKS", []):
        parts = line.split()
        if len(parts) >= 6:
            try:
                tanks[parts[0]] = {"elev": float(parts[1]), "initlvl": float(parts[2]),
                                   "minlvl": float(parts[3]), "maxlvl": float(parts[4]), "diam": float(parts[5])}
            except ValueError: errors.append(f"❌ Tank '{parts[0]}': bad numeric values")

    for line in sections.get("PIPES", []):
        parts = line.split()
        if len(parts) >= 6:
            try:
                pipes[parts[0]] = {"node1": parts[1], "node2": parts[2],
                                   "length": float(parts[3]), "diam": float(parts[4]),
                                   "rough": float(parts[5]),
                                   "status": parts[7] if len(parts)>7 else "Open"}
            except ValueError: errors.append(f"❌ Pipe '{parts[0]}': bad numeric values")

    for line in sections.get("PUMPS", []):
        parts = line.split()
        if len(parts) >= 3: pumps[parts[0]] = {"node1": parts[1], "node2": parts[2]}

    for line in sections.get("VALVES", []):
        parts = line.split()
        if len(parts) >= 5: valves[parts[0]] = {"node1": parts[1], "node2": parts[2]}

    all_nodes = set(junctions) | set(reservoirs) | set(tanks)

    # Checks
    if not reservoirs and not tanks:
        errors.append("❌ CRITICAL: No water source (Reservoir or Tank) found!")

    for pid, p in pipes.items():
        if p["node1"] not in all_nodes: errors.append(f"❌ Pipe '{pid}': start node '{p['node1']}' undefined")
        if p["node2"] not in all_nodes: errors.append(f"❌ Pipe '{pid}': end node '{p['node2']}' undefined")
        if p["length"] <= 0: errors.append(f"❌ Pipe '{pid}': length ≤ 0")
        if p["diam"]   <= 0: errors.append(f"❌ Pipe '{pid}': diameter ≤ 0")
        if p["rough"]  == 0: warnings.append(f"⚠️ Pipe '{pid}': roughness = 0")
        if p["status"].upper() in ("CLOSED","CV"): warnings.append(f"⚠️ Pipe '{pid}': status is CLOSED")

    connected = set()
    for p in pipes.values(): connected.add(p["node1"]); connected.add(p["node2"])
    for p in pumps.values(): connected.add(p["node1"]); connected.add(p["node2"])
    for v in valves.values(): connected.add(v["node1"]); connected.add(v["node2"])

    isolated = [n for n in junctions if n not in connected]
    if isolated: errors.append(f"❌ {len(isolated)} isolated junction(s): {', '.join(isolated[:3])}...")

    for tid, t in tanks.items():
        if t["minlvl"] >= t["maxlvl"]: errors.append(f"❌ Tank '{tid}': min level ≥ max level")
        if t["diam"] <= 0: errors.append(f"❌ Tank '{tid}': diameter ≤ 0")

    small = [(pid, p["diam"]) for pid, p in pipes.items() if 0 < p["diam"] < 50]
    if small: risks.append(f"🔴 {len(small)} pipe(s) with very small diameter (<50mm)")

    if not pumps and junctions:
        elevs = [j["elev"] for j in junctions.values()]
        if elevs and (max(elevs) - min(elevs)) > 20:
            risks.append(f"🔴 No pumps, but elevation range is {max(elevs)-min(elevs):.1f}m")

    if (len(reservoirs) + len(tanks)) == 1:
        risks.append("🟡 Only 1 water source — single point of failure")

    if not valves:
        risks.append("🟡 No valves defined — no pressure control")

    severity = "CRITICAL" if errors else ("AT RISK" if risks else ("WARNING" if warnings else "HEALTHY"))

    return {
        "severity":  severity,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "file":      filepath,
        "summary":   {"junctions": len(junctions), "reservoirs": len(reservoirs),
                      "tanks": len(tanks), "pipes": len(pipes),
                      "pumps": len(pumps), "valves": len(valves)},
        "errors":    errors,
        "warnings":  warnings,
        "risks":     risks,
    }


def write_status(report):
    try:
        with open(STATUS_FILE, "w") as f:
            json.dump(report, f, indent=2)
    except Exception as e:
        print(f"  ⚠️ Could not write status file: {e}")


def print_report(report):
    sev_icon = {"CRITICAL": "🔴", "AT RISK": "🟠", "WARNING": "🟡", "HEALTHY": "🟢"}.get(report["severity"], "⚪")
    print(f"\n{'═'*55}")
    print(f"  {sev_icon} {report['severity']}  |  {report['timestamp']}")
    s = report["summary"]
    print(f"  Junctions:{s['junctions']}  Pipes:{s['pipes']}  Pumps:{s['pumps']}  Valves:{s['valves']}")
    for e in report["errors"][:5]:   print(f"  {e}")
    for w in report["warnings"][:3]: print(f"  {w}")
    for r in report["risks"][:3]:    print(f"  {r}")
    if not report["errors"] and not report["risks"] and not report["warnings"]:
        print("  ✅ Network looks healthy!")
    print(f"{'═'*55}\n")


# ══════════════════════════════════════════════
#  WATCHER
# ══════════════════════════════════════════════
class INPHandler(FileSystemEventHandler):
    def __init__(self): self.last_processed = 0

    def on_created(self, event):  self._handle(event)
    def on_modified(self, event): self._handle(event)

    def _handle(self, event):
        if event.is_directory: return
        if os.path.basename(event.src_path).lower() != WATCH_FILE.lower(): return
        now = time.time()
        if now - self.last_processed < 2: return
        self.last_processed = now

        print(f"\n🔔 Detected: {event.src_path}")
        time.sleep(0.5)  # wait for InfoWorks to finish writing

        report = quick_analyze(event.src_path)
        print_report(report)
        write_status(report)
        print("  📡 Status file updated — dashboard will auto-refresh.")


if __name__ == "__main__":
    print("═"*55)
    print("  InfoWorks WS Pro → Dashboard Bridge")
    print(f"  Watching : {WATCH_FOLDER}\\{WATCH_FILE}")
    print(f"  Status   : {STATUS_FILE}")
    print("  Press Ctrl+C to stop")
    print("═"*55)

    # Analyze on startup if file exists
    target = os.path.join(WATCH_FOLDER, WATCH_FILE)
    if os.path.exists(target):
        print(f"\n📁 Found existing file — analyzing on startup...")
        report = quick_analyze(target)
        print_report(report)
        write_status(report)

    if not os.path.exists(WATCH_FOLDER):
        print(f"\n⚠️  Watch folder doesn't exist yet: {WATCH_FOLDER}")
        print("    Create it, then export from InfoWorks to that path.\n")

    handler  = INPHandler()
    observer = Observer()
    try:
        observer.schedule(handler, path=WATCH_FOLDER, recursive=False)
        observer.start()
        while True:
            time.sleep(1)
    except FileNotFoundError:
        print(f"\n❌ Folder not found: {WATCH_FOLDER}")
        print("   Create the folder first, then re-run this script.")
    except KeyboardInterrupt:
        observer.stop()
        print("\n👋 Watcher stopped.")
    observer.join()
