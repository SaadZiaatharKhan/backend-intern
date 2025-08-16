from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from typing import Optional, List, Dict, Any
from datetime import datetime, time
import asyncio
import aiocron
import asyncpg
import os
from contextlib import asynccontextmanager
import json
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database configuration
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/credits_db")

class DatabaseManager:
    def __init__(self):
        self.pool = None
    
    async def create_pool(self):
        """Create database connection pool"""
        try:
            self.pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=10)
            logger.info("Database pool created successfully")
        except Exception as e:
            logger.error(f"Failed to create database pool: {e}")
            # Fallback to SQLite for development
            import aiosqlite
            self.pool = None
            logger.info("Falling back to SQLite for development")
    
    async def close_pool(self):
        """Close database connection pool"""
        if self.pool:
            await self.pool.close()
    
    async def execute_query(self, query: str, *args):
        """Execute a query and return results"""
        if self.pool:
            async with self.pool.acquire() as conn:
                return await conn.fetch(query, *args)
        else:
            # SQLite fallback
            async with aiosqlite.connect("credits.db") as conn:
                conn.row_factory = aiosqlite.Row
                cursor = await conn.execute(query, args)
                rows = await cursor.fetchall()
                await conn.commit()
                return [dict(row) for row in rows]
    
    async def execute_single(self, query: str, *args):
        """Execute a query and return single result"""
        results = await self.execute_query(query, *args)
        return results[0] if results else None

# Global database manager
db_manager = DatabaseManager()

# Pydantic models
class UserCreate(BaseModel):
    email: EmailStr
    name: str

class CreditOperation(BaseModel):
    amount: int

class CreditResponse(BaseModel):
    user_id: int
    credits: int
    last_updated: datetime

class SchemaUpdate(BaseModel):
    table_name: str
    operation: str  # 'add_column', 'drop_column', 'modify_column'
    column_definition: Optional[str] = None
    column_name: Optional[str] = None

class UserResponse(BaseModel):
    user_id: int
    email: str
    name: str

# Lifespan context manager
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await db_manager.create_pool()
    await init_database()
    
    # Start background task for daily credits
    asyncio.create_task(start_daily_credit_task())
    
    yield
    
    # Shutdown
    await db_manager.close_pool()

