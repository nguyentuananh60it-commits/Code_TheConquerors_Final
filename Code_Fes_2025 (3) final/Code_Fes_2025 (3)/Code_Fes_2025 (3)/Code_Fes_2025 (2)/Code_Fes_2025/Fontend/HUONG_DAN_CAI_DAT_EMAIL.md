# 📧 HƯỚNG DẪN CÀI ĐẶT TÍNH NĂNG GỬI EMAIL OTP

## 🎯 Tổng quan

Hệ thống đã được nâng cấp với tính năng gửi mã OTP qua email thực khi người dùng quên mật khẩu.

---

## 📋 CÁC BƯỚC CÀI ĐẶT

### **BƯỚC 1: Cập nhật Database**

Chạy file SQL để thêm các cột cần thiết vào bảng `ql_nd`:

**Cách 1 - Qua phpMyAdmin:**
1. Mở: `http://localhost/phpmyadmin`
2. Chọn database `the_conquerors`
3. Nhấn tab **SQL**
4. Copy nội dung file `update_database.sql` và paste vào
5. Nhấn **Go**

**Cách 2 - Qua MySQL Command Line:**
```bash
mysql -u root -p the_conquerors < update_database.sql
```

**Các cột được thêm:**
- `id` - Primary key auto increment
- `email` - Email của người dùng
- `reset_token` - Lưu OTP đã hash
- `reset_token_expires` - Thời gian hết hạn OTP
- `role` - Vai trò (admin, manager, user)
- `created_at` - Thời gian tạo tài khoản
- `last_login` - Lần đăng nhập cuối

---

### **BƯỚC 2: Cài đặt PHPMailer**

PHPMailer là thư viện PHP để gửi email qua SMTP.

**Cách 1 - Sử dụng Composer (Khuyến nghị):**

1. Mở Terminal/Command Prompt
2. Di chuyển đến thư mục Fontend:
   ```bash
   cd C:\xampp\htdocs\Code_Fes_2025 (3)\Fontend
   ```

3. Cài đặt Composer (nếu chưa có):
   - Tải về: https://getcomposer.org/download/
   - Cài đặt và khởi động lại Terminal

4. Cài đặt PHPMailer:
   ```bash
   composer require phpmailer/phpmailer
   ```

**Cách 2 - Tải thủ công (Nếu không dùng Composer):**

1. Tải PHPMailer: https://github.com/PHPMailer/PHPMailer/archive/refs/heads/master.zip
2. Giải nén vào thư mục `Fontend/vendor/phpmailer/phpmailer/`
3. Cấu trúc thư mục:
   ```
   Fontend/
   ├── vendor/
   │   └── phpmailer/
   │       └── phpmailer/
   │           ├── src/
   │           │   ├── PHPMailer.php
   │           │   ├── SMTP.php
   │           │   └── Exception.php
   │           └── ...
   └── ...
   ```

---

### **BƯỚC 3: Cấu hình Gmail**

#### **3.1. Bật xác minh 2 bước**

1. Truy cập: https://myaccount.google.com/security
2. Tìm mục **"2-Step Verification"** (Xác minh 2 bước)
3. Nhấn **"Get Started"** và làm theo hướng dẫn
4. Hoàn tất thiết lập xác minh 2 bước

#### **3.2. Tạo App Password (Mật khẩu ứng dụng)**

1. Truy cập: https://myaccount.google.com/apppasswords
2. Đăng nhập nếu được yêu cầu
3. Chọn app: **"Mail"**
4. Chọn device: **"Other (Custom name)"**
5. Nhập tên: **"The Conquerors"** hoặc **"PHP Mailer"**
6. Nhấn **"Generate"**
7. **QUAN TRỌNG:** Copy mật khẩu 16 ký tự (dạng: `xxxx xxxx xxxx xxxx`)
   - Lưu ý: Mật khẩu này chỉ hiển thị 1 lần duy nhất!
   - Lưu lại để sử dụng ở bước tiếp theo

---

### **BƯỚC 4: Cấu hình Email trong hệ thống**

**Cách 1 - Qua giao diện web (Dễ nhất):**

1. Mở trình duyệt và truy cập:
   ```
   http://localhost/Code_Fes_2025%20(3)/Fontend/setup_email.php
   ```

2. Điền thông tin:
   - **Email Gmail:** your-email@gmail.com
   - **App Password:** Mật khẩu 16 ký tự từ bước 3.2
   - **Tên hiển thị:** The Conquerors

3. Nhấn **"Lưu cấu hình"**

4. Test gửi email:
   - Nhập email nhận test
   - Nhấn **"Gửi email test"**
   - Kiểm tra hộp thư đến

**Cách 2 - Chỉnh sửa file trực tiếp:**

1. Mở file `Fontend/email_config.php`
2. Tìm và thay đổi các dòng sau:

```php
define('SMTP_USERNAME', 'your-email@gmail.com'); // Thay bằng email Gmail của bạn
define('SMTP_PASSWORD', 'your-app-password-here'); // Thay bằng App Password 16 ký tự
define('FROM_EMAIL', 'your-email@gmail.com'); // Thay bằng email Gmail của bạn
define('FROM_NAME', 'The Conquerors - Smart Bank Reconcile'); // Tên hiển thị
```

