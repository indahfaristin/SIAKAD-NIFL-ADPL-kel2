"""[LAYER 7 — API / COMPOSITION ROOT] Dependency Injection Container.

Merakit seluruh modul David Parnas (Middleware, Facade, Domain, Repository, Observer).
Mode produksi menggunakan SQLiteKRSRepository persisten (WAL mode) di poc_siakad/data/siakad_nifl.db.
"""

from pathlib import Path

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
from poc_siakad.repository.krs_repository import (
    DEFAULT_DB_PATH,
    InMemoryAtomicKRSRepository,
    SQLiteKRSRepository,
)


class ApplicationContainer:
    """Composition Root yang menyambungkan Provided & Required Interfaces."""

    def __init__(
        self,
        use_sqlite: bool = True,
        db_path: str | Path = DEFAULT_DB_PATH,
        initial_classes: list[CourseClass] | None = None,
    ) -> None:
        self.catalog_cache: dict[str, list | float] = {"items": None, "expires_at": 0.0}
        self.auth = JWTAuthSSOAdapter()
        self.eligibility_cache = BillingEligibilityCache()
        self.event_bus = DomainEventBus()

        if use_sqlite:
            self.repository = SQLiteKRSRepository(db_path=db_path, initial_classes=initial_classes)
        else:
            self.repository = InMemoryAtomicKRSRepository(initial_classes=initial_classes)

        self.audit_observer = AuditLogObserver(repository=self.repository)

        # Registrasi Observer Pattern (Low Coupling)
        self.event_bus.subscribe("UKTPaidEvent", BillingSyncObserver(self.eligibility_cache))
        for ev_name in ("KRSEnrolledEvent", "KRSDroppedEvent", "ClassOpenedEvent", "ClassQuotaUpdatedEvent"):
            self.event_bus.subscribe(ev_name, CatalogInvalidationObserver(self.catalog_cache))
        for ev_name in (
            "UKTPaidEvent",
            "KRSEnrolledEvent",
            "KRSDroppedEvent",
            "KRSSubmittedEvent",
            "KRSApprovedEvent",
            "KRSRevisionRequestedEvent",
            "ClassOpenedEvent",
            "ClassQuotaUpdatedEvent",
        ):
            self.event_bus.subscribe(ev_name, self.audit_observer)

        self.schedule_service = ScheduleService(self.repository, self.catalog_cache)
        self.krs_service = KRSService(self.repository, self.event_bus)
        self.facade = KRSOrchestrationFacade(
            auth=self.auth,
            repository=self.repository,
            schedule_service=self.schedule_service,
            krs_service=self.krs_service,
            eligibility_cache=self.eligibility_cache,
            event_bus=self.event_bus,
        )
