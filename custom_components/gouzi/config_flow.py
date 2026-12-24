"""Fenêtre d'installation de Gouzi."""

from datetime import date
from typing import Any, override

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util

from .const import CONF_BABY_NAME, CONF_BIRTH_DATE, CONF_DAD_USER, CONF_MUM_USER, DOMAIN


class GouziConfigFlow(ConfigFlow, domain=DOMAIN):
    """Demander qui est bébé et qui sont ses parents."""

    VERSION = 1

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Afficher le formulaire, puis créer l'intégration."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                # Le titre reste « Gouzi » : HA l'écrit dans ses journaux techniques.
                return self.async_create_entry(
                    title="Gouzi",
                    data={
                        **user_input,
                        CONF_BABY_NAME: user_input[CONF_BABY_NAME].strip(),
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                await self._async_schema(), user_input
            ),
            errors=errors,
        )

    async def _async_schema(self) -> probatio.Schema:
        """Construire le formulaire avec les comptes de cette maison."""
        accounts = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=user.id, label=user.name or user.id)
                    for user in await self.hass.auth.async_get_users()
                    if user.is_active and not user.system_generated
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
                sort=True,
            )
        )
        return probatio.Schema(
            {
                probatio.Required(CONF_BABY_NAME): selector.TextSelector(),
                probatio.Optional(CONF_BIRTH_DATE): selector.DateSelector(),
                probatio.Optional(CONF_DAD_USER): accounts,
                probatio.Optional(CONF_MUM_USER): accounts,
            }
        )


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    """Renvoyer les erreurs du formulaire, champ par champ."""
    errors: dict[str, str] = {}
    if not user_input[CONF_BABY_NAME].strip():
        errors[CONF_BABY_NAME] = "name_required"

    birth_date = user_input.get(CONF_BIRTH_DATE)
    if birth_date and date.fromisoformat(birth_date) > dt_util.now().date():
        errors[CONF_BIRTH_DATE] = "birth_date_in_future"

    dad = user_input.get(CONF_DAD_USER)
    if dad and dad == user_input.get(CONF_MUM_USER):
        errors[CONF_MUM_USER] = "same_account"
    return errors
