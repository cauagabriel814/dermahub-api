"""
Import patients and procedure records from Dra. Juliana's XLS spreadsheet.
Run: python -m app.import_patients

- Unmapped abbreviations get procedure type "A Confirmar (ABREV)"
- Safe to re-run: skips duplicate records (same patient + procedure_type + date)
"""

import asyncio
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import xlrd
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session as async_session_factory
from app.models.clinic import Clinic
from app.models.patient import Patient
from app.models.procedure_record import ProcedureRecord
from app.models.procedure_type import ProcedureType
from app.models.user import User

# ---------------------------------------------------------------------------
# Abbreviation -> ProcedureType.name mapping
# ---------------------------------------------------------------------------
ABBREV_MAP = {
    "B": "Botox",
    "P": "Peeling medio",                    # ??? ou Preenchimento labial/queixo
    "R": "Radiesse",
    "C": "Consulta cabelo",
    "CI": "Consulta cabelo",                  # ??? confirmar com Dra.
    "MESOINJECT": "Mesoinject cabelos",
    "MESOINJEC": "Mesoinject cabelos",
    "ULTRAFORMER": "Ultraformer",
    "ULTRAF": "Ultraformer",
    "ULT": "Ultraformer",
    "UL": "Ultraformer",
    "ULTR": "Ultraformer",
    "HARMONICA": "HarmoniCa",
    "H": "HarmoniCa",
    "OLIGIOX": "Oligio X",
    "OLIG": "Oligio X",
    "LASERCO2": "Laser fracionado CO2",
    "LASERLUP": "LIP",
    "LASERINTIMO": "Laser intimo",
    "LAS": "Laser fracionado CO2",
    "La": "Laser fracionado CO2",
    "Lase": "Laser fracionado CO2",
    "SCULPTRA": "Sculptra",
    "Sculptra": "Sculptra",
    "Scul": "Sculptra",
    "RADIESSE": "Radiesse",
    "RAD": "Radiesse",
    "PROPHILO": "Profhilo",
    "MMP": "Peeling medio",
    "SKINBOOSTER": "Skinvive",
    "Skinbooster": "Skinvive",
    "PEELING": "Peeling medio",
    "Peeling": "Peeling medio",
    "Pee": "Peeling medio",
    "FIOS": "Fios",
    "1cons": "Consulta cabelo",
}

DEFAULT_DDD = "34"
EXCEL_BASE = datetime(1899, 12, 30)
XLS_PATH = Path(__file__).resolve().parent.parent / "PLANILHA DE PACIENTES.xls"


def normalize_phone(raw: str) -> str:
    """Normalize phone to format 55+DDD+number (digits only)."""
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if digits.startswith("55") and len(digits) > 11:
        digits = digits[2:]
    if len(digits) <= 9:
        digits = DEFAULT_DDD + digits
    return "55" + digits


def normalize_abbrev(raw: str) -> str:
    """Normalize procedure abbreviation for lookup."""
    s = raw.strip()
    if s in ABBREV_MAP:
        return s
    if s.upper() in ABBREV_MAP:
        return s.upper()
    return s


def excel_serial_to_date(serial: float) -> datetime:
    return EXCEL_BASE + timedelta(days=int(serial))


async def get_or_create_confirm_type(
    session: AsyncSession,
    clinic_id,
    abbrev: str,
    proc_types: dict,
) -> ProcedureType:
    """Get or create an 'A Confirmar (ABREV)' procedure type for unmapped abbreviations."""
    key = f"a confirmar ({abbrev.lower()})"
    if key in proc_types:
        return proc_types[key]

    name = f"A Confirmar ({abbrev})"
    pt = ProcedureType(
        clinic_id=clinic_id,
        name=name,
        price=None,
        default_recall_days=365,
        active=False,
    )
    session.add(pt)
    await session.flush()
    proc_types[key] = pt
    return pt


