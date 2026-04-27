# Import all models so Alembic can detect them
from app.models.clinic import Clinic  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.patient import Patient  # noqa: F401
from app.models.procedure_type import ProcedureType  # noqa: F401
from app.models.procedure_record import ProcedureRecord  # noqa: F401
from app.models.message_template import MessageTemplate  # noqa: F401
from app.models.automation_rule import AutomationRule  # noqa: F401
from app.models.scheduled_message import ScheduledMessage  # noqa: F401
from app.models.message_log import MessageLog  # noqa: F401
from app.models.patient_response import PatientResponse  # noqa: F401
from app.models.notification_recipient import NotificationRecipient  # noqa: F401
