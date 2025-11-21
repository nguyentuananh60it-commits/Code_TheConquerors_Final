-- Cập nhật bảng ql_nd để thêm các cột cần thiết cho tính năng quên mật khẩu

-- Thêm cột id (primary key auto increment)
ALTER TABLE `ql_nd` ADD COLUMN `id` INT(11) UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST;

-- Thêm cột email
ALTER TABLE `ql_nd` ADD COLUMN `email` VARCHAR(255) NULL AFTER `mk`;

-- Thêm cột reset_token để lưu OTP
ALTER TABLE `ql_nd` ADD COLUMN `reset_token` VARCHAR(255) NULL AFTER `email`;

-- Thêm cột reset_token_expires để lưu thời gian hết hạn OTP
ALTER TABLE `ql_nd` ADD COLUMN `reset_token_expires` DATETIME NULL AFTER `reset_token`;

-- Thêm cột role để phân quyền
ALTER TABLE `ql_nd` ADD COLUMN `role` VARCHAR(50) DEFAULT 'user' AFTER `reset_token_expires`;

-- Thêm cột created_at
ALTER TABLE `ql_nd` ADD COLUMN `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP AFTER `role`;

-- Thêm cột last_login
ALTER TABLE `ql_nd` ADD COLUMN `last_login` DATETIME NULL AFTER `created_at`;

-- Cập nhật email cho các user hiện có
UPDATE `ql_nd` SET `email` = 'admin@theconquerors.com', `role` = 'admin' WHERE `tk` = 'admin';
UPDATE `ql_nd` SET `email` = 'giamdoc@theconquerors.com', `role` = 'manager' WHERE `tk` = 'giamdoc';
UPDATE `ql_nd` SET `email` = 'user1@theconquerors.com', `role` = 'user' WHERE `tk` = 'user1';
UPDATE `ql_nd` SET `email` = 'user2@theconquerors.com', `role` = 'user' WHERE `tk` = 'user2';
UPDATE `ql_nd` SET `email` = 'user3@theconquerors.com', `role` = 'user' WHERE `tk` = 'user3';

-- Tạo bảng reconcile_history nếu chưa có
CREATE TABLE IF NOT EXISTS `reconcile_history` (
  `id` INT(11) UNSIGNED NOT NULL AUTO_INCREMENT,
  `user_id` INT(11) UNSIGNED NOT NULL,
  `bank_file` VARCHAR(255) NULL,
  `gl_file` VARCHAR(255) NULL,
  `status` VARCHAR(50) DEFAULT 'pending',
  `result` TEXT NULL,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

