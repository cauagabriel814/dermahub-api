"""
Seed the 24 DermaHub procedures for Dermacenter clinic.
Run: python -m app.seed_procedures
"""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session as async_session_factory
from app.models.clinic import Clinic
from app.models.procedure_type import ProcedureType

PROCEDURES = [
    ("Botox", 1300, 120),
    ("Preenchimento labial", 1700, 365),
    ("Preenchimento queixo", 1700, 730),
    ("HarmoniCa", 4800, 548),
    ("Ultraformer", 4400, 365),
    ("Oligio X", 5400, 365),
    ("Sculptra", 2500, 365),
    ("Radiesse", 2500, 365),
    ("Md codes", 6000, 730),
    ("Mesoinject cabelos", 850, 30),
    ("Mesoinject cabelos manutenção", 850, 120),
    ("Laser íntimo", 1500, 30),
    ("Laser íntimo manutenção", 1500, 180),
    ("Laser fracionado CO2", 1200, 365),
    ("LIP", 1200, 30),
    ("LIP manutenção", 1200, 365),
    ("Peeling médio", 1200, 180),
    ("Skinvive", 1700, 365),
    ("Profhilo", 2500, 365),
    ("Fios", 9000, 730),
    ("Glúteo", 9000, 730),
    ("Mapeamento corporal", 1500, 365),
    ("Consulta cabelo", 700, 365),
    ("Exossomos", 3000, 365),
]


async def seed(session: AsyncSession) -> None:
    result = await session.execute(select(Clinic).limit(1))
    clinic = result.scalar_one_or_none()
    if clinic is None:
        print("❌ No clinic found. Run the main seed first: python -m app.seed")
        return

    # Check if already seeded
    existing = await session.execute(
        select(ProcedureType).where(ProcedureType.clinic_id == clinic.id).limit(1)
    )
    if existing.scalar_one_or_none():
        print(f"⚠️  Procedures already seeded for clinic '{clinic.name}'. Skipping.")
        return

    for name, price, recall_days in PROCEDURES:
        pt = ProcedureType(
            clinic_id=clinic.id,
            name=name,
            price=price,
            default_recall_days=recall_days,
            active=True,
        )
        session.add(pt)

    await session.commit()
    print(f"✅ {len(PROCEDURES)} procedures seeded for clinic '{clinic.name}'.")


async def main() -> None:
    async with async_session_factory() as session:
        await seed(session)


if __name__ == "__main__":
    asyncio.run(main())
