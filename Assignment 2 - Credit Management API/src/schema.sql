-- LawVriksh Credit Management System Database Schema
-- PostgreSQL/MySQL Compatible Schema

-- Users table - stores user information
CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Credits table - stores user credit balances and tracking
CREATE TABLE credits (
    id SERIAL PRIMARY KEY,
    user_id INTEGER UNIQUE NOT NULL,
    credits INTEGER DEFAULT 0 CHECK (credits >= 0), -- Ensures no negative balances
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- Schema history table - tracks dynamic schema changes
CREATE TABLE schema_history (
    id SERIAL PRIMARY KEY,
    table_name VARCHAR(255) NOT NULL,
    operation VARCHAR(100) NOT NULL, -- 'add_column', 'drop_column', 'modify_column'
    column_definition TEXT, -- Stores the column definition or name
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    executed_by VARCHAR(255) DEFAULT 'system'
);

-- Create indexes for better performance
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_credits_user_id ON credits(user_id);
CREATE INDEX idx_credits_last_updated ON credits(last_updated);
CREATE INDEX idx_schema_history_table_name ON schema_history(table_name);
CREATE INDEX idx_schema_history_executed_at ON schema_history(executed_at);

-- Insert sample data for testing
INSERT INTO users (email, name) VALUES
    ('alice@lawvriksh.com', 'Alice Johnson'),
    ('bob@lawvriksh.com', 'Bob Smith'),
    ('charlie@lawvriksh.com', 'Charlie Brown');

-- Initialize credits for sample users
INSERT INTO credits (user_id, credits, last_updated) VALUES
    (1, 50, CURRENT_TIMESTAMP),
    (2, 25, CURRENT_TIMESTAMP),
    (3, 100, CURRENT_TIMESTAMP);

-- Views for easier data access and reporting
CREATE VIEW user_credits_view AS
SELECT 
    u.user_id,
    u.email,
    u.name,
    c.credits,
    c.last_updated,
    u.created_at as user_created_at
FROM users u
LEFT JOIN credits c ON u.user_id = c.user_id;

-- Function to automatically create credits record when user is created (PostgreSQL)
CREATE OR REPLACE FUNCTION create_initial_credits()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO credits (user_id, credits, last_updated)
    VALUES (NEW.user_id, 0, CURRENT_TIMESTAMP);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to automatically create credits record for new users
CREATE TRIGGER trigger_create_initial_credits
    AFTER INSERT ON users
    FOR EACH ROW
    EXECUTE FUNCTION create_initial_credits();

-- Function to update last_updated timestamp automatically
CREATE OR REPLACE FUNCTION update_credits_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.last_updated = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to automatically update timestamp when credits are modified
CREATE TRIGGER trigger_update_credits_timestamp
    BEFORE UPDATE ON credits
    FOR EACH ROW
    EXECUTE FUNCTION update_credits_timestamp();

-- Stored procedure for adding daily credits
CREATE OR REPLACE FUNCTION add_daily_credits()
RETURNS INTEGER AS $$
DECLARE
    affected_rows INTEGER;
BEGIN
    -- Update existing credits
    UPDATE credits 
    SET credits = credits + 5,
        last_updated = CURRENT_TIMESTAMP;
    
    GET DIAGNOSTICS affected_rows = ROW_COUNT;
    
    -- Create credits for users who don't have credit records yet
    INSERT INTO credits (user_id, credits, last_updated)
    SELECT u.user_id, 5, CURRENT_TIMESTAMP
    FROM users u
    LEFT JOIN credits c ON u.user_id = c.user_id
    WHERE c.user_id IS NULL;
    
    RETURN affected_rows;
END;
$$ LANGUAGE plpgsql;

-- Sample schema change tracking
INSERT INTO schema_history (table_name, operation, column_definition, executed_by) VALUES
    ('users', 'create_table', 'Initial table creation', 'system'),
    ('credits', 'create_table', 'Initial table creation', 'system'),
    ('schema_history', 'create_table', 'Initial table creation', 'system');

-- Comments for documentation
COMMENT ON TABLE users IS 'Stores user information for the LawVriksh platform';
COMMENT ON TABLE credits IS 'Tracks user credit balances and last update timestamps';
COMMENT ON TABLE schema_history IS 'Audit trail for dynamic schema changes';

COMMENT ON COLUMN users.user_id IS 'Unique identifier for each user';
COMMENT ON COLUMN users.email IS 'User email address - must be unique';
COMMENT ON COLUMN users.name IS 'User full name';

COMMENT ON COLUMN credits.user_id IS 'Foreign key reference to users table';
COMMENT ON COLUMN credits.credits IS 'Current credit balance - cannot be negative';
COMMENT ON COLUMN credits.last_updated IS 'Timestamp of last credit modification';

-- Example queries for testing and validation

-- Query to check credit distribution
-- SELECT 
--     COUNT(*) as user_count,
--     SUM(credits) as total_credits,
--     AVG(credits) as average_credits,
--     MIN(credits) as min_credits,
--     MAX(credits) as max_credits
-- FROM credits;

-- Query to find users with zero credits
-- SELECT u.email, u.name, c.credits 
-- FROM users u 
-- JOIN credits c ON u.user_id = c.user_id 
-- WHERE c.credits = 0;

-- Query to show recent credit activity
-- SELECT u.email, u.name, c.credits, c.last_updated
-- FROM users u 
-- JOIN credits c ON u.user_id = c.user_id 
-- ORDER BY c.last_updated DESC 
-- LIMIT 10;