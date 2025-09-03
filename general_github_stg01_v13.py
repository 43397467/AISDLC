# general_github_stg01_v13.py

import os
import json
import logging
from tqdm import tqdm
from datetime import datetime
from dateutil import parser
import threading
import pandas as pd

from config import (
    LOGGING_LEVEL, LOGGING_FORMAT,
    GITHUB_REPOS_RAW, GITHUB_ORG_NAME,
    GITHUB_START_DATE, GITHUB_END_DATE
)

from auth import get_github_session, check_github_authentication
from utils_fetch_github import (
    fetch_repos_for_org,
    fetch_prs_for_specific_repo,
    fetch_pr_ready_for_review_event,
    fetch_pr_commit_users_enhanced,
    fetch_pr_files,
    fetch_pr_review_comments_and_users,
    fetch_pr_data_bundle,
)

# --- Logging setup ---
logging.basicConfig(level=LOGGING_LEVEL, format=LOGGING_FORMAT)
logger = logging.getLogger(__name__)


def main():
    final_dataset = []

    # --- Thread-safe user data ---
    user_data_df = pd.DataFrame(columns=['user_login', 'user_id', 'user_name', 'user_email', 'user_added_at'])
    user_data_lock = threading.Lock()

    # --- Auth and session ---
    session, GITHUB_API_URL = get_github_session()

    if not check_github_authentication(session, GITHUB_API_URL):
        logger.error("Exiting due to failed authentication.")
        exit(1)

    # --- Repo list ---
    if GITHUB_REPOS_RAW == 'all':
        complete_set_of_repos = fetch_repos_for_org(session, GITHUB_API_URL, GITHUB_ORG_NAME)
    else:
        complete_set_of_repos = [{'name': repo.strip()} for repo in GITHUB_REPOS_RAW.split(',')]

    # --- Fetch data ---
    for repo in tqdm(complete_set_of_repos, desc="Processing Repositories", unit="repo"):
        repo_name = repo['name']
        all_prs = fetch_prs_for_specific_repo(session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name)
        filtered_prs = [
            pr for pr in all_prs
            if GITHUB_START_DATE <= parser.parse(pr['updated_at']).date() <= GITHUB_END_DATE
        ]
        if not filtered_prs:
            continue

        # --- Per-repo counters ---
        total_commits = 0
        total_files = 0
        total_comments = 0

        for pr in tqdm(filtered_prs, desc=f"PRs in {repo_name}", unit="PR", leave=False):
            pr_bundle, user_data_df = fetch_pr_data_bundle(
                session, GITHUB_API_URL, GITHUB_ORG_NAME, repo_name, pr, user_data_df, user_data_lock
            )
            if pr_bundle is None:
                continue

            commit_data = pr_bundle['commit_data']
            files_data = pr_bundle['files_data']
            comments_data = pr_bundle['comments_data']
            ready_for_review_date = pr_bundle['ready_for_review_date']
            final_dataset.append({
                "repo_name": repo_name,
                "pr": pr,
                "commit_data": commit_data,
                "files_data": files_data,
                "comments_data": comments_data,
                "ready_for_review_date": ready_for_review_date
            })

            # --- Accumulate totals ---
            if commit_data and 'commits_number' in commit_data:
                total_commits += commit_data['commits_number']
            # files_data is (added_lines, deleted_lines)
            if files_data and isinstance(files_data, tuple):
                total_files += sum(files_data)  # or just files_data[0] for added, files_data[1] for deleted
            if comments_data and 'total_comments' in comments_data:
                total_comments += comments_data['total_comments']

        # --- Log per-repo summary ---
        logger.info(
            f"Repo '{repo_name}': Total PRs: {len(filtered_prs)}, "
            f"Total commits: {total_commits}, Total files: {total_files}, Total comments: {total_comments}"
        )

    # --- Save fetched data to JSON ---
    with open("github_raw_data.json", "w") as f:
        json.dump(final_dataset, f, default=str, indent=2)
    logger.info(f"Saved {len(final_dataset)} PRs to github_raw_data.json")

    # --- Save user data to JSON  ---
    user_data_df = user_data_df.drop_duplicates(subset=['user_login', 'user_id', 'user_name', 'user_email'])
    user_data_df = user_data_df.reset_index(drop=True)
    user_data_df.to_json("github_user_data.json", orient="records", force_ascii=False, indent=2)
    logger.info(f"Saved user data to github_user_data.json")

if __name__ == "__main__":
    main()
