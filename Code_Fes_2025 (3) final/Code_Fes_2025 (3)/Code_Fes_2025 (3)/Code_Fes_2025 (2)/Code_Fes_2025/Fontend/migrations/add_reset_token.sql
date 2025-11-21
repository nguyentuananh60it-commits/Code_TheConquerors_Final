-- Add reset token column to users table
ALTER TABLE users
ADD COLUMN reset_token VARCHAR(100) DEFAULT NULL,
ADD COLUMN reset_token_expires TIMESTAMP DEFAULT NULL,
ADD INDEX idx_reset_token (reset_token);