from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
CLAIM_DATA_CSV = DATA_DIR / "Claim Data.csv"
ENROLLMENT_CSV = DATA_DIR / "Enrollment details.csv"
RESOLUTION_CSV = DATA_DIR / "Resolution.csv"
ATTACHMENTS_DIR = DATA_DIR / "attachments"
