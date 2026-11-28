"""Engineering calculators useful during layout review (no project needed)."""

from __future__ import annotations

import math

MIL_PER_MM = 39.3701
OZ_TO_MIL = 1.378  # 1 oz/ft^2 copper ~= 1.378 mil (35 um)

E_SERIES = {
    "E12": [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2],
    "E24": [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
            3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1],
    "E96": [1.00, 1.02, 1.05, 1.07, 1.10, 1.13, 1.15, 1.18, 1.21, 1.24, 1.27, 1.30,
            1.33, 1.37, 1.40, 1.43, 1.47, 1.50, 1.54, 1.58, 1.62, 1.65, 1.69, 1.74,
            1.78, 1.82, 1.87, 1.91, 1.96, 2.00, 2.05, 2.10, 2.15, 2.21, 2.26, 2.32,
            2.37, 2.43, 2.49, 2.55, 2.61, 2.67, 2.74, 2.80, 2.87, 2.94, 3.01, 3.09,
            3.16, 3.24, 3.32, 3.40, 3.48, 3.57, 3.65, 3.74, 3.83, 3.92, 4.02, 4.12,
            4.22, 4.32, 4.42, 4.53, 4.64, 4.75, 4.87, 4.99, 5.11, 5.23, 5.36, 5.49,
            5.62, 5.76, 5.90, 6.04, 6.19, 6.34, 6.49, 6.65, 6.81, 6.98, 7.15, 7.32,
            7.50, 7.68, 7.87, 8.06, 8.25, 8.45, 8.66, 8.87, 9.09, 9.31, 9.53, 9.76],
}


def trace_width(current_a: float, temp_rise_c: float = 10.0, copper_oz: float = 1.0,
                external: bool = True, length_mm: float = 0.0, ambient_c: float = 25.0) -> dict:
    """IPC-2221 minimum trace width for a given current and allowed temperature rise.

    I = k * dT^0.44 * A^0.725, A in mil^2; k = 0.048 external, 0.024 internal.
    If length_mm > 0, also estimates resistance, voltage drop and I^2R loss.
    """
    if current_a <= 0 or temp_rise_c <= 0 or copper_oz <= 0:
        raise ValueError("current, temperature rise and copper weight must be positive")
    k = 0.048 if external else 0.024
    area_mil2 = (current_a / (k * temp_rise_c ** 0.44)) ** (1 / 0.725)
    thickness_mil = copper_oz * OZ_TO_MIL
    width_mil = area_mil2 / thickness_mil
    result = {
        "standard": "IPC-2221",
        "layer": "external" if external else "internal",
        "width_mil": round(width_mil, 2),
        "width_mm": round(width_mil / MIL_PER_MM, 4),
        "cross_section_mil2": round(area_mil2, 2),
    }
    if length_mm > 0:
        rho = 1.72e-8  # ohm*m at 20 C
        alpha = 0.00393
        t_c = ambient_c + temp_rise_c
        area_m2 = (width_mil / MIL_PER_MM / 1000) * (thickness_mil / MIL_PER_MM / 1000)
        r = rho * (1 + alpha * (t_c - 20)) * (length_mm / 1000) / area_m2
        result.update({"resistance_mohm": round(r * 1000, 3),
                       "voltage_drop_mv": round(current_a * r * 1000, 2),
                       "power_loss_mw": round(current_a ** 2 * r * 1000, 2)})
    return result


def trace_current(width_mm: float, temp_rise_c: float = 10.0, copper_oz: float = 1.0,
                  external: bool = True) -> dict:
    """IPC-2221 maximum current for an existing trace width."""
    if width_mm <= 0:
        raise ValueError("width must be positive")
    k = 0.048 if external else 0.024
    area = width_mm * MIL_PER_MM * copper_oz * OZ_TO_MIL
    return {"max_current_a": round(k * temp_rise_c ** 0.44 * area ** 0.725, 3),
            "cross_section_mil2": round(area, 2)}


