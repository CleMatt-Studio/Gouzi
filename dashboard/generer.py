"""Génère `bebe.yaml`, le dashboard que Gouzi installe dans Home Assistant.

Lancer `python dashboard/generer.py` après une modification. Le YAML répète les
mêmes styles dans chaque carte ; ce fichier ne les écrit qu'une fois.
"""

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
# Dashboard « Bébé » de Gouzi : Bubble Card 3.4.3, carte Gouzi et cartes natives.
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
SHOW = "switch.gouzi_afficher_"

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
    """Aller à une vue, ou ouvrir un formulaire."""
    return {"action": "navigate", "navigation_path": path}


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
    return {"type": "custom:gouzi-card", "buttons": list(buttons), **more}


def tile(entity: str, delay: str, text: str, domain: str, setting: str | None) -> Card:
    """Un délai écoulé depuis la dernière saisie."""
    return button(
        delay,
        "mdi:circle",
        text=text,
        entity=entity,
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
    return row(
        [
            sub(name, icon, go(path), content_layout="icon-top")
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


def saisir() -> list[Card]:
    """Tout ce qui se note en un appui."""
    age = (
        f"{{% set d = states('{AGE}')|int(-1) %}}"
        "{% if d >= 0 %}{{ d ~ (' jour' if d < 2 else ' jours') if d < 14"
        " else d // 7 ~ ' sem.' if d < 61"
        " else (d / 30.44)|int ~ ' mois' }}{% endif %}"
    )
    header = heading(f"{{{{ {attr(AGE, 'baby_name')} or 'Gouzi' }}}}") | {
        "icon": "mdi:baby-face-outline",
        "sub_button": [
            sub(age, show_background=False),
            # L'adresse racine ouvre le dashboard par défaut de chaque compte.
            sub(
                "Accueil",
                "mdi:home-outline",
                go("/"),
                show_background=False,
                css_class="accueil",
            )
            | {"show_name": False},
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
.accueil, .reglages {{ width: 48px; min-width: 48px; height: 48px; padding: 0; justify-content: center; }}
.accueil .bubble-sub-button-icon, .reglages .bubble-sub-button-icon {{ display: flex !important; --mdc-icon-size: 24px; color: var(--gouzi-encre-douce); }}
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
        ),
        styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-repas); --bubble-button-icon-background-color: var(--gouzi-on-repas); --bubble-sub-button-background-color: transparent; }
.bubble-icon { color: var(--gouzi-repas) !important; }
.bubble-name, .bubble-state { color: var(--gouzi-on-repas); }
.bubble-name { font-size: 48px; line-height: 52px; }
.bubble-container { height: 152px !important; }
.bubble-wrapper .bubble-content-container { margin-top: 8px; min-height: 80px; }
.bubble-sub-button { color: var(--gouzi-on-repas); font-size: 18px; font-weight: 700; border: 2px solid var(--gouzi-on-repas); }
.fin { background: var(--gouzi-on-repas) !important; color: var(--gouzi-repas) !important; }
""",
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
        styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-sommeil); --bubble-button-icon-background-color: var(--gouzi-on-sommeil); }
.bubble-icon { color: var(--gouzi-sommeil) !important; }
.bubble-name, .bubble-state { color: var(--gouzi-on-sommeil); }
""",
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
    relay = f"{{% set r = (({attr(JOURNAL, 'relay')} or {{}}).get(user)) %}}"
    # Toujours là, même sans nouveauté : les boutons ne bougent pas après un appui.
    handover = button(
        relay + "Relais{% if r %} : {{ r.count }} à lire{% endif %}",
        "mdi:account-switch-outline",
        entity=JOURNAL,
        text=relay + "{{ r.text if r else 'rien depuis votre dernière saisie' }}",
        tap=go("#gouzi-relais"),
        visibility=[shown("relais")],
        styles="""\
.bubble-state { overflow: hidden; text-overflow: ellipsis; white-space: nowrap !important; }
""",
    )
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
        ),
        tile(
            DIAPER,
            since(f"states('{DIAPER}')"),
            "dernière couche",
            "couches",
            "couches",
        ),
        tile(
            ASLEEP,
            since(attr(ASLEEP, "since")),
            f"{{{{ 'dort depuis' if is_state('{ASLEEP}', 'on') else 'éveillé depuis' }}}}",
            "sommeil",
            "sommeil",
        ),
        handover,
        timer,
        start,
        bottle,
        diapers,
        sleep,
        wake,
        vitamin,
        forms("past"),
        undo(),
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
    """Soins, médicaments, mesures et notes."""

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

    def measure(name: str, icon: str, object_id: str, kind: str) -> Card:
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
            tap=go(f"#gouzi-mesure-{kind}"),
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
            styles="""\
ha-card { --bubble-button-main-background-color: var(--gouzi-prune); --bubble-button-icon-background-color: var(--gouzi-on-prune); }
.bubble-icon { color: var(--gouzi-prune) !important; }
.bubble-name, .bubble-state { color: var(--gouzi-on-prune); }
""",
        ),
        heading("Médicaments", visibility=[shown("medicaments")]),
        *(favorite(index) for index in range(6)),
        forms("medicine", visibility=[shown("medicaments")]),
        heading("Mesures", visibility=[shown("mesures")]),
        measure("temp.", "mdi:thermometer", "temperature", "temperature"),
        measure("poids", "mdi:scale-bathroom", "poids", "weight"),
        measure("taille", "mdi:human-male-height", "taille", "height"),
        measure("crâne", "mdi:tape-measure", "perimetre_cranien", "head"),
        heading("Notes", visibility=[shown("notes")]),
        # Cette carte ouvre aussi les mesures et les détails : toujours présente.
        forms("note", "past"),
        undo(),
        navigation("Soins"),
    ]


