"""Génère `bebe.yaml`, le dashboard que Gouzi installe dans Home Assistant.

Lancer `python dashboard/generer.py` après une modification. Le YAML répète les
mêmes styles dans chaque carte ; ce fichier ne les écrit qu'une fois.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

type Card = dict[str, Any]

TARGET = (
    Path(__file__).parents[1]
    / "custom_components"
    / "gouzi"
    / "dashboard"
    / "bebe.yaml"
)
HEADER = """\
# Dashboard « Bébé » de Gouzi : Bubble Card 3.4.3, Statistics Graph Chart Card,
# carte Gouzi et cartes natives.
# Fichier généré par dashboard/generer.py. Installation : dashboard/README.md.
"""

AGE = "sensor.gouzi_age"
TIMER = "sensor.gouzi_chrono"
SIDE = "sensor.gouzi_cote_propose"
MEAL = "sensor.gouzi_dernier_repas"
DIAPER = "sensor.gouzi_derniere_couche"
JOURNAL = "sensor.gouzi_journal"
ASLEEP = "binary_sensor.gouzi_dort"
VITAMIN = "binary_sensor.gouzi_vitamine_d"
UNDO = "binary_sensor.gouzi_annulation_possible"
BATH = "sensor.gouzi_dernier_bain"
CORD = "binary_sensor.gouzi_cordon"
TUMMY = "binary_sensor.gouzi_tummy_time"
MEDICINES = "sensor.gouzi_medicaments"
NIGHT = "sensor.gouzi_resume_nuit"
VISIT = "sensor.gouzi_prochaine_visite"
SHOW = "switch.gouzi_afficher_"

DIVERSIFICATION = "switch.gouzi_diversification"
SAISIR = "/bebe-gouzi/saisir"

DIAPERS = (
    ("Pipi", "mdi:water", "pee"),
    ("Caca", "mdi:emoticon-poop", "poop"),
    ("Mixte", "mdi:water-plus", "mixed"),
    ("Change", "mdi:human-baby-changing-table", "change"),
)


class Block(str):
    """Texte écrit sur plusieurs lignes dans le YAML."""


class Dumper(yaml.SafeDumper):
    """YAML sans ancres, lisible et accepté par l'éditeur de HA."""

    def ignore_aliases(self, data: Any) -> bool:
        """Répéter plutôt que renvoyer à une ancre."""
        return True


Dumper.add_representer(
    Block,
    lambda dumper, text: dumper.represent_scalar(
        "tag:yaml.org,2002:str", str(text), style="|"
    ),
)


# Modèles de texte (Jinja)


def attr(entity: str, name: str) -> str:
    """Lire un attribut."""
    return f"state_attr('{entity}', '{name}')"


def span(minutes: str) -> str:
    """Écrire des minutes : « 45 min » ou « 2 h 05 »."""
    return (
        f"{{% set m = ({minutes})|int(0) %}}"
        "{{ m ~ ' min' if m < 60 else m // 60 ~ ' h ' ~ '%02d' % (m % 60) }}"
    )


def since(moment: str) -> str:
    """Écrire le temps écoulé. HA relit ce modèle chaque minute."""
    return (
        f"{{% set t = ({moment})|as_datetime(none) %}}"
        "{% if t %}"
        + span("(now() - t).total_seconds() / 60")
        + "{% else %}–{% endif %}"
    )


def hour(moment: str) -> str:
    """Écrire une heure locale : « 03:12 », « hier à 18:20 », « le 12/01 à 09:00 »."""
    return (
        f"{{% set t = ({moment})|as_datetime(none) %}}"
        "{% if t %}{% set t = t|as_local %}{% set d = (now().date() - t.date()).days %}"
        "{{ '' if d == 0 else 'hier à ' if d == 1 else t.strftime('le %d/%m à ') }}"
        "{{ t.strftime('%H:%M') }}{% endif %}"
    )


# Actions et conditions


def act(name: str, **data: Any) -> Card:
    """Appeler une action de Gouzi."""
    action: Card = {"action": "perform-action", "perform_action": f"gouzi.{name}"}
    return action | ({"data": data} if data else {})


def go(path: str) -> Card:
    """Aller à une vue, ou ouvrir un formulaire ou un graphique."""
    return {"action": "navigate", "navigation_path": path}


def graph(name: str) -> Card:
    """Ouvrir le graphique d'un chiffre."""
    return go(f"#graphique-{name}")


def when(entity: str, state: str) -> Card:
    """Montrer si une entité a cet état."""
    return {"condition": "state", "entity": entity, "state": state}


def unless(entity: str, state: str) -> Card:
    """Montrer sauf si une entité a cet état."""
    return {"condition": "state", "entity": entity, "state_not": state}


def shown(name: str) -> Card:
    """Montrer si les réglages affichent cette donnée ou cette vue."""
    return when(f"{SHOW}{name}", "on")


def test(template: str) -> Card:
    """Montrer si un calcul est vrai."""
    return {"condition": "template", "value_template": f"{{{{ {template} }}}}"}


# Cartes


def button(
    name: str,
    icon: str,
    *,
    text: str | None = None,
    entity: str | None = None,
    tap: Card | None = None,
    domain: str | None = None,
    columns: int = 12,
    rows: float | str = 1,
    styles: str = "",
    **more: Any,
) -> Card:
    """Un grand bouton Bubble Card aux couleurs d'un domaine."""
    background, disc, ink = (
        (f"{domain}-voile", domain, f"on-{domain}")
        if domain
        else ("carte", "prune", "on-prune")
    )
    card: Card = {
        "type": "custom:bubble-card",
        "card_type": "button",
        "card_layout": "large",
        "button_type": "state" if entity else "name",
    }
    if entity:
        card["entity"] = entity
    card |= {"name": name, "icon": icon}
    if text is not None:
        # Bubble Card prend un texte simple pour un nom d'attribut.
        content = text if "{{" in text else f'{{{{ "{text}" }}}}'
        card |= {"state_content": content, "scrolling_effect": False}
    tap = tap or {"action": "none"}
    card |= {"button_action": {"tap_action": tap}, "tap_action": tap}
    card["grid_options"] = {"columns": columns, "rows": rows}
    if isinstance(rows, int) and rows > 1:
        card["rows"] = rows
    card |= more
    card["styles"] = Block(
        f"""\
ha-card {{ --bubble-button-main-background-color: var(--gouzi-{background}); --bubble-button-icon-background-color: var(--gouzi-{disc}); }}
.bubble-icon {{ color: var(--gouzi-{ink}) !important; opacity: 1 !important; }}
.bubble-name {{ font-size: 18px; font-weight: 700; }}
.bubble-state {{ font-size: 14px; font-weight: 500; opacity: 1; color: var(--gouzi-encre-douce); }}
.bubble-sub-button-group, .bubble-sub-button-bottom-container {{ gap: 12px !important; }}
{styles}"""
    )
    return card


def sub(
    name: str, icon: str | None = None, tap: Card | None = None, **more: Any
) -> Card:
    """Un petit bouton dans une carte."""
    card: Card = {"name": name, "show_name": True, "show_icon": icon is not None}
    if icon:
        card["icon"] = icon
    return card | more | {"tap_action": tap or {"action": "none"}}


def bottom(*items: Card) -> Card:
    """Ranger des petits boutons sous la carte."""
    return {"main": [], "bottom": [{"group": list(items)}]}


def earlier(kind: str) -> list[Card]:
    """Rattraper un chrono lancé en retard : ajoute 5 minutes à chaque appui."""
    return [sub("+5 min", None, act("avancer_debut", type=kind), css_class="rattraper")]


def early(moment: str, ink: str) -> str:
    """Le style de « +5 min », montré la première demi-heure seulement."""
    return (
        ".rattraper { height: 48px; padding: 0 14px; background: transparent !important;"
        f" color: var(--gouzi-{ink}) !important; opacity: 1 !important; border: 2px solid var(--gouzi-{ink});"
        " font-size: 16px; font-weight: 700; }\n"
        f"{{% set t = ({moment})|as_datetime(none) %}}"
        "{% if not t or now() - t >= timedelta(minutes=30) %}"
        ".rattraper { display: none !important; }{% endif %}\n"
    )


def row(items: list[Card], styles: str, **more: Any) -> Card:
    """Une rangée de petits boutons."""
    return {
        "type": "custom:bubble-card",
        "card_type": "sub-buttons",
        "hide_main_background": True,
        "sub_button": bottom(*items),
        **more,
        "styles": Block(styles),
    }


