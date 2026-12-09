"""[LAYER 6 — OBSERVER] Domain Event Bus Asinkron (Observer Pattern).

Pilar David Parnas : Low Coupling (Pilar #3)
Kebutuhan SRS      : PROB-03 & FR-05 (Menghapus ketergantungan sinkron Akademik-UKT-Jadwal)
Provided Interface : IEventPublisher, IEventSubscriber
"""

from collections import defaultdict

from poc_siakad.contracts.domain_models import DomainEvent, StudentEligibility
from poc_siakad.contracts.interfaces import IEligibilityCache, IEventSubscriber


class DomainEventBus:
    """Event Bus asinkron yang memisahkan penerbit event dari penerima (Observer)."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[IEventSubscriber]] = defaultdict(list)

    def subscribe(self, event_name: str, subscriber: IEventSubscriber) -> None:
        """Mendaftarkan observer untuk jenis event tertentu."""
        self._subscribers[event_name].append(subscriber)

    async def publish(self, event: DomainEvent) -> None:
        """Menyebarkan event ke seluruh observer terdaftar tanpa tight coupling."""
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
    """Observer #2: Menghapus cache katalog (Cache-Aside Invalidation) saat kuota berubah."""

    def __init__(self, catalog_cache: dict[str, list | float]) -> None:
        self._catalog_cache = catalog_cache

    async def handle(self, event: DomainEvent) -> None:
        self._catalog_cache["expires_at"] = 0.0


class AuditLogObserver:
    """Observer #3: Mencatat seluruh jejak event bisnis untuk audit & tampilan live UI."""

    def __init__(self, max_history: int = 200) -> None:
        self.events: list[DomainEvent] = []
        self._max_history = max_history

    async def handle(self, event: DomainEvent) -> None:
        self.events.append(event)
        if len(self.events) > self._max_history:
            self.events = self.events[-self._max_history :]
