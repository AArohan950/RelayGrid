# Contributing to RelayGrid

Thanks for your interest in contributing to RelayGrid!

## Development Setup

1. Fork the repository.
2. Clone your fork.
3. Create and activate a Python virtual environment.
4. Install dependencies using `pip install -r requirements.txt`.
5. Copy `.env.example` to `.env`.
6. Start PostgreSQL using `docker compose up -d postgres`.

## Tests

`pytest` runs on SQLite and needs no server. Tests with the `postgres` marker are
skipped until `TEST_DATABASE_URL` is set. Start a server that is only for them:

```bash
docker run -d --rm --name relaygrid-test -e POSTGRES_PASSWORD=test -p 127.0.0.1:5434:5432 postgres:16-alpine
TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:5434/postgres pytest
docker stop relaygrid-test
```

Each test creates a schema of its own in that database and drops it afterwards, so
the user needs the right to create one. If the server can't be reached, the tests
fail instead of being skipped. `pytest -m postgres` runs only these.

A test that uses the `database` fixture runs on SQLite and on PostgreSQL. Take the
`postgres` fixture for locks, concurrency, and the migration.

## Branching

Create a descriptive branch for your changes:

- `feat/feature-name`
- `fix/bug-name`
- `docs/documentation-update`
- `test/test-description`

## Commit Convention

Use Conventional Commits:

- `feat:` new functionality
- `fix:` bug fixes
- `docs:` documentation
- `test:` tests
- `refactor:` code restructuring
- `chore:` maintenance

## Pull Requests

1. Keep changes focused.
2. Explain what changed and why.
3. Include tests where applicable.
4. Ensure existing tests pass.
5. Update documentation when necessary.

## Reporting Issues

Use GitHub Issues to report bugs or propose improvements.

Thank you for helping improve RelayGrid!
