"""MCP prompt templates for common review workflows."""

from __future__ import annotations


def design_review(focus: str = "general") -> str:
    """Full schematic + PCB review of the active project."""
    return (
        f"Review the active KiCad project with a focus on: {focus}.\n"
        "1. Call get_project_info and get_board_summary to understand the design.\n"
        "2. Call run_erc and run_drc; group findings by root cause, not by count.\n"
        "3. Use list_components / generate_bom to check for missing footprints, "
        "duplicate or unannotated references, and parts without values.\n"
        "4. Report: critical issues (will break the board), warnings, and suggestions. "
        "Cite references (e.g. U3, R12) and nets for every finding."
    )


def power_stage_review(converter_ref: str, v_in: float, v_out: float, i_out: float,
                       f_sw_khz: float) -> str:
    """Review a switching regulator stage: component sizing and layout loops."""
    return (
        f"Review the switching converter around {converter_ref} "
        f"({v_in} V -> {v_out} V, {i_out} A, {f_sw_khz} kHz).\n"
        f"1. Call buck_converter(v_in={v_in}, v_out={v_out}, i_out={i_out}, "
        f"f_sw_hz={f_sw_khz * 1000}) for target L / Cout / ripple values.\n"
        f"2. Call get_component('{converter_ref}') and list_components; identify the inductor, "
        "input/output capacitors and feedback divider, and compare values against the targets "
        "(check inductor saturation current vs. peak current, cap voltage derating).\n"
        "3. Verify the feedback divider with voltage_divider.\n"
        "4. From list_footprints, check that the hot loop (Cin - high-side - low-side) is tight, "
        "the switch node is small, and the feedback trace is away from SW.\n"
        "5. Use trace_width for the high-current paths and compare with track widths in "
        "get_board_summary."
    )


def fab_release_checklist() -> str:
    """Pre-fabrication checklist ending in Gerber export."""
    return (
        "Prepare the active project for fabrication: run_erc, run_drc (with schematic parity), "
        "stop and report if any error-severity violations remain. Otherwise export_gerbers, "
        "export_bom_csv and export_schematic_pdf, then list the generated files."
    )


def register(mcp) -> None:
    for fn in (design_review, power_stage_review, fab_release_checklist):
        mcp.prompt()(fn)
