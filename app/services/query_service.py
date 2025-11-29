import re
import time
from typing import Dict, Any, List, Optional, Tuple
from app.repositories.dataset_repository import DatasetRepository
from app.database.connection import get_db_context
from app.core.config import settings
from app.core.logging import get_logger
from app.core.errors import InvalidFilterException, DatasetNotFoundException

logger = get_logger(__name__)


class QueryService:
    """Service for handling dynamic query operations."""

    # Supported operators and their SQL equivalents
    OPERATORS = {
        '=': '=',
        '!=': '!=',
        '>': '>',
        '<': '<',
        '>=': '>=',
        '<=': '<=',
        'between': 'BETWEEN',
        'in': 'IN',
        'contains': 'LIKE'
    }

    def execute_query(
            self,
            dataset: str,
            filters: List[Dict[str, Any]],
            logic: str,
            limit: int = None,
            offset: int = 0,
            order_by: Optional[str] = None,
            order_direction: str = "asc"
    ) -> Dict[str, Any]:
        """
        Execute a dynamic query with nested filters.

        Args:
            dataset: Name of the dataset to query
            filters: List of filter definitions
            logic: Boolean logic expression using filter IDs
            limit: Maximum number of rows to return
            offset: Number of rows to skip
            order_by: Column to order by
            order_direction: Sort direction

        Returns:
            Dictionary with query results
        """
        start_time = time.time()

        # Validate and sanitize inputs
        limit = self._validate_limit(limit)
        table_name = f"dataset_{dataset}"

        # Build WHERE clause from filters
        where_clause, params, filter_summary = self._build_where_clause(filters, logic)

        # Execute query
        with get_db_context() as db:
            dataset_repo = DatasetRepository(db)

            # Check if table exists
            if not dataset_repo.table_exists(table_name):
                raise DatasetNotFoundException(dataset)

            # Get total count
            total_count = dataset_repo.count_rows(table_name, where_clause, params)

            # Get data
            rows = dataset_repo.query_data(
                table_name=table_name,
                where_clause=where_clause,
                params=params,
                limit=limit,
                offset=offset,
                order_by=order_by,
                order_direction=order_direction
            )

        duration_ms = (time.time() - start_time) * 1000

        logger.info(
            f"Query executed for dataset '{dataset}': "
            f"{len(rows)} rows returned, {total_count} total, {duration_ms:.2f}ms"
        )

        return {
            "rows": rows,
            "total_count": total_count,
            "returned_count": len(rows),
            "limit": limit,
            "offset": offset,
            "applied_filters": filter_summary,
            "query_duration_ms": round(duration_ms, 2),
            "source": "db"  # Will be overridden by cache service if cached
        }

    def _build_where_clause(
            self,
            filters: List[Dict[str, Any]],
            logic: str
    ) -> Tuple[str, Dict[str, Any], str]:
        """
        Build SQL WHERE clause from filter definitions and logic expression.

        Args:
            filters: List of filter definitions
            logic: Boolean logic expression

        Returns:
            Tuple of (where_clause, parameters, filter_summary)
        """
        if not filters:
            return None, {}, "No filters applied"

        # Build individual filter conditions
        filter_map = {}
        params = {}
        filter_descriptions = []

        for filter_def in filters:
            filter_id = filter_def.get('id')
            column = filter_def.get('column')
            operator = filter_def.get('operator')
            value = filter_def.get('value')

            if not all([filter_id, column, operator]):
                raise InvalidFilterException("Filter must have id, column, and operator")

            if operator not in self.OPERATORS:
                raise InvalidFilterException(f"Unsupported operator: {operator}")

            # Build condition and parameters
            condition, param_dict, description = self._build_filter_condition(
                filter_id, column, operator, value
            )

            filter_map[filter_id] = condition
            params.update(param_dict)
            filter_descriptions.append(description)

        # Parse logic expression
        where_clause = self._parse_logic_expression(logic, filter_map)
        filter_summary = " | ".join(filter_descriptions)

        return where_clause, params, filter_summary

    def _build_filter_condition(
            self,
            filter_id: str,
            column: str,
            operator: str,
            value: Any
    ) -> Tuple[str, Dict[str, Any], str]:
        """
        Build a single filter condition.

        Args:
            filter_id: Unique identifier for the filter
            column: Column name
            operator: Operator type
            value: Filter value

        Returns:
            Tuple of (condition_sql, parameters, description)
        """
        # Sanitize column name
        safe_column = DatasetRepository._sanitize_identifier(column)

        if operator in ['=', '!=', '>', '<', '>=', '<=']:
            param_name = f"{filter_id}_value"
            condition = f"{safe_column} {self.OPERATORS[operator]} :{param_name}"
            params = {param_name: value}
            description = f"{column} {operator} {value}"

        elif operator == 'between':
            if not isinstance(value, list) or len(value) != 2:
                raise InvalidFilterException("'between' operator requires array of 2 values")
            param_name1 = f"{filter_id}_value1"
            param_name2 = f"{filter_id}_value2"
            condition = f"{safe_column} BETWEEN :{param_name1} AND :{param_name2}"
            params = {param_name1: value[0], param_name2: value[1]}
            description = f"{column} between {value[0]} and {value[1]}"

        elif operator == 'in':
            if not isinstance(value, list):
                raise InvalidFilterException("'in' operator requires array of values")
            # Create individual parameters for each value in the list
            param_names = [f"{filter_id}_value{i}" for i in range(len(value))]
            param_placeholders = ", ".join(f":{p}" for p in param_names)
            condition = f"{safe_column} IN ({param_placeholders})"
            params = {param_names[i]: value[i] for i in range(len(value))}
            description = f"{column} in {value}"

        elif operator == 'contains':
            param_name = f"{filter_id}_value"
            condition = f"{safe_column} LIKE :{param_name}"
            params = {param_name: f"%{value}%"}
            description = f"{column} contains '{value}'"

        else:
            raise InvalidFilterException(f"Unsupported operator: {operator}")

        return condition, params, description

    def _parse_logic_expression(self, logic: str, filter_map: Dict[str, str]) -> str:
        """
        Parse boolean logic expression and replace filter IDs with SQL conditions.
        """

        # 1. Validate logic expression only BEFORE replacement
        tokens = re.findall(r'\b[a-zA-Z_][a-zA-Z0-9_]*\b', logic)

        for token in tokens:
            if token not in filter_map and token not in ['AND', 'OR']:
                raise InvalidFilterException(
                    f"Logic expression references undefined filter: {token}"
                )

        # 2. Replace filter IDs with SQL snippets
        result = logic
        for filter_id, condition in filter_map.items():
            result = result.replace(filter_id, f"({condition})")

        return result

    def _validate_limit(self, limit: Optional[int]) -> int:
        """Validate and normalize limit parameter."""
        if limit is None:
            return settings.DEFAULT_QUERY_LIMIT

        if limit < 0:
            raise InvalidFilterException("Limit must be non-negative")

        if limit > settings.MAX_QUERY_LIMIT:
            logger.warning(
                f"Requested limit {limit} exceeds maximum {settings.MAX_QUERY_LIMIT}, "
                f"using maximum"
            )
            return settings.MAX_QUERY_LIMIT

        return limit