def nearest_e_series(value: float, series: str = "E24") -> float:
    if value <= 0:
        raise ValueError("value must be positive")
    if series not in E_SERIES:
        raise ValueError(f"series must be one of {sorted(E_SERIES)}")
    decade = 10 ** math.floor(math.log10(value))
    candidates = [round(m * decade, 9) for m in E_SERIES[series]] + [10 * decade]
    return min(candidates, key=lambda c: abs(c - value))


def voltage_divider(v_in: float, v_out: float, r_bottom_ohm: float = 10_000.0,
                    series: str = "E96") -> dict:
    """Pick R_top for a divider (e.g. regulator feedback: v_in = Vout, v_out = Vref) and report
    the output error with standard parts. series: E12, E24 or E96 (1% - default)."""
    if not 0 < v_out < v_in:
        raise ValueError("require 0 < v_out < v_in")
    r_top = r_bottom_ohm * (v_in / v_out - 1)
    r_top_std = nearest_e_series(r_top, series)
    actual = v_in * r_bottom_ohm / (r_top_std + r_bottom_ohm)
    return {"r_top_ideal_ohm": round(r_top, 2), "r_top_standard_ohm": r_top_std,
            "r_bottom_ohm": r_bottom_ohm, "v_out_actual": round(actual, 4),
            "error_pct": round((actual - v_out) / v_out * 100, 3),
            "divider_current_ua": round(v_in / (r_top_std + r_bottom_ohm) * 1e6, 2)}


def buck_converter(v_in: float, v_out: float, i_out: float, f_sw_hz: float,
                   ripple_ratio: float = 0.3, v_ripple_mv: float = 10.0,
                   efficiency: float = 0.9) -> dict:
    """First-pass buck sizing: duty cycle, inductance, peak current, output capacitance.

    L = (Vin - Vout) * D / (f * dI),  dI = ripple_ratio * Iout,
    Cout >= dI / (8 * f * dV)  (capacitive ripple only; ESR adds dI * ESR).
    """
    if not 0 < v_out < v_in:
        raise ValueError("buck requires 0 < v_out < v_in")
    if i_out <= 0 or f_sw_hz <= 0 or not 0 < ripple_ratio <= 1 or not 0 < efficiency <= 1:
        raise ValueError("invalid i_out / f_sw / ripple_ratio / efficiency")
    duty = v_out / (v_in * efficiency)
    d_i = ripple_ratio * i_out
    inductance = (v_in - v_out) * duty / (f_sw_hz * d_i)
    c_out = d_i / (8 * f_sw_hz * v_ripple_mv / 1000)
    i_in_rms_cap = i_out * math.sqrt(duty * (1 - duty))
    return {
        "duty_cycle": round(duty, 4),
        "inductor_ripple_a": round(d_i, 4),
        "inductance_uh": round(inductance * 1e6, 3),
        "inductor_peak_a": round(i_out + d_i / 2, 4),
        "cout_min_uf": round(c_out * 1e6, 3),
        "max_esr_mohm": round(v_ripple_mv / d_i, 2),
        "cin_rms_current_a": round(i_in_rms_cap, 4),
        "input_current_avg_a": round(v_out * i_out / (v_in * efficiency), 4),
    }


def led_resistor(v_supply: float, v_forward: float, i_led_ma: float) -> dict:
    """Series resistor for an LED, with nearest E24 value and resistor dissipation."""
    if v_supply <= v_forward or i_led_ma <= 0:
        raise ValueError("require v_supply > v_forward and positive current")
    r = (v_supply - v_forward) / (i_led_ma / 1000)
    r_std = nearest_e_series(r)
    i_actual = (v_supply - v_forward) / r_std
    return {"r_ideal_ohm": round(r, 2), "r_standard_ohm": r_std,
            "i_actual_ma": round(i_actual * 1000, 3),
            "p_resistor_mw": round(i_actual ** 2 * r_std * 1000, 2)}


def register(mcp) -> None:
    for fn in (trace_width, trace_current, voltage_divider, buck_converter, led_resistor):
        mcp.tool()(fn)
