# RelayGrid

**Reliable webhook delivery infrastructure for modern applications.**

RelayGrid is an open-source webhook delivery infrastructure project designed to help applications reliably send, process, and track webhook events.

It provides persistent event storage, asynchronous delivery, delivery status tracking, and a foundation for retry handling and distributed worker processing.

## Live Demo

**[Open RelayGrid Dashboard](https://relaygrid-frontend.vercel.app/)**

The frontend prototype is publicly accessible. It currently uses sample data and simulated interactions. Backend integration for dashboard features is in progress.

![RelayGrid Dashboard](frontend/public/relaygrid-dashboard.png)




## Why RelayGrid?

Webhook delivery is not always reliable. Receiving endpoints can become unavailable, networks can fail, and requests can time out.

RelayGrid aims to address these challenges through:

- Durable event persistence.
- Asynchronous webhook delivery.
- Delivery status tracking.
- Retry scheduling.
- Concurrent event processing.
- Event listing, delivery attempt history, inspection, and replay.

## Architecture

```text
        Application
             |
             v
       FastAPI Ingestion
             |
             v
          PostgreSQL
        (Persistent Events)
             |
             v
      Background Worker
             |
             v
      HTTP Webhook Target
             |
       +-----+-----+
       |           |
    Success      Failure
       |           |
    Delivered    Retry
```

## Tech Stack

| Component | Technology |
|---|---|
| Backend API | FastAPI |
| Language | Python |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| HTTP Client | HTTPX |
| Containerization | Docker |
| Frontend | Next.js, React, TypeScript |
| Styling | Tailwind CSS, Custom CSS |
| Charts | Recharts |
| Deployment | Vercel |

## Current Features

- Event ingestion through REST API.
- PostgreSQL-backed event persistence.
- JSONB payload storage.
- Background webhook delivery.
- Delivery attempt tracking.
- Basic exponential retry scheduling.
- Concurrent event claiming using PostgreSQL row locks.

## API

### Submit an event

`POST /v1/events`

Example request:

```json
{
  "event_type": "payment.succeeded",
  "payload": {
    "payment_id": "pay_123",
    "amount": 500,
    "currency": "INR"
  }
}
```

### Health check

`GET /health`

Returns API and database connectivity status.

### Example responses and errors

All examples target a local API instance running on `http://127.0.0.1:8001`.
Include `-H "X-API-Key: <your-api-key>"` only when `RELAYGRID_API_KEY` is configured.
Responses include an `X-Request-ID` header (echoing a valid incoming `X-Request-ID` or generating a new UUID).

#### Create an event (`POST /v1/events`)

```bash
curl -i -X POST http://127.0.0.1:8001/v1/events \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: pay-123-attempt-1" \
  -H "X-Request-ID: req-001" \
  -d '{"event_type":"payment.succeeded","payload":{"payment_id":"pay_123","amount":500,"currency":"INR"}}'
```

First request returns `202 Accepted` with header `X-Request-ID: req-001`:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_type": "payment.succeeded",
  "payload": {
    "payment_id": "pay_123",
    "amount": 500,
    "currency": "INR"
  },
  "status": "pending",
  "attempts": 0,
  "created_at": "2026-12-29T05:00:00Z",
  "delivered_at": null,
  "next_attempt_at": null,
  "last_error": null,
  "request_id": "req-001"
}
```

#### Idempotent retry (`POST /v1/events`)

Repeating the same `Idempotency-Key` (valid format: `[A-Za-z0-9._:-]{1,255}`) returns `200 OK` with the original stored event instead of creating a duplicate:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "event_type": "payment.succeeded",
  "payload": {
    "payment_id": "pay_123",
    "amount": 500,
    "currency": "INR"
  },
  "status": "pending",
  "attempts": 0,
  "created_at": "2026-12-29T05:00:00Z",
  "delivered_at": null,
  "next_attempt_at": null,
  "last_error": null,
  "request_id": "req-001"
}
```

#### Delivery attempts (`GET /v1/events/{event_id}/attempts`)

```bash
curl -s http://127.0.0.1:8001/v1/events/550e8400-e29b-41d4-a716-446655440000/attempts
```

Returns `200 OK` with an array of `AttemptResponse` records ordered by `attempt_number`:

```json
[
  {
    "id": "7b2f1c9a-3e4d-4a5b-8c6d-1e2f3a4b5c6d",
    "attempt_number": 1,
    "status": "succeeded",
    "started_at": "2026-12-29T05:00:01Z",
    "completed_at": "2026-12-29T05:00:01.142000Z",
    "response_status": 200,
    "error": null,
    "duration_ms": 142,
    "next_retry_at": null
  }
]
```

#### Replay an event (`POST /v1/events/{event_id}/replay`)

Replay creates a **new** event with a new `id` and `request_id` using the original `event_type` and `payload`. It does **not** reuse the original `Idempotency-Key`.

```bash
curl -i -X POST http://127.0.0.1:8001/v1/events/550e8400-e29b-41d4-a716-446655440000/replay
```

Returns `202 Accepted` with the newly created `EventResponse`:

```json
{
  "id": "9f1c2e3d-4a5b-4c6d-8e7f-0a1b2c3d4e5f",
  "event_type": "payment.succeeded",
  "payload": {
    "payment_id": "pay_123",
    "amount": 500,
    "currency": "INR"
  },
  "status": "pending",
  "attempts": 0,
  "created_at": "2026-12-29T05:05:00Z",
  "delivered_at": null,
  "next_attempt_at": null,
  "last_error": null,
  "request_id": "8c3e1b2a-4d5f-4a6b-9c8d-7e6f5a4b3c2d"
}
```