3. Lưu file

---

## ✅ KIỂM TRA HOẠT ĐỘNG

### **Test tính năng quên mật khẩu:**

1. Truy cập: `http://localhost/Code_Fes_2025%20(3)/Fontend/forgot_password.php`

2. Nhập tên đăng nhập hoặc email (ví dụ: `admin` hoặc `admin@theconquerors.com`)

3. Nhấn **"Tiếp tục"**

4. Kiểm tra email:
   - Nếu đã cấu hình: Mã OTP sẽ được gửi đến email
   - Nếu chưa cấu hình: Mã OTP sẽ hiển thị trực tiếp trên trang

5. Nhập mã OTP (6 số)

6. Nhập mật khẩu mới

7. Đăng nhập với mật khẩu mới!

---

## 🔧 XỬ LÝ SỰ CỐ

### **Lỗi: "PHPMailer chưa được cài đặt"**

**Nguyên nhân:** Chưa cài đặt PHPMailer

**Giải pháp:**
- Làm theo BƯỚC 2 để cài đặt PHPMailer
- Kiểm tra xem thư mục `Fontend/vendor/` có tồn tại không

---

### **Lỗi: "Email chưa được cấu hình"**

**Nguyên nhân:** Chưa cập nhật thông tin Gmail trong `email_config.php`

**Giải pháp:**
- Làm theo BƯỚC 4 để cấu hình email
- Kiểm tra xem đã thay đổi `SMTP_USERNAME` và `SMTP_PASSWORD` chưa

---

### **Lỗi: "SMTP connect() failed"**

**Nguyên nhân:** 
- Sai App Password
- Chưa bật xác minh 2 bước
- Firewall chặn kết nối SMTP

**Giải pháp:**
1. Kiểm tra lại App Password (16 ký tự, không có khoảng trắng)
2. Đảm bảo đã bật xác minh 2 bước
3. Thử tắt firewall/antivirus tạm thời
4. Thử đổi port:
   - Port 587 với TLS (mặc định)
   - Port 465 với SSL

---

### **Lỗi: "Invalid address"**

**Nguyên nhân:** Email người nhận không hợp lệ

**Giải pháp:**
- Kiểm tra email trong database có đúng định dạng không
- Cập nhật email cho user:
  ```sql
  UPDATE ql_nd SET email = 'user@example.com' WHERE tk = 'username';
  ```

---

### **Email không đến hộp thư**

**Giải pháp:**
1. Kiểm tra thư mục **Spam/Junk**
2. Thêm email gửi vào danh sách liên hệ
3. Kiểm tra log email trong Gmail:
   - Vào: https://mail.google.com/mail/u/0/#sent
   - Xem email đã gửi chưa

---

## 📊 CẤU TRÚC DATABASE SAU KHI CẬP NHẬT

```sql
CREATE TABLE `ql_nd` (
  `id` INT(11) UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  `tk` VARCHAR(20) NOT NULL,
  `mk` VARCHAR(20) NOT NULL,
  `email` VARCHAR(255) NULL,
  `reset_token` VARCHAR(255) NULL,
  `reset_token_expires` DATETIME NULL,
  `role` VARCHAR(50) DEFAULT 'user',
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `last_login` DATETIME NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

---

## 🎨 TÍNH NĂNG MỚI

### **1. Quên mật khẩu với OTP qua email**
- Gửi mã OTP 6 số qua email
- OTP có hiệu lực 5 phút
- Email template đẹp với HTML

### **2. Thông báo đổi mật khẩu thành công**
- Tự động gửi email xác nhận sau khi đổi mật khẩu
- Bảo mật: Cảnh báo nếu không phải người dùng thực hiện

### **3. Giao diện cấu hình email**
- Trang `setup_email.php` để cấu hình dễ dàng
- Test gửi email trực tiếp
- Hướng dẫn chi tiết từng bước

---

## 📞 HỖ TRỢ

Nếu gặp vấn đề, vui lòng:
1. Kiểm tra lại từng bước trong hướng dẫn
2. Xem phần "Xử lý sự cố" ở trên
3. Kiểm tra log lỗi PHP: `C:\xampp\php\logs\php_error_log`
4. Bật debug mode trong `email_config.php`:
   ```php
   define('SMTP_DEBUG', 2); // Bật debug chi tiết
   ```

---

## 🔐 BẢO MẬT

**LƯU Ý QUAN TRỌNG:**

1. **KHÔNG** commit file `email_config.php` lên Git với thông tin thật
2. **KHÔNG** chia sẻ App Password với ai
3. Nên thay đổi App Password định kỳ
4. Sử dụng email riêng cho hệ thống, không dùng email cá nhân chính
5. Nếu App Password bị lộ, xóa ngay tại: https://myaccount.google.com/apppasswords

---

**Chúc bạn cài đặt thành công! 🎉**

