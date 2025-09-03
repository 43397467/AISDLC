# github_processing.py

import pandas as pd
import logging
import sys
import copy
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
from utils import parse_date, calculate_days_excluding_weekends
from add_ai_developers import load_ai_developers, add_is_ai_developer_column
from add_account_project_info import load_account_project_info

logger = logging.getLogger(__name__)


def process_repository_optimized(repo_name, filtered_prs, fetch_pr_data_bundle, user_data_df, user_data_lock, concurrency_limit=4):
    """
    Process all PRs for a repo concurrently and return results.
    fetch_pr_data_bundle should be a function that takes (repo_name, pr, user_data_df, user_data_lock) and returns (PR data bundle, updated user_data_df).
    """
    logger.info(f"Processing {len(filtered_prs)} PRs for {repo_name} concurrently")
    pr_data_results = []
    max_concurrent = min(concurrency_limit, len(filtered_prs))
    with ThreadPoolExecutor(max_workers=max_concurrent) as executor:
        future_to_pr = {
            executor.submit(fetch_pr_data_bundle, repo_name, pr, user_data_df, user_data_lock): pr
            for pr in filtered_prs
        }
        for future in tqdm(as_completed(future_to_pr),
                           total=len(future_to_pr),
                           desc="Processing PR Bundles",
                           unit="PR"):
            pr_bundle, user_data_df = future.result()
            if pr_bundle:
                pr_data_results.append(pr_bundle)
    logger.info(f"Completed fetching data for {len(pr_data_results)} PRs in {repo_name}")
    return pr_data_results, user_data_df

def process_pr_data(pr_data_bundle, repo_name, user_data_df):
    """
    Convert a single PR's fetched data into the final record format.
    """
    pr = pr_data_bundle['pr']
    commit_data = pr_data_bundle['commit_data']
    files_data = pr_data_bundle['files_data']
    comments_data = pr_data_bundle['comments_data']
    ready_for_review_date_str = pr_data_bundle['ready_for_review_date']
    
    if not commit_data:
        logger.warning(f"No commit data for PR {pr['number']}; skipping processing for this PR.")
        return None

    prID = pr['number']
    created_at_str = pr['created_at']

    commits_after_comment = calculate_commits_after_first_comment_optimized(commit_data, comments_data)
    
    all_commits_list = commit_data.get('all_commits', [])
    commits_after_pr_creation = calculate_commits_after_date(all_commits_list, created_at_str, "PR creation date")
    commits_after_pr_ready_for_review = calculate_commits_after_date(
        all_commits_list, 
        ready_for_review_date_str, 
        "PR ready for review date"
    )

    added_lines, deleted_lines = files_data if files_data else (0, 0)
    updated_at = pr['updated_at']
    pr_source_branch = pr['head']['ref']
    pr_target_branch = pr['base']['ref']
    
    calculated_author_login = None
    if not commit_data.get('commit_author_login'):
        author_name_for_lookup = commit_data.get('commit_author_name')
        if author_name_for_lookup:
            calculated_author_login = check_and_return_user_login(author_name_for_lookup, user_data_df)

    # Github PR author info
    pr_created_by = pr['user'].get('login', '')
    pr_created_by_identifier = pr['user'].get('id', None)
    pr_title = pr['title']
    status = pr['state']
    merged_at = pr['merged_at'] if pr['merged_at'] else None
    closed_at = pr['closed_at'] if pr['closed_at'] else None
    pr_merge_status = 'Merged' if pr['merged_at'] else 'Closed not merged' if pr['closed_at'] else 'Open'
    
    return {
        'repository_name': repo_name,
        'pr_source_branch': pr_source_branch,
        'pr_target_branch': pr_target_branch, 
        'pr_id': prID, 
        'pr_title': pr_title, 
        'pr_status': status, 
        'pr_create_date': created_at_str,
        'pr_ready_for_review_date': ready_for_review_date_str if ready_for_review_date_str else None,
        'pr_merge_date': merged_at,
        'pr_close_date': closed_at,
        'pr_update_date': updated_at,
        'pr_merge_status': pr_merge_status,
        'pr_created_by': pr_created_by,
        'pr_created_by_identifier': pr_created_by_identifier,
        'pr_author_login_calculated': calculated_author_login,
        'pr_author_login': commit_data.get('commit_author_login'),
        'pr_author_email': commit_data.get('commit_author_email'),
        'pr_author_name': commit_data.get('commit_author_name'),
        'pr_author_id': commit_data.get('commit_author_id'),
        'pr_committer_login': commit_data.get('committer_login'),
        'pr_committer_id': commit_data.get('committer_id'),
        'pr_committer_name': commit_data.get('committer_name'),
        'pr_committer_email': commit_data.get('committer_email'), 
        'no_of_commits': commit_data.get('commits_number'),
        'pr_added_lines_of_code': added_lines, 
        'pr_deleted_lines_of_code': deleted_lines,
        'pr_comment_count': comments_data.get('total_comments', 0) if comments_data else 0,
        'pr_first_comment_date': comments_data.get('first_comment_date') if comments_data else None,
        'no_of_commits_after_comment': commits_after_comment,
        'no_of_commits_after_pr_creation': commits_after_pr_creation, 
        'no_of_commits_after_pr_ready_for_review': commits_after_pr_ready_for_review
    }


