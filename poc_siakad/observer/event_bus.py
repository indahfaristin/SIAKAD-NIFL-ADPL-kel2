"""[LAYER 6 — OBSERVER] Domain Event Bus Asinkron (Observer Pattern).

Pilar David Parnas : Low Coupling (Pilar #3)
Kebutuhan SRS      : PROB-03 & FR-05
"""

from collections import defaultdict

from poc_siakad.contracts.domain_models import DomainEvent, StudentEligibility
from poc_siakad.contracts.interfaces import IEligibilityCache, IEventSubscriber, IKRSRepository


class DomainEventBus:
    """Event Bus asinkron yang memisahkan penerbit event dari penerima (Observer)."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[IEventSubscriber]] = defaultdict(list)

    def subscribe(self, event_name: str, subscriber: IEventSubscriber) -> None:
        self._subscribers[event_name].append(subscriber)

    async def publish(self, event: DomainEvent) -> None:
        for subscriber in self._subscribers.get(event.event_name, []):
            await subscriber.handle(event)


class BillingSyncObserver:
    """Observer #1: Memperbarui proyeksi cache UKT setiap kali UKTPaidEvent terbit."""

    def __init__(self, eligibility_cache: IEligibilityCache) -> None:
        self._eligibility_cache = eligibility_cache

    async def handle(self, event: DomainEvent) -> None:
        self._eligibility_cache.upsert_eligibility(
            StudentEligibility(
                student_id=str(event.payload["student_id"]),
                ukt_paid=bool(event.payload.get("ukt_paid", True)),
                max_credits=int(event.payload.get("max_credits", 24)),
            )
        )


class CatalogInvalidationObserver:
    """Observer #2: Invalidasi cache katalog setiap ada perubahan kuota atau kelas."""

    def __init__(self, catalog_cache: dict[str, list | float]) -> None:
        self._catalog_cache = catalog_cache

    async def handle(self, event: DomainEvent) -> None:
        self._catalog_cache["expires_at"] = 0.0


class AuditLogObserver:
    """Observer #3: Menyimpan jejak event ke memori & persistensi basis data."""

    def __init__(self, repository: IKRSRepository | None = None, max_history: int = 200) -> None:
        self.events: list[DomainEvent] = []
        self._repository = repository
        self._max_history = max_history

    async def handle(self, event: DomainEvent) -> None:
        self.events.append(event)
        if len(self.events) > self._max_history:
            self.events = self.events[-self._max_history :]
        if self._repository is not None:
            await self._repository.record_event(event)
