from fastapi import FastAPI

from app.core.middleware import setup_cors
from app.modules.auth.router import router as auth_router
from app.modules.patients.router import router as patients_router
from app.modules.procedure_records.router import router as procedure_records_router
from app.modules.procedure_types.router import router as procedure_types_router

app = FastAPI(title="DermaHub API", version="0.2.0")

setup_cors(app)

app.include_router(auth_router)
app.include_router(patients_router)
app.include_router(procedure_types_router)
app.include_router(procedure_records_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
