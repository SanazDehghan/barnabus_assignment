# ETL Query Engine

A production-grade ETL system with dynamic query engine, Redis caching, and comprehensive observability. Built with FastAPI, PostgreSQL, and Redis.

## Features

- **Data Ingestion**: CSV file upload with automatic schema detection and lineage tracking
- **Dynamic Query Engine**: Complex filtering with nested boolean logic
- **Redis Caching**: Intelligent query result caching with configurable TTL
- **Observability**: Health checks, metrics, and structured JSON logging
- **Maintenance**: Automated archiving of stale datasets
- **Clean Architecture**: Strict separation of concerns with repository/service layers

## Tech Stack

- **FastAPI**: Modern Python web framework
- **PostgreSQL**: Relational database for data storage
- **Redis**: In-memory cache for query results
- **SQLAlchemy 2.0**: Database ORM
- **Pydantic v2**: Data validation
- **Docker**: Containerization and orchestration

## Project Structure

```
etl-query-engine/
├── app/
│   ├── core/                 # Core functionality
│   │   ├── config.py        # Configuration management
│   │   ├── logging.py       # Logging setup
│   │   └── errors.py        # Error handling
│   ├── database/            # Database connection
│   │   └── connection.py
│   ├── models/              # SQLAlchemy models
│   │   ├── base.py
│   │   └── lineage.py
│   ├── repositories/        # Data access layer
│   │   ├── dataset_repository.py
│   │   └── lineage_repository.py
│   ├── services/            # Business logic
│   │   ├── ingestion_service.py
│   │   ├── query_service.py
│   │   ├── cache_service.py
│   │   └── maintenance_service.py
│   ├── api/                 # API routes
│   │   ├── ingest.py
│   │   ├── query.py
│   │   ├── health.py
│   │   ├── metrics.py
│   │   └── maintenance.py
│   └── main.py             # Application entry point
├── data/                   # Data storage
│   ├── raw/               # Raw CSV files
│   └── lineage/           # Lineage JSON files
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── example_patients.csv
└── README.md
```

## Architecture

### Layered Architecture

1. **API Layer** (`app/api/`): HTTP endpoints, request/response models
2. **Service Layer** (`app/services/`): Business logic, orchestration
3. **Repository Layer** (`app/repositories/`): Database access, queries
4. **Model Layer** (`app/models/`): Database schemas
5. **Core Layer** (`app/core/`): Configuration, logging, error handling

### Design Principles

- **Separation of Concerns**: Each layer has a single responsibility
- **Dependency Injection**: Services receive dependencies via constructors
- **Type Safety**: Comprehensive type hints throughout
- **Error Handling**: Structured error handling with custom exceptions
- **SQL Injection Protection**: Parameterized queries and identifier sanitization

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Python 3.11+ (for local development)

### Start with Docker

1. Clone the repository and navigate to the project directory

2. Start all services:
```bash
docker-compose up -d
```

3. Check service health:
```bash
curl http://localhost:8000/health
```

4. Access API documentation:
   - Swagger UI: http://localhost:8000/docs
   - ReDoc: http://localhost:8000/redoc

### Local Development Setup

1. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Start PostgreSQL and Redis:
```bash
docker-compose up postgres redis -d
```

4. Copy environment file:
```bash
cp .env.example .env
```

5. Run the application:
```bash
uvicorn app.main:app --reload
```

## API Usage Examples

### 1. Data Ingestion

Upload a CSV file and create a dataset:

```bash
curl -X POST "http://localhost:8000/ingest/" \
  -F "file=@example_patients.csv" \
  -F "dataset_name=patients"
```

Response:
```json
{
  "status": "success",
  "message": "Ingested 10 rows",
  "dataset_name": "patients",
  "table_name": "dataset_patients",
  "row_count": 10,
  "columns": {
    "id": "INTEGER",
    "name": "TEXT",
    "age": "INTEGER",
    "status": "TEXT",
    "unit": "TEXT",
    "admission_date": "TEXT",
    "diagnosis": "TEXT"
  },
  "file_md5": "abc123...",
  "lineage": {...}
}
```

