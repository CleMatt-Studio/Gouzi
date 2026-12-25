"""Courbes par jour, données à Home Assistant pour les graphiques.

Gouzi les calcule depuis `gouzi.db` et les range dans les statistiques à long terme
de HA, que les cartes de graphiques savent lire. Elles n'en reviennent jamais : si
HA les perd ou si une saisie change, Gouzi les réécrit.
"""

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.const import (
    UnitOfLength,
    UnitOfMass,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .figures import Day, DayFigures, NightFigures

_LOGGER = logging.getLogger(__name__)
# HA range chaque valeur dans une heure. Gouzi prend la première du jour.
_HOUR = timedelta(hours=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Trend:
    """Une courbe : une valeur par jour, ou rien."""

    value: Callable[[Day], float | None]
    # Unité, et famille d'unités selon HA.
    unit: tuple[str | None, str | None] = (None, None)
    # Avant la première tétée ou le premier biberon, ne rien montrer.
    skip_first_zeros: bool = True
    # Un poids reste valable jusqu'au suivant.
    lasting: bool = False


def _day(value: Callable[[DayFigures], float]) -> Callable[[Day], float | None]:
    """Lire un jour. Si rien n'a été noté, le laisser vide."""
    return lambda day: value(day.figures) if day.noted else None


def _night(value: Callable[[NightFigures], float]) -> Callable[[Day], float | None]:
    """Lire la nuit qui se termine ce jour-là."""
    return lambda day: value(day.night) if day.night else None


def _measure(name: str) -> Callable[[Day], float | None]:
    """Lire une mesure du jour."""
    return lambda day: day.measures.get(name)


_MINUTES = (UnitOfTime.MINUTES, "duration")
_HOURS = (UnitOfTime.HOURS, "duration")
_VOLUME = (UnitOfVolume.MILLILITERS, "volume")
_LENGTH = (UnitOfLength.CENTIMETERS, "distance")

# Identifiants définitifs, comme ceux des entités : `gouzi:repas`.
TRENDS: Mapping[str, Trend] = {
    "repas": Trend(value=_day(lambda day: day.meals)),
    "sein_gauche": Trend(value=_day(lambda day: day.left_seconds / 60), unit=_MINUTES),
    "sein_droit": Trend(value=_day(lambda day: day.right_seconds / 60), unit=_MINUTES),
    "biberon": Trend(value=_day(lambda day: day.bottle_ml), unit=_VOLUME),
    "couches": Trend(value=_day(lambda day: day.diapers)),
    "pipis": Trend(value=_day(lambda day: day.pees)),
    "cacas": Trend(value=_day(lambda day: day.poops)),
    "sommeil_nuit": Trend(
        value=_day(lambda day: day.night_seconds / 3600), unit=_HOURS
    ),
    "siestes": Trend(value=_day(lambda day: day.nap_seconds / 3600), unit=_HOURS),
    "nuit_sommeil": Trend(
        value=_night(lambda night: night.sleep_seconds / 3600), unit=_HOURS
    ),
    "nuit_affilee": Trend(
        value=_night(lambda night: night.longest_seconds / 3600), unit=_HOURS
    ),
    "nuit_reveils": Trend(
        value=_night(lambda night: night.wakings), skip_first_zeros=False
    ),
    "nuit_sein": Trend(
        value=_night(lambda night: night.noted.breast_seconds / 60), unit=_MINUTES
    ),
    "nuit_biberon": Trend(
        value=_night(lambda night: night.noted.bottle_ml), unit=_VOLUME
    ),
    "temperature": Trend(
        value=_measure("temperature"),
        unit=(UnitOfTemperature.CELSIUS, "temperature"),
    ),
    "poids": Trend(
        value=_measure("weight"),
        unit=(UnitOfMass.KILOGRAMS, "mass"),
        lasting=True,
    ),
    "taille": Trend(value=_measure("height"), unit=_LENGTH, lasting=True),
    "perimetre_cranien": Trend(value=_measure("head"), unit=_LENGTH, lasting=True),
}


def daily_values(trend: Trend, days: Mapping[date, Day]) -> dict[date, float]:
    """Calculer une courbe. Un jour sans rien de noté reste vide."""
    values: dict[date, float] = {}
    for day in sorted(days):
        if (value := trend.value(days[day])) is None:
            continue
        if value or values or not trend.skip_first_zeros:
            values[day] = round(value, 3)
    if trend.lasting and values:
        day, last = min(values), max(days)
        while day < last:
            following = day + timedelta(days=1)
            values.setdefault(following, values[day])
            day = following
    return values


class Trends:
    """Tient les statistiques de HA à jour, sans jamais retarder une saisie."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Préparer l'envoi."""
        self._hass = hass
        self._sending = asyncio.Lock()
        # Ce que HA contient déjà, par courbe et par heure.
        self._known: dict[str, dict[float, float]] | None = None

    async def async_publish(self, days: Mapping[date, Day], time_zone: tzinfo) -> None:
        """Envoyer ce qui a changé. Une erreur ici ne touche pas aux saisies."""
        if "recorder" not in self._hass.config.components:
            return
        async with self._sending:
            try:
                await self._async_send(days, time_zone)
            except Exception:
                _LOGGER.exception("Les graphiques n'ont pas pu être mis à jour")
                self._known = None

    async def _async_send(self, days: Mapping[date, Day], time_zone: tzinfo) -> None:
        """Comparer avec ce que HA contient, puis corriger."""
        recorder = get_instance(self._hass)
        if self._known is None:
            self._known = await recorder.async_add_executor_job(_read, self._hass)
        texts = await async_get_translations(
            self._hass, self._hass.config.language, "selector", [DOMAIN]
        )
        for name, trend in TRENDS.items():
            statistic_id, (unit, unit_class) = f"{DOMAIN}:{name}", trend.unit
            moments = {
                datetime.combine(day, time(), time_zone): value
                for day, value in daily_values(trend, days).items()
            }
            wanted = {start.timestamp(): value for start, value in moments.items()}
            known = self._known.get(statistic_id, {})
            for start in known.keys() - wanted.keys():
                moment = dt_util.utc_from_timestamp(start)
                recorder.async_clear_statistics(
                    [statistic_id], start_time=moment, end_time=moment + _HOUR
                )
            changed = [
                StatisticData(start=start, mean=value, min=value, max=value)
                for start, value in moments.items()
                if known.get(start.timestamp()) != value
            ]
            if changed:
                label = f"component.{DOMAIN}.selector.trends.options.{name}"
                async_add_external_statistics(
                    self._hass,
                    StatisticMetaData(
                        source=DOMAIN,
                        statistic_id=statistic_id,
                        name=f"Gouzi : {texts.get(label, name)}",
                        mean_type=StatisticMeanType.ARITHMETIC,
                        has_sum=False,
                        unit_class=unit_class,
                        unit_of_measurement=unit,
                    ),
                    changed,
                )
            self._known[statistic_id] = wanted


def _read(hass: HomeAssistant) -> dict[str, dict[float, float]]:
    """Lire les courbes déjà dans HA."""
    found = statistics_during_period(
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        {f"{DOMAIN}:{name}" for name in TRENDS},
        "hour",
        None,
        {"mean"},
    )
    return {
        statistic_id: {row["start"]: row.get("mean") or 0.0 for row in rows}
        for statistic_id, rows in found.items()
    }
