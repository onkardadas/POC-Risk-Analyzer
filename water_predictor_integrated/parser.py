"""
PARSER MODULE
=============
This module reads an EPANET .inp file (exported from WS Pro via
"Export > EPANET V2") and converts it into a Python object
(a wntr WaterNetworkModel).

In simple terms: this is the "open the file and read its contents"
step. Once this is done, the raw file is no longer needed directly —
all the data is available in a clean Python object.

REAL-WORLD FIXES (important):
Testing against an actual WS Pro / Civil 3D plugin export revealed
two common problems:

1. BOM character: The file often starts with an invisible "Byte Order
   Mark" character (common with Windows-based export tools). This
   confuses the EPANET parser and causes the file to fail to load.
   Fix: the file is read using "utf-8-sig" encoding, which
   automatically strips the BOM.

2. Duplicate link IDs: Sometimes every pipe in an export shares the
   same ID (e.g., all pipes named "1"). EPANET requires every pipe ID
   to be unique — if it isn't, the parser keeps only the last pipe
   with that ID and silently discards the rest (data loss with no
   error!). Fix: duplicate IDs are automatically renamed to be unique
   before parsing (e.g. the first "1" stays "1", the next duplicate
   becomes "1_dup2", etc.) — since a pipe ID is just a label and has
   no effect on network topology (which is defined by Node1/Node2),
   this renaming is completely safe.
"""

import re
import tempfile
import wntr

# These sections contain "link" type elements whose IDs are just
# labels (topology is defined by Node1/Node2) — so renaming them is safe.
LINK_SECTIONS = {"PIPES", "PUMPS", "VALVES"}


def _clean_inp_file(inp_file_path: str) -> tuple[str, dict]:
    """
    Reads the .inp file and:
      1. Strips the BOM
      2. Renames duplicate pipe/pump/valve IDs to make them unique
    then writes a new temporary file that gets passed to wntr.

    Returns
    -------
    (cleaned_file_path, fix_summary) — fix_summary describes what was fixed
    """
    with open(inp_file_path, "r", encoding="utf-8-sig", errors="replace") as f:
        lines = f.readlines()

    fix_summary = {"duplicates_fixed": []}
    current_section = None
    seen_ids_in_section = {}
    cleaned_lines = []

    section_pattern = re.compile(r"^\s*\[(\w+)\]")

    for line in lines:
        section_match = section_pattern.match(line)
        if section_match:
            current_section = section_match.group(1).upper()
            cleaned_lines.append(line)
            continue

        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            cleaned_lines.append(line)
            continue

        if current_section in LINK_SECTIONS:
            tokens = line.split()
            element_id = tokens[0]
            seen_ids_in_section.setdefault(current_section, {})
            counts = seen_ids_in_section[current_section]

            if element_id in counts:
                counts[element_id] += 1
                new_id = f"{element_id}_dup{counts[element_id]}"
                fix_summary["duplicates_fixed"].append(
                    (current_section, element_id, new_id)
                )
                tokens[0] = new_id
                line = " ".join(tokens) + "\n"
            else:
                counts[element_id] = 1

        cleaned_lines.append(line)

    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".inp", delete=False, encoding="utf-8"
    )
    tmp.writelines(cleaned_lines)
    tmp.close()

    return tmp.name, fix_summary


def load_network(inp_file_path: str):
    """
    Loads the .inp file and returns a WaterNetworkModel object.
    The file is first "cleaned" (BOM stripped, duplicate IDs fixed),
    then loaded via wntr.

    Parameters
    ----------
    inp_file_path : str
        Path to the EPANET .inp file (exported from WS Pro)

    Returns
    -------
    wn : wntr.network.WaterNetworkModel
        The full network model (pipes, junctions, reservoirs, demands)
    """
    try:
        cleaned_path, fix_summary = _clean_inp_file(inp_file_path)
    except Exception as e:
        raise RuntimeError(
            f"[Parser] Failed to read the file: {inp_file_path}\n"
            f"Reason: {e}"
        )

    try:
        wn = wntr.network.WaterNetworkModel(cleaned_path)
    except Exception as e:
        raise RuntimeError(
            f"[Parser] Failed to load the file: {inp_file_path}\n"
            f"Reason: {e}\n"
            f"Verify this is a valid EPANET .inp file (exported from WS "
            f"Pro via 'Export > EPANET V2')."
        )

    if fix_summary["duplicates_fixed"]:
        n = len(fix_summary["duplicates_fixed"])
        print(f"[Parser] WARNING: Found {n} duplicate ID(s) in the file "
              f"(e.g., multiple pipes sharing the same ID) — automatically "
              f"renamed to prevent data loss:")
        for section, old_id, new_id in fix_summary["duplicates_fixed"]:
            print(f"[Parser]   {section}: '{old_id}' -> '{new_id}'")
        print(f"[Parser]   Suggestion: check the WS Pro/Civil 3D plugin "
              f"export settings to ensure future exports use unique IDs.")

    print(f"[Parser] Network loaded successfully: {inp_file_path}")
    print(f"[Parser]   Junctions  : {len(wn.junction_name_list)}")
    print(f"[Parser]   Pipes      : {len(wn.pipe_name_list)}")
    print(f"[Parser]   Reservoirs : {len(wn.reservoir_name_list)}")
    print(f"[Parser]   Tanks      : {len(wn.tank_name_list)}")

    return wn
