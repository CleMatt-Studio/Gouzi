"""Tests de la fenêtre d'installation."""

from datetime import timedelta
from typing import Any

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, MockUser

from custom_components.gouzi.const import (
    CONF_BABY_NAME,
    CONF_BIRTH_DATE,
    CONF_DAD_USER,
    CONF_MUM_USER,
    DOMAIN,
)


@pytest.fixture
def accounts(hass: HomeAssistant) -> dict[str, str]:
    """Créer deux comptes fictifs."""
    return {
        name: MockUser(id=name, name=name).add_to_hass(hass).id
        for name in ("parent_a", "parent_b")
    }


async def _submit(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any]:
    """Ouvrir le formulaire et l'envoyer."""
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert form["type"] is FlowResultType.FORM
    assert form["errors"] == {}
    result = await hass.config_entries.flow.async_configure(form["flow_id"], data)
    await hass.async_block_till_done()
    return result


async def test_full_install(hass: HomeAssistant, accounts: dict[str, str]) -> None:
    """Une installation complète garde toutes les réponses."""
    data = {
        CONF_BABY_NAME: "  Bébé test ",
        CONF_BIRTH_DATE: dt_util.now().date().isoformat(),
        CONF_DAD_USER: accounts["parent_a"],
        CONF_MUM_USER: accounts["parent_b"],
    }
    result = await _submit(hass, data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Gouzi"
    assert result["data"] == {**data, CONF_BABY_NAME: "Bébé test"}


async def test_name_is_enough(hass: HomeAssistant) -> None:
    """Le nom suffit, par exemple avant la naissance."""
    result = await _submit(hass, {CONF_BABY_NAME: "Bébé test"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_BABY_NAME: "Bébé test"}


@pytest.mark.parametrize(
    ("changes", "errors"),
    [
        ({CONF_BABY_NAME: "   "}, {CONF_BABY_NAME: "name_required"}),
        ({CONF_BIRTH_DATE: "demain"}, {CONF_BIRTH_DATE: "birth_date_in_future"}),
        (
            {CONF_DAD_USER: "parent_a", CONF_MUM_USER: "parent_a"},
            {CONF_MUM_USER: "same_account"},
        ),
    ],
)
async def test_errors_can_be_fixed(
    hass: HomeAssistant,
    accounts: dict[str, str],
    changes: dict[str, str],
    errors: dict[str, str],
) -> None:
    """Une erreur s'affiche sur le bon champ, puis se corrige."""
    if CONF_BIRTH_DATE in changes:
        tomorrow = dt_util.now().date() + timedelta(days=1)
        changes = {CONF_BIRTH_DATE: tomorrow.isoformat()}
    result = await _submit(hass, {CONF_BABY_NAME: "Bébé test", **changes})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_BABY_NAME: "Bébé test"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_only_real_accounts_are_offered(
    hass: HomeAssistant, accounts: dict[str, str]
) -> None:
    """Les comptes techniques ou désactivés ne sont pas proposés."""
    MockUser(id="systeme", name="Système", system_generated=True).add_to_hass(hass)
    MockUser(id="ancien", name="Ancien", is_active=False).add_to_hass(hass)
    form = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    selector = form["data_schema"].schema[CONF_DAD_USER]
    offered = {option["value"] for option in selector.config["options"]}
    assert set(accounts.values()) <= offered
    assert not offered & {"systeme", "ancien"}


async def test_second_install_is_refused(hass: HomeAssistant) -> None:
    """Gouzi ne s'installe qu'une fois."""
    MockConfigEntry(domain=DOMAIN).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"
