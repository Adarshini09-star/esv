import math
from typing import Dict, Any, List

def calculate_flood_current_risk(data: Dict[str, float]) -> Dict[str, Any]:
    """
    Uncalibrated rule-based flood index (0-100) from the current inputs. Coefficients are not derived
    from observed floods; Phase 1-2 replace this with stage against each gauge's warning/danger levels.
    """
    rain_24h = data.get("rainfall_24h_mm", 0.0)
    rain_72h = data.get("rainfall_72h_mm", 0.0)
    river_gauge = data.get("river_gauge_m", 2.0)
    soil_sat = data.get("soil_saturation_pct", 50.0)
    elevation = data.get("elevation_m", 30.0)
    slope = data.get("slope_degrees", 5.0)
    impervious = data.get("impervious_surface_pct", 40.0)
    drainage = data.get("drainage_capacity_m3s", 50.0)

    # Hydrological runoff volume index
    saturation_multiplier = (soil_sat / 100.0) ** 1.3
    impervious_factor = 1.0 + (impervious / 100.0) * 0.8
    effective_precipitation = (rain_24h * 0.65 + rain_72h * 0.25) * saturation_multiplier * impervious_factor

    # Hydraulic head stress (river stage relative to typical 5m channel bankfull capacity)
    stage_ratio = max(0.0, (river_gauge - 2.0) / 4.0)
    channel_stress = min(40.0, stage_ratio * 35.0)

    # Relief factors: elevation gradient relief & pump/channel drainage throughput
    drainage_relief = min(30.0, (drainage / 80.0) * 20.0 + (elevation / 100.0) * 10.0)

    raw_score = 15.0 + effective_precipitation * 0.55 + channel_stress - drainage_relief
    score = int(max(5, min(100, round(raw_score))))

    if score >= 75:
        level = "Critical"
    elif score >= 55:
        level = "High"
    elif score >= 35:
        level = "Moderate"
    else:
        level = "Low"

    # Identify driving physical factors
    factors = []
    if rain_24h > 40.0:
        factors.append(f"Heavy 24h precipitation ({rain_24h:.1f} mm)")
    elif rain_24h > 20.0:
        factors.append(f"Moderate rainfall ({rain_24h:.1f} mm)")
        
    if soil_sat > 80.0:
        factors.append(f"Near-saturated soil profile ({soil_sat:.1f}%)")
    elif soil_sat > 65.0:
        factors.append(f"Elevated soil moisture ({soil_sat:.1f}%)")
        
    if river_gauge > 4.5:
        factors.append(f"River stage near bankfull threshold ({river_gauge:.2f} m)")
    elif river_gauge > 3.5:
        factors.append(f"Elevated river stage ({river_gauge:.2f} m)")
        
    if impervious > 60.0:
        factors.append(f"High impervious surface fraction ({impervious:.0f}%) accelerating runoff")
        
    if not factors:
        factors.append("Normal hydrological equilibrium")

    return {
        "score": score,
        "level": level,
        "factors": factors,
        "method": "Uncalibrated rule-based index; coefficients not fitted to observed floods",
        "components": {
            "effective_precipitation": round(effective_precipitation, 2),
            "channel_stress": round(channel_stress, 2),
            "drainage_relief": round(drainage_relief, 2)
        }
    }

# Upper limits of the NWS heat index chart (air temperature 80-110 F; tabulated heat index up to ~137 F).
# NWS states the Rothfusz regression is not valid beyond the range of Steadman's data, so values outside
# these limits are reported but not scored.
HEAT_INDEX_MAX_AIR_TEMP_F = 110.0
HEAT_INDEX_MAX_VALUE_F = 137.0