def heading(name: str, **more: Any) -> Card:
    """Un titre de partie."""
    return {
        "type": "custom:bubble-card",
        "card_type": "separator",
        "name": name,
        "icon": "mdi:circle",
        "grid_options": {"columns": 12, "rows": 0.8},
        **more,
        "styles": Block(
            """\
.bubble-icon { display: none !important; }
.bubble-line { background: transparent; }
.bubble-name { font-size: 22px; font-weight: 800; }
"""
        ),
    }


def forms(*buttons: str, **more: Any) -> Card:
    """La carte des formulaires. Il en faut une par vue pour ouvrir ce qu'on touche."""
    shown_buttons = {"buttons": list(buttons)} if buttons else {}
    return {"type": "custom:gouzi-card", **shown_buttons, **more}


def tile(
    entity: str, delay: str, text: str, domain: str, setting: str | None, opens: str
) -> Card:
    """Un délai écoulé depuis la dernière saisie."""
    return button(
        delay,
        "mdi:circle",
        text=text,
        entity=entity,
        tap=graph(opens),
        columns=4,
        visibility=[shown(setting)] if setting else [],
        styles=f"""\
.bubble-icon-container {{ display: none !important; }}
.bubble-name-container {{ margin: 0 !important; align-items: center; text-align: center; }}
.bubble-name {{ color: var(--gouzi-{domain}-encre); }}
.bubble-name, .bubble-state {{ width: 100%; text-align: center; }}
""",
    )


def undo() -> Card:
    """Le bandeau « Annuler », seulement chez la personne qui a appuyé."""
    mine = f"{{% set tap = ({attr(UNDO, 'taps')} or {{}}).get(user) %}}"
    return row(
        [
            sub(
                mine + "{{ tap.label if tap else '' }}",
                "mdi:check",
                go("#gouzi-details"),
                state_background=False,
                scrolling_effect=False,
            ),
            sub("Annuler", None, act("annuler"), css_class="annuler", fill_width=False),
        ],
        """\
ha-card { --bubble-sub-button-background-color: transparent; --bubble-footer-box-shadow: none; }
.bubble-container { height: 56px !important; background: var(--gouzi-encre) !important; }
.bubble-container::before { display: none; }
.bubble-sub-button-bottom-container { margin: 0 4px; width: calc(100% - 8px); }
.bubble-sub-button { color: var(--gouzi-carte); font-size: 16px; }
.annuler { background: var(--gouzi-carte) !important; color: var(--gouzi-encre) !important; font-size: 18px; font-weight: 700; }
"""
        + mine
        + "{% if not tap %}ha-card { display: none !important; }{% endif %}\n",
        footer_mode=True,
        footer_bottom_offset=88,
        visibility=[when(UNDO, "on")],
    ) | {"hide_main_background": False}


def navigation(active: str) -> Card:
    """La barre du bas."""
    items = (
        ("Saisir", "mdi:plus-circle-outline", "saisir", None),
        ("Soins", "mdi:heart-outline", "soins", "soins"),
        ("Journal", "mdi:format-list-bulleted", "journal", "journal"),
        ("Synthèse", "mdi:chart-timeline", "synthese", "synthese"),
    )

    def moves(path: str) -> Card:
        # Le geste « retour » du téléphone mène aussi à Saisir, quelle que soit la page.
        return go(path) | ({} if active == "Saisir" else {"navigation_replace": True})

    return row(
        [
            sub(name, icon, moves(path), content_layout="icon-top")
            | ({"css_class": "actif"} if name == active else {})
            | ({"visibility": [shown(view)]} if view else {})
            for name, icon, path, view in items
        ],
        """\
ha-card { --bubble-sub-button-background-color: transparent; --bubble-sub-button-height: 52px; --bubble-footer-box-shadow: none; }
.bubble-container { height: 60px !important; }
.bubble-sub-button-bottom-container { margin: 0 4px 4px; width: calc(100% - 8px); }
.bubble-sub-button { font-size: 14px; font-weight: 500; color: var(--gouzi-encre-douce); }
.actif { background: var(--gouzi-prune) !important; color: var(--gouzi-on-prune) !important; }
""",
        footer_mode=True,
    ) | {"hide_main_background": False}


# Vues


def view(title: str, path: str, cards: list[Card], **more: Any) -> Card:
    """Une vue à une colonne, faite pour un téléphone."""
    return {
        "title": title,
        "path": path,
        "type": "sections",
        "theme": "Gouzi",
        "max_columns": 1,
        **more,
        "sections": [{"type": "grid", "cards": cards}],
    }


def age() -> str:
    """Écrire l'âge du bébé, ou rien sans date de naissance."""
    return (
        f"{{% set d = states('{AGE}')|int(-1) %}}"
        "{% if d >= 0 %}{{ d ~ (' jour' if d < 2 else ' jours') if d < 14"
        " else d // 7 ~ ' sem.' if d < 61"
        " else (d / 30.44)|int ~ ' mois' }}{% endif %}"
    )


def saisir() -> list[Card]:
    """Tout ce qui se note en un appui."""
    header = heading(f"{{{{ {attr(AGE, 'baby_name')} or 'Gouzi' }}}}") | {
        "icon": "mdi:baby-face-outline",
        "sub_button": [
            sub(age(), show_background=False),
            sub(
                "Réglages",
                "mdi:cog-outline",
                go("reglages"),
                show_background=False,
                css_class="reglages",
            )
            | {"show_name": False},
        ],
        "styles": Block(
            f"""\
.bubble-name {{ font-family: "Bagel Fat One", system-ui, sans-serif; font-size: 40px; font-weight: 400; line-height: 44px; }}
.bubble-icon {{ display: none !important; }}
.bubble-line {{ background: transparent; }}
.bubble-sub-button {{ font-size: 14px; color: var(--gouzi-encre-douce); }}
.bubble-sub-button-container {{ gap: 0 !important; }}
.reglages {{ width: 48px; min-width: 48px; height: 48px; padding: 0; justify-content: center; }}
.reglages .bubble-sub-button-icon {{ display: flex !important; --mdc-icon-size: 24px; color: var(--gouzi-encre-douce); }}
{{% if user not in ({attr(AGE, "parents")} or []) %}}.reglages {{ display: none !important; }}{{% endif %}}
"""
        ),
    }
    feeding = f"is_state('{TIMER}', 'none')"
    elapsed = (
        f"{{% set r = {attr(TIMER, 'running_since')} %}}"
        f"{{% set s = {attr(TIMER, 'elapsed_seconds')}|int(0)"
        " + ((now() - r|as_datetime).total_seconds() if r else 0) %}"
        "{{ (s / 60)|int }} min"
    )
    side = "{{ 'à gauche' if is_state('%s', 'left') else 'à droite' }}"
    timer = button(
        elapsed,
        "mdi:mother-nurse",
        domain="repas",
        entity=TIMER,
        text=(
            f"{{{{ {{'left': 'sein gauche', 'right': 'sein droit', 'paused': 'en pause'}}"
            f".get(states('{TIMER}'), '') }}}}, début "
            + hour(attr(TIMER, "started_at"))
        ),
        tap=go("#gouzi-chrono"),
        rows="auto",
        visibility=[shown("tetee"), unless(TIMER, "none")],
        sub_button=bottom(
            sub(
                f"{{{{ 'Gauche' if {attr(TIMER, 'side')} == 'right' else 'Droit' }}}}",
                "mdi:swap-horizontal",
                act("changer_cote"),
            ),
            sub("Pause", "mdi:pause", act("pause"))
            | {"visibility": [unless(TIMER, "paused")]},
            sub("Reprendre", None, act("reprendre"))
            | {"visibility": [when(TIMER, "paused")]},
            sub(
                "Fin",
                "mdi:stop",
                act("terminer", type="breastfeeding"),
                css_class="fin",
            ),
        )
        | {"main": earlier("breastfeeding")},
        styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-repas); --bubble-button-icon-background-color: var(--gouzi-on-repas); --bubble-sub-button-background-color: transparent; }