**Key Features:**
- Idempotency: Same file (by MD5) won't be ingested twice
- Auto-detection: Column types are automatically detected
- Lineage tracking: Full audit trail of ingestion
- File storage: Raw CSV saved to `data/raw/patients/`

### 2. Dynamic Query with Filters

Execute complex queries with nested boolean logic:

```bash
curl -X POST "http://localhost:8000/query/" \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": "patients",
    "filters": [
      {"id": "f1", "column": "age", "operator": ">=", "value": 65},
      {"id": "f2", "column": "status", "operator": "in", "value": ["ICU", "WARD"]},
      {"id": "f3", "column": "unit", "operator": "=", "value": "ED"}
    ],
    "logic": "(f1 AND f2) OR f3",
    "limit": 50,
    "offset": 0,
    "order_by": "age",
    "order_direction": "desc"
  }'
```

Response:
```json
{
  "rows": [
    {"id": 7, "name": "Eve Davis", "age": 82, "status": "ICU", ...},
    {"id": 4, "name": "Alice Williams", "age": 78, "status": "ICU", ...}
  ],
  "total_count": 8,
  "returned_count": 8,
  "limit": 50,
  "offset": 0,
  "applied_filters": "age >= 65 | status in ['ICU', 'WARD'] | unit = ED",
  "query_duration_ms": 15.23,
  "source": "db"
}
```

**Supported Operators:**
- `=`, `!=`: Equality
- `>`, `<`, `>=`, `<=`: Comparison
- `in`: List membership (e.g., `["ICU", "WARD"]`)
- `between`: Range (e.g., `[18, 65]`)
- `contains`: Text search (e.g., `"heart"`)

**Logic Expression:**
- Combine filters with `AND`, `OR`
- Use parentheses for grouping: `(f1 AND f2) OR (f3 AND f4)`
- Reference filters by their unique `id`

### 3. Simple Query Examples

**Get all patients:**
```bash
curl -X POST "http://localhost:8000/query/" \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": "patients",
    "filters": [],
    "logic": "",
    "limit": 100
  }'
```

**Filter by age:**
```bash
curl -X POST "http://localhost:8000/query/" \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": "patients",
    "filters": [
      {"id": "f1", "column": "age", "operator": ">", "value": 70}
    ],
    "logic": "f1"
  }'
```

**Text search:**
```bash
curl -X POST "http://localhost:8000/query/" \
  -H "Content-Type: application/json" \
  -d '{
    "dataset": "patients",
    "filters": [
      {"id": "f1", "column": "diagnosis", "operator": "contains", "value": "Heart"}
    ],
    "logic": "f1"
  }'
```

### 4. Health Check

```bash
curl http://localhost:8000/health
```

Response:
```json
{
  "status": "healthy",
  "database": "healthy",
  "redis": "healthy",
  "details": {
    "database_connected": true,
    "redis_connected": true
  }
}
```

### 5. Metrics

```bash
curl http://localhost:8000/metrics
```

Response:
```json
{
  "total_queries": 150,
  "cache_hits": 75,
  "cache_misses": 75,
  "cache_hit_rate": 0.5,
  "last_query_duration_ms": 12.45
}
```

### 6. Maintenance - Archive Stale Datasets

**Preview archivable datasets:**
```bash
curl "http://localhost:8000/maintenance/archivable?days=30"
```

**Execute archiving:**
```bash
curl -X POST "http://localhost:8000/maintenance/archive_stale?days=30"
```

Response:
```json
{
  "archived_count": 2,
  "failed_count": 0,
  "threshold_days": 30,
  "archived_datasets": [
    {
      "dataset_name": "old_patients",
      "table_name": "dataset_old_patients",
      "last_ingestion": "2023-11-15T10:30:00",
      "row_count": 1000,
      "status": "archived"
    }
  ],
  "failed_datasets": []
}
```

## Caching Strategy

### How It Works

