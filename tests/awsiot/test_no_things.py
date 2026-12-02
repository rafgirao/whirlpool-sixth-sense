"""Accounts without AWS IoT appliances should not connect to MQTT."""

import logging
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
from aiointercept import aiointercept

from tests.awsiot.mocks import (
    FakeMqttClient,
    make_mqtt_factory,
    mock_aws_http_api,
    patch_aws_manager_mqtt,
)
from whirlpool.auth import Auth
from whirlpool.awsiot.appliancesmanager import AppliancesManager as AwsAppliancesManager
from whirlpool.awsiot.auth import Auth as AwsAuth
from whirlpool.awsiot.things import Things
from whirlpool.backendselector import BackendSelector


@pytest.mark.parametrize("status", [200, 404])
async def test_connect_without_things_skips_mqtt(
    auth: Auth,
    backend_selector: BackendSelector,
    client_session_fixture: aiohttp.ClientSession,
    aiointercept_mock: aiointercept,
    caplog: pytest.LogCaptureFixture,
    status: int,
) -> None:
    mock_aws_http_api(aiointercept_mock, backend_selector, [], things_status=status)
    holder: dict[str, FakeMqttClient] = {}
    mqtt_factory = make_mqtt_factory({}, {}, holder)

    with patch_aws_manager_mqtt(mqtt_factory):
        manager = AwsAppliancesManager(auth, client_session_fixture, lambda: None)
        with patch.object(
            holder["client"], "connect", new_callable=AsyncMock
        ) as connect:
            connect.return_value = False
            result = await manager.connect()

    assert result is False
    assert not [record for record in caplog.records if record.levelno >= logging.ERROR]
    connect.assert_not_called()
    assert manager.all_appliances == {}


@pytest.mark.parametrize(
    ("status", "expected_level"),
    [(404, logging.DEBUG), (403, logging.ERROR), (500, logging.ERROR)],
)
async def test_list_things_response_logging(
    auth: Auth,
    backend_selector: BackendSelector,
    client_session_fixture: aiohttp.ClientSession,
    aiointercept_mock: aiointercept,
    caplog: pytest.LogCaptureFixture,
    status: int,
    expected_level: int,
) -> None:
    mock_aws_http_api(aiointercept_mock, backend_selector, [], things_status=status)
    things = Things(AwsAuth(auth, client_session_fixture), client_session_fixture)

    with caplog.at_level(logging.DEBUG, logger="whirlpool.awsiot.things"):
        assert await things.list_things() == []

    records = [
        record for record in caplog.records if record.name == "whirlpool.awsiot.things"
    ]
    assert len(records) == 1
    assert records[0].levelno == expected_level
