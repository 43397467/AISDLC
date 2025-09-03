# github_export.py

import os
import logging
import pandas as pd
from openpyxl.drawing.image import Image

logger = logging.getLogger(__name__)

def export_to_excel(
    raw_dataset_for_export,
    staging_data_df,
    fact_cr_lead_time_df,
    cr_lead_time_report_df,
    user_data_df,
    plot_image_path=None,
    excel_filename=None,
    github_start_date=None,
    github_end_date=None
):
    """
    Export multiple DataFrames and an optional plot image to an Excel file.
    """
    logger.info("Preparing Excel export...")

    if excel_filename is None:
        # Use default naming if not provided
        if github_start_date is not None and github_end_date is not None:
            excel_filename = f"github_prs_{github_start_date}_{github_end_date}_as_of_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        else:
            excel_filename = f"github_prs_export_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    raw_data_df = pd.DataFrame(raw_dataset_for_export)

    with pd.ExcelWriter(excel_filename, engine='openpyxl') as writer:
        raw_data_df.to_excel(writer, sheet_name='raw_data', index=False, freeze_panes=(1, 0))
        staging_data_df.to_excel(writer, sheet_name='staging', index=False, freeze_panes=(1, 0))
        fact_cr_lead_time_df.to_excel(writer, sheet_name='fact_cr_lead_time', index=False, freeze_panes=(1, 0))
        cr_lead_time_report_df.to_excel(writer, sheet_name='cr_lead_time_report', index=False, freeze_panes=(1, 0))
        user_data_df.to_excel(writer, sheet_name='user_data', index=False, freeze_panes=(1, 0))
        if plot_image_path and os.path.exists(plot_image_path):
            try:
                workbook = writer.book
                graphs_sheet = workbook.create_sheet("graphs")
                img = Image(plot_image_path)
                graphs_sheet.add_image(img, 'A1')
                logger.info(f"Added plot from {plot_image_path} to 'graphs' sheet.")
            except Exception as e:
                logger.error(f"Could not add plot to Excel: {e}")
        elif plot_image_path:
            logger.warning(f"Plot image file not found at {plot_image_path}, skipping embedding in Excel.")
    logger.info(f"Export completed: {excel_filename}")

def export_dataframe_to_csv(df, filename):
    """
    Export a DataFrame to a CSV file.
    """
    try:
        df.to_csv(filename, index=False)
        logger.info(f"Exported DataFrame to CSV: {filename}")
    except Exception as e:
        logger.error(f"Error exporting DataFrame to CSV: {e}")

def export_plot_image(fig, filename):
    """
    Save a matplotlib figure to a file.
    """
    try:
        fig.savefig(filename)
        logger.info(f"Plot image saved to {filename}")
    except Exception as e:
        logger.error(f"Error saving plot image: {e}")