#### Common error responses

- **`401 Unauthorized`** — missing or invalid `X-API-Key` when `RELAYGRID_API_KEY` is set:
  ```json
  { "detail": "Invalid or missing API key" }
  ```
- **`422 Unprocessable Entity`** — invalid `Idempotency-Key` format:
  ```json
  { "detail": "Invalid Idempotency-Key" }
  ```
- **`404 Not Found`** — unknown `event_id` on inspection, attempts, or replay:
  ```json
  { "detail": "Event not found" }
  ```
- **`413 Payload Too Large`** — serialized payload exceeds `MAX_EVENT_PAYLOAD_BYTES`:
  ```json
  { "detail": "Event payload exceeds configured size limit" }
  ```

### Event inspection and replay

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/ready` | Check that the database and event schema are available |
| `GET` | `/v1/events?limit=50&offset=0` | List newest events; supports `status` and `event_type` filters |
| `GET` | `/v1/events/{event_id}` | Inspect an event and its payload |
| `GET` | `/v1/events/{event_id}/attempts` | Inspect delivery attempt history |
| `POST` | `/v1/events/{event_id}/replay` | Create a new event using the original type and payload |

`POST /v1/events` accepts the optional `Idempotency-Key` header. Repeating a
key returns the original event. Requests return `202 Accepted` when persisted
and `200 OK` for a duplicate key. Responses include an `X-Request-ID` header.

When `RELAYGRID_API_KEY` is set, `/v1` endpoints require the matching
`X-API-Key` header. This is single-key protection; tenant isolation and a
production identity system are not implemented. Configure browser origins with
`RELAYGRID_CORS_ORIGINS` as a comma-separated list.
Ingestion rejects event payloads larger than `MAX_EVENT_PAYLOAD_BYTES`
(default 1 MiB).

## Getting Started

### Prerequisites

- Python 3.12+
- Docker and Docker Compose
- Git

### Clone the repository

```bash
git clone https://github.com/Raizeo/RelayGrid.git
cd RelayGrid
```

### Configure environment

```bash
cp .env.example .env
```

Set a local PostgreSQL password in `.env`. Local processes use `DATABASE_URL`;
Compose builds its internal connection from the database settings and
`POSTGRES_PASSWORD`. `DELIVERY_URL` selects the worker's single delivery
target. Destination registration and fan-out are not implemented yet.

### Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Start PostgreSQL

```bash
docker compose up -d postgres
```

To run the API, worker, and PostgreSQL together in containers, use
`docker compose up --build -d` instead. The API listens on `127.0.0.1:8001`.

Compose applies the idempotent additive migration before starting the API. For
local processes, apply it before starting the API or worker:

```bash
python -m app.db.migrate
```

The migration adds event correlation and idempotency fields plus delivery
attempt history. It does not drop or rewrite event payloads.

### Start the API

```bash
uvicorn app.receiver.main:app --reload --port 8001
```

### Start the worker

In another terminal:

```bash
source .venv/bin/activate
python -m app.worker.main
```

## Roadmap

- [ ] Worker crash recovery and processing leases.
- [ ] Comprehensive retry and dead-letter handling.
- [ ] Idempotency and duplicate event prevention.
- [ ] Multi-tenant isolation and API authentication.
- [ ] Configurable webhook destinations.
- [ ] Delivery history and event replay.
- [ ] Automated test suite.
- [ ] GitHub Actions CI.
- [x] Next.js monitoring dashboard prototype.
- [ ] Integrate dashboard with backend APIs.
- [ ] Metrics and distributed tracing.

## Delivery Semantics

RelayGrid is being designed around **at-least-once delivery**.

Webhook consumers should implement idempotent processing because retries can result in duplicate requests.

Exactly-once HTTP delivery is not guaranteed.

Worker claims use PostgreSQL row locks and a processing lease. Retryable network
failures and HTTP `408`, `425`, `429`, and `5xx` responses use exponential
backoff with jitter. Other non-`2xx` responses are treated as permanent
failures. A worker crash after the receiver accepted an HTTP request but before
RelayGrid committed the result can cause a duplicate attempt.

The worker supports bounded concurrent deliveries through
`WORKER_CONCURRENCY` (default `4`). Each claimed row is locked and committed
before any outbound network request begins.

## Contributing

Contributions, bug reports, and suggestions are welcome. See `CONTRIBUTING.md` for contribution guidelines.

## License

MIT License — see `LICENSE` for details.

---

## Project Resources

| Resource | Description |
|---|---|
| [Roadmap](ROADMAP.md) | Development milestones and planned features |
| [Contributing](CONTRIBUTING.md) | Guidelines for contributing |
| [Security](SECURITY.md) | Vulnerability reporting policy |
| [Code of Conduct](CODE_OF_CONDUCT.md) | Community standards |
| [Changelog](CHANGELOG.md) | Project development history |
| [Support](SUPPORT.md) | Getting help with RelayGrid |
| [License](LICENSE) | MIT License |

## Community

Contributions, bug reports, feature suggestions, and discussions are welcome.

Please read [CONTRIBUTING.md](CONTRIBUTING.md) before submitting a pull request.
