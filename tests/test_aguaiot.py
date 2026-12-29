"""Test the aguaiot class."""

import json
import logging
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.helpers import (
    AguaIOTConnectionError,
    AguaIOTError,
    AguaIOTUnauthorized,
    AguaIOTUpdateError,
    aguaiot,
)


class FakeDevice:
    """Device stub which fails or succeeds on every update."""

    def __init__(self, name, fail=False):
        self.name = name
        self.fail = fail
        self.updated = False

    async def update(self):
        if self.fail:
            raise AguaIOTUpdateError(f"Failed to update {self.name}")
        self.updated = True


class TestHeaders:
    def test_default_headers(self, aguaiot_mock):
        headers = aguaiot_mock._headers()
        assert headers["id_brand"] == "1"
        assert headers["customer_code"] == "000000"
        assert headers["Accept"] == "application/json, text/javascript, */*; q=0.01"
        assert headers["Content-Type"] == "application/json"
        assert "brand" not in headers

    def test_brand_in_headers(self):
        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
            brand_id="2",
            brand="superior",
        )
        headers = inst._headers()
        assert headers["id_brand"] == "2"
        assert headers["brand"] == "superior"

    def test_brand_id_defaults_to_one(self):
        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
            brand="superior",
        )
        headers = inst._headers()
        assert headers["id_brand"] == "1"
        assert headers["brand"] == "superior"


class TestInit:
    def test_default_values(self):
        inst = aguaiot(
            api_url="https://example.com",
            customer_code="123456",
            email="user@example.com",
            password="secret",
            unique_id="abc-123",
        )
        assert inst.api_url == "https://example.com"
        assert inst.customer_code == "123456"
        assert inst.email == "user@example.com"
        assert inst.unique_id == "abc-123"
        assert inst.token is None
        assert inst.devices == []
        assert inst.air_temp_fix is False
        assert inst.language == "ENG"
        assert inst.http_timeout == 30
        assert inst.buffer_read_timeout == 30

    def test_custom_values(self):
        inst = aguaiot(
            api_url="https://custom.com/",
            customer_code="999999",
            email="a@b.com",
            password="pass",
            unique_id="id",
            air_temp_fix=True,
            language="ITA",
            http_timeout=60,
            buffer_read_timeout=45,
        )
        assert inst.api_url == "https://custom.com"
        assert inst.air_temp_fix is True
        assert inst.language == "ITA"
        assert inst.http_timeout == 60
        assert inst.buffer_read_timeout == 45

    def test_url_strips_trailing_slash(self):
        inst = aguaiot("https://test.com/", "000", "a@b.com", "p", "id")
        assert inst.api_url == "https://test.com"


@pytest.fixture
def cloud_http_mock():
    """Create a cloud client without creating an HTTP connection."""
    return aguaiot(
        "https://example.com",
        "000000",
        "test@example.com",
        "synthetic-password",
        "test-uuid",
        async_client=AsyncMock(),
    )


class TestConnectFlow:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("status", [400, 401, 500])
    async def test_register_app_id_http_error(self, cloud_http_mock, status):
        cloud_http_mock.async_client.post.return_value = SimpleNamespace(
            status_code=status
        )

        with pytest.raises(AguaIOTError) as err:
            await cloud_http_mock.register_app_id()

        assert not isinstance(err.value, AguaIOTUnauthorized)
        assert f"HTTP {status}" in str(err.value)

    @pytest.mark.asyncio
    async def test_register_app_id_success(self, cloud_http_mock):
        cloud_http_mock.async_client.post.return_value = SimpleNamespace(
            status_code=201
        )

        assert await cloud_http_mock.register_app_id() is True

    @pytest.mark.asyncio
    async def test_login_success(self):
        import time

        import jwt

        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
        )

        future_exp = int(time.time()) + 3600
        token = jwt.encode(
            {"exp": future_exp},
            "synthetic-test-signing-key-with-adequate-length",
            algorithm="HS256",
        )

        mock_response = AsyncMock()
        mock_response.status_code = 200
        mock_response.json = MagicMock(
            return_value={
                "token": token,
                "refresh_token": "refresh-123",
            }
        )
        mock_response.text = "OK"

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.return_value = mock_response

        inst.async_client = mock_client

        result = await inst.login()
        assert result is True
        assert inst.token == token
        assert inst.refresh_token == "refresh-123"
        assert inst.token_expires == future_exp

    @pytest.mark.asyncio
    async def test_login_unauthorized(self):
        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
        )

        mock_response = AsyncMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.return_value = mock_response

        inst.async_client = mock_client

        with pytest.raises(AguaIOTUnauthorized):
            await inst.login()


