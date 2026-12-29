"""Traces from a request to its deliveries. None of this needs a collector."""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import httpx
import pytest
from opentelemetry import trace
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import telemetry
from app.db.models import Event
from app.receiver import main as receiver
from app.worker import main as worker

TRACE_ID = "0af7651916cd43dd8448eb211c80319c"
CALLER = f"00-{TRACE_ID}-b7ad6b7169203331-01"
EVENT = {"event_type": "order.created", "payload": {"n": 1}}


@pytest.fixture
def no_provider(monkeypatch):
    """A program can set its provider once. This lets every test have its own."""
    monkeypatch.delenv("OTEL_SDK_DISABLED")
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", raising=False)
    monkeypatch.setattr(trace, "_TRACER_PROVIDER", None)
    monkeypatch.setattr(
        trace, "set_tracer_provider", lambda provider: monkeypatch.setattr(trace, "_TRACER_PROVIDER", provider)
    )
    yield
    SQLAlchemyInstrumentor().uninstrument()


@pytest.fixture
def spans(database, no_provider):
    """Tracing is on: `exported` is what leaves the process, `raw` what was collected."""
    exported, raw = InMemorySpanExporter(), InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(telemetry.AllowListExporter(exported)))
    provider.add_span_processor(SimpleSpanProcessor(raw))
    telemetry.instrument_database(database.kw["bind"], provider)
    trace.set_tracer_provider(provider)
    return SimpleNamespace(exported=exported.get_finished_spans, raw=raw.get_finished_spans)


def deliver(answer):
    """Claims and sends what is due, as run_worker does. Returns the requests."""
    requests = []

    def receive(request):
        requests.append(request)
        return answer(request)

    with httpx.Client(transport=httpx.MockTransport(receive)) as client:
        telemetry.instrument_client(client)
        for claim in worker.claim_events():
            worker.deliver_event(*claim, client=client)
    return requests


def ok(_request):
    return httpx.Response(204)


def named(spans, name):
    return [span for span in spans.exported() if span.name == name]


def test_one_trace_from_the_request_to_the_destination(client, spans):
    response = client.post("/v1/events", json=EVENT, headers={"traceparent": CALLER})
    assert response.status_code == 202
    (request,) = deliver(ok)

    (server,), (accept,), (claim,), (delivery,), (outbound,) = (
        named(spans, name)
        for name in ("POST /v1/events", "relaygrid.accept", "relaygrid.claim", "relaygrid.deliver", "POST")
    )
    assert {f"{span.context.trace_id:032x}" for span in spans.exported()} == {TRACE_ID}
    assert f"{server.parent.span_id:016x}" == CALLER.split("-")[2]
    assert accept.parent.span_id == server.context.span_id
    assert claim.parent.span_id == delivery.parent.span_id == accept.context.span_id
    assert outbound.parent.span_id == delivery.context.span_id
    assert request.headers["traceparent"] == f"00-{TRACE_ID}-{outbound.context.span_id:016x}-01"

    event_id = response.json()["id"]
    assert dict(accept.attributes) == {"relaygrid.event.id": event_id}
    assert dict(claim.attributes) == {"relaygrid.event.id": event_id, "relaygrid.attempt.number": 1}
    assert dict(delivery.attributes) == {
        "relaygrid.event.id": event_id,
        "relaygrid.attempt.number": 1,
        "relaygrid.delivery.outcome": "delivered",
    }
    assert outbound.attributes["http.response.status_code"] == 204
    assert outbound.attributes["server.address"] == "127.0.0.1"


@pytest.mark.parametrize("header", [None, "nonsense", f"00-{'0' * 32}-b7ad6b7169203331-01"])
def test_a_trace_starts_here_without_a_usable_header(client, spans, header):
    client.post("/v1/events", json=EVENT, headers={"traceparent": header} if header else {})
    deliver(ok)

    (server,), (delivery,) = named(spans, "POST /v1/events"), named(spans, "relaygrid.deliver")
    assert server.parent is None
    assert delivery.context.trace_id == server.context.trace_id


def test_the_caller_decides_that_a_trace_is_not_sampled(client, spans):
    client.post("/v1/events", json=EVENT, headers={"traceparent": CALLER[:-2] + "00"})
    (request,) = deliver(ok)

    assert spans.raw() == ()
    assert request.headers["traceparent"].startswith(f"00-{TRACE_ID}-")
    assert request.headers["traceparent"].endswith("-00")


def test_a_retry_continues_the_trace_and_a_replay_links_to_it(client, spans, monkeypatch):
    monkeypatch.setattr(worker, "retry_delay", lambda _attempt: 0)
    event_id = client.post("/v1/events", json=EVENT, headers={"traceparent": CALLER}).json()["id"]
    deliver(lambda _request: httpx.Response(503))
    deliver(ok)
    replay_id = client.post(f"/v1/events/{event_id}/replay").json()["id"]
    deliver(ok)

    first, second, replayed = named(spans, "relaygrid.deliver")
    assert first.context.trace_id == second.context.trace_id == int(TRACE_ID, 16)
    assert [span.attributes["relaygrid.attempt.number"] for span in (first, second)] == [1, 2]
    assert first.attributes["relaygrid.delivery.outcome"] == "retry_scheduled"
    assert (first.status.status_code, second.status.status_code) == (StatusCode.ERROR, StatusCode.UNSET)

    original, replay = named(spans, "relaygrid.accept")
    assert replay.attributes["relaygrid.event.id"] == replay_id
    assert replay.context.trace_id == replayed.context.trace_id != original.context.trace_id
    assert [link.context.span_id for link in replay.links] == [original.context.span_id]
    assert original.links == ()


