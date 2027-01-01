"""Capteurs : chrono, dernières saisies, chiffres du jour et journal."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTime, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .catalog import CATALOG
from .display import is_fever
from .entity import GouziEntity
from .figures import DayFigures
from .models import Entry
from .runtime import Gouzi, GouziConfigEntry
from .sleep_guide import SLEEP_GUIDES, current_guide

type Attributes = dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class GouziSensorDescription(SensorEntityDescription):
    """Comment calculer un capteur."""

    object_id: str
    value: Callable[[Gouzi], str | int | float | datetime | None]
    attributes: Callable[[Gouzi], Attributes] = lambda gouzi: {}


def _age(gouzi: Gouzi) -> int | None:
    """Compter les jours depuis la naissance."""
    born = dt_util.parse_date(gouzi.baby.birth_date or "")
    return max((gouzi.data.day - born).days, 0) if born else None


def _age_attributes(gouzi: Gouzi) -> Attributes:
    """Décrire le bébé, avec les repères de sommeil de chaque âge."""
    born = dt_util.parse_date(gouzi.baby.birth_date or "")
    return {
        "baby_name": gouzi.baby.name,
        "birth_date": gouzi.baby.birth_date,
        # Comptes qui voient les réglages.
        "parents": gouzi.display.parents,
        "sleep_guide": [
            {"total": guide.total, "nap": guide.nap} for guide in SLEEP_GUIDES
        ],
        "sleep_guide_index": current_guide(born, gouzi.data.day),
    }


def _timer(gouzi: Gouzi) -> str:
    """Dire où en est la tétée."""
    feeding = gouzi.data.feeding
    if feeding is None:
        return "none"
    side = feeding.segments[-1].side
    return "paused" if feeding.is_paused or side is None else side.value


def _timer_attributes(gouzi: Gouzi) -> Attributes:
    """Donner de quoi afficher le chrono sans le relire chaque seconde."""
    feeding = gouzi.data.feeding
    if feeding is None:
        return {}
    done = sum(
        (segment.ended_at - segment.started_at).total_seconds()
        for segment in feeding.segments
        if segment.ended_at
    )
    current = feeding.segments[-1]
    return {
        **gouzi.row(feeding),
        "side": current.side,
        # Durée affichée : elapsed_seconds, plus le temps écoulé depuis running_since.
        "elapsed_seconds": round(done),
        "running_since": None if current.ended_at else current.started_at.isoformat(),
    }


def _last(name: str) -> Callable[[Gouzi], datetime | None]:
    """Donner l'heure d'une dernière saisie."""

    def value(gouzi: Gouzi) -> datetime | None:
        entry: Entry | None = getattr(gouzi.data, name)
        return entry.started_at if entry else None

    return value


def _last_attributes(name: str) -> Callable[[Gouzi], Attributes]:
    """Décrire une dernière saisie."""
    return lambda gouzi: gouzi.row(getattr(gouzi.data, name))


def _day(
    key: str,
    object_id: str,
    value: Callable[[DayFigures], float],
    details: Mapping[str, Callable[[DayFigures], float]] | None = None,
    parts: tuple[str, ...] = (),
    **kwargs: Any,
) -> GouziSensorDescription:
    """Décrire un chiffre du jour, comparé à la veille et aux jours d'avant.

    `parts` nomme les détails dont on veut aussi la moyenne, comme les siestes.
    """
    shown = details or {}

    def attributes(gouzi: Gouzi) -> Attributes:
        data = gouzi.data
        found: Attributes = {"yesterday": value(data.yesterday)}
        found |= {name: detail(data.today) for name, detail in shown.items()}
        for name, period in (("week", data.week), ("month", data.month)):
            found |= {
                f"{name}_days": period.days,
                f"{name}_total": value(period.total),
                f"{name}_average": _rounded(period.average(value)),
            }
            for part in parts:
                found[f"{name}_{part}"] = _rounded(period.average(shown[part]))
        return found

    return GouziSensorDescription(
        key=key,
        translation_key=key,
        object_id=object_id,
        value=lambda gouzi: value(gouzi.data.today),
        attributes=attributes,
        **kwargs,
    )


def _rounded(number: float | None) -> float | None:
    """Garder un chiffre après la virgule."""
    return None if number is None else round(number, 1)


def _minutes(seconds: int) -> int:
    """Arrondir à la minute."""
    return round(seconds / 60)


def _medicine_attributes(gouzi: Gouzi) -> Attributes:
    """Donner les favoris, chacun avec sa dernière prise."""
    taken = {
        str(entry.details["name"]).casefold(): entry for entry in gouzi.data.medicines
    }
    return {
        "favorites": [
            {
                "name": medicine["name"],
                "dose": medicine.get("dose"),
                "last": gouzi.row(taken.get(medicine["name"].casefold())),
            }
            for medicine in gouzi.settings.medicines
        ]
    }


def _visit_attributes(gouzi: Gouzi) -> Attributes:
    """Décrire la prochaine visite. Le nom du médecin reste hors de l'historique."""
    return gouzi.row(gouzi.data.next_visit)


