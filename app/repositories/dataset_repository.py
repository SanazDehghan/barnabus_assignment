from sqlalchemy import text, Table, MetaData, inspect
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from app.core.logging import get_logger
from app.core.errors import DatabaseException, DatasetNotFoundException

logger = get_logger(__name__)


class DatasetRepository:
    """Repository for dataset-related database operations."""

    def __init__(self, db: Session):
        self.db = db
        self.metadata = MetaData()

    def table_exists(self, table_name: str) -> bool:
        """Check if a table exists in the database."""
        try:
            inspector = inspect(self.db.bind)
            return table_name in inspector.get_table_names()
        except Exception as e:
            logger.error(f"Error checking table existence: {e}")
            raise DatabaseException(f"Failed to check table existence: {str(e)}")

    def create_table_from_columns(self, table_name: str, columns: Dict[str, str]) -> None:
        """
        Create a new table with specified columns.

        Args:
            table_name: Name of the table to create
            columns: Dict mapping column names to SQL types
        """
        try:
            # Sanitize table name
            safe_table_name = self._sanitize_identifier(table_name)

            # Build CREATE TABLE statement
            column_defs = []

            # Check if 'id' column exists in the CSV data
            has_id_column = any(col.lower() == 'id' for col in columns.keys())

            if not has_id_column:
                # Add auto-increment id if not present in CSV
                column_defs.append("_id SERIAL PRIMARY KEY")

            for col_name, col_type in columns.items():
                safe_col_name = self._sanitize_identifier(col_name)
                # If this is the id column from CSV, make it primary key
                if col_name.lower() == 'id':
                    column_defs.append(f"{safe_col_name} {col_type} PRIMARY KEY")
                else:
                    column_defs.append(f"{safe_col_name} {col_type}")

            create_stmt = f"CREATE TABLE IF NOT EXISTS {safe_table_name} ({', '.join(column_defs)})"

            self.db.execute(text(create_stmt))
            self.db.commit()
            logger.info(f"Table '{safe_table_name}' created successfully")

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error creating table: {e}")
            raise DatabaseException(f"Failed to create table: {str(e)}")

    def insert_data(self, table_name: str, data: List[Dict[str, Any]]) -> int:
        """
        Insert data into a table.

        Args:
            table_name: Name of the table
            data: List of dictionaries containing row data

        Returns:
            Number of rows inserted
        """
        if not data:
            return 0

        try:
            safe_table_name = self._sanitize_identifier(table_name)

            # Get column names from first row
            columns = list(data[0].keys())
            safe_columns = [self._sanitize_identifier(col) for col in columns]

            # Build INSERT statement with placeholders
            columns_str = ", ".join(safe_columns)
            placeholders = ", ".join([f":{col}" for col in columns])
            insert_stmt = f"INSERT INTO {safe_table_name} ({columns_str}) VALUES ({placeholders})"

            # Execute bulk insert
            self.db.execute(text(insert_stmt), data)
            self.db.commit()

            logger.info(f"Inserted {len(data)} rows into '{safe_table_name}'")
            return len(data)

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error inserting data: {e}")
            raise DatabaseException(f"Failed to insert data: {str(e)}")

    def query_data(
            self,
            table_name: str,
            where_clause: Optional[str] = None,
            params: Optional[Dict[str, Any]] = None,
            limit: int = 50,
            offset: int = 0,
            order_by: Optional[str] = None,
            order_direction: str = "asc"
    ) -> List[Dict[str, Any]]:
        """
        Query data from a table with optional filtering and pagination.

        Args:
            table_name: Name of the table to query
            where_clause: Optional WHERE clause (parameterized)
            params: Parameters for the WHERE clause
            limit: Maximum number of rows to return
            offset: Number of rows to skip
            order_by: Column to order by
            order_direction: Sort direction ('asc' or 'desc')

        Returns:
            List of dictionaries representing rows
        """
        try:
            if not self.table_exists(table_name):
                raise DatasetNotFoundException(table_name)

            safe_table_name = self._sanitize_identifier(table_name)

            # Build query
            query = f"SELECT * FROM {safe_table_name}"

            if where_clause:
                query += f" WHERE {where_clause}"

            if order_by:
                safe_order_col = self._sanitize_identifier(order_by)
                direction = "DESC" if order_direction.lower() == "desc" else "ASC"
                query += f" ORDER BY {safe_order_col} {direction}"

            query += f" LIMIT {limit} OFFSET {offset}"

            # Execute query
            result = self.db.execute(text(query), params or {})

            # Convert to list of dicts
            rows = []
            for row in result:
                rows.append(dict(row._mapping))

            return rows

        except DatasetNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error querying data: {e}")
            raise DatabaseException(f"Failed to query data: {str(e)}")

    def count_rows(
            self,
            table_name: str,
            where_clause: Optional[str] = None,
            params: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Count rows in a table with optional filtering.

        Args:
            table_name: Name of the table
            where_clause: Optional WHERE clause
            params: Parameters for the WHERE clause

        Returns:
            Number of rows matching the criteria
        """
        try:
            if not self.table_exists(table_name):
                raise DatasetNotFoundException(table_name)

            safe_table_name = self._sanitize_identifier(table_name)

            query = f"SELECT COUNT(*) as count FROM {safe_table_name}"

            if where_clause:
                query += f" WHERE {where_clause}"

            result = self.db.execute(text(query), params or {})
            row = result.fetchone()

            return row[0] if row else 0

        except DatasetNotFoundException:
            raise
        except Exception as e:
            logger.error(f"Error counting rows: {e}")
            raise DatabaseException(f"Failed to count rows: {str(e)}")

    def get_table_columns(self, table_name: str) -> List[str]:
        """Get list of column names for a table."""
        try:
            inspector = inspect(self.db.bind)
            columns = inspector.get_columns(table_name)
            return [col['name'] for col in columns]
        except Exception as e:
            logger.error(f"Error getting table columns: {e}")
            raise DatabaseException(f"Failed to get table columns: {str(e)}")

    def move_table_to_archive(self, table_name: str, archive_schema: str) -> None:
        """
        Move a table to the archive schema.

        Args:
            table_name: Name of the table to archive
            archive_schema: Name of the archive schema
        """
        try:
            safe_table_name = self._sanitize_identifier(table_name)
            safe_schema = self._sanitize_identifier(archive_schema)

            # Move table to archive schema
            move_stmt = f"ALTER TABLE {safe_table_name} SET SCHEMA {safe_schema}"
            self.db.execute(text(move_stmt))
            self.db.commit()

            logger.info(f"Table '{safe_table_name}' moved to schema '{safe_schema}'")

        except Exception as e:
            self.db.rollback()
            logger.error(f"Error archiving table: {e}")
            raise DatabaseException(f"Failed to archive table: {str(e)}")

    def drop_table(self, table_name: str) -> None:
        """Drop a table from the database."""
        try:
            safe_table_name = self._sanitize_identifier(table_name)
            drop_stmt = f"DROP TABLE IF EXISTS {safe_table_name}"
            self.db.execute(text(drop_stmt))
            self.db.commit()
            logger.info(f"Table '{safe_table_name}' dropped")
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error dropping table: {e}")
            raise DatabaseException(f"Failed to drop table: {str(e)}")

    @staticmethod
    def _sanitize_identifier(identifier: str) -> str:
        """
        Sanitize SQL identifiers to prevent SQL injection.
        Only allows alphanumeric characters and underscores.
        """
        if not identifier:
            raise ValueError("Identifier cannot be empty")

        # Remove any characters that aren't alphanumeric or underscore
        sanitized = ''.join(c for c in identifier if c.isalnum() or c == '_')

        if not sanitized:
            raise ValueError(f"Invalid identifier: {identifier}")

        # Ensure it doesn't start with a number
        if sanitized[0].isdigit():
            sanitized = f"_{sanitized}"

        return sanitized