def check_and_return_user_login(user_name, user_data_df):

    if user_data_df.empty or not user_name:
        return None
    user_row = user_data_df[user_data_df['user_name'] == user_name]
    if not user_row.empty:
        return user_row['user_login'].values[0]
    logger.warning(f"User login for {user_name} not found.")
    return None


def calculate_commits_after_first_comment_optimized(commit_data, review_data):
    try:
        first_comment_date_str = review_data.get('first_comment_date')
        if not first_comment_date_str:
            logger.debug("No comments recorded; returning 0 commits after comment")
            return 0
        first_comment_date = parse_date(first_comment_date_str)
        all_commits = commit_data.get('all_commits', [])
        if not all_commits:
            logger.debug("No commit timestamps found; returning 0")
            return 0
        count = 0
        for commit in all_commits:
            commit_date_str = commit.get('author_date') or commit.get('committer_date')
            if commit_date_str:
                try:
                    commit_date = parse_date(commit_date_str)
                    if commit_date > first_comment_date:
                        count += 1
                except Exception as e:
                    logger.warning(f"Error parsing commit date {commit_date_str}: {e}")
        logger.debug(f"{count} commits occurred after first comment")
        return count
    except Exception as e:
        logger.error(f"Error calculating commits after comment: {e}")
        return 0


def calculate_commits_after_date(all_commits_data, reference_date_str, reference_date_name="reference date"):
    """
    Calculates the number of commits that occurred after a given reference date.
    Prioritizes committer_date. Returns None if reference_date is invalid or calculation fails.
    Returns 0 if reference_date is valid but no commits are found after it.
    """
    try:
        if not reference_date_str:
            logger.debug(f"No {reference_date_name} provided; metric cannot be calculated.")
            return None
        
        reference_date = parse_date(reference_date_str)
        if not reference_date:
            logger.warning(f"Could not parse {reference_date_name}: '{reference_date_str}'; metric cannot be calculated.")
            return None

        if not all_commits_data:
            logger.debug(f"No commit data provided for {reference_date_name}; 0 commits after this date.")
            return 0

        count = 0
        for commit in all_commits_data:
            commit_date_str = commit.get('committer_date') or commit.get('author_date')
            if commit_date_str:
                try:
                    commit_date = parse_date(commit_date_str)
                    if commit_date and commit_date > reference_date:
                        count += 1
                except Exception as e:
                    logger.warning(f"Error parsing commit date '{commit_date_str}' while comparing with {reference_date_name}: {e}. Skipping this commit.")
        logger.debug(f"{count} commits occurred after {reference_date_name} ({reference_date_str})")
        return count
    except Exception as e:
        logger.error(f"Unexpected error calculating commits after {reference_date_name}: {e}")
        return None


def calculate_code_review_lead_time(dataset, start_logic):
    """Calculate Code Review Lead Time as difference between PR creation and PR merge/close date."""
    if not dataset:
        logger.warning("calculate_code_review_lead_time received an empty dataset.")
        return []
   
    for record in dataset:
        pr_created_at = parse_date(record['pr_create_date'])
        pr_merged_at = parse_date(record['pr_merge_date']) if record['pr_merge_date'] else None
        pr_closed_at = parse_date(record['pr_close_date']) if record['pr_close_date'] else None
        pr_ready_for_review_date = parse_date(record['pr_ready_for_review_date']) if record['pr_ready_for_review_date'] else None
        pr_first_comment_date = parse_date(record['pr_first_comment_date']) if record['pr_first_comment_date'] else None
        
        if start_logic == 'after_ready_for_review':
            start_date = pr_ready_for_review_date if pr_ready_for_review_date else pr_created_at
        elif start_logic == 'after_pr_creation':
            start_date = pr_created_at
        elif start_logic == 'after_first_comment':
            start_date = pr_first_comment_date if pr_first_comment_date else pr_created_at
        else:
            logger.error(f"Invalid start_logic '{start_logic}' provided. Defaulting to 'after_ready_for_review'.")
            start_date = pr_ready_for_review_date if pr_ready_for_review_date else pr_created_at
        
        if pr_merged_at:
            cr_lead_time = calculate_days_excluding_weekends(start_date, pr_merged_at)
        elif pr_closed_at:
            cr_lead_time = calculate_days_excluding_weekends(start_date, pr_closed_at) 
        else:
            cr_lead_time = None
                
        record['code_review_lead_time'] = cr_lead_time

    return dataset