def _measure(kind: str) -> Callable[[Gouzi], float | None]:
    """Donner la dernière valeur d'une mesure."""

    def value(gouzi: Gouzi) -> float | None:
        entry = gouzi.data.measures.get(kind)
        return entry.value if entry else None

    return value


def _measure_attributes(kind: str) -> Callable[[Gouzi], Attributes]:
    """Décrire la dernière mesure, avec le repère « fièvre »."""

    def attributes(gouzi: Gouzi) -> Attributes:
        entry = gouzi.data.measures.get(kind)
        if entry is None:
            return {}
        shown = {"text": gouzi.display.value(entry)}
        fever = {"fever": is_fever(entry)} if kind == "temperature" else {}
        return gouzi.row(entry) | shown | fever

    return attributes


def _night_attributes(gouzi: Gouzi) -> Attributes:
    """Donner le résumé de la dernière nuit finie."""
    night, week = gouzi.data.night, gouzi.data.week
    averages = {
        "sleep": lambda night: _minutes(night.sleep_seconds),
        "longest_sleep": lambda night: _minutes(night.longest_seconds),
        "wakings": lambda night: night.wakings,
        "breast_minutes": lambda night: _minutes(night.noted.breast_seconds),
        "bottle_ml": lambda night: night.noted.bottle_ml,
    }
    return {
        "started_at": night.start.isoformat(),
        "ended_at": night.end.isoformat(),
        "breastfeedings": night.noted.breastfeedings,
        "breast_minutes": _minutes(night.noted.breast_seconds),
        "bottles": night.noted.bottles,
        "bottle_ml": round(night.noted.bottle_ml),
        "diapers": night.noted.diapers,
        "longest_sleep": _minutes(night.longest_seconds),
        "wakings": night.wakings,
        "empty": night.is_empty,
        # De la fin de la nuit jusqu'à midi.
        "morning": gouzi.data.morning,
    } | {
        f"week_{name}": _rounded(week.night_average(value))
        for name, value in averages.items()
    }


def _timeline(gouzi: Gouzi) -> Attributes:
    """Donner la frise : début et fin en secondes, sans fin pour un chrono."""
    lanes: Attributes = {"meals": [], "sleep": [], "diapers": []}
    for entry in gouzi.data.timeline:
        end = entry.ended_at
        lanes[CATALOG[entry.type].group].append(
            [round(entry.started_at.timestamp()), end and round(end.timestamp())]
        )
    return lanes


def _relay(gouzi: Gouzi) -> Attributes:
    """Dire à chacun ce que les autres ont noté depuis sa dernière saisie.

    Bubble Card connaît la personne par le nom de son compte.
    """
    relay = {}
    for user_id in gouzi.display.people:
        if unseen := gouzi.data.unseen(user_id):
            relay[gouzi.display.users[user_id]] = {
                "count": len(unseen),
                "text": gouzi.display.relay(unseen),
            }
    return relay


