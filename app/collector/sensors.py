
"""Conversione dei valori grezzi Davis LOOP2 in unità metriche.

Il decoder è responsabile della validazione del pacchetto.
Questo modulo converte le misure già decodificate.

I valori grezzi originali non vengono modificati.
Le misure mancanti o non valide restituiscono None.
"""

from collections.abc import Mapping
from typing import Any


FAHRENHEIT_TO_CELSIUS = 5 / 9
INHG_TO_HPA = 33.8638866667
MPH_TO_KMH = 1.609344

DEFAULT_RAIN_RESOLUTION_MM = 0.2


def _is_integer(value: Any) -> bool:
    """Verifica un intero, escludendo i booleani."""
    return isinstance(value, int) and not isinstance(value, bool)


def _temperature_f_to_c(raw: Any) -> float | None:
    """Converte decimi di Fahrenheit in Celsius."""
    if not _is_integer(raw):
        return None

    fahrenheit = raw / 10
    return round((fahrenheit - 32) * FAHRENHEIT_TO_CELSIUS, 2)


def _derived_temperature_f_to_c(raw: Any) -> float | None:
    """Converte temperature derivate espresse in Fahrenheit interi."""
    if not _is_integer(raw) or raw in (255, 32767, -1):
        return None

    if not -150 <= raw <= 200:
        return None

    return round((raw - 32) * FAHRENHEIT_TO_CELSIUS, 2)

def _thsw_temperature_f_to_c(raw: Any) -> float | None:
    """Converte THSW applicando la regola missing-data di WeeWX."""
    if not _is_integer(raw) or (raw & 0xFF) == 0xFF:
        return None

    return _derived_temperature_f_to_c(raw)

def _humidity_pct(raw: Any) -> int | None:
    """Valida l'umidità relativa."""
    if not _is_integer(raw) or not 0 <= raw <= 100:
        return None

    return raw


def _pressure_inhg_to_hpa(raw: Any) -> float | None:
    """Converte millesimi di inHg in hPa."""
    if not _is_integer(raw):
        return None

    inhg = raw / 1000

    if not 20 <= inhg <= 32.5:
        return None

    return round(inhg * INHG_TO_HPA, 2)


def _wind_mph_to_kmh(raw: Any, tenths: bool = False) -> float | None:
    """Converte mph o decimi di mph in km/h."""
    if not _is_integer(raw) or raw < 0:
        return None

    mph = raw / 10 if tenths else raw
    return round(mph * MPH_TO_KMH, 2)


def _wind_direction_deg(raw: Any) -> int | None:
    """Valida una direzione del vento in gradi."""
    if not _is_integer(raw) or not 1 <= raw <= 360:
        return None

    return raw


def _rain_mm(raw: Any, resolution_mm: float) -> float | None:
    """Converte i click del pluviometro in millimetri."""
    if not _is_integer(raw) or raw < 0:
        return None

    return round(raw * resolution_mm, 3)

def _evapotranspiration_mm(raw: Any) -> float | None:
    """Converte l'evapotraspirazione da millesimi di pollice a mm."""
    if not _is_integer(raw) or raw < 0:
        return None

    return round((raw / 1000) * 25.4, 3)

def _valid_resolution(value: Any) -> bool:
    """Verifica la risoluzione configurata del pluviometro."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and 0 < value <= 10
    )


def convert_loop2_sensors(
    data: Mapping[str, Any],
    rain_resolution_mm: float = DEFAULT_RAIN_RESOLUTION_MM,
) -> dict[str, Any]:
    """Converte le misure LOOP2 in unità metriche."""

    if not isinstance(data, Mapping):
        raise TypeError("data deve essere un mapping di valori LOOP2")

    if not _valid_resolution(rain_resolution_mm):
        raise ValueError("rain_resolution_mm deve essere maggiore di 0 e <= 10")

    wind_speed_raw = data.get("wind_speed_raw_mph")

    return {
        # Temperature e umidità
        "temperature_inside_c": _temperature_f_to_c(
            data.get("inside_temperature_raw")
        ),
        "humidity_inside_pct": _humidity_pct(
            data.get("inside_humidity_raw")
        ),
        "temperature_outside_c": _temperature_f_to_c(
            data.get("outside_temperature_raw")
        ),
        "humidity_outside_pct": _humidity_pct(
            data.get("outside_humidity_raw")
        ),

        # Pressioni
        "pressure_hpa": _pressure_inhg_to_hpa(
            data.get("barometer_raw")
        ),
        "absolute_pressure_hpa": _pressure_inhg_to_hpa(
            data.get("absolute_pressure_raw")
        ),
        "altimeter_setting_hpa": _pressure_inhg_to_hpa(
            data.get("altimeter_setting_raw")
        ),

        # Vento
        "wind_speed_kmh": _wind_mph_to_kmh(wind_speed_raw),
        "wind_direction_deg": _wind_direction_deg(
            data.get("wind_direction_raw_deg")
        ),
        "wind_speed_10min_kmh": _wind_mph_to_kmh(
            data.get("wind_speed_10min_raw"), tenths=True
        ),
        "wind_speed_2min_kmh": _wind_mph_to_kmh(
            data.get("wind_speed_2min_raw"), tenths=True
        ),
        "wind_gust_10min_kmh": _wind_mph_to_kmh(
            data.get("wind_gust_10min_raw"), tenths=False
        ),
       "wind_gust_direction_10min_deg": _wind_direction_deg(
            data.get("wind_gust_direction_raw_deg")
        ),

        # Temperature derivate
        "dew_point_c": _derived_temperature_f_to_c(
            data.get("dew_point_raw_f")
        ),
        "heat_index_c": _derived_temperature_f_to_c(
            data.get("heat_index_raw_f")
        ),
        "wind_chill_c": _derived_temperature_f_to_c(
            data.get("wind_chill_raw_f")
        ),
        "thsw_index_c": _thsw_temperature_f_to_c(
            data.get("thsw_index_raw_f")
        ),

        # Pioggia
        "rain_rate_mm_h": _rain_mm(
            data.get("rain_rate_raw"), rain_resolution_mm
        ),
        "storm_rain_mm": _rain_mm(
            data.get("storm_rain_raw"), rain_resolution_mm
        ),
        "daily_rain_mm": _rain_mm(
            data.get("daily_rain_raw"), rain_resolution_mm
        ),
        "rain_15min_mm": _rain_mm(
            data.get("rain_15min_raw"), rain_resolution_mm
        ),
        "rain_1hour_mm": _rain_mm(
            data.get("rain_1hour_raw"), rain_resolution_mm
        ),
        "rain_24hour_mm": _rain_mm(
            data.get("rain_24hour_raw"), rain_resolution_mm
        ),

        # Evapotraspirazione
        "daily_et_mm": _evapotranspiration_mm(
            data.get("daily_et_raw")
        ),

        # Radiazione e UV
        "uv_index": (
            data.get("uv_index_raw")
            if _is_integer(data.get("uv_index_raw"))
            and 0 <= data.get("uv_index_raw") <= 200
            else None
        ),
        "solar_radiation_w_m2": (
            data.get("solar_radiation_raw")
            if _is_integer(data.get("solar_radiation_raw"))
            and 0 <= data.get("solar_radiation_raw") < 32767
            else None
        ),
    }