def filter_by_branches(dataset, branches_env_value):
    """Filter dataset by branches specified in GITHUB_BRANCHES environment variable."""
    if not dataset:
        logger.warning("filter_by_branches received an empty dataset.")
        return []

    if branches_env_value == 'all' or not branches_env_value.strip():
        branches_to_consider_list = None
        logger.info("No branch filtering applied (GITHUB_BRANCHES='all'); marking all as valid.")
    else:
        branches_to_consider_list = [b.strip() for b in branches_env_value.split(',') if b.strip()]
        if not branches_to_consider_list:
            logger.warning(f"GITHUB_BRANCHES ('{branches_env_value}') parsed to an empty list. No branches will be considered valid.")
        else:
            logger.info(f"Filtering dataset for branches: {branches_to_consider_list}")

    valid_records_count = 0
    for record in dataset:
        target_branch = record.get('pr_target_branch', '').strip()
        
        if branches_to_consider_list is None:
            record['is_valid_branch'] = True
            valid_records_count += 1
        elif branches_to_consider_list and target_branch in branches_to_consider_list:
            record['is_valid_branch'] = True
            valid_records_count += 1
        else:
            record['is_valid_branch'] = False
    
    if branches_to_consider_list is not None and not branches_to_consider_list:
        logger.info(f"All {len(dataset)} records marked with is_valid_branch=False as GITHUB_BRANCHES resulted in no specific branches.")
    elif branches_to_consider_list is not None:
        differences = len(dataset) - valid_records_count
        logger.info(f"Filter by branches: {branches_to_consider_list}. Difference (marked invalid): {differences}. {valid_records_count} records are valid.")
    
    logger.info(f"filter_by_branches processed {len(dataset)} records, setting 'is_valid_branch' flags.")
    return dataset


def prepare_dataset_for_staging(dataset_for_staging, resource_plan_file, branches_env_value, user_data_df):
    """
    Prepare the dataset for analysis by applying business logic and transformations.
    Returns:
        staging_dataset_df: pd.DataFrame
        user_data_df: pd.DataFrame (updated)
    """
    logger.info("Preparing dataset for output sheet...")

    account_info = load_account_project_info(resource_plan_file)

    if account_info is None:
        logger.error("Failed to load account and project information. Exiting.")
        sys.exit(1)

    for record in dataset_for_staging:
        record['account_name'] = account_info.get('Account', 'Undefined')
        record['epam_project_name'] = account_info.get('Project', 'Undefined')
        
        if not record['pr_author_login']:
            record['pr_author_login'] = record['pr_author_login_calculated']
        if not record['pr_author_login']:
            record['pr_author_login'] = record['pr_created_by']
        if not record['pr_author_login']:
            record['pr_author_login'] = record['pr_committer_login']
    
        date_fields = [
            'pr_create_date', 'pr_merge_date', 'pr_close_date', 
            'pr_update_date', 'pr_first_comment_date', 'pr_ready_for_review_date'
        ]
        for date_field in date_fields:
            if record[date_field]:
                try:
                    record[date_field] = parse_date(record[date_field]) if record[date_field] else None
                except Exception as e:
                    logger.warning(f"Error parsing date for field {date_field}: {e}")
                    record[date_field] = None
                
                record[f'{date_field}_week_iso'] = record[date_field].isocalendar()[1] if record[date_field] else None
                record[f'{date_field}_week_year_iso'] = f"{record[date_field].isocalendar()[0]}-{record[date_field].isocalendar()[1]}" if record[date_field] else None
                record[f'{date_field}_month_iso'] = record[date_field].strftime('%Y-%m') if record[date_field] else None
                record[f'{date_field}_year_iso'] = record[date_field].strftime('%Y') if record[date_field] else None
        
        if 'code_review_lead_time' in record:
            if record['code_review_lead_time'] is None:
                record['is_valid_lead_time'] = False
            elif record['code_review_lead_time'] >= 0.05:
                record['is_valid_lead_time'] = True
            else:
                record['is_valid_lead_time'] = False

    logger.info("Validating branches in the dataset...")
    staging_dataset_w_branches = filter_by_branches(dataset_for_staging, branches_env_value)
    staging_dataset_df = pd.DataFrame(staging_dataset_w_branches)

    if staging_dataset_df.empty:
        logger.warning("Staging dataset is empty after adding AI developer column.")
        user_data_df = user_data_df.drop_duplicates(subset=['user_login', 'user_id', 'user_name', 'user_email'])
        user_data_df = user_data_df.reset_index(drop=True)
        return staging_dataset_df, user_data_df

    ai_developers = load_ai_developers(resource_plan_file)

    if not ai_developers:
        logger.info("No AI developers found. Exiting.")
        sys.exit(1)
    staging_dataset_df = add_is_ai_developer_column(staging_dataset_df, ai_developers, df_name="staging")

    # Clean up user_data_df before returning
    user_data_df = user_data_df.drop_duplicates(subset=['user_login', 'user_id', 'user_name', 'user_email'])
    user_data_df = user_data_df.reset_index(drop=True)

    return staging_dataset_df, user_data_df


