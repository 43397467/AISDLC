# config.py

import os
from dotenv import load_dotenv
from datetime import datetime
import logging
import pytz

TARGET_TIMEZONES = pytz.timezone(os.getenv("TIMEZONE", "UTC"))

# Load environment variables from .env file
load_dotenv()

SCRIPT_VERSION = "V13"
ACCOUNT_INFO = os.getenv("ACCOUNT_NAME")
JIRA_BASE_URL = os.getenv("JIRA_BASE_URL")
GITHUB_REPOS_RAW = os.getenv("GITHUB_REPOS", "all")
GITHUB_ORG_NAME = os.getenv("GITHUB_ORG_NAME")
GITHUB_CONCURRENCY_LIMIT = int(os.getenv("GITHUB_CONCURRENCY_LIMIT", 1))  # Max concurrent requests
GITHUB_START_DATE = os.getenv("GITHUB_START_DATE")
GITHUB_END_DATE = os.getenv("GITHUB_END_DATE")
RESOURCE_PLAN_FILE = os.getenv("RESOURCE_PLAN_FILE")
GITHUB_BRANCHES = os.getenv("GITHUB_BRANCHES")
GITHUB_START_CR_CALC_LOGIC_RAW = os.getenv("GITHUB_START_CR_CALC_LOGIC", "after_ready_for_review")  # Start date for Code Review Lead Time calculation

# Handle dates
try:
    GITHUB_START_DATE = datetime.strptime(GITHUB_START_DATE, '%Y-%m-%d').date()
    GITHUB_END_DATE = datetime.strptime(GITHUB_END_DATE, '%Y-%m-%d').date()
except (TypeError, ValueError):
    raise ValueError("GITHUB_START_DATE and GITHUB_END_DATE must be set and in YYYY-MM-DD format")

# Logging configuration
LOGGING_LEVEL = logging.INFO
LOGGING_FORMAT = '%(asctime)s - %(levelname)s - %(message)s'