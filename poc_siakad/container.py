"""Shared Dependency Injection Container wiring Parnas modules & Observer subscriptions."""

from poc_siakad.auth_sso import JWTAuthSSOAdapter
from poc_siakad.domain_models import CourseClass
from poc_siakad.event_bus import (
    AuditLogObserver,
    BillingSyncObserver,
    CatalogInvalidationObserver,
    DomainEventBus,
)
from poc_siakad.facade import KRSOrchestrationFacade
from poc_siakad.repository import InMemoryAtomicKRSRepository
from poc_siakad.services import BillingEligibilityCache, KRSService, ScheduleService


class ApplicationContainer:
    """Wires Facade, Repository, Services, Auth, and Observer EventBus."""

    def __init__(self, initial_classes: list[CourseClass] | None = None) -> None:
        self.catalog_cache: dict[str, list | float] = {"items": None, "expires_at": 0.0}
        self.auth = JWTAuthSSOAdapter()
        self.eligibility_cache = BillingEligibilityCache()
        self.event_bus = DomainEventBus()
        self.audit_observer = AuditLogObserver()

        self.event_bus.subscribe("UKTPaidEvent", BillingSyncObserver(self.eligibility_cache))
        self.event_bus.subscribe(
            "KRSEnrolledEvent", CatalogInvalidationObserver(self.catalog_cache)
        )
        self.event_bus.subscribe("KRSEnrolledEvent", self.audit_observer)
        self.event_bus.subscribe("KRSApprovedEvent", self.audit_observer)

        self.repository = InMemoryAtomicKRSRepository(initial_classes=initial_classes)
        self.schedule_service = ScheduleService(self.repository, self.catalog_cache)
        self.krs_service = KRSService(self.repository, self.event_bus)
        self.facade = KRSOrchestrationFacade(
            repository=self.repository,
            schedule_service=self.schedule_service,
            krs_service=self.krs_service,
            eligibility_cache=self.eligibility_cache,
        )
