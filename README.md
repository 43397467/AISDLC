# Github PR Analytics ETL

This project provides ETL (Extract, Transform, Load) pipeline for collecting, processing, and analyzing Pull Request (PR) data from Github repositories.
It supports exporting analytics to Excel and generating summary plots for code review metrics.

## 📦 Installation

1. **Clone the repository** (or download the project files).
2. **Create a virtual environment (optional but recommended):**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate

3. **Install dependencies:**  
   pip install -r requirements.txt

4. **Before running scripts, you must set the variables in a .env file located in the project folder**  
   Some of the "environment variables" in .env file are self explanatory and some of them have instruction comments inside file itself.

5. **Prepare 'resource plan and info.xlsx' file located in the project folder**  
   Please fill 'D' (ai developers bitbucket logins) and 'J' (team names) column in this file.

6. **Run the following files in sequence:**

   1. __general_bitbucket_stg01_vXX.py__  
   This script connects to Bitbucket, authenticates to Bitbucket and fetches PRs, commits, comments, files, and user data using the REST API.  
   Saves raw data to bitbucket_raw_data.json and bitbucket_user_data.json  

   2. __general_bitbucket_stg02_vXX.py__  
   Loads raw data and user data.  
   Processes and transforms PR records. 
   Calculates code review lead times and other metrics.  
   Prepares fact tables and presentation summaries.  
   Exports results to Excel and generates summary plots.  


ℹ️ Note: While running the scripts, please monitor the log messages displayed in the terminal. They may include important status updates, warnings, or instructions that require your attention. Be sure to follow any prompts or guidance provided.

For questions or contributions, please contact:  
Authors: Alexey Krylov, Vakhtang Dolidze  
Initial Date: May 1, 2025  
Last Updated: july 04, 2025