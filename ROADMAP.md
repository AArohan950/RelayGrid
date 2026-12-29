# RelayGrid Roadmap

RelayGrid is under active development. This roadmap outlines the planned
evolution of the project.

## Phase 1 — Core Infrastructure

- [x] FastAPI event ingestion API
- [x] PostgreSQL-backed event persistence
- [x] SQLAlchemy database integration
- [x] Background webhook delivery worker
- [x] HTTP webhook delivery
- [x] Delivery attempt tracking
- [x] Basic exponential retry scheduling
- [x] Concurrent event claiming with PostgreSQL row locking

## Phase 2 — Reliability

- [x] Worker crash recovery and processing leases
- [x] Configurable retry policies
- [x] Dead-letter handling
- [x] Event replay
- [x] Idempotency and duplicate event prevention
- [x] Delivery timeout and failure handling
- [x] Integration and concurrency tests

## Phase 3 — Multi-Tenant Infrastructure

- [ ] Tenant management
- [x] Single-key API key authentication (`RELAYGRID_API_KEY`); tenant-scoped keys are not implemented
- [ ] Configurable webhook destinations
- [ ] Tenant-level delivery isolation
- [ ] Rate limiting
- [ ] Destination-level delivery configuration

## Phase 4 — Observability

- [ ] Delivery metrics
- [x] Structured logging
- [x] Health and readiness checks
- [x] OpenTelemetry integration
- [ ] Prometheus metrics
- [x] Distributed tracing

## Phase 5 — Developer Experience

- [ ] Next.js management dashboard (partly integrated: Events uses the API, other views still use sample data)
- [ ] Event explorer
- [ ] Delivery attempt inspection
- [ ] Destination management interface
- [x] API documentation
- [ ] SDK and integration examples

## Phase 6 — Release Readiness

- [ ] Comprehensive automated test coverage
- [x] Automated CI checks
- [x] Dockerized API and worker services (`compose.yaml`)
- [ ] Performance and load testing
- [ ] Security review
- [ ] Versioned release documentation

---

This roadmap is evolving as the architecture and implementation mature.
Features listed as planned are not necessarily available yet.