class TestUpdate:
    @pytest.mark.asyncio
    async def test_failing_device_raises_error(self, aguaiot_mock):
        aguaiot_mock.devices = [FakeDevice("failing", fail=True)]

        with pytest.raises(AguaIOTUpdateError):
            await aguaiot_mock.update()

    @pytest.mark.asyncio
    async def test_failing_device_does_not_stop_other_devices(self, aguaiot_mock):
        working = FakeDevice("working")
        aguaiot_mock.devices = [FakeDevice("failing", fail=True), working]

        await aguaiot_mock.update()

        assert working.updated is True

    @pytest.mark.asyncio
    async def test_all_devices_failing_raises_error(self, aguaiot_mock):
        aguaiot_mock.devices = [
            FakeDevice("failing-1", fail=True),
            FakeDevice("failing-2", fail=True),
        ]

        with pytest.raises(AguaIOTUpdateError):
            await aguaiot_mock.update()

    @pytest.mark.asyncio
    async def test_no_devices_does_not_raise_error(self, aguaiot_mock):
        aguaiot_mock.devices = []

        await aguaiot_mock.update()


class TestHttpClient:
    """Exercise the component with a real HTTP client transport.

    The component imports ``httpx`` at module level.  Home Assistant aliases that
    name to ``httpx2`` on newer releases, while older releases use ``httpx``.
    These tests import ``httpx`` lazily, after ``tests.helpers`` has installed
    the alias, so both setups exercise the same code path.
    """

    @pytest.mark.asyncio
    async def test_login_over_http_client(self):
        import time

        import httpx
        import jwt

        token = jwt.encode(
            {"exp": int(time.time()) + 3600},
            "test-secret-key-that-is-at-least-32-bytes-long",
            algorithm="HS256",
        )
        captured = {}

        async def handler(request):
            captured["method"] = request.method
            captured["url"] = str(request.url)
            captured["authorization"] = request.headers.get("Authorization")
            captured["local"] = request.headers.get("local")
            captured["payload"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={"token": token, "refresh_token": "refresh-123"},
            )

        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
            async_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )

        try:
            assert await inst.login() is True
        finally:
            await inst.async_client.aclose()

        assert captured["method"] == "POST"
        assert captured["url"] == "https://example.com/userLogin"
        assert captured["authorization"] == "test-uuid"
        assert captured["local"] == "true"
        assert captured["payload"] == {
            "email": "test@example.com",
            "password": "test",
        }
        assert inst.token == token
        assert inst.refresh_token == "refresh-123"
        assert inst.token_expires > time.time()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("method", "expected_url", "expected_payload"),
        [
            ("GET", "https://example.com/deviceList?id=1", {}),
            ("POST", "https://example.com/deviceList", {"id": "1"}),
        ],
    )
    async def test_handle_webcall_over_http_client(
        self, method, expected_url, expected_payload
    ):
        import time

        import httpx

        captured = {}

        async def handler(request):
            captured["method"] = request.method
            captured["url"] = str(request.url)
            captured["authorization"] = request.headers.get("Authorization")
            captured["local"] = request.headers.get("local")
            captured["payload"] = json.loads(request.content) if request.content else {}
            return httpx.Response(200, json={"result": "ok"})

        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
            async_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        inst.token = "token-123"
        inst.refresh_token = "refresh-123"
        inst.token_expires = time.time() + 3600

        try:
            result = await inst.handle_webcall(
                method, "https://example.com/deviceList", {"id": "1"}
            )
        finally:
            await inst.async_client.aclose()

        assert result == {"result": "ok"}
        assert captured["method"] == method
        assert captured["url"] == expected_url
        assert captured["authorization"] == "token-123"
        assert captured["local"] == "false"
        assert captured["payload"] == expected_payload

    @pytest.mark.asyncio
    async def test_handle_webcall_transport_error(self):
        import time

        import httpx

        async def handler(request):
            raise httpx.ConnectError("connection refused")

        inst = aguaiot(
            api_url="https://example.com",
            customer_code="000000",
            email="test@example.com",
            password="test",
            unique_id="test-uuid",
            async_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        inst.token = "token-123"
        inst.refresh_token = "refresh-123"
        inst.token_expires = time.time() + 3600

        try:
            with pytest.raises(AguaIOTConnectionError):
                await inst.handle_webcall("GET", "https://example.com/deviceList", {})
        finally:
            await inst.async_client.aclose()


def _cloud_token(expires):
    import jwt

    return jwt.encode(
        {"exp": expires},
        "synthetic-test-signing-key-with-adequate-length",
        algorithm="HS256",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("retry_status", [200, 401])
async def test_cloud_request_recovers_once_after_401(cloud_http_mock, retry_status):
    import httpx

    cloud_http_mock.token = "initial-access-token"
    cloud_http_mock.token_expires = time.time() + 120
    cloud_http_mock.refresh_token = "initial-refresh-token"
    new_token = _cloud_token(int(time.time()) + 600)
    cloud_http_mock.async_client.post.return_value = httpx.Response(
        201, json={"token": new_token, "refresh_token": "rotated-refresh-token"}
    )
    cloud_http_mock.async_client.get.side_effect = [
        httpx.Response(401),
        httpx.Response(retry_status, json={"result": "ok"}),
    ]

    async def request():
        return await cloud_http_mock.handle_webcall(
            "GET", "https://example.com/deviceList", {}
        )

    if retry_status == 200:
        assert await request() == {"result": "ok"}
    else:
        with pytest.raises(AguaIOTUnauthorized):
            await request()

    assert cloud_http_mock.async_client.post.await_count == 1
    assert cloud_http_mock.async_client.get.await_count == 2
    assert [
        call.kwargs["headers"]["Authorization"]
        for call in cloud_http_mock.async_client.get.await_args_list
    ] == ["initial-access-token", new_token]
    assert cloud_http_mock.refresh_token == "rotated-refresh-token"


@pytest.mark.asyncio
async def test_cloud_login_server_error_keeps_credentials_distinct(cloud_http_mock):
    import httpx

    cloud_http_mock.async_client.post.return_value = httpx.Response(500)

    with pytest.raises(AguaIOTError, match="HTTP 500") as err:
        await cloud_http_mock.login()

    assert not isinstance(err.value, AguaIOTUnauthorized)


@pytest.mark.asyncio
async def test_cloud_refresh_uses_login_for_expired_refresh_credentials(
    cloud_http_mock,
):
    import httpx

    token = _cloud_token(int(time.time()) + 600)
    cloud_http_mock.refresh_token = "old-refresh-token"
    cloud_http_mock.async_client.post.side_effect = [
        httpx.Response(401),
        httpx.Response(
            200, json={"token": token, "refresh_token": "new-refresh-token"}
        ),
    ]

    assert await cloud_http_mock.do_refresh_token() is True

    assert cloud_http_mock.token == token
    assert cloud_http_mock.refresh_token == "new-refresh-token"
    assert [
        call.args[0].rsplit("/", 1)[-1]
        for call in cloud_http_mock.async_client.post.await_args_list
    ] == ["refreshToken", "userLogin"]


@pytest.mark.asyncio
async def test_cloud_debug_logs_exclude_request_and_response_data(
    cloud_http_mock, caplog
):
    import httpx

    caplog.set_level(logging.DEBUG, logger=type(cloud_http_mock).__module__)
    token = _cloud_token(int(time.time()) + 600)
    refreshed_token = _cloud_token(int(time.time()) + 1200)
    refresh_token = "synthetic-refresh-token"
    cloud_http_mock.async_client.post.side_effect = [
        httpx.Response(201, text="synthetic-registration-body"),
        httpx.Response(200, json={"token": token, "refresh_token": refresh_token}),
        httpx.Response(201, json={"token": refreshed_token}),
        httpx.Response(200, json={"data": "synthetic-response-payload"}),
    ]

    await cloud_http_mock.register_app_id()
    await cloud_http_mock.login()
    await cloud_http_mock.do_refresh_token()
    await cloud_http_mock.handle_webcall(
        "POST",
        "https://example.com/deviceJobStatus/synthetic-job-id",
        {"data": "synthetic-request-payload"},
    )

    assert "token refresh: HTTP 201" in caplog.text
    for private_value in (
        cloud_http_mock.unique_id,
        cloud_http_mock.email,
        cloud_http_mock.password,
        token,
        refreshed_token,
        refresh_token,
        "synthetic-registration-body",
        "synthetic-job-id",
        "synthetic-request-payload",
        "synthetic-response-payload",
    ):
        assert private_value not in caplog.text


@pytest.mark.asyncio
async def test_cloud_can_close_owned_http_client():
    client = aguaiot("https://example.com", "000", "test@example.com", "test", "id")

    assert not client.async_client.is_closed
    await client.close()
    assert client.async_client.is_closed


@pytest.mark.asyncio
async def test_cloud_reuses_injected_client_without_closing_it():
    import httpx

    token = _cloud_token(int(time.time()) + 600)

    async def handle_request(request):
        if request.url.path == "/appSignup":
            return httpx.Response(201)
        return httpx.Response(200, json={"token": token, "refresh_token": "test-token"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle_request)) as http:
        client = aguaiot(
            "https://example.com",
            "000",
            "test@example.com",
            "test",
            "id",
            async_client=http,
        )

        assert await client.register_app_id()
        assert await client.login()
        await client.close()
        assert not http.is_closed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        False,
        {
            "jobAnswerStatus": "completed",
            "jobAnswerData": {"Items": [1, 2], "Values": [3]},
        },
        {
            "jobAnswerStatus": "completed",
            "jobAnswerData": {"Items": [1], "Values": [2, 3]},
        },
        {
            "jobAnswerStatus": "completed",
            "jobAnswerData": {"Items": [1], "Values": "3"},
        },
        {
            "jobAnswerStatus": "completed",
            "jobAnswerData": {"Items": [], "Values": []},
        },
        {
            "jobAnswerStatus": "completed",
            "jobAnswerData": {"Items": [1], "Values": [None]},
        },
    ],
)
async def test_cloud_buffer_bad_response_is_an_update_error(cloud_http_mock, response):
    cloud_http_mock.handle_webcall = AsyncMock(
        side_effect=[{"idRequest": "job"}, response]
    )
    device = SimpleNamespace(id_device="device", id_product="model")

    with pytest.raises(AguaIOTUpdateError):
        await cloud_http_mock._fetch_device_information(device)
