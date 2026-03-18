from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    UAZAPI_BASE_URL: str = ""
    UAZAPI_TOKEN: str = ""
    UAZAPI_INSTANCE: str = ""

    CORS_ORIGINS: str = "http://localhost:3000"

    SEED_ADMIN_EMAIL: str = "admin@dermahub.com"
    SEED_ADMIN_PASSWORD: str = "dermahub123"

    model_config = {"env_file": ".env"}


settings = Settings()