.bubble-icon { color: var(--gouzi-repas) !important; }
.bubble-name, .bubble-state { color: var(--gouzi-on-repas); }
.bubble-name { font-size: 48px; line-height: 52px; }
.bubble-container { height: 152px !important; }
.bubble-wrapper .bubble-content-container { margin-top: 8px; min-height: 80px; }
.bubble-sub-button { color: var(--gouzi-on-repas); font-size: 18px; font-weight: 700; border: 2px solid var(--gouzi-on-repas); }
.fin { background: var(--gouzi-on-repas) !important; color: var(--gouzi-repas) !important; }
"""
        + early(attr(TIMER, "started_at"), "on-repas"),
    )
    start = button(
        "Tétée " + side % SIDE,
        "mdi:mother-nurse",
        domain="repas",
        entity=MEAL,
        text="toucher pour démarrer",
        tap=act("demarrer", type="breastfeeding"),
        visibility=[shown("tetee"), when(TIMER, "none")],
    )
    # Un biberon se corrige facilement pendant 3 heures, puis dans le journal.
    drunk = (
        f"{{% set b = {attr(MEAL, 'type')} == 'bottle'"
        f" and now() - states('{MEAL}')|as_datetime < timedelta(hours=3) %}}"
    )
    bottle = button(
        "Biberon",
        "mdi:baby-bottle-outline",
        entity=MEAL,
        text=(
            drunk
            + f"{{% if b %}}{{{{ {attr(MEAL, 'value')}|int }}}} ml bus à "
            + hour(attr(MEAL, "started_at"))
            + "{% else %}en ml, un appui enregistre{% endif %}"
        ),
        tap=go("#gouzi-biberon"),
        rows=2,
        visibility=[shown("biberon")],
        sub_button=bottom(
            *(
                sub(
                    f"{{{{ states('number.gouzi_biberon_{i}')|int(0) }}}}",
                    None,
                    act("enregistrer", type="bottle", preset=i),
                )
                for i in range(1, 5)
            )
        )
        | {
            "main": [
                sub(name, icon, act("ajuster", amount=amount), css_class="ajuster")
                | {"show_name": False}
                for name, icon, amount in (
                    ("Moins 10 ml", "mdi:minus", -10),
                    ("Plus 10 ml", "mdi:plus", 10),
                )
            ]
        },
        styles="""\
ha-card { --bubble-button-icon-background-color: var(--gouzi-repas); --bubble-sub-button-background-color: var(--gouzi-repas-voile); }
.bubble-icon { color: var(--gouzi-on-repas) !important; }
.bubble-sub-button { font-size: 18px; font-weight: 700; }
.ajuster { width: 48px; min-width: 48px; height: 48px; padding: 0; justify-content: center; }
"""
        + drunk
        + "{% if not b %}.ajuster { display: none !important; }{% endif %}\n",
    )
    solid = button(
        "Repas solide",
        "mdi:silverware-fork-knife",
        domain="repas",
        entity=MEAL,
        text="un appui enregistre, puis l'aliment",
        tap=act("enregistrer", type="solid"),
        visibility=[when(DIVERSIFICATION, "on")],
    )
    diapers = row(
        [
            sub(
                name,
                icon,
                act("enregistrer", type="diaper", subtype=kind),
                content_layout="icon-top",
            )
            for name, icon, kind in DIAPERS
        ],
        """\
ha-card { --bubble-sub-button-background-color: var(--gouzi-couches-voile); --bubble-sub-button-height: 80px; --bubble-sub-button-border-radius: 24px; }
.bubble-container { height: 80px !important; }
.bubble-sub-button-group, .bubble-sub-button-bottom-container { gap: 12px !important; }
.bubble-sub-button-bottom-container { margin: 0; width: 100%; }
.bubble-sub-button { font-size: 18px; font-weight: 700; gap: 4px; }
.bubble-sub-button-icon { --mdc-icon-size: 28px; color: var(--gouzi-couches-encre); }
""",
        grid_options={"columns": 12, "rows": "auto"},
        visibility=[shown("couches")],
    )
    sleep = button(
        "Dodo",
        "mdi:sleep",
        domain="sommeil",
        entity=ASLEEP,
        text="toucher quand bébé s'endort",
        tap=act("demarrer", type="sleep"),
        visibility=[shown("sommeil"), when(ASLEEP, "off")],
    )
    wake = button(
        "Réveil",
        "mdi:sleep",
        domain="sommeil",
        entity=ASLEEP,
        text="dort depuis " + since(attr(ASLEEP, "since")),
        tap=act("terminer", type="sleep"),
        hold_action=go("#gouzi-dodo"),
        visibility=[shown("sommeil"), when(ASLEEP, "on")],
        sub_button=earlier("sleep"),
        styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-sommeil); --bubble-button-icon-background-color: var(--gouzi-on-sommeil); }
.bubble-icon { color: var(--gouzi-sommeil) !important; }
.bubble-name, .bubble-state { color: var(--gouzi-on-sommeil); }
"""
        + early(attr(ASLEEP, "since"), "on-sommeil"),
    )
    note = button(
        "Note",
        "mdi:note-text-outline",
        text="un souvenir, une question",
        tap=go("#gouzi-note"),
        visibility=[shown("notes")],
    )
    given = f"is_state('{VITAMIN}', 'on')"
    vitamin = button(
        "Vitamine D",
        f"{{{{ 'mdi:check' if {given} else 'mdi:pill' }}}}",
        entity=VITAMIN,
        text=(
            f"{{% if {attr(VITAMIN, 'started_at')} %}}"
            "{{ 'donnée ' if "
            + given
            + " else 'dernière : ' }}"
            + hour(attr(VITAMIN, "started_at"))
            + f", {{{{ {attr(VITAMIN, 'author')} }}}}"
            "{% else %}pas encore donnée{% endif %}"
        ),
        tap=act("enregistrer", type="vitamin_d"),
        visibility=[shown("vitamine_d")],
        styles=f"""\
{{% if {given} %}}ha-card {{ --bubble-button-main-background-color: var(--gouzi-prune); --bubble-button-icon-background-color: var(--gouzi-on-prune); }}
.bubble-icon {{ color: var(--gouzi-prune) !important; }}
.bubble-name, .bubble-state {{ color: var(--gouzi-on-prune); }}{{% endif %}}
""",
    )
    # Les autres boutons remontent quand elle se cache, faute de nouveauté.
    handover = forms(relay=True, visibility=[shown("relais")])
    morning = night(
        visibility=[
            shown("resume_nuit"),
            test(f"{attr(NIGHT, 'morning')} and not {attr(NIGHT, 'empty')}"),
        ],
        tap=go("synthese"),
    )
    return [
        header,
        morning,
        tile(
            MEAL,
            f"{{% if {feeding} %}}{since(f"states('{MEAL}')")}{{% else %}}en cours{{% endif %}}",
            f"{{{{ 'dernier repas' if {feeding} else 'repas' }}}}",
            "repas",
            None,
            "repas",
        ),
        tile(
            DIAPER,
            since(f"states('{DIAPER}')"),
            "dernière couche",
            "couches",
            "couches",
            "couches",
        ),
        tile(
            ASLEEP,
            since(attr(ASLEEP, "since")),
            f"{{{{ 'dort depuis' if is_state('{ASLEEP}', 'on') else 'éveillé depuis' }}}}",
            "sommeil",
            "sommeil",
            "sommeil",
        ),
        handover,
        timer,
        start,
        sleep,
        wake,
        bottle,
        solid,
        diapers,
        note,
        vitamin,
        forms("past"),
        undo(),
        *(CHARTS[name]() for name in ("repas", "couches", "sommeil")),
        navigation("Saisir"),
    ]


def count(entity: str, name: str, word: str) -> str:
    """Écrire un nombre et son nom, au pluriel si besoin."""
    return (
        f"{{% set n = {attr(entity, name)}|int(0) %}}"
        f"{{{{ n ~ ' {word}' ~ ('s' if n > 1 else '') }}}}"
    )


def night(**more: Any) -> Card:
    """La nuit dernière en une carte."""
    return button(
        "Nuit : " + span(f"states('{NIGHT}')"),
        "mdi:weather-night",
        domain="sommeil",
        entity=NIGHT,
        text=", ".join(
            (
                count(NIGHT, "breastfeedings", "tétée"),
                count(NIGHT, "bottles", "biberon"),
                count(NIGHT, "diapers", "couche"),
                count(NIGHT, "wakings", "réveil"),
            )
        ),
        **more,
    )


