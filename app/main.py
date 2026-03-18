from fastapi import FastAPI

from app.core.middleware import setup_cors
from app.modules.auth.router import router as auth_router

app = FastAPI(title="DermaHub API", version="0.1.0")

setup_cors(app)

app.include_router(auth_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
