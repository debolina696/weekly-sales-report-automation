"""Project settings: all paths and business rules live here."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# --- Folders -------------------------------------------------------------
INBOX_DIR = BASE_DIR / "data" / "inbox"      # drop new raw uploads here
ARCHIVE_DIR = BASE_DIR / "data" / "archive"  # untouched raw data, kept forever
RUNS_DIR = BASE_DIR / "runs"                 # one dated folder per run

RUN_SUBFOLDERS = ["clean_data", "reports", "charts", "logs", "ml"]
RUN_NAME_SUFFIX = "weekly_sales"

# --- Input files an upload must contain ----------------------------------
ORDERS_FILE = "sales_orders.csv"
PRODUCTS_FILE = "products.csv"
REPS_FILE = "sales_reps.csv"
TARGETS_FILE = "weekly_targets.csv"
REQUIRED_FILES = [ORDERS_FILE, PRODUCTS_FILE, REPS_FILE, TARGETS_FILE]

# --- Cleaning rules ------------------------------------------------------
MAX_QUANTITY = 100          # orders above this are treated as outliers and rejected
VALID_STATUSES = ["Completed", "Returned", "Cancelled", "Pending"]
UNKNOWN_CUSTOMER = "UNKNOWN"
