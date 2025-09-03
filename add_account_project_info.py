# add_account_project_info.py

import pandas as pd
import logging

from config import (
    LOGGING_LEVEL, LOGGING_FORMAT,
)

# --- Logging setup ---
logging.basicConfig(level=LOGGING_LEVEL, format=LOGGING_FORMAT)
logger = logging.getLogger(__name__)

# function to load account name and project name from resource plan file, info tab
def load_account_project_info(resource_plan_file):
    account_name = None
    project_name = None

    # The function in general_github_01_v10.py expects a dictionary.
    # Let's prepare to return a dictionary.
    account_info = {'Account': None, 'Project': None}


    if not resource_plan_file:
        logger.warning("Resource plan file path is not provided.")
        # Return a dictionary with default None values
        return account_info

    try:
        # Read the resource plan and extract account and project names
        # By default, read_excel treats the first row as header.
        # So, iloc[0,3] refers to the first data row (Excel row 2), fourth column (Excel col D).
        resource_plan_df = pd.read_excel(resource_plan_file, sheet_name='Info')

        # Check if the DataFrame has at least 1 row (for index 0)
        # and at least 5 columns (for index 3 and 4 for account and project respectively)
        if resource_plan_df.shape[0] > 0 and resource_plan_df.shape[1] > 4:
            account_name_val = resource_plan_df.iloc[0, 3] 
            project_name_val = resource_plan_df.iloc[0, 4]  

            if pd.isna(account_name_val):
                logger.warning(f"Account name is missing or empty in the resource plan file (sheet 'Info', cell D2).")
                # account_name remains None
            else:
                account_name = str(account_name_val) # Ensure it's a string

            if pd.isna(project_name_val):
                logger.warning(f"Project name is missing or empty in the resource plan file (sheet 'Info', cell E2).")
                # project_name remains None
            else:
                project_name = str(project_name_val) # Ensure it's a string
            
            if account_name and project_name:
                logger.info(f"Loaded account name: {account_name}, project name: {project_name}")
            elif account_name:
                logger.info(f"Loaded account name: {account_name}. Project name is missing/empty.")
            elif project_name:
                logger.info(f"Loaded project name: {project_name}. Account name is missing/empty.")
            else:
                logger.warning("Both account name and project name are missing/empty in the specified cells (D2, E2).")

        else:
            logger.warning(
                f"Sheet 'Info' in '{resource_plan_file}' does not have enough rows/columns "
                f"to access data at expected cells (D2 for account, E2 for project). "
                f"DataFrame shape: {resource_plan_df.shape}"
            )
            # account_name and project_name remain None

        account_info['Account'] = account_name
        account_info['Project'] = project_name
        return account_info

    except FileNotFoundError:
        logger.error(f"Error loading account/project info: Resource plan file '{resource_plan_file}' not found.")
        account_info['Account'] = "Undefined_FileNotFound"
        account_info['Project'] = "N/A_FileNotFound"
        return account_info
    except ValueError as ve: # Catches errors like sheet not found
        logger.error(f"Error parsing Excel file '{resource_plan_file}': {str(ve)}")
        account_info['Account'] = "Undefined_SheetError"
        account_info['Project'] = "N/A_SheetError"
        return account_info
    except Exception as e:
        logger.error(f"An unexpected error occurred loading account/project info: {str(e)}")
        account_info['Account'] = "Undefined_Error"
        account_info['Project'] = "N/A_Error"
        return account_info