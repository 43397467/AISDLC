# utils.py

from datetime import datetime, timedelta
from dateutil import parser
import logging
from config import (
    LOGGING_LEVEL, LOGGING_FORMAT, TARGET_TIMEZONES
)

# --- Logging setup ---
logging.basicConfig(level=LOGGING_LEVEL, format=LOGGING_FORMAT)
logger = logging.getLogger(__name__)


def parse_date(date_input):
    """
    Parse date strings into a datetime object using multiple formats.
    Removes timezones by converting to TARGET_TIMEZONES and returns a naive datetime.
    """
    if isinstance(date_input, datetime):
        date = date_input
    else:
        original_input = date_input
        # Pre-process input: if it has a timezone with a colon, remove the colon.
        # Example: convert '2025-06-06T15:32:59+00:00' to '2025-06-06T15:32:59+0000'
        if date_input[-3] == ":" and ("+" in date_input[-6:] or "-" in date_input[-6:]):
            date_input = date_input[:-3] + date_input[-2:]
        
        # Try several formats.
        for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
            try:
                date = datetime.strptime(date_input, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"time data '{original_input}' does not match any expected format")
    
    date = date.astimezone(TARGET_TIMEZONES).replace(tzinfo=None)
    # date = date.replace(tzinfo=None)
    return date


def calculate_days_excluding_weekends(start_date, end_date):
    # Calculate the number of days (as a decimal) between two dates, excluding weekends.

    # Ensure start_date and end_date are datetime objects
    if isinstance(start_date, str) or (isinstance(start_date, datetime) and start_date.tzinfo is not None):
        start_date = parse_date(start_date)
    if isinstance(end_date, str) or (isinstance(end_date, datetime) and end_date.tzinfo is not None):
        end_date = parse_date(end_date)

    if start_date > end_date:
        logger.warning("Start date is after end date. Returning 0.")
        return 0.0  # Avoid negative or erroneous calculations

    total_hours = 0
    current_date = start_date

    while current_date < end_date:
        if current_date.weekday() < 5:  # Monday to Friday are considered workdays
            next_date = min(end_date, current_date + timedelta(days=1))
            total_hours += (next_date - current_date).total_seconds() / 3600  # Convert to hours
        current_date += timedelta(days=1)

    return round(total_hours, 2)