def soins() -> list[Card]:
    """Visites, soins, médicaments et mesures."""

    def last(entity: str, nothing: str) -> str:
        return (
            f"{{% if {attr(entity, 'started_at')} %}}dernier : "
            + hour(attr(entity, "started_at"))
            + f", {{{{ {attr(entity, 'author')} }}}}{{% else %}}{nothing}{{% endif %}}"
        )

    def favorite(index: int) -> Card:
        found = (
            f"{{% set f = ({attr(MEDICINES, 'favorites')} or [])[{index}:{index + 1}]"
            "|first|default({'name': '', 'dose': '', 'last': {}}) %}"
        )
        return button(
            found + "{{ f.name }}",
            "mdi:medication-outline",
            entity=MEDICINES,
            text=(
                found
                + "{% if f.dose %}{{ f.dose }}, {% endif %}"
                + "{% if f.last %}dernière prise : "
                + hour("f.last.started_at")
                + ", {{ f.last.author }}{% else %}pas encore donné{% endif %}"
            ),
            tap=act("enregistrer", type="medicine", preset=index + 1),
            visibility=[
                shown("medicaments"),
                test(f"({attr(MEDICINES, 'favorites')} or [])|length > {index}"),
            ],
        )

    def measure(name: str, icon: str, object_id: str) -> Card:
        entity = f"sensor.gouzi_{object_id}"
        fever = f"{{% if {attr(entity, 'fever')} %}}"
        return button(
            f"{{{{ {attr(entity, 'text')} or '–' }}}}",
            icon,
            entity=entity,
            text=(
                f"{name}{{% set t = ({attr(entity, 'started_at')})|as_datetime(none) %}}"
                "{% if t %} {{ (t|as_local).strftime('%d/%m') }}{% endif %}"
            ),
            tap=graph(object_id),
            columns=6,
            visibility=[shown("mesures")],
            styles=".bubble-name { font-size: 22px; line-height: 26px; }\n"
            + fever
            + """\
ha-card { --bubble-button-main-background-color: var(--gouzi-alerte-voile); --bubble-button-icon-background-color: var(--gouzi-alerte); }
.bubble-icon { color: var(--gouzi-on-alerte) !important; }
.bubble-name { color: var(--gouzi-alerte-encre); }{% endif %}
""",
        )

    minutes = f"{{{{ {attr(TUMMY, 'today')}|int(0) }}}} min aujourd'hui"
    return [
        heading("Soins"),
        button(
            "Visite chez le médecin",
            "mdi:stethoscope",
            entity=VISIT,
            text=(
                f"{{% set t = states('{VISIT}')|as_datetime(none) %}}"
                "{% if t %}{% set t = t|as_local %}"
                "{% set n = (t.date() - now().date()).days %}"
                'prochaine : {{ "aujourd\'hui" if n == 0 else "demain" if n == 1'
                " else t.strftime('le %d/%m') }} à {{ t.strftime('%H:%M') }}"
                "{% else %}noter une visite, préparer le résumé{% endif %}"
            ),
            tap=go("#gouzi-visite"),
            visibility=[shown("visites")],
        ),
        button(
            "Bain",
            "mdi:bathtub-outline",
            entity=BATH,
            text=last(BATH, "pas encore noté"),
            tap=act("enregistrer", type="bath"),
            visibility=[shown("bain")],
        ),
        button(
            "Soin du cordon",
            "mdi:bandage",
            entity=CORD,
            text=last(CORD, "pas encore noté"),
            tap=act("enregistrer", type="cord", subtype="cord_care"),
            rows=2,
            visibility=[when(CORD, "on")],
            sub_button=bottom(
                sub(
                    "Cordon tombé",
                    "mdi:party-popper",
                    act("enregistrer", type="cord", subtype="cord_fallen"),
                )
            ),
            styles="""\
.bubble-sub-button { background: var(--gouzi-creux) !important; color: var(--gouzi-encre); font-size: 16px; font-weight: 700; }
""",
        ),
        button(
            "Tummy time",
            "mdi:baby",
            entity=TUMMY,
            text="toucher pour démarrer, " + minutes,
            tap=act("demarrer", type="tummy_time"),
            visibility=[shown("tummy_time"), when(TUMMY, "off")],
        ),
        button(
            "Fin du tummy time",
            "mdi:stop",
            entity=TUMMY,
            text="depuis " + since(attr(TUMMY, "started_at")),
            tap=act("terminer", type="tummy_time"),
            hold_action=go("#gouzi-tummy"),
            visibility=[shown("tummy_time"), when(TUMMY, "on")],
            sub_button=earlier("tummy_time"),
            styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-prune); --bubble-button-icon-background-color: var(--gouzi-on-prune); }
.bubble-icon { color: var(--gouzi-prune) !important; }
.bubble-name, .bubble-state { color: var(--gouzi-on-prune); }
"""
            + early(attr(TUMMY, "started_at"), "on-prune"),
        ),
        heading("Médicaments", visibility=[shown("medicaments")]),
        *(favorite(index) for index in range(6)),
        forms("medicine", visibility=[shown("medicaments")]),
        heading("Mesures", visibility=[shown("mesures")]),
        measure("temp.", "mdi:thermometer", "temperature"),
        measure("poids", "mdi:scale-bathroom", "poids"),
        measure("taille", "mdi:human-male-height", "taille"),
        measure("crâne", "mdi:tape-measure", "perimetre_cranien"),
        forms("measure", visibility=[shown("mesures")]),
        # Cette carte ouvre aussi les visites et les détails : toujours présente.
        forms("past"),
        undo(),
        *(CHARTS[name]() for name in MEASURES),
        navigation("Soins"),
    ]


def total(
    entity: str,
    name: str,
    text: str,
    icon: str,
    domain: str,
    setting: str | None,
    opens: str,
    *,
    columns: int = 6,
) -> Card:
    """Un chiffre du jour. Le toucher ouvre son graphique."""
    return button(
        name,
        icon,
        text=text,
        entity=entity,
        domain=domain,
        tap=graph(opens),
        columns=columns,
        visibility=[shown(setting)] if setting else [],
        styles=f"""\
ha-card {{ --bubble-button-main-background-color: var(--gouzi-carte); }}
.bubble-name {{ font-size: 24px; line-height: 28px; color: var(--gouzi-{domain}-encre); }}
""",
    )


def to_check() -> Card:
    """Les durées douteuses : ouvre la saisie, ou la liste s'il y en a plusieurs."""
    count = f"{attr(JOURNAL, 'to_check')}|int(0)"
    return button(
        f"{{{{ {count} }}}} à vérifier",
        "mdi:alert-circle-outline",
        text="durée trop longue, toucher pour corriger",
        entity=JOURNAL,
        tap=go("#gouzi-a-verifier"),
        visibility=[test(f"{count} > 0")],
    )


def journal() -> list[Card]:
    """Les dernières saisies, puis les jours plus anciens."""
    entries = f"({attr(JOURNAL, 'entries')} or [])"
    count = 8

    def line(index: int) -> Card:
        entry = f"{{% set e = {entries}[{index}] if {entries}|length > {index} %}}"
        domain = (
            "{% set d = {'breastfeeding': 'repas', 'bottle': 'repas', 'solid': 'repas',"
            " 'diaper': 'couches', 'sleep': 'sommeil'}.get(e.type, 'prune')"
            " if e else 'prune' %}"
        )
        moment = "{% if e %}{% set t = e.started_at|as_datetime|as_local %}"
        day = (
            "{% set n = (now().date() - t.date()).days %}"
            "{{ ['hier'] if n == 1 else [t.strftime('%d/%m')] if n > 1 else [] }}"
        )
        text = (
            entry
            + moment
            + day.replace("{{ ", "{% set day = ").replace(" }}", " %}")
            + "{{ (day + [e.summary, 'par ' ~ e.author])"
            "|select|join(', ') }}{% endif %}"
        )
        link = (
            f"{{% if {entries}|length > {index + 1} %}}"
            ".bubble-button-card-container::after { content: ''; position: absolute;"
            " left: 27px; top: 52px; height: 24px; width: 2px;"
            " background: var(--gouzi-trait); opacity: .5; }{% endif %}\n"
        )
        return button(
            entry + "{{ e.title if e else '' }}",
            entry + "{{ e.icon if e else 'mdi:circle' }}",
            entity=JOURNAL,
            text=text,
            tap=go(f"#gouzi-ligne-{index + 1}"),
            visibility=[
                {
                    "condition": "template",
                    "value_template": f"{{{{ {entries}|length > {index} }}}}",
                }
            ],
            sub_button=[
                sub(
                    entry + moment + "{{ t.strftime('%H:%M') }}{% endif %}",
                    show_background=False,
                )
            ],
            styles=entry
            + domain
            + """
ha-card { --bubble-button-main-background-color: transparent; --bubble-button-icon-background-color: var(--gouzi-{{ d }}); }
.bubble-icon { color: var(--gouzi-on-{{ d }}) !important; }
.bubble-sub-button { font-size: 18px; font-weight: 700; color: var(--gouzi-{{ 'encre' if d == 'prune' else d ~ '-encre' }}); }
.bubble-container, .bubble-button-card-container, ha-card { overflow: visible !important; }
"""
            + (link if index + 1 < count else ""),
        )

    return [
        to_check(),
        heading("Dernières saisies"),
        *(line(index) for index in range(count)),
        forms("older", "past"),
        heading("Tout le journal"),
        {
            "type": "calendar",
            "initial_view": "listWeek",
            # HA donne à chaque calendrier sa couleur, dans l'ordre, prise dans le thème.
            "entities": [
                f"calendar.gouzi_{name}"
                for name in ("repas", "couches", "sommeil", "suivi")
            ],
            "grid_options": {"columns": 12, "rows": 8},
        },
        undo(),
        navigation("Journal"),
    ]


