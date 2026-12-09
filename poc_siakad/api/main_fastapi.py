"""[LAYER 7 — API ADAPTER OPSIONAL] FastAPI REST Adapter untuk SIAKAD NIFL.

Menyediakan endpoint identik dengan api/server.py apabila FastAPI & Uvicorn terpasang.
Jalankan: uvicorn poc_siakad.api.main_fastapi:app --host 127.0.0.1 --port 8000
"""

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from poc_siakad.api.container import ApplicationContainer
from poc_siakad.contracts.domain_models import (
    DomainError,
    DomainEvent,
    TokenClaims,
    UnauthorizedError,
)


class TokenRequest(BaseModel):
    user_id: str
    role: str = "student"
    full_name: str = "Mahasiswa SIAKAD NIFL"


class EnrollRequest(BaseModel):
    class_id: str


class UKTPaidEventRequest(BaseModel):
    student_id: str
    ukt_paid: bool = True
    max_credits: int = 24


def create_app(container: ApplicationContainer | None = None) -> FastAPI:
    ctx = container or ApplicationContainer()
    app = FastAPI(title="SIAKAD NIFL — Portal KRS PoC (Kelompok 2 ADPL)", version="2.0.0")
    app.state.container = ctx

    def get_current_claims(authorization: str | None = Header(default=None)) -> TokenClaims:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Header Authorization Bearer wajib ada.")
        token = authorization.split(" ", 1)[1].strip()
        try:
            return ctx.auth.verify_token(token)
        except UnauthorizedError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    @app.get("/api/v1/health")
    async def health() -> dict:
        return {"status": "ok", "service": "siakad-nifl-krs-poc"}

    @app.post("/api/v1/auth/sso-token")
    async def issue_sso_token(payload: TokenRequest) -> dict:
        try:
            token = ctx.auth.issue_token(payload.user_id, payload.role, payload.full_name)
            return {"access_token": token, "token_type": "bearer"}
        except DomainError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    @app.post("/api/v1/billing/events/ukt-paid")
    async def publish_ukt_event(payload: UKTPaidEventRequest) -> dict:
        await ctx.event_bus.publish(
            DomainEvent(
                event_name="UKTPaidEvent",
                payload=payload.model_dump(),
            )
        )
        return {"status": "EVENT_PUBLISHED", **payload.model_dump()}

    @app.get("/api/v1/krs/catalog")
    async def get_catalog() -> dict:
        return await ctx.facade.get_catalog()

    @app.post("/api/v1/krs/enroll", status_code=201)
    async def enroll(payload: EnrollRequest, claims: TokenClaims = Depends(get_current_claims)) -> dict:
        try:
            return await ctx.facade.enroll_class(claims=claims, class_id=payload.class_id)
        except DomainError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    @app.post("/api/v1/krs/drop")
    async def drop(payload: EnrollRequest, claims: TokenClaims = Depends(get_current_claims)) -> dict:
        try:
            return await ctx.facade.drop_class(claims=claims, class_id=payload.class_id)
        except DomainError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    @app.post("/api/v1/krs/{student_id}/approve")
    async def approve(student_id: str, claims: TokenClaims = Depends(get_current_claims)) -> dict:
        try:
            return await ctx.facade.approve_krs(claims=claims, student_id=student_id)
        except DomainError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return app


app = create_app()
