# github_analytics.py

import pandas as pd
import logging
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

logger = logging.getLogger(__name__)

def prepare_dataset_for_presentation(data_for_cr_lead_time_report_df):
    """
    Prepare a summary DataFrame for presentation/reporting.
    Groups by month, calculates median/average lead time, PR count, and acceptance rate.
    """
    logger.info("Preparing dataset for presentation layer...")

    required_cols = [
        'code_review_lead_time', 'date_pr_merged_month_iso', 'no_of_commits'
    ]
    if not all(col in data_for_cr_lead_time_report_df.columns for col in required_cols) or data_for_cr_lead_time_report_df.empty:
        logger.warning("Could not calculate presentation summary: required columns missing or DataFrame is empty.")
        return pd.DataFrame(columns=['pr_merge_date_month_iso', 'median_code_review_lead_time', 'average_code_review_lead_time', 'prs_count', 'acceptance_rate'])
        
    temp_df = data_for_cr_lead_time_report_df.copy()
    
    if not pd.api.types.is_datetime64_any_dtype(temp_df['date_pr_merged_month_iso']):
        try:
            temp_df['date_pr_merged_month_iso'] = pd.to_datetime(temp_df['date_pr_merged_month_iso'] + '-01')
        except Exception as e:
            logger.error(f"Error converting 'date_pr_merged_month_iso' to datetime: {e}. Skipping presentation data generation.")
            return pd.DataFrame(columns=['pr_merge_date_month_iso', 'median_code_review_lead_time', 'average_code_review_lead_time', 'prs_count', 'acceptance_rate'])

    temp_df['no_of_commits'] = pd.to_numeric(temp_df['no_of_commits'], errors='coerce').fillna(0)

    summary_by_month = temp_df.groupby('date_pr_merged_month_iso').agg(
        median_lead_time=('code_review_lead_time', 'median'),
        average_lead_time=('code_review_lead_time', 'mean'),
        prs_count=('pr_id', 'count'),
        acceptance_rate_numerator=('no_of_commits', lambda x: (x > 1).sum()),
        acceptance_rate_denominator=('no_of_commits', 'count')
    ).reset_index()

    summary_by_month['acceptance_rate'] = summary_by_month.apply(
        lambda row: row['acceptance_rate_numerator'] / row['acceptance_rate_denominator'] if row['acceptance_rate_denominator'] > 0 else 0.0,
        axis=1
    )
    
    summary_by_month.rename(columns={
        'median_lead_time': 'median_code_review_lead_time',
        'average_lead_time': 'average_code_review_lead_time',
        'prs_count': 'prs_count',
        'date_pr_merged_month_iso': 'pr_merge_date_month_iso'
    }, inplace=True)
    
    final_columns = ['pr_merge_date_month_iso', 'median_code_review_lead_time', 'average_code_review_lead_time', 'prs_count', 'acceptance_rate']
    summary_by_month = summary_by_month[final_columns]
    
    logger.info(f"Calculated presentation summary by month. Resulting shape: {summary_by_month.shape}")
    return summary_by_month

def create_monthly_summary_plot(summary_df, output_plot_filename):
    """
    Generates and saves a plot from the monthly summary DataFrame.
    """
    required_columns = ['pr_merge_date_month_iso', 'median_code_review_lead_time', 
                        'average_code_review_lead_time', 'prs_count', 'acceptance_rate']
    if summary_df.empty or not all(col in summary_df.columns for col in required_columns):
        logger.warning(f"Summary DataFrame is empty or missing required columns for plotting. Skipping plot generation.")
        return None

    plot_df = summary_df.copy()
    if not pd.api.types.is_datetime64_any_dtype(plot_df['pr_merge_date_month_iso']):
        try:
            plot_df['pr_merge_date_month_iso'] = pd.to_datetime(plot_df['pr_merge_date_month_iso'])
        except ValueError:
            logger.error("Could not convert 'pr_merge_date_month_iso' to datetime for plotting.")
            return None

    plot_df = plot_df.sort_values(by='pr_merge_date_month_iso')
    
    fig, ax1 = plt.subplots(figsize=(15, 8))

    color_median = 'tab:red'
    color_average = 'darkorange'
    ax1.set_xlabel('Month-Year')
    ax1.set_ylabel('Code Review Lead Time (Hours)', color=color_median)
    ax1.plot(plot_df['pr_merge_date_month_iso'], plot_df['median_code_review_lead_time'], color=color_median, linestyle='-', marker='o', label='Median Lead Time (Hours)')
    ax1.plot(plot_df['pr_merge_date_month_iso'], plot_df['average_code_review_lead_time'], color=color_average, linestyle='--', marker='x', label='Average Lead Time (Hours)')
    ax1.tick_params(axis='y', labelcolor=color_median)
    ax1.legend(loc='upper left')
    ax1.grid(True, axis='y', linestyle=':', alpha=0.7)

    ax2 = ax1.twinx() 
    color_count = 'tab:blue'
    color_acceptance = 'tab:green'
    
    ax2.set_ylabel('PRs Count / Acceptance Rate (%)', color=color_count) 
    ax2.bar(plot_df['pr_merge_date_month_iso'], plot_df['prs_count'], color=color_count, alpha=0.6, width=20, label='PRs Count')
    ax2.plot(plot_df['pr_merge_date_month_iso'], plot_df['acceptance_rate'] * 100, color=color_acceptance, linestyle=':', marker='s', linewidth=2, label='Acceptance Rate (%)')
    ax2.tick_params(axis='y', labelcolor=color_count)
    ax2.legend(loc='upper right')
    ax2.grid(True, axis='y', linestyle='--', alpha=0.5)

    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=1)) 
    plt.xticks(rotation=45, ha="right")
    
    plt.title('Monthly GitHub PR Metrics: CR Lead Times, Volume, and Acceptance Rate', fontsize=16, pad=20)
    fig.tight_layout(rect=[0, 0, 1, 0.96])

    try:
        plt.savefig(output_plot_filename)
        logger.info(f"Saved plot to {output_plot_filename}")
        plt.close(fig) 
        return output_plot_filename
    except Exception as e:
        logger.error(f"Error saving plot: {e}")
        plt.close(fig)
        return None