# Graphiques, frise et moyennes

MEALS, BREAST, BOTTLE, SLEEP, NAPPIES = (
    f"sensor.gouzi_{name}_jour"
    for name in ("repas", "sein", "biberon", "sommeil", "couches")
)
WEEK_DAYS = f"{attr(MEALS, 'week_days')}|int(0)"
MEASURES = ("temperature", "poids", "taille", "perimetre_cranien")


def decimal(number: str) -> str:
    """Écrire un nombre à la française, ou un tiret s'il manque."""
    return (
        f"{{% set n = {number} %}}{{{{ '–' if n is none else"
        " ('%g' % (n|float|round(1)))|replace('.', ',') ~ '\u2060' }}"
    )


def spell(value: str, unit: str) -> str:
    """Écrire une valeur : durée en minutes, volume ou nombre."""
    if unit == "min":
        return f"{{% if {value} is none %}}–{{% else %}}{span(value)}{{% endif %}}"
    if unit == "ml":
        return f"{{% if {value} is none %}}–{{% else %}}{{{{ {value}|round|int }}}} ml{{% endif %}}"
    return decimal(value)


def popup(name: str, title: str, icon: str, *cards: Card) -> Card:
    """Une fenêtre qui monte du bas de l'écran."""
    return {
        "type": "custom:bubble-card",
        "card_type": "pop-up",
        "hash": f"#{name}",
        "popup_mode": "fit-content",
        # Laisse la place de la barre du bas.
        "with_bottom_offset": True,
        "button_type": "name",
        "name": title,
        "icon": icon,
        "cards": list(cards),
        "styles": Block(".bubble-name { font-size: 20px; font-weight: 800; }\n"),
    }


def key_figure(value: str, text: str, entity: str) -> Card:
    """Un des chiffres clés au-dessus d'un graphique."""
    return button(
        value,
        "mdi:circle",
        text=text,
        entity=entity,
        columns=4,
        styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-creux); }
.bubble-icon-container { display: none !important; }
.bubble-name-container { margin: 0 !important; align-items: center; text-align: center; }
.bubble-name, .bubble-state { width: 100%; text-align: center; }
""",
    )


def plot(
    *series: tuple[str, str, str], unit: str = "", line: bool = False, decimals: int = 0
) -> Card:
    """Le graphique, dessiné par Statistics Graph Chart Card.

    Les valeurs viennent des statistiques que Gouzi calcule depuis sa base.
    """
    return {
        "type": "custom:statistics-graph-chart-card",
        "height": 220,
        "show_interval_picker": True,
        "interval_options": ["7D", "30D", "90D", "1Y"],
        "default_interval": "30D",
        "data_source": "statistics",
        "group_by": "date",
        # Au-delà d'un mois, une barre par semaine ou par mois : la moyenne par jour.
        "auto_scale_points": True,
        "auto_scale_rules": [
            {"up_to_hours": 800, "group_by": "date"},
            {"up_to_hours": 2400, "group_by": "week"},
            {"up_to_hours": 9000, "group_by": "month"},
        ],
        "datetime_format": "DD/MM",
        "show_legend": len(series) > 1,
        "stacked": len(series) > 1 and unit != "",
        "card_shadow": False,
        "card_border": False,
        **({} if line else {"lower_bound": 0}),
        "entities": [
            {
                "statistic_id": f"gouzi:{name}",
                "name": label,
                "unit": unit,
                "color": f"var(--gouzi-{color})",
                "graph_type": "line" if line else "bar",
                "aggregate_func": "avg",
                "decimals": decimals,
                "show_state": False,
            }
            for name, label, color in series
        ],
        "grid_options": {"columns": 12, "rows": "auto"},
    }


def day_chart(
    name: str,
    title: str,
    icon: str,
    entity: str,
    unit: str,
    chart: Card,
) -> Card:
    """Fenêtre d'un chiffre du jour : aujourd'hui, hier, moyenne et graphique."""
    return popup(
        f"graphique-{name}",
        title,
        icon,
        key_figure(spell(f"states('{entity}')", unit), "aujourd'hui", entity),
        key_figure(spell(attr(entity, "yesterday"), unit), "hier", entity),
        key_figure(spell(attr(entity, "week_average"), unit), "moyenne 7 j", entity),
        chart,
    )


def night_chart(
    name: str, title: str, icon: str, attribute: str, unit: str, chart: Card
) -> Card:
    """Fenêtre d'un chiffre de la nuit."""
    last = f"states('{NIGHT}')" if attribute == "sleep" else attr(NIGHT, attribute)
    return popup(
        f"graphique-{name}",
        title,
        icon,
        key_figure(spell(last, unit), "la nuit dernière", NIGHT) | HALF,
        key_figure(
            spell(attr(NIGHT, f"week_{attribute}"), unit), "moyenne 7 nuits", NIGHT
        )
        | HALF,
        chart,
    )


def measure_chart(name: str, title: str, icon: str, kind: str, unit: str) -> Card:
    """Fenêtre d'une mesure : la dernière, le graphique et un bouton pour ajouter."""
    entity = f"sensor.gouzi_{name}"
    noted = test(f"{attr(entity, 'started_at')} is not none")
    lines = plot(
        (name, title, "prune"),
        unit=unit,
        line=True,
        decimals=2 if kind == "weight" else 1,
    )
    if kind == "temperature":
        charts = [lines | {"visibility": [noted]}]
    else:
        # Selon l'âge dès que la date de naissance est connue, sinon par date.
        born = f"{attr(AGE, 'birth_date')} is not none"
        charts = [
            forms(curve=kind, visibility=[test(born)]),
            lines | {"visibility": [noted, test(f"not ({born})")]},
        ]
    return popup(
        f"graphique-{name}",
        title,
        icon,
        button(
            f"{{{{ ({attr(entity, 'text')} or '–') }}}}",
            icon,
            entity=entity,
            text=f"{{% if {attr(entity, 'started_at')} %}}"
            + hour(attr(entity, "started_at"))
            + f", {{{{ {attr(entity, 'author')} }}}}{{% else %}}pas encore noté{{% endif %}}",
        ),
        *charts,
        button("Ajouter", "mdi:plus", tap=go(f"#gouzi-mesure-{kind}")),
    )


