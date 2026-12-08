from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any


CENTIMETERS_TO_INCHES = 0.3937008


class WeatherNormalizationError(ValueError):
    """Raised when provider weather data cannot be normalized."""


@dataclass(frozen=True)
class HourlyWeather:
    """Provider-independent weather data for one hourly sample."""

    sample_time: datetime
    temperature_f: float | None
    wind_speed_mph: float | None
    rain_inches: float | None
    showers_inches: float | None
    snowfall_inches: float | None
    precipitation_probability_percent: float | None
    visibility_meters: float | None
    weather_code: int | None

    @property
    def rainfall_inches(self) -> float | None:
        """Return combined liquid precipitation when both values exist."""

        if self.rain_inches is None or self.showers_inches is None:
            return None

        return self.rain_inches + self.showers_inches


def _parse_sample_time(value: Any) -> datetime:
    """Parse an Open-Meteo timestamp and normalize it to UTC."""

    if not isinstance(value, str):
        raise WeatherNormalizationError(
            "Weather sample timestamps must be strings."
        )

    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise WeatherNormalizationError(
            f"Invalid weather sample timestamp: {value!r}."
        ) from None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc)


def _parse_optional_number(
    value: Any,
    field_name: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    """Validate an optional finite numeric provider value."""

    if value is None:
        return None

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise WeatherNormalizationError(
            f"Weather field {field_name!r} must contain finite numbers or null."
        )

    if minimum is not None and value < minimum:
        raise WeatherNormalizationError(
            f"Weather field {field_name!r} cannot be below {minimum}."
        )

    if maximum is not None and value > maximum:
        raise WeatherNormalizationError(
            f"Weather field {field_name!r} cannot exceed {maximum}."
        )

    return float(value)


def _parse_weather_code(value: Any) -> int | None:
    """Validate an optional WMO weather code."""

    if value is None:
        return None

    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 <= value <= 99
    ):
        raise WeatherNormalizationError(
            "Weather code must be an integer between 0 and 99 or null."
        )

    return value


def normalize_open_meteo_forecast(
    response: dict[str, Any],
) -> tuple[HourlyWeather, ...]:
    """
    Convert one Open-Meteo location response into hourly weather records.

    Missing variables and null values remain unavailable. Malformed
    structures and inconsistent array lengths raise an error.
    """

    if not isinstance(response, dict):
        raise WeatherNormalizationError(
            "Open-Meteo location response must be an object."
        )

    hourly = response.get("hourly")

    if not isinstance(hourly, dict):
        raise WeatherNormalizationError(
            "Open-Meteo response must contain an hourly object."
        )

    times = hourly.get("time")

    if not isinstance(times, list) or not times:
        raise WeatherNormalizationError(
            "Hourly forecast must contain a non-empty time array."
        )

    parsed_times = tuple(
        _parse_sample_time(value)
        for value in times
    )

    if any(
        current <= previous
        for previous, current in zip(parsed_times, parsed_times[1:])
    ):
        raise WeatherNormalizationError(
            "Weather sample timestamps must be strictly increasing."
        )

    variable_names = (
        "temperature_2m",
        "wind_speed_10m",
        "rain",
        "showers",
        "snowfall",
        "precipitation_probability",
        "visibility",
        "weather_code",
    )

    arrays: dict[str, list[Any]] = {}

    for name in variable_names:
        values = hourly.get(name)

        if values is None:
            arrays[name] = [None] * len(parsed_times)
            continue

        if not isinstance(values, list):
            raise WeatherNormalizationError(
                f"Hourly field {name!r} must be an array or missing."
            )

        if len(values) != len(parsed_times):
            raise WeatherNormalizationError(
                f"Hourly field {name!r} has a different length from time."
            )

        arrays[name] = values

    records = []

    for index, sample_time in enumerate(parsed_times):
        snowfall_cm = _parse_optional_number(
            arrays["snowfall"][index],
            "snowfall",
            minimum=0,
        )

        snowfall_inches = (
            snowfall_cm * CENTIMETERS_TO_INCHES
            if snowfall_cm is not None
            else None
        )

        records.append(
            HourlyWeather(
                sample_time=sample_time,
                temperature_f=_parse_optional_number(
                    arrays["temperature_2m"][index],
                    "temperature_2m",
                ),
                wind_speed_mph=_parse_optional_number(
                    arrays["wind_speed_10m"][index],
                    "wind_speed_10m",
                    minimum=0,
                ),
                rain_inches=_parse_optional_number(
                    arrays["rain"][index],
                    "rain",
                    minimum=0,
                ),
                showers_inches=_parse_optional_number(
                    arrays["showers"][index],
                    "showers",
                    minimum=0,
                ),
                snowfall_inches=snowfall_inches,
                precipitation_probability_percent=_parse_optional_number(
                    arrays["precipitation_probability"][index],
                    "precipitation_probability",
                    minimum=0,
                    maximum=100,
                ),
                visibility_meters=_parse_optional_number(
                    arrays["visibility"][index],
                    "visibility",
                    minimum=0,
                ),
                weather_code=_parse_weather_code(
                    arrays["weather_code"][index]
                ),
            )
        )

    return tuple(records)
