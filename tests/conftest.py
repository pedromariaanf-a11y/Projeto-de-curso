"""Shared by every test: traces stay in memory, so no test can send one to Langfuse,
even on a machine whose .env holds real keys."""

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from secondsmatter import tracing

MEMORY = InMemorySpanExporter()
CLIENT = Langfuse(
    public_key="pk-lf-test", secret_key="sk-lf-test", environment="test", span_exporter=MEMORY
)


@pytest.fixture(autouse=True)
def spans(monkeypatch):
    """spans() returns what this test recorded, in the order it ended."""
    monkeypatch.setattr(tracing, "_client", lambda: CLIENT)
    CLIENT.flush()  # what an earlier test recorded goes out before it is cleared
    MEMORY.clear()

    def recorded():
        CLIENT.flush()  # the SDK sends in batches
        return MEMORY.get_finished_spans()

    return recorded