HALF: Card = {"grid_options": {"columns": 6, "rows": 1}}
CHARTS: dict[str, Callable[[], Card]] = {
    "repas": lambda: day_chart(
        "repas",
        "Repas",
        "mdi:silverware-fork-knife",
        MEALS,
        "",
        plot(("repas", "Repas", "repas")),
    ),
    "couches": lambda: day_chart(
        "couches",
        "Couches",
        "mdi:human-baby-changing-table",
        NAPPIES,
        "",
        plot(("couches", "Couches", "couches")),
    ),
    "sommeil": lambda: day_chart(
        "sommeil",
        "Sommeil",
        "mdi:sleep",
        SLEEP,
        "min",
        plot(
            ("sommeil_nuit", "Nuit", "sommeil"),
            ("siestes", "Siestes", "sommeil-clair"),
            unit="h",
            decimals=1,
        ),
    ),
    "pipis": lambda: popup(
        "graphique-pipis",
        "Pipis et cacas",
        "mdi:water",
        plot(("pipis", "Pipis", "couches"), ("cacas", "Cacas", "couches-fonce")),
    ),
    "sein": lambda: day_chart(
        "sein",
        "Temps au sein",
        "mdi:mother-nurse",
        BREAST,
        "min",
        plot(
            ("sein_gauche", "Gauche", "repas"),
            ("sein_droit", "Droite", "repas-clair"),
            unit="min",
        ),
    ),
    "biberon": lambda: day_chart(
        "biberon",
        "Biberon",
        "mdi:baby-bottle-outline",
        BOTTLE,
        "ml",
        plot(("biberon", "Biberon", "repas"), unit="ml"),
    ),
    "nuit": lambda: night_chart(
        "nuit",
        "Sommeil de la nuit",
        "mdi:weather-night",
        "sleep",
        "min",
        plot(("nuit_sommeil", "Sommeil", "sommeil"), unit="h", decimals=1),
    ),
    "nuit-affilee": lambda: night_chart(
        "nuit-affilee",
        "Sommeil d'affilée",
        "mdi:sleep",
        "longest_sleep",
        "min",
        plot(("nuit_affilee", "D'affilée", "sommeil"), unit="h", decimals=1),
    ),
    "nuit-reveils": lambda: night_chart(
        "nuit-reveils",
        "Réveils la nuit",
        "mdi:weather-sunset-up",
        "wakings",
        "",
        plot(("nuit_reveils", "Réveils", "sommeil")),
    ),
    "nuit-sein": lambda: night_chart(
        "nuit-sein",
        "Au sein la nuit",
        "mdi:mother-nurse",
        "breast_minutes",
        "min",
        plot(("nuit_sein", "Au sein", "repas"), unit="min"),
    ),
    "nuit-biberon": lambda: night_chart(
        "nuit-biberon",
        "Biberon la nuit",
        "mdi:baby-bottle-outline",
        "bottle_ml",
        "ml",
        plot(("nuit_biberon", "Biberon", "repas"), unit="ml"),
    ),
    "temperature": lambda: measure_chart(
        "temperature", "Température", "mdi:thermometer", "temperature", "°C"
    ),
    "poids": lambda: measure_chart(
        "poids", "Poids", "mdi:scale-bathroom", "weight", "kg"
    ),
    "taille": lambda: measure_chart(
        "taille", "Taille", "mdi:human-male-height", "height", "cm"
    ),
    "perimetre_cranien": lambda: measure_chart(
        "perimetre_cranien", "Périmètre crânien", "mdi:tape-measure", "head", "cm"
    ),
}


def timeline() -> list[Card]:
    """La frise des dernières 24 heures : une ligne par domaine, et les heures."""

    def lane(name: str, key: str, domain: str, setting: str | None) -> Card:
        # Une couche ou un biberon n'a pas de durée : un trait d'au moins 1 %.
        bars = (
            f"{{% set lanes = {attr(JOURNAL, 'timeline')} or {{}} %}}"
            "{% set now_ = as_timestamp(now()) %}"
            "{% set ns = namespace(bars=[]) %}"
            f"{{% for start, end in lanes.get('{key}', []) %}}"
            "{% set a = [(start - now_ + 86400) / 864, 0]|max %}"
            "{% set b = [((end or now_) - now_ + 86400) / 864, a + 1]|max %}"
            "{% set a, b = [a, 99]|min, [b, 100]|min %}"
            "{% set ns.bars = ns.bars + ['linear-gradient(var(--gouzi-"
            + domain
            + "), var(--gouzi-"
            + domain
            + ")) ' ~ '%.2f'|format(a * 100 / (100 - (b - a)) if b - a < 100 else 0)"
            " ~ '% 0 / ' ~ '%.2f'|format(b - a) ~ '% 100% no-repeat'] %}"
            "{% endfor %}"
        )
        return button(
            name,
            "mdi:circle",
            text="{{ '' }}",
            entity=JOURNAL,
            tap=go("journal") | {"navigation_replace": True},
            visibility=[shown(setting)] if setting else [],
            styles=bars
            + """
ha-card { --bubble-button-main-background-color: transparent; }
.bubble-icon-container, .bubble-state { display: none !important; }
.bubble-button-card { align-items: flex-start !important; }
.bubble-name-container { margin: 0 !important; justify-content: flex-start; }
.bubble-name { font-size: 14px; line-height: 18px; font-weight: 500; }
.bubble-button-card-container { overflow: visible !important; border-radius: 0 !important; }
.bubble-button-card-container::after { content: ''; position: absolute; left: 0; right: 0; bottom: 2px; height: 28px; border-radius: 8px; background: {{ (ns.bars + ['var(--gouzi-carte)'])|join(', ') }}; }
""",
        )

    hours = [
        f"{{{{ (now() - timedelta(hours={back})).strftime('%H:%M') }}}}"
        for back in (24, 18, 12, 6)
    ]
    return [
        lane("Sommeil", "sleep", "sommeil", "sommeil"),
        lane("Repas", "meals", "repas", None),
        lane("Couches", "diapers", "couches", "couches"),
        row(
            [sub(text, show_background=False) for text in (*hours, "maintenant")],
            """\
ha-card { --bubble-sub-button-background-color: transparent; --bubble-sub-button-height: 20px; }
.bubble-container { height: 20px !important; }
.bubble-sub-button-bottom-container { margin: 0; width: 100%; }
.bubble-sub-button { font-size: 14px; padding: 0; color: var(--gouzi-encre-douce); }
""",
            grid_options={"columns": 12, "rows": "auto"},
        ),
    ]


def split(
    entity: str,
    first: tuple[str, str, str],
    second: tuple[str, str, str],
    setting: str,
    opens: str,
) -> Card:
    """Une barre partagée en deux, avec ses pourcentages."""
    (a, name_a, color_a), (b, name_b, color_b) = first, second
    share = (
        f"{{% set a, b = {attr(entity, f'week_{a}')}|float(0),"
        f" {attr(entity, f'week_{b}')}|float(0) %}}"
        "{% set part = (a * 100 / (a + b))|round|int if a + b else 0 %}"
    )
    return button(
        share + f"{name_a} {{{{ part }}}} %",
        "mdi:circle",
        text=share + f"{name_b} {{{{ 100 - part }}}} %",
        entity=entity,
        tap=graph(opens),
        visibility=[
            shown(setting),
            test(
                f"{attr(entity, f'week_{a}')}|float(0)"
                f" + {attr(entity, f'week_{b}')}|float(0) > 0"
            ),
        ],
        styles=share
        + f"""
ha-card {{ --bubble-button-main-background-color: transparent; }}
.bubble-icon-container {{ display: none !important; }}
.bubble-button-card {{ align-items: flex-start !important; }}
.bubble-name-container {{ margin: 0 !important; flex-direction: row !important; justify-content: space-between !important; align-items: flex-start !important; width: 100%; }}
.bubble-name, .bubble-state {{ flex: none; width: auto; font-size: 16px; line-height: 20px; font-weight: 600; color: var(--gouzi-encre); }}
.bubble-button-card-container {{ overflow: visible !important; border-radius: 0 !important; }}
.bubble-button-card-container::after {{ content: ''; position: absolute; left: 0; right: 0; bottom: 2px; height: 24px; border-radius: 12px; background: linear-gradient(90deg, var(--gouzi-{color_a}) calc({{{{ part }}}}% - 1px), var(--gouzi-fond) calc({{{{ part }}}}% - 1px) calc({{{{ part }}}}% + 1px), var(--gouzi-{color_b}) calc({{{{ part }}}}% + 1px)); }}
""",
    )


def averages(name: str, title: str, icon: str, period: str) -> Card:
    """Moyenne par jour et total d'une semaine ou d'un mois."""

    def average(
        entity: str, unit: str, text: str, icon: str, domain: str, opens: str,
        setting: str | None = None,
    ) -> Card:  # fmt: skip
        whole = attr(entity, f"{period}_total")
        amount = (
            f"{{{{ ({whole}|int(0) / 60)|round|int }}}} h"
            if unit == "min"
            else f"{{{{ {whole}|int(0) }}}}" + (" ml" if unit else "")
        )
        return total(
            entity,
            spell(attr(entity, f"{period}_average"), unit),
            f"{text}, total " + amount,
            icon,
            domain,
            setting,
            opens,
            columns=12,
        )

    def part(key: str, text: str, icon: str) -> Card:
        return total(
            SLEEP,
            spell(attr(SLEEP, f"{period}_{key}"), "min"),
            text,
            icon,
            "sommeil",
            "sommeil",
            "sommeil",
        )

    days = f"{attr(MEALS, f'{period}_days')}|int(0)"
    return popup(
        name,
        title,
        icon,
        average(MEALS, "", "repas", "mdi:silverware-fork-knife", "repas", "repas"),
        average(BREAST, "min", "au sein", "mdi:mother-nurse", "repas", "sein", "tetee"),
        average(
            BOTTLE,
            "ml",
            "biberon",
            "mdi:baby-bottle-outline",
            "repas",
            "biberon",
            "biberon",
        ),
        average(
            NAPPIES,
            "",
            "couches",
            "mdi:human-baby-changing-table",
            "couches",
            "couches",
            "couches",
        ),
        average(
            SLEEP, "min", "de sommeil", "mdi:sleep", "sommeil", "sommeil", "sommeil"
        ),
        part("night", "de nuit", "mdi:weather-night"),
        part("nap", "de sieste", "mdi:weather-sunny"),
        {
            "type": "markdown",
            "text_only": True,
            "content": f"{{% set d = {days} %}}"
            "{{ 'Calculé sur ' ~ d ~ (' jours notés' if d > 1 else ' jour noté')"
            ' ~ ", sans compter aujourd\'hui." if d'
            " else 'Les moyennes arrivent demain, après un premier jour complet.' }}",
            "grid_options": {"columns": 12, "rows": "auto"},
        },
    )


