-- Database schema for the application
-- Generated from SQLModel classes

-- Create user table
CREATE TABLE IF NOT EXISTS user (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create session table
CREATE TABLE IF NOT EXISTS session (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES user(id) ON DELETE CASCADE
);

-- Create thread table
CREATE TABLE IF NOT EXISTS thread (
    id TEXT PRIMARY KEY,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create portfolio table
CREATE TABLE IF NOT EXISTS portfolio (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT,
    user_id INTEGER NOT NULL,
    target_uplift REAL NOT NULL DEFAULT 5.0,
    current_occupancy REAL NOT NULL DEFAULT 95.0,
    settings TEXT, -- JSON string
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES user(id) ON DELETE CASCADE
);

-- Create property table
CREATE TABLE IF NOT EXISTS property (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    address TEXT NOT NULL,
    bedrooms INTEGER NOT NULL DEFAULT 1,
    bathrooms REAL NOT NULL DEFAULT 1.0,
    square_feet INTEGER,
    property_type TEXT NOT NULL DEFAULT 'apartment',
    current_rent REAL NOT NULL DEFAULT 0.0,
    portfolio_id INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (portfolio_id) REFERENCES portfolio(id) ON DELETE CASCADE
);

-- Create optimization_run table
CREATE TABLE IF NOT EXISTS optimizationrun (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    error_message TEXT,
    results TEXT, -- JSON string
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (portfolio_id) REFERENCES portfolio(id) ON DELETE CASCADE
);

-- Create recommendation table
CREATE TABLE IF NOT EXISTS recommendation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    optimization_run_id INTEGER NOT NULL,
    property_id INTEGER NOT NULL,
    current_rent REAL NOT NULL,
    recommended_rent REAL NOT NULL,
    uplift_percentage REAL NOT NULL,
    risk_level TEXT NOT NULL DEFAULT 'medium',
    implementation_timeline TEXT NOT NULL DEFAULT '3-6 months',
    market_data TEXT, -- JSON string
    roi_projection TEXT, -- JSON string
    is_approved BOOLEAN NOT NULL DEFAULT 0,
    is_implemented BOOLEAN NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (optimization_run_id) REFERENCES optimizationrun(id) ON DELETE CASCADE,
    FOREIGN KEY (property_id) REFERENCES property(id) ON DELETE CASCADE
);

-- Create indexes for frequently queried columns
CREATE INDEX IF NOT EXISTS idx_user_email ON user(email);
CREATE INDEX IF NOT EXISTS idx_session_user_id ON session(user_id);
CREATE INDEX IF NOT EXISTS idx_portfolio_user_id ON portfolio(user_id);
CREATE INDEX IF NOT EXISTS idx_property_portfolio_id ON property(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_property_address ON property(address);
CREATE INDEX IF NOT EXISTS idx_optimization_run_portfolio_id ON optimizationrun(portfolio_id);
CREATE INDEX IF NOT EXISTS idx_optimization_run_status ON optimizationrun(status);
CREATE INDEX IF NOT EXISTS idx_recommendation_optimization_run_id ON recommendation(optimization_run_id);
CREATE INDEX IF NOT EXISTS idx_recommendation_property_id ON recommendation(property_id);
