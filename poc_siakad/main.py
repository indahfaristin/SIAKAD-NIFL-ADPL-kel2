"""FastAPI REST API PoC (Skema 2) for SIAKAD UNS KRS Redesign."""

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from poc_siakad.container import ApplicationContainer
from poc_siakad.domain_models import (
    CourseClass,
    DomainError,
    DomainEvent,
    TokenClaims,
    UnauthorizedError,
)


class SSOTokenRequest(BaseModel):
    user_id: str = Field(..., examples=["M0521001"])
    role: str = Field(default="student", examples=["student", "advisor"])
    full_name: str = Field(default="Mahasiswa UNS")


class EnrollRequest(BaseModel):
    class_id: str = Field(..., examples=["TIF301-A"])


class BillingEventRequest(BaseModel):
    student_id: str
    ukt_paid: bool = True
    max_credits: int = 24


def create_app(initial_classes: list[CourseClass] | None = None) -> FastAPI:
    app = FastAPI(
        title="SIAKAD UNS KRS Redesign PoC",
        version="1.0.0",
        description="PoC REST API berbasis IEEE 42010, 3 Pilar David Parnas, Facade, Repository, & Observer.",
    )
    container = ApplicationContainer(initial_classes=initial_classes)
    app.state.container = container

    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    def get_current_claims(authorization: str | None = Header(default=None)) -> TokenClaims:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise UnauthorizedError("Header Authorization: Bearer <token> wajib disertakan.")
        token = authorization.split(" ", 1)[1].strip()
        return container.auth.verify_token(token)

    @app.get("/api/v1/health")
    async def health() -> dict:
        return {"status": "ok", "service": "siakad-krs-poc"}

    @app.post("/api/v1/auth/sso-token")
    async def issue_sso_token(body: SSOTokenRequest) -> dict:
        token = container.auth.issue_token(body.user_id, body.role, body.full_name)
        return {"access_token": token, "token_type": "bearer"}

    @app.post("/api/v1/billing/events/ukt-paid")
    async def simulate_billing_ukt_event(body: BillingEventRequest) -> dict:
        """Simulate decoupled Billing UKT event delivered via Observer Event Bus."""
        await container.event_bus.publish(
            DomainEvent(
                event_name="UKTPaidEvent",
                payload={
                    "student_id": body.student_id,
                    "ukt_paid": body.ukt_paid,
                    "max_credits": body.max_credits,
                },
            )
        )
        return {"status": "EVENT_PUBLISHED", "student_id": body.student_id, "ukt_paid": body.ukt_paid}

    @app.get("/api/v1/krs/catalog")
    async def get_krs_catalog() -> dict:
        return {"classes": await container.facade.get_catalog()}

    @app.post("/api/v1/krs/enroll", status_code=201)
    async def enroll_krs_class(
        body: EnrollRequest, claims: TokenClaims = Depends(get_current_claims)
    ) -> dict:
        return await container.facade.enroll_class(claims=claims, class_id=body.class_id)

    @app.post("/api/v1/krs/{student_id}/approve")
    async def approve_student_krs(
        student_id: str, claims: TokenClaims = Depends(get_current_claims)
    ) -> dict:
        return await container.facade.approve_krs(claims=claims, student_id=student_id)

    return app


app = create_app()