# Mêmes tranches d'âge, dans le même ordre, que `sleep_guide.py`.
SLEEP_AGES = (
    "0 à 2 mois",
    "2 à 4 mois",
    "4 à 8 mois",
    "8 à 12 mois",
    "12 à 15 mois",
    "15 mois à 3 ans",
    "3 à 5 ans",
    "5 ans",
)
GUIDE_INDEX = attr(AGE, "sleep_guide_index")


def sleep_guide(index: str) -> str:
    """Préparer `total` et `nap`, les repères d'une tranche d'âge, en toutes lettres."""
    return (
        "{% macro h(m) %}{{ m // 60 }} h{{ ' %02d' % (m % 60) if m % 60 }}{% endmacro %}"
        f"{{% set i = {index} %}}"
        f"{{% set guides = {attr(AGE, 'sleep_guide')} or [] %}}"
        "{% set g = guides[i] if i is not none and i < guides|length else none %}"
        "{% set total = h(g.total[0]) ~ ' à ' ~ h(g.total[1]) if g else '' %}"
        "{% set nap = h(g.nap[0]) ~ ' à ' ~ h(g.nap[1]) if g and g.nap else '' %}"
    )


def sleep_line() -> Card:
    """Le repère de sommeil à l'âge du bébé. Le toucher ouvre le tableau."""
    guide = sleep_guide(GUIDE_INDEX)
    return button(
        guide
        + "{{ 'Repère indicatif à cet âge :' if g else 'Repères de sommeil par âge' }}",
        "mdi:chevron-right",
        text=guide + "{{ total ~ ' par 24 h' if g else 'à titre indicatif' }}",
        entity=AGE,
        tap=go("#reperes-sommeil"),
        rows=1.2,
        visibility=[shown("sommeil")],
        styles=guide
        + """
ha-card { --bubble-button-main-background-color: transparent; --bubble-button-icon-background-color: transparent; }
.bubble-icon-container { order: 2; margin: 0 !important; }
.bubble-icon { color: var(--gouzi-encre-douce) !important; }
.bubble-name-container { margin: 0 0 0 60px !important; }
.bubble-name { font-size: 15px; line-height: 20px; font-weight: 400; color: var(--gouzi-encre-douce); }
.bubble-state { font-size: 15px; line-height: 20px; {% if g %}font-weight: 700; color: var(--gouzi-encre);{% endif %} }
{% if g %}.bubble-state::after { content: "{{ 'souvent sans sieste' if not nap else 'dont ' ~ nap ~ (' si sieste' if i == 6 else ' de sieste') }}"; display: block; font-weight: 400; color: var(--gouzi-encre-douce); }{% endif %}
""",
    )


def sleep_table() -> Card:
    """Le tableau des repères de sommeil, avec l'âge du bébé en couleur."""

    def line(index: int, name: str) -> Card:
        guide = sleep_guide(str(index))
        return button(
            name,
            "mdi:circle",
            text=guide + "{{ total }}",
            entity=AGE,
            rows=0.8,
            styles=guide
            + f"{{% set mine = {GUIDE_INDEX} == {index} %}}"
            + """
ha-card { --bubble-button-main-background-color: {{ 'var(--gouzi-sommeil-voile)' if mine else 'transparent' }}; }
.bubble-icon-container { display: none !important; }
.bubble-name-container { margin: 0 14px !important; flex-direction: row !important; justify-content: space-between !important; align-items: center !important; width: 100%; }
.bubble-name, .bubble-state { flex: none; width: auto; font-size: 17px; line-height: 20px; color: var(--gouzi-{{ 'sommeil-encre' if mine else 'encre' }}); }
.bubble-name { font-weight: {{ 700 if mine else 500 }}; }
.bubble-state { font-weight: 700; text-align: right; }
.bubble-state::after { content: "{{ 'souvent sans sieste' if not nap else ('si sieste : ' if i == 6 else 'siestes : ') ~ nap }}"; display: block; font-size: 14px; font-weight: 400; }
{% if mine %}.bubble-name::after { content: \""""
            + age()
            + """\"; display: block; font-size: 14px; font-weight: 500; }{% endif %}
""",
        )

    def text(content: str) -> Card:
        return {
            "type": "markdown",
            "text_only": True,
            "content": content,
            "grid_options": {"columns": 12, "rows": "auto"},
        }

    return popup(
        "reperes-sommeil",
        "Repères de sommeil",
        "mdi:sleep",
        text("Sommeil total par 24 h, dont les siestes."),
        *(line(index, name) for index, name in enumerate(SLEEP_AGES)),
        text(
            "Repères indicatifs : les besoins varient beaucoup d'un bébé à l'autre."
            " Total : moyenne entre « Le Grand guide du sommeil de mon bébé » et le"
            " ministère de la Santé. Siestes : moyenne entre ce livre et des études."
        ),
    )


def synthese() -> list[Card]:
    """Les chiffres du jour, comparés à la veille."""

    def value(name: str) -> str:
        return f"states('sensor.gouzi_{name}')"

    def before(name: str) -> str:
        return attr(f"sensor.gouzi_{name}", "yesterday")

    def number(name: str, unit: str = "") -> str:
        return f"{{{{ {value(name)}|int(0) }}}}{unit}"

    def yesterday(name: str, unit: str = "") -> str:
        return f"hier {{{{ {before(name)}|int(0) }}}}{unit}"

    diapers, sleep = "sensor.gouzi_couches_jour", "sensor.gouzi_sommeil_jour"

    logged = [shown("resume_nuit"), test(f"not {attr(NIGHT, 'empty')}")]
    return [
        heading("Aujourd'hui"),
        total(
            "sensor.gouzi_repas_jour",
            number("repas_jour"),
            "repas, " + yesterday("repas_jour"),
            "mdi:silverware-fork-knife",
            "repas",
            None,
            "repas",
        ),
        total(
            diapers,
            number("couches_jour"),
            "couches, " + yesterday("couches_jour"),
            "mdi:human-baby-changing-table",
            "couches",
            "couches",
            "couches",
        ),
        total(
            diapers,
            count(diapers, "pees", "pipi") + ", " + count(diapers, "poops", "caca"),
            "mixte compte pour les deux",
            "mdi:water",
            "couches",
            "couches",
            "pipis",
            columns=12,
        ),
        total(
            "sensor.gouzi_sein_jour",
            span(value("sein_jour")),
            "au sein, hier " + span(before("sein_jour")),
            "mdi:mother-nurse",
            "repas",
            "tetee",
            "sein",
            columns=12,
        ),
        total(
            "sensor.gouzi_biberon_jour",
            number("biberon_jour", " ml"),
            "biberon, " + yesterday("biberon_jour"),
            "mdi:baby-bottle-outline",
            "repas",
            "biberon",
            "biberon",
            columns=12,
        ),
        total(
            sleep,
            span(value("sommeil_jour")),
            "de sommeil, hier " + span(before("sommeil_jour")),
            "mdi:sleep",
            "sommeil",
            "sommeil",
            "sommeil",
            columns=12,
        ),
        sleep_line(),
        total(
            sleep,
            span(attr(sleep, "night")),
            "de nuit",
            "mdi:weather-night",
            "sommeil",
            "sommeil",
            "sommeil",
        ),
        total(
            sleep,
            span(attr(sleep, "nap")),
            "de sieste",
            "mdi:weather-sunny",
            "sommeil",
            "sommeil",
            "sommeil",
        ),
        to_check(),
        heading("La nuit dernière", visibility=logged),
        night(visibility=logged, tap=graph("nuit")),
        total(
            NIGHT,
            span(attr(NIGHT, "longest_sleep")),
            "d'affilée",
            "mdi:sleep",
            "sommeil",
            None,
            "nuit-affilee",
        )
        | {"visibility": logged},
        total(
            NIGHT,
            f"{{{{ {attr(NIGHT, 'wakings')}|int(0) }}}}",
            f"{{{{ 'réveils' if {attr(NIGHT, 'wakings')}|int(0) > 1 else 'réveil' }}}}",
            "mdi:weather-sunset-up",
            "sommeil",
            None,
            "nuit-reveils",
        )
        | {"visibility": logged},
        total(
            NIGHT,
            span(attr(NIGHT, "breast_minutes")),
            "au sein",
            "mdi:mother-nurse",
            "repas",
            None,
            "nuit-sein",
        )
        | {"visibility": [*logged, shown("tetee")]},
        total(
            NIGHT,
            f"{{{{ {attr(NIGHT, 'bottle_ml')}|int(0) }}}} ml",
            "biberon",
            "mdi:baby-bottle-outline",
            "repas",
            None,
            "nuit-biberon",
        )
        | {"visibility": [*logged, shown("biberon")]},
        heading("Dernières 24 heures"),
        *timeline(),
        heading("Répartition sur 7 jours", visibility=[test(f"{WEEK_DAYS} > 0")]),
        split(
            BREAST,
            ("left", "Gauche", "repas"),
            ("right", "Droite", "repas-clair"),
            "tetee",
            "sein",
        ),
        split(
            SLEEP,
            ("night", "Nuit", "sommeil"),
            ("nap", "Siestes", "sommeil-clair"),
            "sommeil",
            "sommeil",
        ),
        heading("Moyennes et totaux"),
        button(
            "Semaine",
            "mdi:calendar-week",
            text="sur 7 jours",
            tap=go("#semaine"),
            columns=6,
        ),
        button(
            "Mois",
            "mdi:calendar-month",
            text="sur 30 jours",
            tap=go("#mois"),
            columns=6,
        ),
        forms("album"),
        undo(),
        sleep_table(),
        averages("semaine", "Moyennes, 7 jours", "mdi:calendar-week", "week"),
        averages("mois", "Moyennes, 30 jours", "mdi:calendar-month", "month"),
        *(chart() for name, chart in CHARTS.items() if name not in MEASURES),
        navigation("Synthèse"),
    ]


