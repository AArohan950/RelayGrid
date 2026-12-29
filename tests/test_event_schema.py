import pytest
from pydantic import ValidationError

from app.receiver.main import EventCreate


def test_valid_event_creation():
    event = EventCreate(
        event_type="payment.succeeded",
        payload={
            "payment_id": "pay_123",
            "amount": 500,
        },
    )

    assert event.event_type == "payment.succeeded"
    assert event.payload["payment_id"] == "pay_123"


@pytest.mark.parametrize("event_type", ["a", "x" * 255])
def test_event_type_length_after_trimming(event_type):
    event = EventCreate(event_type=f" {event_type} ", payload={})
    assert event.event_type == event_type


@pytest.mark.parametrize("event_type", ["", "   ", "x" * 256])
def test_invalid_event_type_length(event_type):
    with pytest.raises(ValidationError):
        EventCreate(
            event_type=event_type,
            payload={"payment_id": "pay_123"},
        )


def test_payload_is_required():
    with pytest.raises(ValidationError):
        EventCreate(event_type="payment.succeeded")