async def run_import(session: AsyncSession) -> None:
    sys.stdout.reconfigure(encoding="utf-8")

    # Get clinic
    result = await session.execute(select(Clinic).limit(1))
    clinic = result.scalar_one_or_none()
    if not clinic:
        print("Erro: Nenhuma clinica encontrada. Execute o seed primeiro.")
        return

    # Get admin user
    result = await session.execute(
        select(User).where(User.clinic_id == clinic.id).limit(1)
    )
    admin_user = result.scalar_one_or_none()
    if not admin_user:
        print("Erro: Nenhum usuario encontrado. Execute o seed primeiro.")
        return

    # Load procedure types
    result = await session.execute(
        select(ProcedureType).where(ProcedureType.clinic_id == clinic.id)
    )
    proc_types = {pt.name.lower(): pt for pt in result.scalars().all()}

    # Read XLS
    if not XLS_PATH.exists():
        print(f"Erro: Arquivo nao encontrado: {XLS_PATH}")
        return

    wb = xlrd.open_workbook(str(XLS_PATH))
    sheet = wb.sheet_by_index(0)

    # Load existing records for dedup: set of (patient_id, procedure_type_id, date)
    result = await session.execute(
        select(
            ProcedureRecord.patient_id,
            ProcedureRecord.procedure_type_id,
            ProcedureRecord.procedure_date,
        ).where(ProcedureRecord.clinic_id == clinic.id)
    )
    existing_records = {(r[0], r[1], r[2]) for r in result.all()}

    # Stats
    patients_created = 0
    patients_existing = 0
    records_created = 0
    records_duplicates = 0
    records_no_date = 0
    confirm_types_created = []

    # Cache patients
    patient_cache: dict[str, Patient] = {}

    for row_idx in range(1, sheet.nrows):
        name = str(sheet.cell_value(row_idx, 0)).strip()
        phone_raw = str(sheet.cell_value(row_idx, 1)).strip()
        date_serial = sheet.cell_value(row_idx, 2)
        procs_raw = str(sheet.cell_value(row_idx, 3)).strip()

        if not name:
            continue

        phone = normalize_phone(phone_raw)
        proc_date = excel_serial_to_date(date_serial) if date_serial else None

        # --- Get or create patient ---
        if name in patient_cache:
            patient = patient_cache[name]
        else:
            result = await session.execute(
                select(Patient).where(
                    Patient.clinic_id == clinic.id,
                    Patient.full_name == name,
                )
            )
            patient = result.scalar_one_or_none()

            if not patient:
                patient = Patient(
                    clinic_id=clinic.id,
                    full_name=name,
                    phone=phone,
                )
                session.add(patient)
                await session.flush()
                patients_created += 1
            else:
                if phone and (not patient.phone or len(phone) > len(patient.phone)):
                    patient.phone = phone
                patients_existing += 1

            patient_cache[name] = patient

        # --- Create procedure records ---
        if not procs_raw or not proc_date:
            records_no_date += 1
            continue

        for abbrev in procs_raw.split("/"):
            abbrev = abbrev.strip()
            if not abbrev:
                continue

            normalized = normalize_abbrev(abbrev)
            proc_name = ABBREV_MAP.get(normalized)

            if proc_name:
                proc_type = proc_types.get(proc_name.lower())
                if not proc_type:
                    # Name in map but not in DB — create as "A Confirmar"
                    proc_type = await get_or_create_confirm_type(
                        session, clinic.id, abbrev, proc_types
                    )
                    confirm_types_created.append(abbrev)
            else:
                # Unmapped abbreviation — create "A Confirmar (ABREV)"
                proc_type = await get_or_create_confirm_type(
                    session, clinic.id, abbrev, proc_types
                )
                confirm_types_created.append(abbrev)

            # Dedup check
            dedup_key = (patient.id, proc_type.id, proc_date.date())
            if dedup_key in existing_records:
                records_duplicates += 1
                continue

            record = ProcedureRecord(
                clinic_id=clinic.id,
                patient_id=patient.id,
                procedure_type_id=proc_type.id,
                procedure_date=proc_date.date(),
                notes=f"Importado da planilha (linha {row_idx + 1})",
                created_by_user_id=admin_user.id,
            )
            session.add(record)
            existing_records.add(dedup_key)
            records_created += 1

            # Update last_procedure_date
            if not patient.last_procedure_date or proc_date.date() > patient.last_procedure_date:
                patient.last_procedure_date = proc_date.date()

    await session.commit()

    print(f"--- Importacao concluida ---")
    print(f"Pacientes criados:     {patients_created}")
    print(f"Pacientes existentes:  {patients_existing}")
    print(f"Registros criados:     {records_created}")
    print(f"Registros duplicados:  {records_duplicates} (ignorados)")
    print(f"Registros sem data:    {records_no_date} (ignorados)")
    if confirm_types_created:
        unique = sorted(set(confirm_types_created))
        print(f"\nTipos 'A Confirmar' criados (inativos):")
        for u in unique:
            print(f"  - A Confirmar ({u})")


async def main() -> None:
    async with async_session_factory() as session:
        await run_import(session)


if __name__ == "__main__":
    asyncio.run(main())
