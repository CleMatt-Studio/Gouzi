"""Téléchargement des PDF, réservé aux parents.

La carte demande à HA une adresse signée et de courte durée : le téléphone peut
alors télécharger le fichier sans montrer de mot de passe. Rien n'est gardé sur le
disque.
"""

from collections.abc import Callable
from datetime import date
from http import HTTPStatus

from aiohttp import web

from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .documents import album_pdf, visit_pdf
from .documents.style import Words
from .runtime import Gouzi, find_gouzi
from .settings import is_parent
from .store import EntryNotFoundError

_TEXTS = f"component.{DOMAIN}.selector.pdf.options."


class GouziPdfView(HomeAssistantView):
    """Donne un PDF, dessiné au moment où on le demande."""

    url = "/api/gouzi/pdf/{name}"
    extra_urls = ["/api/gouzi/pdf/{name}/{choice}"]
    name = "api:gouzi:pdf"

    async def get(
        self, request: web.Request, name: str, choice: str | None = None
    ) -> web.Response:
        """Dessiner et envoyer un PDF."""
        hass = request.app[KEY_HASS]
        try:
            gouzi = find_gouzi(hass)
        except ServiceValidationError:
            return self.json_message("not_loaded", HTTPStatus.SERVICE_UNAVAILABLE)
        if not is_parent(request[KEY_HASS_USER], gouzi.settings):
            return self.json_message("parents_only", HTTPStatus.FORBIDDEN)

        language = hass.config.language
        texts = await async_get_translations(hass, language, "selector", [DOMAIN])
        words = Words(
            texts={
                key.removeprefix(_TEXTS): text
                for key, text in texts.items()
                if key.startswith(_TEXTS)
            },
            language=language,
        )
        if (draw := _drawing(gouzi, name, choice, words)) is None:
            return self.json_message("not_found", HTTPStatus.NOT_FOUND)
        try:
            body = await hass.async_add_executor_job(draw)
        except EntryNotFoundError:
            return self.json_message("entry_not_found", HTTPStatus.NOT_FOUND)
        # Sans le nom du bébé : ce nom de fichier passe par les journaux du téléphone.
        file = f"gouzi-{words(f'file_{name}')}-{dt_util.now():%Y-%m-%d}.pdf"
        return web.Response(
            body=body,
            content_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{file}"',
                "Cache-Control": "no-store",
            },
        )


def _drawing(
    gouzi: Gouzi, name: str, choice: str | None, words: Words
) -> Callable[[], bytes] | None:
    """Trouver quoi dessiner, ou rien si l'adresse ne veut rien dire."""
    now, time_zone = dt_util.utcnow(), dt_util.get_default_time_zone()
    baby, store, settings = gouzi.baby, gouzi.store, gouzi.settings
    if name == "visit":
        return lambda: visit_pdf(store, baby, choice, settings, words, now, time_zone)
    if name == "album" and choice in (None, "year") and baby.birth_date:
        born, display = date.fromisoformat(baby.birth_date), gouzi.display
        if born <= now.astimezone(time_zone).date():
            return lambda: album_pdf(
                store,
                baby,
                born,
                display,
                words,
                now,
                time_zone,
                first_year=choice == "year",
            )
    return None