1. **Cache Key Generation**: SHA256 hash of query parameters (dataset, filters, logic, pagination)
2. **Cache Hit**: Return cached result immediately
3. **Cache Miss**: Execute query, cache result, return data
4. **TTL**: Configurable expiration (default: 1 hour)

### Cache Invalidation

Cache is automatically invalidated when:
- New data is ingested for a dataset
- Manual invalidation is triggered

### Observability

- `source` field indicates if data came from `"cache"` or `"db"`
- Metrics track cache hit rate
- All cache operations are logged

## Maintenance & Archiving

### Archiving Strategy

Datasets not updated within a threshold period are moved to an archive schema:

1. **Detection**: Find datasets with last ingestion > N days ago
2. **Archiving**: Move table to `archived` schema
3. **Lineage Update**: Mark as archived in lineage table
4. **Preservation**: Data is NOT deleted, just moved

### Scheduling in Production

**Option 1: Cron Job**
```bash
# Edit crontab
crontab -e

# Run daily at 2 AM
0 2 * * * curl -X POST http://localhost:8000/maintenance/archive_stale?days=30
```

**Option 2: Celery Beat**
```python
# celeryconfig.py
from celery.schedules import crontab

beat_schedule = {
    'archive-stale-datasets': {
        'task': 'tasks.archive_stale',
        'schedule': crontab(hour=2, minute=0),
        'args': (30,)
    }
}
```

**Option 3: Kubernetes CronJob**
```yaml
apiVersion: batch/v1
kind: CronJob
metadata:
  name: archive-stale-datasets
spec:
  schedule: "0 2 * * *"
  jobTemplate:
    spec:
      template:
        spec:
          containers:
          - name: archive
            image: curlimages/curl
            args:
            - "-X"
            - "POST"
            - "http://etl-service:8000/maintenance/archive_stale?days=30"
          restartPolicy: OnFailure
```

**Option 4: Cloud Schedulers**
- AWS EventBridge + Lambda
- GCP Cloud Scheduler + Cloud Run
- Azure Logic Apps

## Configuration

All configuration is managed through environment variables. See `.env.example` for all options.

### Key Configuration Options

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://...` |
| `REDIS_URL` | Redis connection string | `redis://localhost:6379/0` |
| `REDIS_CACHE_TTL` | Cache expiration in seconds | `3600` |
| `MAX_QUERY_LIMIT` | Maximum rows per query | `1000` |
| `ARCHIVE_STALE_DAYS` | Days before archiving | `30` |
| `LOG_LEVEL` | Logging level | `INFO` |

## Logging

### Structured JSON Logging

All logs are output in JSON format for easy parsing:

```json
{
  "timestamp": "2024-01-20T15:30:45.123Z",
  "level": "INFO",
  "logger": "app.services.query_service",
  "message": "Query executed for dataset 'patients': 8 rows returned",
  "query_duration_ms": 15.23
}
```

### Log Levels

- `DEBUG`: Detailed diagnostic information
- `INFO`: General informational messages
- `WARNING`: Warning messages
- `ERROR`: Error messages
- `CRITICAL`: Critical errors

## Error Handling

### Custom Exception Types

- `DatasetNotFoundException`: Dataset/table doesn't exist
- `InvalidFilterException`: Invalid filter syntax
- `CacheException`: Redis/cache errors
- `DatabaseException`: Database operation failures

### Error Response Format

```json
{
  "error": "Dataset 'unknown' not found",
  "path": "/query/"
}
```

## Performance Considerations

### Query Optimization

1. **Indexing**: Automatic indexes on frequently queried columns
2. **Pagination**: Always use `limit` and `offset`
3. **Connection Pooling**: Configurable pool size
4. **Caching**: Redis cache for repeat queries

### Scalability

- **Horizontal Scaling**: Stateless design allows multiple app instances
- **Database**: PostgreSQL supports read replicas
- **Redis**: Can use Redis Cluster for distributed caching
- **Load Balancing**: Standard HTTP load balancer compatible

## Security

### SQL Injection Protection

- Parameterized queries for all user input
- Identifier sanitization (alphanumeric + underscore only)
- No dynamic SQL construction from raw user input

### Best Practices