def reglages() -> list[Card]:
    """Les réglages, en cartes natives. Gouzi refuse la tierce personne."""

    def rows(title: str, *items: tuple[str, str]) -> Card:
        return {
            "type": "entities",
            "title": title,
            "show_header_toggle": False,
            "entities": [{"entity": entity, "name": name} for entity, name in items],
            "grid_options": {"columns": 12},
        }

    return [
        forms("identity", "doctors", "favorites", "trash"),
        button(
            "Le cordon est tombé",
            "mdi:bandage",
            text=hour(attr(CORD, "started_at")) + ", supprimer pour revenir",
            entity=CORD,
            tap=go("#gouzi-cordon"),
            visibility=[when(CORD, "off")],
        ),
        rows(
            "Biberon",
            *(
                (f"number.gouzi_biberon_{i}", f"{name} bouton")
                for i, name in enumerate(
                    ("Premier", "Deuxième", "Troisième", "Quatrième"), 1
                )
            ),
        ),
        rows(
            "Sommeil",
            ("time.gouzi_nuit_debut", "Début de la nuit"),
            ("time.gouzi_nuit_fin", "Fin de la nuit"),
            ("switch.gouzi_tetee_termine_dodo", "Une tétée termine le dodo"),
            (
                "switch.gouzi_tummy_time_termine_dodo",
                "Un tummy time termine le dodo",
            ),
        ),
        rows("Diversification", (DIVERSIFICATION, "Bouton « Repas solide »")),
        rows(
            "Données affichées",
            (f"{SHOW}tetee", "Tétée"),
            (f"{SHOW}biberon", "Biberon"),
            (f"{SHOW}couches", "Couches"),
            (f"{SHOW}sommeil", "Sommeil"),
            (f"{SHOW}vitamine_d", "Vitamine D"),
            (f"{SHOW}bain", "Bain"),
            (f"{SHOW}tummy_time", "Tummy time"),
            (f"{SHOW}medicaments", "Médicaments et vaccins"),
            (f"{SHOW}mesures", "Mesures"),
            (f"{SHOW}notes", "Notes"),
            (f"{SHOW}visites", "Visites chez le médecin"),
        ),
        rows(
            "Vues affichées",
            (f"{SHOW}soins", "Soins"),
            (f"{SHOW}journal", "Journal"),
            (f"{SHOW}synthese", "Synthèse"),
            (f"{SHOW}relais", "Relais"),
            (f"{SHOW}resume_nuit", "Résumé de la nuit"),
        ),
        button(
            "Exporter",
            "mdi:export",
            text="crée deux fichiers dans gouzi_exports",
            entity=JOURNAL,
            tap=act("exporter"),
        ),
        navigation("Réglages"),
    ]


def secours() -> list[Card]:
    """L'essentiel sans Bubble Card, au cas où une mise à jour la casserait."""

    def press(
        name: str, icon: str, tap: Card, *conditions: Card, columns: int = 6
    ) -> Card:
        return {
            "type": "button",
            "name": name,
            "icon": icon,
            "tap_action": tap,
            "grid_options": {"columns": columns, "rows": 2},
            "visibility": list(conditions),
        }

    def state(entity: str, name: str) -> Card:
        return {
            "type": "tile",
            "entity": entity,
            "name": name,
            "grid_options": {"columns": 12, "rows": 1},
        }

    feeding, idle = unless(TIMER, "none"), when(TIMER, "none")
    return [
        {
            "type": "markdown",
            "content": "Vue de secours, si les boutons habituels ne s'affichent plus.",
            "grid_options": {"columns": 12},
        },
        state(MEAL, "Dernier repas"),
        state(TIMER, "Tétée"),
        state(SIDE, "Côté proposé"),
        press(
            "Démarrer la tétée",
            "mdi:mother-nurse",
            act("demarrer", type="breastfeeding"),
            idle,
            columns=12,
        ),
        press("Changer de côté", "mdi:swap-horizontal", act("changer_cote"), feeding),
        press("Pause", "mdi:pause", act("pause"), feeding, unless(TIMER, "paused")),
        press("Reprendre", "mdi:play", act("reprendre"), when(TIMER, "paused")),
        press(
            "Fin de la tétée",
            "mdi:stop",
            act("terminer", type="breastfeeding"),
            feeding,
            columns=12,
        ),
        state(ASLEEP, "Sommeil"),
        press(
            "Dodo",
            "mdi:sleep",
            act("demarrer", type="sleep"),
            when(ASLEEP, "off"),
            columns=12,
        ),
        press(
            "Réveil",
            "mdi:weather-sunny",
            act("terminer", type="sleep"),
            when(ASLEEP, "on"),
            columns=12,
        ),
        *(
            press(
                f"Biberon {i}",
                "mdi:baby-bottle-outline",
                act("enregistrer", type="bottle", preset=i),
                columns=3,
            )
            for i in range(1, 5)
        ),
        *(
            press(
                name, icon, act("enregistrer", type="diaper", subtype=kind), columns=3
            )
            for name, icon, kind in DIAPERS
        ),
        press("Vitamine D", "mdi:pill", act("enregistrer", type="vitamin_d")),
        press("Annuler", "mdi:undo", act("annuler")),
    ]


def build() -> str:
    """Écrire le dashboard entier."""
    # La flèche du haut ramène toujours à Saisir.
    hidden = {"subview": True, "back_path": SAISIR}
    dashboard = {
        "title": "Bébé",
        "views": [
            # La maison est tout à gauche. HA ouvre la première vue quand on arrive
            # par la barre latérale : la carte mène alors à Saisir.
            view(
                "Accueil",
                "accueil",
                [forms(home=True)],
                icon="mdi:home-outline",
            ),
            view("Bébé", "saisir", saisir(), icon="mdi:baby-face-outline"),
            view("Soins", "soins", soins(), **hidden),
            view("Journal", "journal", journal(), **hidden),
            view("Synthèse", "synthese", synthese(), **hidden),
            view("Réglages", "reglages", reglages(), **hidden),
            # Un onglet de HA y mène, sans dépendre de Bubble Card.
            view("Secours", "secours", secours(), icon="mdi:lifebuoy"),
        ],
    }
    return HEADER + yaml.dump(
        dashboard, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=1000
    )


if __name__ == "__main__":
    TARGET.write_text(build(), encoding="utf-8")
