# auth.py

import os
import requests
from dotenv import load_dotenv
import logging

load_dotenv()
logger = logging.getLogger(__name__)

def get_github_session():
    GITHUB_API_URL = os.getenv("GITHUB_API_URL", "https://api.github.com").rstrip('/')
    GITHUB_API_TOKEN = os.getenv("GITHUB_API_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Authorization": f"Bearer {GITHUB_API_TOKEN}",
        "User-Agent": "AI analytic scripts"
    }
    session = requests.Session()
    session.headers.update(headers)
    return session, GITHUB_API_URL

def check_github_authentication(session, GITHUB_API_URL):
    url = f"{GITHUB_API_URL}/user"
    try:
        response = session.get(url)
        if response.status_code == 200:
            user = response.json()
            logger.info(f"Authenticated as: {user.get('login')} (id: {user.get('id')})")
            return True
        else:
            logger.error(f"Authentication failed! Status code: {response.status_code}, Response: {response.text}")
            return False
    except Exception as e:
        logger.error(f"Error during authentication check: {e}")
        return False