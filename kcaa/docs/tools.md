# Tool reference

All tools act on the **active project**, set by `--project`, `KCAA_PROJECT_DIR`, or the
`set_project` tool. Inspection tools parse KiCad files directly and never modify them.
Export tools write only into `<project>/kcaa_out/` and are disabled by `KCAA_READ_ONLY=1`.

When a tool fails for an expected reason (no project, unknown reference, missing
`kicad-cli`, read-only mode) the error text is returned to the model so it can recover.

## Project

| Tool | Description |
|---|---|
| `set_project(path)` | Select a project by `.kicad_pro` file or folder. |
| `get_project_info()` | Paths, `kicad-cli` location, `min_*`/`max_*` design rules and net classes from the `.kicad_pro`. |
| `list_project_files()` | KiCad-related files in the project folder (backups excluded). |

## Schematic (pure Python)

| Tool | Description |
|---|---|
| `list_components(include_power=False)` | Every placed symbol across the whole sheet hierarchy: reference, value, footprint, datasheet, lib_id, DNP, in-BOM, sheet, extra fields (MPN, …). Sorted naturally (C2 before C10). |
| `get_component(reference)` | One symbol, case-insensitive. |
| `list_net_labels()` | Local, global, hierarchical labels and power nets. |
| `generate_bom()` | BOM lines grouped by value + footprint; DNP and not-in-BOM parts excluded. |

## PCB (pure Python)

| Tool | Description |
|---|---|
| `get_board_summary()` | Copper layers, thickness, Edge.Cuts bounding box, counts of footprints / nets / segments / vias / zones, total track length and a histogram of track widths. |
| `list_footprints(layer="")` | Reference, value, footprint, layer and position. Supports KiCad 6/7 `fp_text` and KiCad 8+ `property` forms. |

## Checks and exports (kicad-cli)

`kicad-cli` can only open files saved by the same or an older KiCad: a KiCad 9 project needs
KiCad 9's `kicad-cli`. When a file fails to load, the result includes a `hint` saying so.
`run_erc`, `run_drc` and `export_bom_csv` need KiCad 8+ and refuse with a clear message on
KiCad 7 (use `generate_bom` instead of `export_bom_csv` there). `get_project_info` reports
the `kicad_cli_version` in use.

| Tool | kicad-cli command |
|---|---|
| `run_erc()` | `sch erc --format json --severity-all` → summary by severity and type, first 25 items |
| `run_drc(schematic_parity=True)` | `pcb drc --format json --severity-all [--schematic-parity]` |
| `export_gerbers(layers="")` | `pcb export gerbers` + `pcb export drill` into `kcaa_out/gerbers/` |
| `export_bom_csv()` | `sch export bom` |
| `export_netlist()` | `sch export netlist` |
| `export_schematic_pdf()` | `sch export pdf` |

## Calculators

| Tool | Formula / notes |
|---|---|
| `trace_width(current_a, temp_rise_c=10, copper_oz=1, external=True, length_mm=0, ambient_c=25)` | IPC-2221: `I = k·ΔT^0.44·A^0.725`, k = 0.048 external / 0.024 internal. With `length_mm`, adds resistance (temperature-corrected), voltage drop and I²R loss. |
| `trace_current(width_mm, …)` | Inverse of the above. |
| `voltage_divider(v_in, v_out, r_bottom_ohm=10k, series="E96")` | Picks the nearest standard R_top and reports the resulting error and divider current. E12 / E24 / E96. |
| `buck_converter(v_in, v_out, i_out, f_sw_hz, ripple_ratio=0.3, v_ripple_mv=10, efficiency=0.9)` | D = Vout/(Vin·η); L = (Vin−Vout)·D/(f·ΔI); Cout ≥ ΔI/(8·f·ΔV); max ESR = ΔV/ΔI; input-cap RMS current = Iout·√(D(1−D)). First-pass sizing — check the controller datasheet. |
| `led_resistor(v_supply, v_forward, i_led_ma)` | Nearest E24 resistor, actual current and dissipation. |

IPC-2221 is conservative for wide traces and ignores nearby copper and planes; use
IPC-2152 data for final current-carrying decisions.
