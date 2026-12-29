-- Additive migration: the W3C traceparent of the request that created the event,
-- so that its deliveries can continue the trace. NULL while tracing is off.
ALTER TABLE events ADD COLUMN IF NOT EXISTS traceparent varchar(55);