app = FastAPI(
    title="Credit Management API", 
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def init_database():
    """Initialize database tables"""
    
    # Create users table
    users_table = """
    CREATE TABLE IF NOT EXISTS users (
        user_id SERIAL PRIMARY KEY,
        email VARCHAR(255) UNIQUE NOT NULL,
        name VARCHAR(255) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """
    
    # Create credits table
    credits_table = """
    CREATE TABLE IF NOT EXISTS credits (
        id SERIAL PRIMARY KEY,
        user_id INTEGER UNIQUE NOT NULL,
        credits INTEGER DEFAULT 0 CHECK (credits >= 0),
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
    );
    """
    
    # Create schema_history table for tracking dynamic changes
    schema_history_table = """
    CREATE TABLE IF NOT EXISTS schema_history (
        id SERIAL PRIMARY KEY,
        table_name VARCHAR(255) NOT NULL,
        operation VARCHAR(100) NOT NULL,
        column_definition TEXT,
        executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        executed_by VARCHAR(255) DEFAULT 'system'
    );
    """
    
    try:
        if db_manager.pool:
            # PostgreSQL
            async with db_manager.pool.acquire() as conn:
                await conn.execute(users_table)
                await conn.execute(credits_table)
                await conn.execute(schema_history_table)
        else:
            # SQLite fallback
            import aiosqlite
            async with aiosqlite.connect("credits.db") as conn:
                await conn.execute(users_table.replace("SERIAL", "INTEGER").replace("user_id INTEGER", "user_id INTEGER"))
                await conn.execute(credits_table.replace("SERIAL", "INTEGER"))
                await conn.execute(schema_history_table.replace("SERIAL", "INTEGER"))
                await conn.commit()
        
        logger.info("Database tables initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")

# Background task for daily credit updates
async def add_daily_credits():
    """Add 5 credits to all users daily at midnight UTC"""
    try:
        query = """
        UPDATE credits 
        SET credits = credits + 5, 
            last_updated = CURRENT_TIMESTAMP
        WHERE user_id IN (SELECT user_id FROM users)
        """
        
        await db_manager.execute_query(query)
        
        # Also create credits record for users who don't have one
        create_missing_credits = """
        INSERT INTO credits (user_id, credits, last_updated)
        SELECT u.user_id, 5, CURRENT_TIMESTAMP
        FROM users u
        LEFT JOIN credits c ON u.user_id = c.user_id
        WHERE c.user_id IS NULL
        """
        
        await db_manager.execute_query(create_missing_credits)
        
        logger.info(f"Daily credits added at {datetime.utcnow()}")
    except Exception as e:
        logger.error(f"Failed to add daily credits: {e}")

async def start_daily_credit_task():
    """Start the daily credit update task"""
    # Schedule to run daily at midnight UTC
    @aiocron.crontab('0 0 * * *')
    async def daily_credit_job():
        await add_daily_credits()
    
    logger.info("Daily credit task scheduled for midnight UTC")

# API Endpoints

@app.get("/")
async def root():
    return {"message": "Credit Management API is running!"}

# User management endpoints
@app.post("/api/users", response_model=UserResponse)
async def create_user(user: UserCreate):
    """Create a new user"""
    try:
        # Insert user
        insert_query = """
        INSERT INTO users (email, name) 
        VALUES ($1, $2) 
        RETURNING user_id, email, name
        """
        
        result = await db_manager.execute_single(insert_query, user.email, user.name)
        
        if not result:
            raise HTTPException(status_code=500, detail="Failed to create user")
        
        # Create initial credits record
        credits_query = """
        INSERT INTO credits (user_id, credits, last_updated)
        VALUES ($1, 0, CURRENT_TIMESTAMP)
        """
        
        await db_manager.execute_query(credits_query, result["user_id"])
        
        return UserResponse(**result)
    
    except Exception as e:
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            raise HTTPException(status_code=400, detail="Email already exists")
        raise HTTPException(status_code=500, detail=f"Failed to create user: {str(e)}")

@app.get("/api/users", response_model=List[UserResponse])
async def get_all_users():
    """Get all users"""
    query = "SELECT user_id, email, name FROM users ORDER BY user_id"
    results = await db_manager.execute_query(query)
    return [UserResponse(**result) for result in results]

# Credit management endpoints
@app.get("/api/credits/{user_id}", response_model=CreditResponse)
async def get_user_credits(user_id: int):
    """Retrieve current credit balance and last update timestamp"""
    query = """
    SELECT c.user_id, c.credits, c.last_updated
    FROM credits c
    WHERE c.user_id = $1
    """
    
    result = await db_manager.execute_single(query, user_id)
    
    if not result:
        # Check if user exists
        user_query = "SELECT user_id FROM users WHERE user_id = $1"
        user = await db_manager.execute_single(user_query, user_id)
        
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Create credits record for existing user
        create_query = """
        INSERT INTO credits (user_id, credits, last_updated)
        VALUES ($1, 0, CURRENT_TIMESTAMP)
        RETURNING user_id, credits, last_updated
        """
        
        result = await db_manager.execute_single(create_query, user_id)
    
    return CreditResponse(**result)

@app.post("/api/credits/{user_id}/add")
async def add_credits(user_id: int, operation: CreditOperation):
    """Add credits to user account"""
    if operation.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")
    
    # Check if user exists
    user_query = "SELECT user_id FROM users WHERE user_id = $1"
    user = await db_manager.execute_single(user_query, user_id)
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Update credits
    update_query = """
    INSERT INTO credits (user_id, credits, last_updated)
    VALUES ($1, $2, CURRENT_TIMESTAMP)
    ON CONFLICT (user_id) 
    DO UPDATE SET 
        credits = credits.credits + $2,
        last_updated = CURRENT_TIMESTAMP
    RETURNING user_id, credits, last_updated
    """
    
    try:
        result = await db_manager.execute_single(update_query, user_id, operation.amount)
        
        if not result:
            # Fallback for SQLite
            check_query = "SELECT credits FROM credits WHERE user_id = $1"
            existing = await db_manager.execute_single(check_query, user_id)
            
            if existing:
                update_fallback = """
                UPDATE credits 
                SET credits = credits + $1, last_updated = CURRENT_TIMESTAMP
                WHERE user_id = $2
                """
                await db_manager.execute_query(update_fallback, operation.amount, user_id)
            else:
                insert_fallback = """
                INSERT INTO credits (user_id, credits, last_updated)
                VALUES ($1, $2, CURRENT_TIMESTAMP)
                """
                await db_manager.execute_query(insert_fallback, user_id, operation.amount)
            
            # Get updated result
            result = await db_manager.execute_single(
                "SELECT user_id, credits, last_updated FROM credits WHERE user_id = $1", 
                user_id
            )
        
        return {
            "message": f"Added {operation.amount} credits successfully",
            "credits": result
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to add credits: {str(e)}")

@app.post("/api/credits/{user_id}/deduct")
async def deduct_credits(user_id: int, operation: CreditOperation):
    """Subtract credits from user account (no negative balances allowed)"""
    if operation.amount <= 0:
        raise HTTPException(status_code=400, detail="Amount must be positive")
    
    # Get current credits
    current_credits_result = await get_user_credits(user_id)
    
    if current_credits_result.credits < operation.amount:
        raise HTTPException(
            status_code=400, 
            detail=f"Insufficient credits. Current balance: {current_credits_result.credits}"
        )
    
    # Deduct credits
    update_query = """
    UPDATE credits 
    SET credits = credits - $1, last_updated = CURRENT_TIMESTAMP
    WHERE user_id = $2
    RETURNING user_id, credits, last_updated
    """
    
    result = await db_manager.execute_single(update_query, operation.amount, user_id)
    
    return {
        "message": f"Deducted {operation.amount} credits successfully",
        "credits": result
    }

@app.patch("/api/credits/{user_id}/reset")
async def reset_credits(user_id: int):
    """Reset user's credits to zero"""
    # Check if user exists
    user_query = "SELECT user_id FROM users WHERE user_id = $1"
    user = await db_manager.execute_single(user_query, user_id)
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Reset credits
    update_query = """
    INSERT INTO credits (user_id, credits, last_updated)
    VALUES ($1, 0, CURRENT_TIMESTAMP)
    ON CONFLICT (user_id)
    DO UPDATE SET
        credits = 0,
        last_updated = CURRENT_TIMESTAMP
    RETURNING user_id, credits, last_updated
    """
    
    try:
        result = await db_manager.execute_single(update_query, user_id)
        
        if not result:
            # Fallback for SQLite
            check_query = "SELECT user_id FROM credits WHERE user_id = $1"
            existing = await db_manager.execute_single(check_query, user_id)
            
            if existing:
                update_fallback = """
                UPDATE credits 
                SET credits = 0, last_updated = CURRENT_TIMESTAMP
                WHERE user_id = $1
                """
                await db_manager.execute_query(update_fallback, user_id)
            else:
                insert_fallback = """
                INSERT INTO credits (user_id, credits, last_updated)
                VALUES ($1, 0, CURRENT_TIMESTAMP)
                """
                await db_manager.execute_query(insert_fallback, user_id)
            
            # Get updated result
            result = await db_manager.execute_single(
                "SELECT user_id, credits, last_updated FROM credits WHERE user_id = $1", 
                user_id
            )
        
        return {
            "message": "Credits reset to zero successfully",
            "credits": result
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to reset credits: {str(e)}")

# Dynamic schema management endpoints
@app.post("/api/schema/update")
async def update_schema(schema_update: SchemaUpdate):
    """Allow external update of the schema, reflecting changes dynamically"""
    try:
        if schema_update.operation == "add_column":
            if not schema_update.column_definition:
                raise HTTPException(status_code=400, detail="Column definition required for add_column operation")
            
            query = f"ALTER TABLE {schema_update.table_name} ADD COLUMN {schema_update.column_definition}"
            
        elif schema_update.operation == "drop_column":
            if not schema_update.column_name:
                raise HTTPException(status_code=400, detail="Column name required for drop_column operation")
            
            query = f"ALTER TABLE {schema_update.table_name} DROP COLUMN {schema_update.column_name}"
            
        elif schema_update.operation == "modify_column":
            if not schema_update.column_definition:
                raise HTTPException(status_code=400, detail="Column definition required for modify_column operation")
            
            # PostgreSQL syntax for modifying columns
            query = f"ALTER TABLE {schema_update.table_name} ALTER COLUMN {schema_update.column_definition}"
            
        else:
            raise HTTPException(status_code=400, detail="Invalid operation. Use: add_column, drop_column, modify_column")
        
        # Execute the schema change
        await db_manager.execute_query(query)
        
        # Log the schema change
        log_query = """
        INSERT INTO schema_history (table_name, operation, column_definition, executed_at)
        VALUES ($1, $2, $3, CURRENT_TIMESTAMP)
        """
        
        await db_manager.execute_query(
            log_query, 
            schema_update.table_name, 
            schema_update.operation,
            schema_update.column_definition or schema_update.column_name
        )
        
        return {
            "message": f"Schema updated successfully: {schema_update.operation} on {schema_update.table_name}",
            "operation": schema_update.operation,
            "table": schema_update.table_name
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update schema: {str(e)}")

@app.get("/api/schema/history")
async def get_schema_history():
    """Get history of schema changes"""
    query = """
    SELECT table_name, operation, column_definition, executed_at, executed_by
    FROM schema_history 
    ORDER BY executed_at DESC
    LIMIT 50
    """
    
    results = await db_manager.execute_query(query)
    return {"schema_changes": results}

@app.get("/api/schema/tables")
async def get_table_info():
    """Get information about current tables and their structure"""
    try:
        if db_manager.pool:
            # PostgreSQL
            query = """
            SELECT 
                table_name,
                column_name,
                data_type,
                is_nullable,
                column_default
            FROM information_schema.columns 
            WHERE table_schema = 'public' 
            AND table_name IN ('users', 'credits', 'schema_history')
            ORDER BY table_name, ordinal_position
            """
        else:
            # SQLite
            query = "SELECT name FROM sqlite_master WHERE type='table'"
        
        results = await db_manager.execute_query(query)
        
        # Group by table name for better organization
        tables_info = {}
        for row in results:
            if db_manager.pool:
                table_name = row['table_name']
                if table_name not in tables_info:
                    tables_info[table_name] = []
                tables_info[table_name].append({
                    'column_name': row['column_name'],
                    'data_type': row['data_type'],
                    'is_nullable': row['is_nullable'],
                    'column_default': row['column_default']
                })
            else:
                tables_info[row['name']] = "Table exists (SQLite - detailed info not available)"
        
        return {"tables": tables_info}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get table info: {str(e)}")

# Manual trigger for daily credits (for testing)
@app.post("/api/credits/daily-update")
async def trigger_daily_credits():
    """Manually trigger daily credit update (for testing purposes)"""
    await add_daily_credits()
    return {"message": "Daily credits update triggered successfully"}

# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Test database connection
        await db_manager.execute_query("SELECT 1")
        return {
            "status": "healthy",
            "database": "connected",
            "timestamp": datetime.utcnow()
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "error": str(e),
            "timestamp": datetime.utcnow()
        }

# Statistics endpoint
@app.get("/api/credits/stats")
async def get_credit_stats():
    """Get credit statistics across all users"""
    try:
        stats_query = """
        SELECT 
            COUNT(*) as total_users,
            SUM(credits) as total_credits,
            AVG(credits) as average_credits,
            MAX(credits) as max_credits,
            MIN(credits) as min_credits
        FROM credits
        """
        
        result = await db_manager.execute_single(stats_query)
        
        return {
            "statistics": result,
            "generated_at": datetime.utcnow()
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get statistics: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)