def filter_staging_data_by_valid_is_flags(staging_data_for_presentation_df):
    """
    Returns a DataFrame filtered to rows where all specified flags are True.
    """
    logger.info("Filtering staging data by valid flags...")
    logger.info(f"Initial dataset size: {len(staging_data_for_presentation_df)} records")
    filtered_df = staging_data_for_presentation_df[
        (staging_data_for_presentation_df['is_valid_lead_time'] == True) &
        (staging_data_for_presentation_df['is_valid_branch'] == True) &
        (staging_data_for_presentation_df['is_ai_enabled_flag'] == True) &
        (staging_data_for_presentation_df['pr_merge_status'] == 'Merged')
    ]
    logger.info(f"Filtered dataset size: {len(filtered_df)} records")
    return filtered_df

def prepare_dataset_fact_table_cr_lead_time(staging_data_for_fact_df, calculation_logic='after_ready_for_review'):
    logger.info("Preparing dataset for fact table...")
    
    if calculation_logic == 'after_ready_for_review':
        no_of_commits_column = 'no_of_commits_after_pr_ready_for_review'
    elif calculation_logic == 'after_pr_creation':
        no_of_commits_column = 'no_of_commits_after_pr_creation'
    elif calculation_logic == 'after_first_comment':
        no_of_commits_column = 'no_of_commits_after_comment'
    elif calculation_logic == 'all_commits':
        no_of_commits_column = 'no_of_commits'
    else:
        logger.error(f"Invalid calculation logic specified: {calculation_logic}. Exiting.")
        sys.exit(1)
    
    required_columns = [
        'account_name', 'epam_project_name', 'team_name', 'repository_name',
        'pr_target_branch', 'pr_id', 'pr_merge_date', 'pr_merge_date_month_iso',
        'code_review_lead_time', no_of_commits_column
    ]
    
    if not all(col in staging_data_for_fact_df.columns for col in required_columns):
        missing_cols = [col for col in required_columns if col not in staging_data_for_fact_df.columns]
        logger.error(f"Missing required columns for fact table: {missing_cols}. Exiting.")
        sys.exit(1)

    valid_merged_prs_df = filter_staging_data_by_valid_is_flags(staging_data_for_fact_df)

    fact_table_df = valid_merged_prs_df[required_columns].copy()
    
    fact_table_df.rename(columns={
        'repository_name': 'repo_name',
        'pr_target_branch': 'target_branch',
        'pr_id': 'pr_id',
        'pr_merge_date': 'date_pr_merged',
        'pr_merge_date_month_iso': 'date_pr_merged_month_iso',
        'code_review_lead_time': 'code_review_lead_time',
        no_of_commits_column: 'no_of_commits'
    }, inplace=True)

    fact_table_df['calculation_logic'] = calculation_logic
    return fact_table_df

def select_columns(df, columns_to_keep):
    """
    Return a new DataFrame that contains only the specified columns.
    """
    kept_columns = [col for col in columns_to_keep if col in df.columns]
    return df.loc[:, kept_columns].copy()