# add_ai_developers.py

import pandas as pd
import logging

from config import (
    LOGGING_LEVEL, LOGGING_FORMAT,
)

# --- Logging setup ---
logging.basicConfig(level=LOGGING_LEVEL, format=LOGGING_FORMAT)
logger = logging.getLogger(__name__)

# Read the AI developer list from resource plan and info.xlsx file
def load_ai_developers(resource_plan_file):
    try:
        # Read the resource plan and extract developer logins (column D, index 3)
        resource_plan_df = pd.read_excel(resource_plan_file)
        logins = resource_plan_df.iloc[:, 3].astype(str).str.strip().str.lower()  # Extract and normalize logins from column D
        teams = resource_plan_df.iloc[:, 9]  # Column J (0-indexed, so J is 9)
        # Create a DataFrame with clean logins and team info
        ai_df = pd.DataFrame({
            'login': logins.astype(str).str.strip().str.lower(),
            'team': teams
        }).dropna(subset=['login'])  # Drop rows with missing logins

        # Remove duplicates to keep only the first team per login
        ai_df = ai_df.drop_duplicates(subset='login', keep='first')

        ai_developers_dict = ai_df.set_index('login')['team'].to_dict()
        logger.info(f"Loaded {len(ai_developers_dict)} AI developer logins.")
        return ai_developers_dict
    except Exception as e:
        logger.info(f"Error loading AI developer logins: {str(e)}")
        return []


def add_is_ai_developer_column(history_df, ai_developers_dict, df_name):
    try:

        # Normalize logins: fill NaNs, lowercase + strip
        normalized_logins = (
            history_df['pr_author_login']
            .fillna('')                # replace NaN with empty string
            .astype(str)               # ensure all entries are strings
            .str.strip()               # remove leading/trailing whitespace
            .str.lower()               # lowercase everything
        )

        # Compare normalized logins against AI developer set
        is_ai = normalized_logins.isin(ai_developers_dict.keys())

        # Map team values using the normalized login, defaulting to 'unknown_team' if not found
        team_values = normalized_logins.map(ai_developers_dict).fillna('unknown_team')
        is_ai_col_name = 'is_ai_enabled_flag'

        # if 'is_ai_developer' in history_df.columns:
        #     # If the 'Is AI Developer' column already exists, update its values
        #     history_df['is_ai_developer'] = is_ai
        #     logger.info(f"'is_ai_developer' column already exists in '{df_name}' sheet. Updating values.")
        # else:
        #     # If the column doesn't exist, insert it right after the 'Assignee Email' column
        #     insert_position = history_df.columns.get_loc('PR Author login') + 1
        #     history_df.insert(loc=insert_position, column='is_ai_developer', value=is_ai)
        #     logger.info(f"Added 'is_ai_developer' column to '{df_name}' successfully.")

        if is_ai_col_name in history_df.columns:
            # If the 'is_ai_enabled_flag' column already exists, update its values
            history_df[is_ai_col_name] = is_ai
            logger.info(f"'{is_ai_col_name}' column already exists in '{df_name}' sheet. Updating values.")
        else:
            insert_position = history_df.columns.get_loc('pr_author_login') + 1
            history_df.insert(loc=insert_position, column=is_ai_col_name, value=is_ai)
            logger.info(f"Added '{is_ai_col_name}' column to '{df_name}' successfully.")

        # Insert 'team_name' column
        team_col_name = 'team_name'
        if team_col_name in history_df.columns:
            history_df[team_col_name] = team_values
        else:
            insert_position = history_df.columns.get_loc(is_ai_col_name) + 1
            history_df.insert(loc=insert_position, column=team_col_name, value=team_values)
            logger.info(f"Added '{team_col_name}' column to '{df_name}' successfully.")

        return history_df

    except Exception as e:
        logger.info(f"Error adding 'is_ai_developer' column: {e}")
        return None