def test_nothing_private_is_exported(client, spans, database, monkeypatch):
    monkeypatch.setenv("RELAYGRID_API_KEY", "secret-key")
    monkeypatch.setattr(worker, "DELIVERY_URL", "https://secret-user:secret-pass@hooks.example/secret-path?t=secret-token")
    body = {"event_type": "secret-type", "payload": {"card": "secret-payload"}}
    headers = {"X-API-Key": "secret-key", "Idempotency-Key": "secret-idempotency", "User-Agent": "secret-agent"}

    def refuse(request):
        raise httpx.ConnectError(f"no route to {request.url}")

    for answer in (ok, lambda _request: httpx.Response(400, text="secret-answer"), refuse):
        with database() as db:
            for event in db.scalars(select(Event)):
                db.delete(event)
            db.commit()
        assert client.post("/v1/events?note=secret-query", json=body, headers=headers).status_code == 202
        assert client.get("/v1/events?event_type=secret-type", headers=headers).json()["total"] == 1
        deliver(answer)
    # PostgreSQL quotes the key in this error.
    with database() as db, pytest.raises(IntegrityError):
        receiver.save_event(db, Event(**body, idempotency_key="secret-idempotency"))

    exported = "".join(span.to_json() for span in spans.exported())
    collected = "".join(span.to_json() for span in spans.raw())
    assert "secret" not in exported
    # Without the filter they would be in there.
    assert "secret-query" in collected and "secret-path" in collected and "secret-token" in collected
    for span in spans.exported():
        assert set(span.attributes) <= telemetry.EXPORTED_ATTRIBUTES
        assert span.events == () and span.status.description is None
    assert {span.attributes.get("error.type") for span in spans.exported()} >= {"400", "ConnectError", "IntegrityError"}


def test_health_checks_and_an_idle_worker_leave_no_spans(client, spans):
    assert client.get("/health").status_code == client.get("/ready").status_code == 200
    assert worker.claim_events() == []
    assert spans.raw() == ()


@pytest.mark.parametrize(
    "settings", [{}, {"OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:4318", "OTEL_SDK_DISABLED": "true"}]
)
def test_tracing_is_off_by_default(client, database, no_provider, monkeypatch, settings):
    for name, value in settings.items():
        monkeypatch.setenv(name, value)

    assert telemetry.start("relaygrid-test") is None
    client.post("/v1/events", json=EVENT, headers={"traceparent": CALLER})
    (request,) = deliver(ok)

    assert "traceparent" not in request.headers
    with database() as db:
        assert db.scalars(select(Event.traceparent)).all() == [None]


class Collector(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.received.append((self.path, body))
        self.send_response(self.server.status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args):
        pass


@pytest.fixture
def collector(no_provider, monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), Collector)
    server.received, server.status = [], 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TIMEOUT", "1")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_COMPRESSION", "none")
    yield server
    server.shutdown()
    server.server_close()


def test_spans_are_sent_to_the_configured_endpoint(client, collector):
    provider = telemetry.start("relaygrid-test")
    client.post("/v1/events", json=EVENT, headers={"traceparent": CALLER})
    provider.shutdown()

    ((path, body),) = collector.received
    (resource,) = ExportTraceServiceRequest.FromString(body).resource_spans
    assert path == "/v1/traces"
    assert {attribute.key: attribute.value.string_value for attribute in resource.resource.attributes}[
        "service.name"
    ] == "relaygrid-test"
    names = {span.name for scope in resource.scope_spans for span in scope.spans}
    assert names >= {"POST /v1/events", "relaygrid.accept"}


@pytest.mark.parametrize("problem", ["error", "offline"])
def test_a_broken_collector_does_not_stop_events(client, database, collector, problem):
    provider = telemetry.start("relaygrid-test")
    if problem == "error":
        collector.status = 500
    else:
        collector.shutdown()
        collector.server_close()

    assert client.post("/v1/events", json=EVENT).status_code == 202
    assert len(deliver(ok)) == 1
    provider.shutdown()

    with database() as db:
        assert db.scalars(select(Event.status)).all() == ["delivered"]


def test_a_broken_setting_does_not_stop_the_api(client, collector, monkeypatch, caplog):
    monkeypatch.setenv("OTEL_BSP_MAX_QUEUE_SIZE", "1")
    monkeypatch.setenv("OTEL_BSP_MAX_EXPORT_BATCH_SIZE", "512")

    assert telemetry.start("relaygrid-test") is None
    assert "tracing_setup_failed" in caplog.text
    assert not telemetry.enabled()
    assert client.post("/v1/events", json=EVENT).status_code == 202
