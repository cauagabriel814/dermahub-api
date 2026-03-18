import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session
from app.core.security import hash_password
from app.models.clinic import Clinic
from app.models.user import User, UserRole


async def seed():
    async with async_session() as session:
        # Check if clinic already exists
        result = await session.execute(select(Clinic).limit(1))
        if result.scalar_one_or_none() is not None:
            print("Seed already applied. Skipping.")
            return

        # Create clinic
        clinic = Clinic(name="Dermacenter", whatsapp_number="", timezone="America/Sao_Paulo")
        session.add(clinic)
        await session.flush()

        # Create admin user
        admin = User(
            clinic_id=clinic.id,
            name="Administrador",
            email=settings.SEED_ADMIN_EMAIL,
            password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
            role=UserRole.admin,
        )
        session.add(admin)
        await session.commit()

        print(f"Seed applied: clinic '{clinic.name}' + admin '{admin.email}' created.")


if __name__ == "__main__":
    asyncio.run(seed())
