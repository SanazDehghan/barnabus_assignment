from sqlalchemy import Column, String, Integer, DateTime, Boolean, JSON, Index
from sqlalchemy.sql import func
from app.models.base import Base


class IngestionLineage(Base):
    """Model for tracking data ingestion lineage."""

    __tablename__ = "ingestion_lineage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_name = Column(String(255), nullable=False, index=True)
    table_name = Column(String(255), nullable=False)
    columns = Column(JSON, nullable=False)  # Store column definitions as JSON
    row_count = Column(Integer, nullable=False)
    ingestion_timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    file_md5 = Column(String(32), nullable=False, unique=True, index=True)
    source = Column(String(50), default="upload", nullable=False)
    status = Column(String(50), default="success", nullable=False)
    archived = Column(Boolean, default=False, nullable=False, index=True)
    archived_at = Column(DateTime(timezone=True), nullable=True)

    # Composite index for efficient queries
    __table_args__ = (
        Index('idx_dataset_timestamp', 'dataset_name', 'ingestion_timestamp'),
        Index('idx_status_archived', 'status', 'archived'),
    )

    def to_dict(self):
        """Convert model to dictionary."""
        return {
            "id": self.id,
            "dataset_name": self.dataset_name,
            "table_name": self.table_name,
            "columns": self.columns,
            "row_count": self.row_count,
            "ingestion_timestamp": self.ingestion_timestamp.isoformat() if self.ingestion_timestamp else None,
            "file_md5": self.file_md5,
            "source": self.source,
            "status": self.status,
            "archived": self.archived,
            "archived_at": self.archived_at.isoformat() if self.archived_at else None
        }