# general_github_stg02_v13.py

import os
import json
import logging
import copy
from datetime import datetime
import threading
import pandas as pd

from config import (
    LOGGING_LEVEL, LOGGING_FORMAT,
    RESOURCE_PLAN_FILE, GITHUB_BRANCHES,
    GITHUB_START_CR_CALC_LOGIC_RAW, GITHUB_START_DATE, GITHUB_END_DATE
)
from github_processing import (
    calculate_code_review_lead_time,
    filter_by_branches,
    prepare_dataset_for_staging,
    select_columns,
    prepare_dataset_fact_table_cr_lead_time,
)
from github_analytics import (
    prepare_dataset_for_presentation,
    create_monthly_summary_plot,
)
from github_export import (
    export_to_excel,
    export_dataframe_to_csv,
    export_plot_image,
)

# --- Logging setup ---
logging.basicConfig(level=LOGGING_LEVEL, format=LOGGING_FORMAT)
logger = logging.getLogger(__name__)


def main():
    logger.info(f"Start time: {datetime.now()}")
    logger.info("Reading data from github_raw_data.json...")

    # --- Thread-safe user data ---
    user_data_df = pd.DataFrame(columns=['user_login', 'user_id', 'user_name', 'user_email', 'user_added_at'])
    user_data_lock = threading.Lock()

    # --- Load raw data ---
    with open("github_raw_data.json", "r") as f:
        raw_data = json.load(f)

    # --- Flatten/transform raw data if needed ---
    # If raw_data is a list of PR bundles, flatten as needed
    final_dataset = []
    for entry in raw_data:
        # If fetcher already produces flat records, this step may not be needed
        if "repo_name" in entry and "pr" in entry:
            # If we have a process_pr_data function, I can use it here
            from github_processing import process_pr_data  # avoid circular import
            pr_record = process_pr_data(entry, entry["repo_name"], user_data_df)
            if pr_record:
                final_dataset.append(pr_record)
        else:
            final_dataset.append(entry)

    # --- Calculate code review lead time ---
    GITHUB_START_CR_CALC_LOGIC = GITHUB_START_CR_CALC_LOGIC_RAW.lower().strip() if GITHUB_START_CR_CALC_LOGIC_RAW else "after_ready_for_review"
    raw_data_for_export = calculate_code_review_lead_time(final_dataset, GITHUB_START_CR_CALC_LOGIC)

    # --- Prepare for staging (business logic, AI developer, etc.) ---
    raw_data_for_staging = copy.deepcopy(raw_data_for_export)
    staging_data_df, user_data_df = prepare_dataset_for_staging(
        raw_data_for_staging, RESOURCE_PLAN_FILE, GITHUB_BRANCHES, user_data_df
    )

    # --- Prepare fact table (filtered, renamed columns, etc.) ---
    staging_data_for_cr_lead_time_fact_df = copy.deepcopy(staging_data_df)
    fact_cr_lead_time_df = prepare_dataset_fact_table_cr_lead_time(
        staging_data_for_cr_lead_time_fact_df, GITHUB_START_CR_CALC_LOGIC
    )

    # --- Analytics: summary for presentation ---
    data_for_cr_lead_time_report_df = copy.deepcopy(fact_cr_lead_time_df)
    cr_lead_time_report_df = prepare_dataset_for_presentation(data_for_cr_lead_time_report_df)

    # --- Analytics: plot ---
    plot_image_path = None
    if cr_lead_time_report_df is not None and not cr_lead_time_report_df.empty:
        plot_filename = f"monthly_summary_plot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        plot_image_path = create_monthly_summary_plot(cr_lead_time_report_df, plot_filename)
    else:
        logger.info("Presentation data is empty, skipping plot generation.")

    # --- Export to Excel ---
    export_to_excel(
        raw_data_for_export,
        staging_data_df,
        fact_cr_lead_time_df,
        cr_lead_time_report_df,
        user_data_df,
        plot_image_path=plot_image_path,
        github_start_date=GITHUB_START_DATE,
        github_end_date=GITHUB_END_DATE
    )

    # --- Export user data to JSON ---
    user_data_df = user_data_df.drop_duplicates(subset=['user_login', 'user_id', 'user_name', 'user_email'])
    user_data_df = user_data_df.reset_index(drop=True)
    user_data_df.to_json("github_user_data.json", orient="records", force_ascii=False, indent=2)
    logger.info(f"Saved user data to github_user_data.json")

    logger.info(f"End time: {datetime.now()}")

if __name__ == "__main__":
    main()