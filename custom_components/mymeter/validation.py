"""Consumption record validation for MyMeter."""

import math
from datetime import UTC, datetime
from decimal import Decimal

from mymeter_api import ConsumptionRecord


def validate_timestamp(timestamp: datetime) -> datetime:
    """Validate and normalize an hourly timestamp."""
    if timestamp.utcoffset() is None:
        raise ValueError("Timestamp must have a timezone")

    timestamp = timestamp.astimezone(UTC)

    if timestamp.minute or timestamp.second or timestamp.microsecond:
        raise ValueError("Timestamp must be aligned to an exact hour")

    return timestamp


def validate_value(value: Decimal) -> Decimal:
    """Validate a consumption value."""
    value = Decimal(str(value))

    if not value.is_finite():
        raise ValueError("Consumption must be finite")

    if value < 0:
        raise ValueError("Negative consumption is not supported")

    if not math.isfinite(float(value)):
        raise ValueError("Consumption exceeds the supported numeric range")

    return value


def validate_record(record: ConsumptionRecord) -> datetime:
    """Validate a consumption record and return its UTC timestamp."""
    timestamp = validate_timestamp(record.timestamp)

    if record.value is not None:
        validate_value(record.value)

    return timestamp
