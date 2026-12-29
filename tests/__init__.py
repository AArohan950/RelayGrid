import os

# A test run sends no traces, whatever .env says. The tests for tracing turn it on.
os.environ["OTEL_SDK_DISABLED"] = "true"
