from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db
from app.core.errors import register_exception_handlers
from app.modules.admin.audit_router import router as audit_router
from app.modules.admin.router import router as admin_router
from app.modules.admin.worker_router import router as worker_router
from app.modules.appointments.router import router as appointments_router
from app.modules.billing.router import router as billing_router
from app.modules.branches.router import router as branches_router
from app.modules.calls.router import router as calls_router
from app.modules.care.router import router as care_router
from app.modules.doctors.router import router as doctors_router
from app.modules.identity.router import router as identity_router
from app.modules.knowledge.router import router as knowledge_router
from app.modules.leads.router import router as leads_router
from app.modules.messaging.router import router as messaging_router
from app.modules.payments.public_patient import router as public_patient_router
from app.modules.payments.router import router as payments_router
from app.modules.reports.router import router as reports_router
from app.modules.tasks.router import router as tasks_router
from app.modules.voice.router import router as voice_router
from app.modules.voice.rtc_router import router as ai_rtc_router
from app.routers.agent_tools import router as agent_tools_router
from app.routers.events import router as events_router
from app.routers.voicebot_ws import router as voicebot_ws_router
from app.routers.webhooks import router as webhooks_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Sreerudra AI Receptionist API", lifespan=lifespan)

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_exception_handlers(app)


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(identity_router, prefix="/api/v1")
app.include_router(branches_router, prefix="/api/v1")
app.include_router(audit_router, prefix="/api/v1")
app.include_router(leads_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(doctors_router, prefix="/api/v1")
app.include_router(appointments_router, prefix="/api/v1")
app.include_router(knowledge_router, prefix="/api/v1")
app.include_router(calls_router, prefix="/api/v1")
app.include_router(messaging_router, prefix="/api/v1")
app.include_router(care_router, prefix="/api/v1")
app.include_router(voice_router, prefix="/api/v1")
app.include_router(ai_rtc_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")
app.include_router(payments_router, prefix="/api/v1")
app.include_router(public_patient_router, prefix="/api/v1")
app.include_router(billing_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(worker_router, prefix="/api/v1")
app.include_router(events_router, prefix="/api/v1")
app.include_router(agent_tools_router)
app.include_router(webhooks_router)
app.include_router(voicebot_ws_router)