def calculate_heat_stress(temp_c: float, humidity_pct: float) -> Dict[str, Any]:
    """
    NWS heat index (simple Steadman formula below 80 F, Rothfusz regression with NWS adjustments above).
    Assumes shade and light wind. Returns score=None when outside the NWS chart range.
    """
    # Convert Celsius to Fahrenheit
    T = temp_c * 9.0 / 5.0 + 32.0
    R = max(0.0, min(100.0, humidity_pct))

    # Simple formula first
    hi_simple = 0.5 * (T + 61.0 + ((T - 68.0) * 1.2) + (R * 0.094))

    if hi_simple >= 80.0:
        # Full Rothfusz regression equation
        hi = (-42.379 + 2.04901523 * T + 10.14333127 * R
              - 0.22475541 * T * R - 0.00683783 * (T ** 2)
              - 0.05481717 * (R ** 2) + 0.00122874 * (T ** 2) * R
              + 0.00085282 * T * (R ** 2) - 0.00000199 * (T ** 2) * (R ** 2))

        # Adjustments
        if R < 13.0 and 80.0 <= T <= 112.0:
            hi -= ((13.0 - R) / 4.0) * math.sqrt((17.0 - abs(T - 95.0)) / 17.0)
        elif R > 85.0 and 80.0 <= T <= 87.0:
            hi += ((R - 85.0) / 10.0) * ((87.0 - T) / 5.0)
    else:
        hi = hi_simple

    heat_index_c = round((hi - 32.0) * 5.0 / 9.0, 1)

    method = "NWS heat index (Rothfusz regression; shade, light wind)"
    if T > HEAT_INDEX_MAX_AIR_TEMP_F or hi > HEAT_INDEX_MAX_VALUE_F:
        return {
            "score": None,
            "level": "Indeterminate",
            "temperature_c": temp_c,
            "humidity_pct": humidity_pct,
            "heat_index_c": heat_index_c,
            "within_valid_range": False,
            "method": method,
            "advisory": "Outside the range of the NWS heat index chart (air temperature up to 43.3 °C, "
                        "heat index up to about 58 °C). The value is an extrapolation and is not scored.",
        }

    # Risk scoring (0-100)
    if heat_index_c >= 45.0:
        score = min(100, int(85 + (heat_index_c - 45.0) * 2.5))
        level = "Critical"
        advisory = "Extreme Danger: Heat stroke imminent with continued exposure."
    elif heat_index_c >= 38.0:
        score = int(70 + (heat_index_c - 38.0) * 2.1)
        level = "High"
        advisory = "Danger: Heat cramps and heat exhaustion likely; heat stroke possible."
    elif heat_index_c >= 32.0:
        score = int(45 + (heat_index_c - 32.0) * 4.1)
        level = "Moderate"
        advisory = "Extreme Caution: Heat cramps and exhaustion possible with prolonged activity."
    elif heat_index_c >= 27.0:
        score = int(25 + (heat_index_c - 27.0) * 4.0)
        level = "Low"
        advisory = "Caution: Fatigue possible with prolonged exposure and activity."
    else:
        score = max(5, int(temp_c * 0.8))
        level = "Low"
        advisory = "Comfortable thermal conditions."

    return {
        "score": score,
        "level": level,
        "temperature_c": temp_c,
        "humidity_pct": humidity_pct,
        "heat_index_c": heat_index_c,
        "within_valid_range": True,
        "method": method,
        "advisory": advisory
    }

def calculate_aqi(pollutants: Dict[str, float]) -> Dict[str, Any]:
    """
    Indicative AQI using US EPA piecewise breakpoints.

    Limitations (Phase 0 labels them; Phase 4 fixes them):
    - PM2.5 uses the pre-May-2024 EPA table ("Good" up to 12.0 ug/m3; EPA now uses 9.0).
    - EPA AQI requires 24-hour PM, 8-hour CO (ppm) and 1-hour NO2 (ppb); this takes single values
      without unit checks.
    - Indian sites should use the CPCB National AQI.
    """
    # EPA Breakpoint Tables: (C_low, C_high, I_low, I_high)
    BREAKPOINTS = {
        "pm25": [
            (0.0, 12.0, 0, 50),
            (12.1, 35.4, 51, 100),
            (35.5, 55.4, 101, 150),
            (55.5, 150.4, 151, 200),
            (150.5, 250.4, 201, 300),
            (250.5, 500.4, 301, 500),
        ],
        "pm10": [
            (0, 54, 0, 50),
            (55, 154, 51, 100),
            (155, 254, 101, 150),
            (255, 354, 151, 200),
            (355, 424, 201, 300),
            (425, 604, 301, 500),
        ],
        "no2": [
            (0, 53, 0, 50),
            (54, 100, 51, 100),
            (101, 360, 101, 150),
            (361, 649, 151, 200),
            (650, 1249, 201, 300),
            (1250, 2049, 301, 500),
        ],
        "co": [
            (0.0, 4.4, 0, 50),
            (4.5, 9.4, 51, 100),
            (9.5, 12.4, 101, 150),
            (12.5, 15.4, 151, 200),
            (15.5, 30.4, 201, 300),
            (30.5, 50.4, 301, 500),
        ]
    }

    sub_indices = {}
    for pol, value in pollutants.items():
        if pol not in BREAKPOINTS:
            continue
        bps = BREAKPOINTS[pol]
        sub_i = 0
        for c_low, c_high, i_low, i_high in bps:
            if c_low <= value <= c_high:
                sub_i = int(round(((i_high - i_low) / (c_high - c_low)) * (value - c_low) + i_low))
                break
        else:
            if value > bps[-1][1]:
                sub_i = 500
        sub_indices[pol] = sub_i

    overall_aqi = max(sub_indices.values()) if sub_indices else 25
    dominant = max(sub_indices.items(), key=lambda x: x[1])[0] if sub_indices else "pm25"

    if overall_aqi >= 301:
        category = "Hazardous"
        level = "Critical"
    elif overall_aqi >= 201:
        category = "Very Unhealthy"
        level = "High"
    elif overall_aqi >= 151:
        category = "Unhealthy"
        level = "High"
    elif overall_aqi >= 101:
        category = "Unhealthy for Sensitive Groups"
        level = "Moderate"
    elif overall_aqi >= 51:
        category = "Moderate"
        level = "Moderate"
    else:
        category = "Good"
        level = "Low"

    # Normalize AQI to a 0-100 risk score
    normalized_score = min(100, max(5, int(overall_aqi / 2.5)))

    return {
        "score": normalized_score,
        "aqi": overall_aqi,
        "category": category,
        "level": level,
        "dominant_pollutant": dominant.upper(),
        "sub_indices": sub_indices,
        "raw_pollutants": pollutants,
        "method": "Indicative only: US EPA breakpoints (pre-2024 PM2.5 table) applied to single readings; "
                  "not an official AQI",
    }
