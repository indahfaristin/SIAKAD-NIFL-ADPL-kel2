"""[LAYER 7 — API / COMPOSITION ROOT] Dependency Injection Container.

Merakit seluruh modul David Parnas (Middleware, Facade, Domain, Repository, Observer)
di satu titik pusat sehingga seluruh modul bisnis tetap bebas ketergantungan konkret.
"""

from poc_siakad.contracts.domain_models import CourseClass
from poc_siakad.domain.services import BillingEligibilityCache, KRSService, ScheduleService
from poc_siakad.facade.krs_facade import KRSOrchestrationFacade
from poc_siakad.middleware.auth_sso import JWTAuthSSOAdapter
from poc_siakad.observer.event_bus import (
    AuditLogObserver,
    BillingSyncObserver,
    CatalogInvalidationObserver,
    DomainEventBus,
)
from poc_siakad.repository.krs_repository import InMemoryAtomicKRSRepository


class ApplicationContainer:
    """Composition Root yang menyambungkan Provided & Required Interfaces."""

    def __init__(self, initial_classes: list[CourseClass] | None = None) -> None:
        self._initial_classes = initial_classes
        self._wire_components()

    def _wire_components(self) -> None:
        self.catalog_cache: dict[str, list | float] = {"items": None, "expires_at": 0.0}
        self.auth = JWTAuthSSOAdapter()
        self.eligibility_cache = BillingEligibilityCache()
        self.event_bus = DomainEventBus()
        self.audit_observer = AuditLogObserver()

        # Seed akun demo SIAKAD NIFL (1 Lunas UKT, 1 Belum Lunas untuk demo HTTP 403 -> Event Sync)
        self.eligibility_cache.seed_student("M0521001", ukt_paid=True, max_credits=24)
        self.eligibility_cache.seed_student("M0521002", ukt_paid=False, max_credits=24)

        # Registrasi Observer Pattern (Low Coupling)
        self.event_bus.subscribe("UKTPaidEvent", BillingSyncObserver(self.eligibility_cache))
        self.event_bus.subscribe("UKTPaidEvent", self.audit_observer)
        self.event_bus.subscribe(
            "KRSEnrolledEvent", CatalogInvalidationObserver(self.catalog_cache)
        )
        self.event_bus.subscribe(
            "KRSDroppedEvent", CatalogInvalidationObserver(self.catalog_cache)
        )
        self.event_bus.subscribe("KRSEnrolledEvent", self.audit_observer)
        self.event_bus.subscribe("KRSDroppedEvent", self.audit_observer)
        self.event_bus.subscribe("KRSApprovedEvent", self.audit_observer)

        # Perakitan Repository -> Domain Services -> Facade
        self.repository = InMemoryAtomicKRSRepository(initial_classes=self._initial_classes)
        self.schedule_service = ScheduleService(self.repository, self.catalog_cache)
        self.krs_service = KRSService(self.repository, self.event_bus)
        self.facade = KRSOrchestrationFacade(
            repository=self.repository,
            schedule_service=self.schedule_service,
            krs_service=self.krs_service,
            eligibility_cache=self.eligibility_cache,
        )

    def reset_demo_state(self) -> None:
        """Mengembalikan seluruh kuota kelas & event log ke kondisi awal untuk latihan demo."""
        self._wire_components()
