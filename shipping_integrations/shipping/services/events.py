"""Shipping events (outbox). Story 11 replaces this no-op `emit` with the real outbox."""


def emit(type: str, shipment: str, parcel: str | None = None, extra: dict | None = None) -> None:
	"""Record event `type` for `shipment` in the caller's transaction. A no-op until story 11."""
