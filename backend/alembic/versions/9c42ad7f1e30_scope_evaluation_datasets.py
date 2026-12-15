"""scope evaluation datasets to projects"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9c42ad7f1e30"
down_revision: str | None = "536c996f9610"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evaluation_datasets",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_evaluation_datasets_project_id_projects",
        "evaluation_datasets",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_evaluation_datasets_project_id", "evaluation_datasets", ["project_id"])
    op.execute(
        """
        UPDATE evaluation_datasets AS d
        SET project_id = owners.project_id
        FROM (
            SELECT dataset_id, min(project_id::text)::uuid AS project_id
            FROM evaluation_tasks
            GROUP BY dataset_id
            HAVING count(DISTINCT project_id) = 1
        ) AS owners
        WHERE d.dataset_id = owners.dataset_id
        """
    )


def downgrade() -> None:
    op.drop_index("ix_evaluation_datasets_project_id", table_name="evaluation_datasets")
    op.drop_constraint(
        "fk_evaluation_datasets_project_id_projects", "evaluation_datasets", type_="foreignkey"
    )
    op.drop_column("evaluation_datasets", "project_id")
