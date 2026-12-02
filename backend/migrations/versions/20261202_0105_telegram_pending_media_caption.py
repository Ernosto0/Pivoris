"""Telegram photo flow: keep the owner's caption on the pending photo.

Revision 0105, parent 0104 (Telegram owner channel improvements, Wave 1, S1).

``telegram_pending_media`` is now the state of the photo buttons: its ``id`` is the single-use
reference in the button's callback data and ``caption`` holds the text that came with the photo, so
a chosen "Post" can carry it and a "Story" can drop it. The row is deleted when the owner decides.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0105"
down_revision: str | None = "0104"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("telegram_pending_media", sa.Column("caption", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("telegram_pending_media", "caption")
