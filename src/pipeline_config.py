"""Configuration contract for the Phase 2 Zippto Night Owl cleaning pipeline.

IMPORTANT:
No raw ZIP dataset was available in the workspace during Phase 1 or Phase 2.
All column names below MUST be verified and mapped via a JSON config file
generated from actual Phase 1 inspection before running on real data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")

# Confirmed business definitions from the project brief:
# - Night order interval: [00:00:00, 04:00:00) IST (00:00 inclusive, 04:00 exclusive)
# - Night Owl launch: 28 September 2026, 00:00:00 IST
NIGHT_START_HOUR = 0
NIGHT_END_HOUR_EXCLUSIVE = 4
NIGHT_OWL_LAUNCH_IST = datetime(2026, 9, 28, 0, 0, 0, tzinfo=IST)

DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_PROCESSED_DIR = Path("data/processed")
DEFAULT_REPORT_DIR = Path("reports/artifacts")


@dataclass(frozen=True)
class DatasetSpec:
    """Declares a logical dataset and the filename expected under data/raw/."""

    logical_name: str
    filename: str
    required: bool = True
    primary_key: str | None = None
    city_column: str | None = None
    timestamp_columns: tuple[str, ...] = ()
    monetary_columns: tuple[str, ...] = ()


@dataclass
class PipelineConfig:
    """Schema mapping verified against real Phase 1 data prior to execution."""

    raw_dir: Path = DEFAULT_RAW_DIR
    processed_dir: Path = DEFAULT_PROCESSED_DIR
    report_dir: Path = DEFAULT_REPORT_DIR
    schema_verified: bool = False
    datasets: dict[str, DatasetSpec] = field(default_factory=dict)
    city_alias_map: dict[str, str] = field(default_factory=dict)
    status_delivered_values: tuple[str, ...] = ("delivered",)
    status_cancelled_values: tuple[str, ...] = ("cancelled", "canceled")
    status_refunded_values: tuple[str, ...] = ("refunded",)
    test_order_flag_column: str | None = None
    order_id_column: str = "order_id"
    customer_id_column: str = "customer_id"
    store_id_column: str = "store_id"
    rider_id_column: str = "rider_id"
    order_timestamp_column: str = "order_timestamp"
    order_status_column: str = "order_status"
    refund_amount_column: str | None = None
    refund_order_id_column: str = "order_id"
    refund_id_column: str | None = None
    naive_timestamp_assumed_tz: str | None = None  # Never guess; None marks unresolved