SENSORS = (
    GouziSensorDescription(
        key="age",
        translation_key="age",
        object_id="age",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        value=_age,
        attributes=_age_attributes,
    ),
    GouziSensorDescription(
        key="feeding_timer",
        translation_key="feeding_timer",
        object_id="chrono",
        device_class=SensorDeviceClass.ENUM,
        options=["none", "left", "right", "paused"],
        value=_timer,
        attributes=_timer_attributes,
    ),
    GouziSensorDescription(
        key="next_side",
        translation_key="next_side",
        object_id="cote_propose",
        device_class=SensorDeviceClass.ENUM,
        options=["left", "right"],
        value=lambda gouzi: gouzi.data.next_side.value,
    ),
    GouziSensorDescription(
        key="last_meal",
        translation_key="last_meal",
        object_id="dernier_repas",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_last("last_meal"),
        attributes=_last_attributes("last_meal"),
    ),
    GouziSensorDescription(
        key="last_diaper",
        translation_key="last_diaper",
        object_id="derniere_couche",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_last("last_diaper"),
        attributes=_last_attributes("last_diaper"),
    ),
    _day(
        "meals_today",
        "repas_jour",
        lambda day: day.meals,
        {
            "breastfeedings": lambda day: day.breastfeedings,
            "bottles": lambda day: day.bottles,
            "solids": lambda day: day.solids,
            "to_check": lambda day: day.to_check,
        },
    ),
    _day(
        "breast_today",
        "sein_jour",
        lambda day: _minutes(day.breast_seconds),
        {
            "left": lambda day: _minutes(day.left_seconds),
            "right": lambda day: _minutes(day.right_seconds),
        },
        parts=("left", "right"),
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    _day(
        "bottle_today",
        "biberon_jour",
        lambda day: day.bottle_ml,
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.MILLILITERS,
        suggested_display_precision=0,
    ),
    _day(
        "diapers_today",
        "couches_jour",
        lambda day: day.diapers,
        {"pees": lambda day: day.pees, "poops": lambda day: day.poops},
    ),
    _day(
        "sleep_today",
        "sommeil_jour",
        lambda day: _minutes(day.sleep_seconds),
        {
            "night": lambda day: _minutes(day.night_seconds),
            "nap": lambda day: _minutes(day.nap_seconds),
        },
        parts=("night", "nap"),
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    GouziSensorDescription(
        key="last_bath",
        translation_key="last_bath",
        object_id="dernier_bain",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=_last("last_bath"),
        attributes=_last_attributes("last_bath"),
    ),
    GouziSensorDescription(
        key="medicines",
        translation_key="medicines",
        object_id="medicaments",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda gouzi: next(
            (entry.started_at for entry in gouzi.data.medicines), None
        ),
        attributes=_medicine_attributes,
    ),
    GouziSensorDescription(
        key="next_visit",
        translation_key="next_visit",
        object_id="prochaine_visite",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda gouzi: (
            gouzi.data.next_visit.started_at if gouzi.data.next_visit else None
        ),
        attributes=_visit_attributes,
    ),
    *(
        GouziSensorDescription(
            key=kind,
            translation_key=kind,
            object_id=object_id,
            device_class=device_class,
            native_unit_of_measurement=CATALOG[kind].unit,
            suggested_unit_of_measurement=CATALOG[kind].unit,
            value=_measure(kind),
            attributes=_measure_attributes(kind),
        )
        for kind, object_id, device_class in (
            ("temperature", "temperature", SensorDeviceClass.TEMPERATURE),
            ("weight", "poids", SensorDeviceClass.WEIGHT),
            ("height", "taille", SensorDeviceClass.DISTANCE),
            ("head", "perimetre_cranien", SensorDeviceClass.DISTANCE),
        )
    ),
    GouziSensorDescription(
        key="last_night",
        translation_key="last_night",
        object_id="resume_nuit",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=lambda gouzi: _minutes(gouzi.data.night.sleep_seconds),
        attributes=_night_attributes,
    ),
    GouziSensorDescription(
        key="journal",
        translation_key="journal",
        object_id="journal",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(
            {
                name
                for kind, rules in CATALOG.items()
                for name in rules.subtypes or {kind}
            }
        ),
        value=lambda gouzi: next(
            (entry.subtype or entry.type for entry in gouzi.data.journal), None
        ),
        attributes=lambda gouzi: {
            "entries": [gouzi.row(entry) for entry in gouzi.data.journal],
            "relay": _relay(gouzi),
            "timeline": _timeline(gouzi),
            "to_check": gouzi.data.to_check,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter les capteurs."""
    async_add_entities(
        GouziSensor(entry.runtime_data, description) for description in SENSORS
    )


class GouziSensor(GouziEntity, SensorEntity):
    """Un capteur de Gouzi."""

    entity_description: GouziSensorDescription
    # Prénoms et textes : visibles sur le dashboard, absents de l'historique.
    _unrecorded_attributes = frozenset(
        {
            "author",
            "baby_name",
            "birth_date",
            "entries",
            "favorites",
            "parents",
            "relay",
            "sleep_guide",
            "sleep_guide_index",
            "summary",
            "timeline",
            "title",
        }
    )

    def __init__(self, gouzi: Gouzi, description: GouziSensorDescription) -> None:
        """Préparer le capteur."""
        super().__init__(gouzi, "sensor", description, description.object_id)

    @property
    @override
    def native_value(self) -> str | int | float | datetime | None:
        """Donner la valeur."""
        return self.entity_description.value(self.coordinator)

    @property
    @override
    def extra_state_attributes(self) -> Attributes:
        """Donner les détails."""
        return self.entity_description.attributes(self.coordinator)
