import random
import string
from datetime import datetime


def generate_tracking_number() -> str:
    date_part = datetime.utcnow().strftime("%Y%m%d")
    random_part = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"LMS-{date_part}-{random_part}"
