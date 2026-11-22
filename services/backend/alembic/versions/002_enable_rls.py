"""Enable Row Level Security (RLS) across all six TalkBridge tables.

Revision ID: 002_enable_rls
Revises: 001_initial_schema
Create Date: 2026-11-22

"""

from typing import Sequence, Union
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "002_enable_rls"
down_revision: Union[str, None] = "001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES: list[str] = [
    "app_devices",
    "device_push_tokens",
    "user_preferences",
    "call_sessions",
    "call_events",
    "webhook_events",
]


def upgrade() -> None:
    # Enable Row Level Security (RLS) on all public tables to prevent unauthorized
    # public PostgREST HTTP reads or writes via Supabase
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
