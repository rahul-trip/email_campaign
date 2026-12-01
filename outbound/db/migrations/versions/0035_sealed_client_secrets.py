"""Chat apps' client secrets are kept encrypted.

``oauth_clients.secret`` now holds a confidential client's secret sealed with ``SECRETS_KEYS``
(AES-256-GCM, bound to the client id): ``sealed:<key version>:<nonce>:<ciphertext>``, longer than
the old 100 characters, so the column becomes TEXT. A secret stored in the clear before this is
sealed the next time the app is looked up (``OAuthService.client``); nothing is lost.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-01
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("oauth_clients") as batch:
        batch.alter_column(
            "secret", existing_type=sa.String(length=100), type_=sa.Text(), existing_nullable=True
        )


def downgrade() -> None:
    # Sealed secrets are longer than 100 characters; a downgrade drops them, and those apps
    # register again.
    op.execute("UPDATE oauth_clients SET secret = NULL WHERE length(secret) > 100")
    with op.batch_alter_table("oauth_clients") as batch:
        batch.alter_column(
            "secret", existing_type=sa.Text(), type_=sa.String(length=100), existing_nullable=True
        )
