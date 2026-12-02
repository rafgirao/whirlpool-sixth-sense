import asyncio

import pytest
from aiointercept import aiointercept

from tests import ACCOUNT_ID
from whirlpool.appliancesmanager import AppliancesManager
from whirlpool.auth import Auth
from whirlpool.backendselector import BackendSelector
from whirlpool.httpapi import appliancesmanager as http_appliancesmanager


@pytest.mark.usefixtures("appliances_manager")
async def test_fetch_appliances_calls_owned_and_shared_methods(
    auth: Auth,
    backend_selector: BackendSelector,
    aiointercept_mock: aiointercept,
):
    headers = auth.create_headers()
    shared_headers = {**headers, "WP-CLIENT-BRAND": backend_selector.brand.name}

    aiointercept_mock.assert_called_with(
        backend_selector.get_owned_appliances_url(ACCOUNT_ID),
        "GET",
        headers=headers,
    )

    aiointercept_mock.assert_called_with(
        backend_selector.shared_appliances_url, "GET", headers=shared_headers
    )


async def test_keepalive_periodically_fetches_an_appliance(
    appliances_manager: AppliancesManager,
    backend_selector: BackendSelector,
    aiointercept_mock: aiointercept,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(http_appliancesmanager, "KEEPALIVE_INTERVAL_SECONDS", 0.01)
    http_manager = appliances_manager._http_appliances_manager

    mocks = {
        said: aiointercept_mock.get(
            backend_selector.get_appliance_data_url(said), payload={}, repeat=True
        )
        for said in http_manager.all_appliances
    }
    kept_alive_mock = mocks[next(iter(http_manager.all_appliances))]

    # Restart the listener so the patched keepalive interval takes effect.
    await http_manager.stop_event_listener()
    await http_manager.start_event_listener()
    count_after_start = kept_alive_mock.call_count

    await asyncio.sleep(0.05)
    assert kept_alive_mock.call_count > count_after_start


async def test_keepalive_stops_with_event_listener(
    appliances_manager: AppliancesManager,
    backend_selector: BackendSelector,
    aiointercept_mock: aiointercept,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(http_appliancesmanager, "KEEPALIVE_INTERVAL_SECONDS", 0.01)
    http_manager = appliances_manager._http_appliances_manager

    mocks = {
        said: aiointercept_mock.get(
            backend_selector.get_appliance_data_url(said), payload={}, repeat=True
        )
        for said in http_manager.all_appliances
    }
    kept_alive_mock = mocks[next(iter(http_manager.all_appliances))]

    await http_manager.stop_event_listener()
    await http_manager.start_event_listener()
    await http_manager.stop_event_listener()

    count_after_stop = kept_alive_mock.call_count
    await asyncio.sleep(0.05)
    assert kept_alive_mock.call_count == count_after_stop


async def test_vesta_range_is_added_as_oven(appliances_manager: AppliancesManager):
    # Freestanding US ranges (e.g. WFE975H0HZ) report the same OvenUpperCavity_*
    # and KitchenTimer* attributes as the ovens already supported.
    http_manager = appliances_manager._http_appliances_manager

    http_manager._add_appliance(
        {
            "SAID": "SAIDVESTA1",
            "APPLIANCE_NAME": "Range",
            "CATEGORY_NAME": "Cooking",
            "MODEL_NO": "WFE975H0HZ",
            "SERIAL": "000000000000",
            "DATA_MODEL_KEY": "DDM_COOKING_VESTA_V1",
        }
    )

    assert "SAIDVESTA1" in [oven.said for oven in http_manager.ovens]
