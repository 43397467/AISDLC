# utils_fetch_github.py

import requests
import time
import pandas as pd
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import logging
from config import LOGGING_LEVEL, LOGGING_FORMAT, GITHUB_CONCURRENCY_LIMIT

# --- Logging setup ---
logging.basicConfig(level=LOGGING_LEVEL, format=LOGGING_FORMAT)
logger = logging.getLogger(__name__)

############################################
# Utility functions for rate limiting & retry
############################################

def check_rate_limit(session, GITHUB_API_URL):
    url = f"{GITHUB_API_URL}/rate_limit"
    try:
        response = session.get(url)
        response.raise_for_status()
        rate_limit = response.json()
        remaining = rate_limit['rate']['remaining']
        reset_time = datetime.fromtimestamp(rate_limit['rate']['reset'])
        if remaining == 0:
            logger.info(f"Rate limited. Waiting until reset at {reset_time}")
            wait_for_rate_limit_reset(reset_time)
        return True
    except requests.RequestException as e:
        logger.error(f"Error checking rate limit: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return False


def wait_for_rate_limit_reset(reset_time):
    now = datetime.now()
    sleep_time = (reset_time - now).total_seconds()
    if sleep_time > 0:
        logger.info(f"Sleeping for {sleep_time} seconds until rate limit reset at {reset_time}")
        time.sleep(sleep_time)
    else:
        time.sleep(60)


def check_if_next_page_exists(linkHeader):
    if linkHeader is not None:
        for link in linkHeader.split(','):
            if 'rel="next"' in link:
                return True
    return False


def fetch_with_retries(session, GITHUB_API_URL, url, params, retries=3, backoff_factor=1):
    for attempt in range(retries):
        try:
            response = session.get(url, params=params)
            response.raise_for_status()
            logger.debug(f"Rate limit remaining: {response.headers.get('X-RateLimit-Remaining')}")
            return response
        except requests.RequestException as e:
            code = getattr(e.response, "status_code", None)
            logger.error(f"Request error (attempt {attempt+1}): {e}")
            # If we get a 403 or 429 error, wait longer
            if code in (403, 429):
                check_rate_limit(session, GITHUB_API_URL)
            sleep = backoff_factor * (2 ** attempt)
            logger.info(f"Backing off for {sleep} seconds...")
            time.sleep(sleep)
    return None


# --- Fetching functions ---

############################################
# GitHub API fetching functions
############################################

def fetch_repos_for_org(session, GITHUB_API_URL, GITHUB_ORG_NAME, page_number=1, repos=None):
    if repos is None:
        repos = []
    repos_url = f"{GITHUB_API_URL}/orgs/{GITHUB_ORG_NAME}/repos"
    params = {"page": page_number, "per_page": 100}
    response = fetch_with_retries(session, GITHUB_API_URL, repos_url, params)
    if response is not None:
        repos.extend(response.json())
        linkHeader = response.headers.get('Link')
        if check_if_next_page_exists(linkHeader):
            return fetch_repos_for_org(session, GITHUB_API_URL, GITHUB_ORG_NAME, page_number + 1, repos)
    else:
        logger.error("Error fetching repos.")
    if page_number == 1:  # Only log once, at the end of the recursion
        logger.info(f"Total repositories fetched: {len(repos)}")
    return repos


def fetch_prs_for_specific_repo(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, page_number=1, prs=None):
    if prs is None:
        prs = []
    prs_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/pulls"
    params = {"state": "all", "page": page_number, "per_page": 100}
    response = fetch_with_retries(session, GITHUB_API_URL, prs_url, params)
    if response is not None:
        prs.extend(response.json())
        linkHeader = response.headers.get('Link')
        if check_if_next_page_exists(linkHeader):
            return fetch_prs_for_specific_repo(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, page_number + 1, prs)
    else:
        logger.error(f"Error fetching PRs for repo '{repo_name}'.")
    if page_number == 1:
        logger.info(f"Total PRs fetched for repo '{repo_name}': {len(prs)}")
    return prs


def fetch_pr_ready_for_review_event(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID, page_number=1):
    """Fetch events for a specific PR."""
    events = []
    events_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/issues/{prID}/events"
    def fetch_all_events_pages(page_num):
        response = fetch_with_retries(session, GITHUB_API_URL, events_url, {"page": page_num, "per_page": 100})
        if response is not None:
            page_events = response.json()
            events.extend(page_events)
            linkHeader = response.headers.get('Link')
            if check_if_next_page_exists(linkHeader):
                fetch_all_events_pages(page_num + 1)
    try:
        fetch_all_events_pages(1)
        if not events:
            logger.warning(f"No events for PR {prID} in {repo_name}")
            return None
        # Filter events to only include 'review_requested'
        # Sort events by created_at in ascending order (oldest first)
        events_sorted = sorted(
            [e for e in events if e.get('created_at')],
            key=lambda e: e['created_at']
        )
        for event in events_sorted:
            if event.get('event') == 'review_requested':
                # The date field is usually 'created_at'
                ready_for_review_date = event.get('created_at')
                return ready_for_review_date if ready_for_review_date else None
        return None
    except Exception as e:
        logger.error(f"Error in fetch_pr_events for PR {prID}: {e}")
        return None    


def fetch_pr_commit_users_enhanced(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID, user_data_df, user_data_lock, page_number=1):
    """Returns commit and user data with commit timestamps"""
    commits = []
    commits_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/pulls/{prID}/commits"
    def fetch_all_commits_pages(page_num):
        response = fetch_with_retries(session, GITHUB_API_URL, commits_url, {"page": page_num, "per_page": 100})
        if response is not None:
            page_commits = response.json()
            commits.extend(page_commits)
            linkHeader = response.headers.get('Link')
            if check_if_next_page_exists(linkHeader):
                fetch_all_commits_pages(page_num + 1)
    try:
        fetch_all_commits_pages(1)
        if not commits:
            logger.warning(f"No commits for PR {prID} in {repo_name}")
            return None

        # Extract user data from first commit
        committer_login = commits[0]['committer']['login'] if commits[0]['committer'] is not None else None
        committer_id = commits[0]['committer']['id'] if commits[0]['committer'] is not None else None
        committer_name = commits[0]['commit']['committer']['name'] if commits[0]['commit']['committer'] is not None else None
        committer_email = commits[0]['commit']['committer']['email'] if commits[0]['commit']['committer'] is not None else None

        commit_author_email = commits[0]['commit']['author']['email'] if commits[0]['commit']['author'] is not None else None
        commit_author_name = commits[0]['commit']['author']['name'] if commits[0]['commit']['author'] is not None else None
        commit_author_login = commits[0]['author']['login'] if commits[0]['author'] is not None else None
        commit_author_id = commits[0]['author']['id'] if commits[0]['author'] is not None else None
        commit_author_added_at = commits[0]['commit']['author']['date'] if commits[0]['commit']['author'] is not None else None
        commits_number = len(commits)


        def safe_str(value):
            return str(value).strip() if value is not None else None

        # Extract commit timestamps
        all_commits_data = []
        for commit in commits:
            commit_data = {
                'sha': commit.get('sha'),
                'author_date': commit['commit']['author']['date'] if commit['commit']['author'] else None,
                'committer_date': commit['commit']['committer']['date'] if commit['commit']['committer'] else None,
                'message': commit['commit']['message'] if commit['commit'] else None
            }
            all_commits_data.append(commit_data)

        commit_users_data = {
            'committer_login': safe_str(committer_login),
            'committer_id': committer_id,
            'committer_name': safe_str(committer_name),
            'committer_email': safe_str(committer_email),
            'commit_author_email': safe_str(commit_author_email),
            'commit_author_name': safe_str(commit_author_name),
            'commit_author_login': safe_str(commit_author_login),
            'commit_author_id': commit_author_id,
            'commits_number': commits_number,
            'commit_author_added_at': commit_author_added_at,
            'all_commits': all_commits_data
        }
        # Send only user-related data to gather_users_data
        user_data_only = {k: v for k, v in commit_users_data.items() if k != 'all_commits'}
        user_data_df = gather_users_data(user_data_only, user_data_df, user_data_lock)
        return commit_users_data, user_data_df

    except Exception as e:
        logger.error(f"Error in fetch_pr_commit_users_enhanced for PR {prID}: {e}")
        return None, user_data_df


def fetch_pr_files(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID, page_number=1):
    files = []
    added_lines = 0
    deleted_lines = 0
    files_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/pulls/{prID}/files"
    params = {"page": page_number, "per_page": 100}
    response = fetch_with_retries(session, GITHUB_API_URL, files_url, params)
    if response is not None:
        files.extend(response.json())
        for file in files:
            added_lines += file['additions']
            deleted_lines += file['deletions']
        linkHeader = response.headers.get('Link')
        if check_if_next_page_exists(linkHeader):
            more_lines, more_deleted = fetch_pr_files(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID, page_number + 1)
            added_lines += more_lines
            deleted_lines += more_deleted
    else:
        logger.error(f"Error fetching PR files for PR {prID} in repo '{repo_name}'.")
    return added_lines, deleted_lines


def fetch_pr_review_comments_and_users(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, pr_number, user_data_df, user_data_lock):
    def fetch_paginated_data(url, params=None):
        all_data = []
        while url:
            response = fetch_with_retries(session, GITHUB_API_URL, url, params)
            if response is None:
                break
            data = response.json()
            all_data.extend(data)
            link_header = response.headers.get("Link")
            if check_if_next_page_exists(link_header):
                next_page = [l.split(';')[0].strip()[1:-1] for l in link_header.split(',') if 'rel="next"' in l]
                url = next_page[0] if next_page else None
            else:
                break
        return all_data

    review_comments_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/pulls/{pr_number}/comments"
    review_comments = fetch_paginated_data(review_comments_url)
    reviews_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/pulls/{pr_number}/reviews"
    reviews = fetch_paginated_data(reviews_url)
    review_bodies = [r for r in reviews if r.get("body")]
    issue_comments_url = f"{GITHUB_API_URL}/repos/{GITHUB_ORG_NAME}/{repo_name}/issues/{pr_number}/comments"
    issue_comments = fetch_paginated_data(issue_comments_url)
    all_comments = review_comments + review_bodies + issue_comments
    user_tracker = {}
    comment_dates = []

    for comment in all_comments:
        user = comment.get("user", {})
        login = user.get("login")
        user_id = user.get("id")
        created_at = comment.get("created_at")
        email = user.get("email", None)
        if login and login not in user_tracker:
            user_tracker[login] = {
                "user_login": login,
                "user_id": user_id,
                "user_name": None,
                "user_email": email,
                "user_added_at": created_at
            }
        if created_at:
            try:
                # comment_dates.append(parser.parse(created_at))
                comment_dates.append(created_at)
            except Exception:
                pass

    for user_data in user_tracker.values():
        user_data_df = gather_users_data(user_data, user_data_df, user_data_lock)

    return {
        "total_comments": len(all_comments),
        "commenting_users": list(user_tracker.values()),
        "first_comment_date": min(comment_dates) if comment_dates else None
    }, user_data_df


def fetch_pr_data_bundle(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, pr, user_data_df, user_data_lock):
    """Fetch all data for one PR concurrently."""
    prID = pr['number']
    try:
        with ThreadPoolExecutor(max_workers=GITHUB_CONCURRENCY_LIMIT) as executor:
            futures = {
                'commits': executor.submit(fetch_pr_commit_users_enhanced, session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID, user_data_df, user_data_lock),
                'files': executor.submit(fetch_pr_files, session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID),
                'comments': executor.submit(fetch_pr_review_comments_and_users, session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID, user_data_df, user_data_lock),
                'ready_for_review': executor.submit(fetch_pr_ready_for_review_event, session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, prID)
            }
            results = {}
            for key, future in futures.items():
                try:
                    results[key] = future.result(timeout=30)
                except Exception as e:
                    logger.error(f"Error fetching {key} for PR {prID}: {e}")
                    results[key] = None
        # Unpack user_data_df from commits/comments
        commit_data, user_data_df = results['commits'] if results['commits'] else (None, user_data_df)
        comments_data, user_data_df = results['comments'] if results['comments'] else (None, user_data_df)
        return {
            'pr': pr,
            'commit_data': commit_data,
            'files_data': results['files'],
            'comments_data': comments_data,
            'ready_for_review_date': results['ready_for_review']
        }, user_data_df
    except Exception as e:
        logger.error(f"Error fetching PR bundle for PR {prID}: {e}")
        return None, user_data_df


############################################
# User Data Aggregation – Batch Processing
############################################

def gather_users_data(users_data, user_data_df, user_data_lock):
    with user_data_lock:
        if users_data is not None:
            author_login = users_data.get('commit_author_login', '')
            author_id = users_data.get('commit_author_id', None)
            author_name = users_data.get('commit_author_name', '')
            author_email = users_data.get('commit_author_email', '')
            author_added_at = users_data.get('commit_author_added_at', '')
            if author_login and not ((user_data_df['user_login'] == author_login) & 
                    (user_data_df['user_id'] == author_id) &
                    (user_data_df['user_name'] == author_name) &
                    (user_data_df['user_email'] == author_email)).any():
                new_author_data = {
                    'user_login': author_login,
                    'user_id': author_id,
                    'user_name': author_name,
                    'user_email': author_email,
                    'user_added_at': author_added_at
                }
                user_data_df = pd.concat([user_data_df, pd.DataFrame([new_author_data])], ignore_index=True)
            committer_login = users_data.get('committer_login', '')
            committer_id = users_data.get('committer_id', None)
            committer_name = users_data.get('committer_name', '')
            committer_email = users_data.get('committer_email', '')
            committer_added_at = users_data.get('commit_author_added_at', '')
            if not ((user_data_df['user_login'] == committer_login) & 
                    (user_data_df['user_id'] == committer_id) &
                    (user_data_df['user_name'] == committer_name) &
                    (user_data_df['user_email'] == committer_email)).any():
                new_committer_data = {
                    'user_login': committer_login,
                    'user_id': committer_id,
                    'user_name': committer_name,
                    'user_email': committer_email,
                    'user_added_at': committer_added_at 
                }
                user_data_df = pd.concat([user_data_df, pd.DataFrame([new_committer_data])], ignore_index=True)
        else:
            logger.error("User data is None; cannot gather user data.")
    return user_data_df