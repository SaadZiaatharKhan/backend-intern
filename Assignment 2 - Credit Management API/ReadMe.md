# Credit Management API

A FastAPI-based credit tracking service that manages user credits with automated daily updates and dynamic schema management capabilities.

## Features

- **User Management**: Create and manage users
- **Credit Operations**: Add, deduct, reset user credits with balance validation
- **Daily Credit Updates**: Automated background job adds 5 credits daily at midnight UTC
- **Dynamic Schema Management**: API endpoints to modify database schema at runtime
- **Credit Statistics**: Analytics and reporting on credit usage
- **PostgreSQL/SQLite Support**: Production PostgreSQL with SQLite fallback for development

## Setup Instructions

### Prerequisites

- Python 3.8+
- PostgreSQL 12+ (recommended) or SQLite (fallback)
- pip

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd backend-intern-credits
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Set up the database:

**For PostgreSQL (recommended):**
```bash
# Create database
createdb credits_db

# Set environment variable
export DATABASE_URL="postgresql://username:password@localhost:5432/credits_db"

# Run schema
psql credits_db < schema.sql
```

**For SQLite (development):**
```bash
# SQLite will be used automatically if PostgreSQL is not available
# Database file will be created as credits.db
```

5. Run the application:
```bash
python src/main.py
```

The API will be available at `http://localhost:8001`

### API Documentation

Interactive API documentation is available at:
- Swagger UI: `http://localhost:8001/docs`
- ReDoc: `http://localhost:8001/redoc`

## API Endpoints

### User Management

- `POST /api/users` - Create a new user
- `GET /api/users` - Get all users

### Credit Operations

- `GET /api/credits/{user_id}` - Get user's current credit balance and last update
- `POST /api/credits/{user_id}/add` - Add credits to user account
- `POST /api/credits/{user_id}/deduct` - Deduct credits (prevents negative balances)
- `PATCH /api/credits/{user_id}/reset` - Reset user's credits to zero

### Schema Management

- `POST /api/schema/update` - Update database schema dynamically
- `GET /api/schema/history` - Get history of schema changes
- `GET /api/schema/tables` - Get current table structure information

### System Operations

- `POST /api/credits/daily-update` - Manually trigger daily credit update (testing)
- `GET /api/credits/stats` - Get credit statistics across all users
- `GET /health` - Health check endpoint

## Database Schema

### Users Table
```sql
CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Credits Table
```sql
CREATE TABLE credits (
    id SERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE NOT NULL,
    credits INTEGER DEFAULT 0 CHECK (credits >= 0),
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);
```

### Schema History Table
```sql
CREATE TABLE schema_history (
    id SERIAL PRIMARY KEY,
    table_name VARCHAR(255) NOT NULL,
    operation VARCHAR(100) NOT NULL,
    column_definition TEXT,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    executed_by VARCHAR(255) DEFAULT 'system'
);
```

## Automated Background Tasks

### Daily Credit Update
- **Schedule**: Every day at midnight UTC (00:00)
- **Action**: Adds 5 credits to all users
- **Implementation**: Uses `aiocron` for scheduling
- **Logging**: All operations are logged with timestamps

## Dynamic Schema Management

The API supports runtime schema modifications:

### Add Column
```bash
curl -X POST "http://localhost:8001/api/schema/update" \
     -H "Content-Type: application/json" \
     -d '{
       "table_name": "users",
       "operation": "add_column",
       "column_definition": "phone VARCHAR(20)"
     }'
```

### Drop Column
```bash
curl -X POST "http://localhost:8001/api/schema/update" \
     -H "Content-Type: application/json" \
     -d '{
       "table_name": "users",
       "operation": "drop_column",
       "column_name": "phone"
     }'
```

## Sample Usage

1. **Create a user**:
```bash
curl -X POST "http://localhost:8001/api/users" \
     -H "Content-Type: application/json" \
     -d '{"email": "john.doe@example.com", "name": "John Doe"}'
```

2. **Add credits**:
```bash
curl -X POST "http://localhost:8001/api/credits/1/add" \
     -H "Content-Type: application/json" \
     -d '{"amount": 50}'
```

3. **Check balance**:
```bash
curl "http://localhost:8001/api/credits/1"
```

4. **Deduct credits**:
```bash
curl -X POST "http://localhost:8001/api/credits/1/deduct" \
     -H "Content-Type: application/json" \
     -d '{"amount": 10}'
```

5. **Get statistics**:
```bash
curl "http://localhost:8001/api/credits/stats"
```

## Project Structure

```
backend-intern-credits/
├── src/
│   └── main.py
├── schema.sql
├── requirements.txt
├── README.md
├── postman_collection.json
└── deployment_pipeline.pdf
```

## Key Features

### Credit Safety
- **No Negative Balances**: Database constraints and API validation prevent negative credits
- **Atomic Operations**: All credit operations are atomic to prevent race conditions
- **Balance Validation**: Deduction operations check sufficient balance before execution

### Monitoring & Logging
- **Health Checks**: Database connectivity monitoring
- **Operation Logging**: All credit operations are logged
- **Schema Audit**: Complete audit trail of schema changes

### Performance Optimization
- **Database Connection Pooling**: Efficient connection management
- **Indexed Queries**: Optimized database queries with proper indexing
- **Async Operations**: Non-blocking I/O for better performance

## Testing

Import the provided Postman collection to test all endpoints with sample requests and automated test scripts.

## Deployment Considerations

See `deployment_pipeline.pdf` for detailed deployment strategy from development to production.