def total(
    entity: str,
    name: str,
    text: str,
    icon: str,
    domain: str,
    setting: str | None,
    *,
    columns: int = 6,
) -> Card:
    """Un chiffre du jour."""
    return button(
        name,
        icon,
        text=text,
        entity=entity,
        domain=domain,
        columns=columns,
        visibility=[shown(setting)] if setting else [],
        styles=f"""\
ha-card {{ --bubble-button-main-background-color: var(--gouzi-carte); }}
.bubble-name {{ font-size: 24px; line-height: 28px; color: var(--gouzi-{domain}-encre); }}
""",
    )


def journal() -> list[Card]:
    """Les dernières saisies, puis les jours plus anciens."""
    entries = f"({attr(JOURNAL, 'entries')} or [])"
    count = 8

    def line(index: int) -> Card:
        entry = f"{{% set e = {entries}[{index}] if {entries}|length > {index} %}}"
        domain = (
            "{% set d = {'breastfeeding': 'repas', 'bottle': 'repas',"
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
        ),
        total(
            diapers,
            number("couches_jour"),
            "couches, " + yesterday("couches_jour"),
            "mdi:human-baby-changing-table",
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
            columns=12,
        ),
        total(
            "sensor.gouzi_sein_jour",
            span(value("sein_jour")),
            "au sein, hier " + span(before("sein_jour")),
            "mdi:mother-nurse",
            "repas",
            "tetee",
            columns=12,
        ),
        total(
            "sensor.gouzi_biberon_jour",
            number("biberon_jour", " ml"),
            "biberon, " + yesterday("biberon_jour"),
            "mdi:baby-bottle-outline",
            "repas",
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
            columns=12,
        ),
        total(
            sleep,
            span(attr(sleep, "night")),
            "de nuit",
            "mdi:weather-night",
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
        ),
        button(
            f"{{{{ {attr('sensor.gouzi_repas_jour', 'to_check')} }}}} à vérifier",
            "mdi:alert-circle-outline",
            text="durée trop longue, à corriger dans le journal",
            entity="sensor.gouzi_repas_jour",
            tap=go("journal"),
            visibility=[
                {
                    "condition": "template",
                    "value_template": f"{{{{ {attr('sensor.gouzi_repas_jour', 'to_check')}|int(0) > 0 }}}}",
                }
            ],
        ),
        heading("La nuit dernière", visibility=logged),
        night(visibility=logged),
        total(
            NIGHT,
            span(attr(NIGHT, "longest_sleep")),
            "d'affilée",
            "mdi:sleep",
            "sommeil",
            None,
        )
        | {"visibility": logged},
        total(
            NIGHT,
            f"{{{{ {attr(NIGHT, 'wakings')}|int(0) }}}}",
            f"{{{{ 'réveils' if {attr(NIGHT, 'wakings')}|int(0) > 1 else 'réveil' }}}}",
            "mdi:weather-sunset-up",
            "sommeil",
            None,
        )
        | {"visibility": logged},
        total(
            NIGHT,
            span(attr(NIGHT, "breast_minutes")),
            "au sein",
            "mdi:mother-nurse",
            "repas",
            None,
        )
        | {"visibility": [*logged, shown("tetee")]},
        total(
            NIGHT,
            f"{{{{ {attr(NIGHT, 'bottle_ml')}|int(0) }}}} ml",
            "biberon",
            "mdi:baby-bottle-outline",
            "repas",
            None,
        )
        | {"visibility": [*logged, shown("biberon")]},
        undo(),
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
        forms("identity", "favorites", "trash"),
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
        ),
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
        press("Vitamine D", "mdi:pill", act("enregistrer", type="vitamin_d")),
        press("Annuler", "mdi:undo", act("annuler")),
    ]


def build() -> str:
    """Écrire le dashboard entier."""
    hidden = {"subview": True}
    dashboard = {
        "title": "Bébé",
        "views": [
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
