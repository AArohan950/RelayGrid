"""Exercise the example command with HTTP requests handled entirely in memory."""

import json
import runpy

import httpx
import pytest


@pytest.mark.parametrize(
    "configured_url,api_key,expected_url",
    [
        (None, None, "http://127.0.0.1:8001/v1/events"),
        (
            "https://relaygrid.invalid/ingest",
            "fixture-key",
            "https://relaygrid.invalid/ingest",
        ),
        ("https://relaygrid.invalid/ingest", "", "https://relaygrid.invalid/ingest"),
    ],
)
def test_example_sender_success(
    monkeypatch, capsys, configured_url, api_key, expected_url
):
    monkeypatch.delenv("RELAYGRID_INGEST_URL", raising=False)
    monkeypatch.delenv("RELAYGRID_API_KEY", raising=False)
    if configured_url is not None:
        monkeypatch.setenv("RELAYGRID_INGEST_URL", configured_url)
    if api_key is not None:
        monkeypatch.setenv("RELAYGRID_API_KEY", api_key)

    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(202, json={"id": "fixture-event", "status": "pending"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(httpx, "post", client.post)
        runpy.run_module("app.sender.main", run_name="__main__")

    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == expected_url
    assert json.loads(request.content) == {
        "event_type": "payment.succeeded",
        "payload": {
            "payment_id": "pay_456",
            "amount": 1500,
            "currency": "INR",
        },
    }
    assert request.headers["Idempotency-Key"] == "example-payment-pay_456"
    assert request.headers.get("X-API-Key") == (api_key or None)
    assert capsys.readouterr().out == "Event accepted: fixture-event (pending)\n"


@pytest.mark.parametrize("status_code", [401, 503])
def test_example_sender_reports_rejected_response(monkeypatch, capsys, status_code):
    monkeypatch.setenv("RELAYGRID_INGEST_URL", "https://relaygrid.invalid/ingest")
    monkeypatch.delenv("RELAYGRID_API_KEY", raising=False)
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(status_code, json={"detail": "rejected"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        monkeypatch.setattr(httpx, "post", client.post)
        runpy.run_module("app.sender.main", run_name="__main__")

    assert len(requests) == 1
    output = capsys.readouterr().out
    assert output.startswith("Event submission failed:")
    assert str(status_code) in output
    assert "Event accepted" not in output
