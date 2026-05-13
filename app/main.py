from fastapi import FastAPI

from app.core.middleware import setup_cors
from app.modules.auth.router import router as auth_router
from app.modules.automations.router import router as automations_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.message_templates.router import router as message_templates_router
from app.modules.messaging.router import router as messaging_router
from app.modules.patients.router import router as patients_router
from app.modules.procedure_records.router import router as procedure_records_router
from app.modules.procedure_types.router import router as procedure_types_router
from app.modules.leads.router import router as leads_router
from app.modules.scheduled_messages.router import router as scheduled_messages_router
from app.modules.notifications.router import router as notifications_router
from app.modules.uploads.router import router as uploads_router
from app.modules.whatsapp.router import router as whatsapp_router
from app.modules.users.router import router as users_router

app = FastAPI(title="DermaHub API", version="0.4.0")

setup_cors(app)

app.include_router(auth_router)
app.include_router(patients_router)
app.include_router(procedure_types_router)
app.include_router(procedure_records_router)
app.include_router(message_templates_router)
app.include_router(automations_router)
app.include_router(scheduled_messages_router)
app.include_router(messaging_router)
app.include_router(dashboard_router)
app.include_router(leads_router)
app.include_router(notifications_router)
app.include_router(uploads_router)
app.include_router(whatsapp_router)
app.include_router(users_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
