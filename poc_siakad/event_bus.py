"""Observer Pattern implementation for decoupled inter-module communication."""

from collections import defaultdict

from poc_siakad.domain_models import DomainEvent, StudentEligibility
from poc_siakad.interfaces import IEligibilityCache, IEventSubscriber


class DomainEventBus:
    """In-process async Event Bus enabling Low Coupling (Parnas Pillar #3)."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[IEventSubscriber]] = defaultdict(list)

    def subscribe(self, event_name: str, subscriber: IEventSubscriber) -> None:
        """Register a subscriber for a specific domain event."""
        self._subscribers[event_name].append(subscriber)

    async def publish(self, event: DomainEvent) -> None:
        """Notify all interested observers without tight coupling to the publisher."""
        for subscriber in self._subscribers.get(event.event_name, []):
            await subscriber.handle(event)


class BillingSyncObserver:
    """Updates the local eligibility cache whenever Billing emits UKTPaidEvent."""

    def __init__(self, eligibility_cache: IEligibilityCache) -> None:
        self._eligibility_cache = eligibility_cache

    async def handle(self, event: DomainEvent) -> None:
        student_id = str(event.payload["student_id"])
        ukt_paid = bool(event.payload.get("ukt_paid", True))
        max_credits = int(event.payload.get("max_credits", 24))
        self._eligibility_cache.upsert_eligibility(
            StudentEligibility(
                student_id=student_id,
                ukt_paid=ukt_paid,
                max_credits=max_credits,
            )
        )


class CatalogInvalidationObserver:
    """Refreshes or invalidates the catalog read-cache when KRS enrollment changes."""

    def __init__(self, catalog_cache: dict[str, list | float]) -> None:
        self._catalog_cache = catalog_cache

    async def handle(self, event: DomainEvent) -> None:
        self._catalog_cache["expires_at"] = 0.0


class AuditLogObserver:
    """Captures domain events for auditability without cluttering business services."""

    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    async def handle(self, event: DomainEvent) -> None:
        self.events.append(event)