- Use environment variables for secrets
- Enable HTTPS in production
- Implement rate limiting (e.g., with nginx)
- Regular security audits
- Keep dependencies updated

## Testing

### Run Tests (Coming Soon)

```bash
pytest tests/ -v
```

### Manual Testing with Example Data

1. Upload example CSV:
```bash
curl -X POST "http://localhost:8000/ingest/" \
  -F "file=@example_patients.csv" \
  -F "dataset_name=patients"
```

2. Query the data:
```bash
curl -X POST "http://localhost:8000/query/" \
  -H "Content-Type: application/json" \
  -d '{"dataset": "patients", "filters": [], "logic": "", "limit": 10}'
```

3. Check metrics:
```bash
curl http://localhost:8000/metrics
```

## Monitoring

### Health Checks

Regular health checks should be performed:
```bash
*/5 * * * * curl -f http://localhost:8000/health || alert
```

### Metrics Collection

Integrate with monitoring systems:
- Prometheus: Scrape `/metrics` endpoint (requires additional exporter)
- Datadog: Use StatsD integration
- CloudWatch: Push custom metrics

### Logging Integration

Forward logs to aggregation systems:
- ELK Stack (Elasticsearch, Logstash, Kibana)
- Splunk
- CloudWatch Logs
- Datadog Logs

## Troubleshooting

### Database Connection Issues

```bash
# Check PostgreSQL is running
docker-compose ps postgres

# Check database logs
docker-compose logs postgres

# Test connection
docker-compose exec postgres psql -U etl_user -d etl_database -c "SELECT 1"
```

### Redis Connection Issues

```bash
# Check Redis is running
docker-compose ps redis

# Test connection
docker-compose exec redis redis-cli ping
```

### Application Errors

```bash
# View application logs
docker-compose logs app -f

# Check application health
curl http://localhost:8000/health
```

## Trade-offs and Design Decisions

### 1. Schema-on-Write vs Schema-on-Read

**Decision**: Schema-on-write (create table during ingestion)

**Trade-offs**:
- ✅ Faster queries with proper types
- ✅ Better data validation
- ❌ Less flexible for varying schemas
- ❌ Schema changes require migration

### 2. Redis Caching Strategy

**Decision**: Query-level caching with automatic invalidation

**Trade-offs**:
- ✅ Significant performance improvement
- ✅ Reduced database load
- ❌ Eventual consistency
- ❌ Additional infrastructure dependency

### 3. Archive vs Delete

**Decision**: Move tables to archive schema

**Trade-offs**:
- ✅ Data preserved for potential recovery
- ✅ Regulatory compliance friendly
- ✅ Can be retrieved if needed
- ❌ Still consumes storage
- ❌ More complex than simple deletion

### 4. Synchronous Processing

**Decision**: Synchronous CSV ingestion

**Trade-offs**:
- ✅ Simpler implementation
- ✅ Immediate feedback
- ❌ Blocks during large file uploads
- **Alternative**: Use Celery for async processing

### 5. Filter Logic Parser

**Decision**: Simple string replacement for boolean logic

**Trade-offs**:
- ✅ Easy to understand
- ✅ Flexible syntax
- ❌ Limited validation
- **Alternative**: Use proper parser (pyparsing, lark)

## Future Enhancements

1. **Async Processing**: Celery for background ingestion
2. **Authentication**: JWT-based API authentication
3. **Multi-tenancy**: Organization-level data isolation
4. **Query Builder UI**: Web interface for building queries
5. **Data Validation**: Schema validation during ingestion
6. **Audit Logging**: Comprehensive audit trail
7. **API Versioning**: Support multiple API versions
8. **Export Functionality**: Export query results to CSV/Excel
9. **Scheduled Queries**: Cron-like query scheduling
10. **Data Transformations**: Built-in ETL transformations

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## License

MIT License - see LICENSE file for details

## Support

For issues and questions:
- Create an issue on GitHub
- Email: support@example.com
- Documentation: https://docs.example.com

---

**Built with ❤️ using FastAPI, PostgreSQL, and Redis**