import uuid


def generate_uuid():
    return str(uuid.uuid4())


from models.user import User  # noqa: E402,F401
from models.guardian import Guardian  # noqa: E402,F401
from models.session import Session  # noqa: E402,F401
from models.notification import Notification  # noqa: E402,F401
from models.health_profile import HealthProfile  # noqa: E402,F401
