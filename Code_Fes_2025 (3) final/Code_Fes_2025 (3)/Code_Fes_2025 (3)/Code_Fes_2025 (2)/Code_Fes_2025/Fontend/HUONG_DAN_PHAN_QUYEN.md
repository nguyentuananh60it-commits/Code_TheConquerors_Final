# 🔐 HƯỚNG DẪN HỆ THỐNG PHÂN QUYỀN

## The Conquerors - Smart Bank Reconcile AI

---

## 📋 MỤC LỤC

1. [Tổng quan](#tổng-quan)
2. [Ma trận phân quyền](#ma-trận-phân-quyền)
3. [Chi tiết từng role](#chi-tiết-từng-role)
4. [Cài đặt và cấu hình](#cài-đặt-và-cấu-hình)
5. [Hướng dẫn sử dụng](#hướng-dẫn-sử-dụng)
6. [Tài khoản test](#tài-khoản-test)

---

## 🎯 TỔNG QUAN

Hệ thống phân quyền được thiết kế với 3 cấp độ:

- **Admin (Quản trị viên)**: Toàn quyền quản lý hệ thống
- **Manager (Giám đốc)**: Xem báo cáo và giám sát
- **User (Người dùng)**: Thực hiện công việc đối soát

---

## 📊 MA TRẬN PHÂN QUYỀN

| Tính năng | Admin | Manager | User |
|-----------|:-----:|:-------:|:----:|
| 📊 Dashboard | ✅ | ✅ | ✅ |
| ☁️ Upload File | ✅ | ❌ | ✅ |
| 📄 Báo cáo | ✅ | ✅ | ✅ |
| 🕐 Lịch sử | ✅ | ✅ | ✅ |
| 🤖 AI Chat | ✅ | ✅ | ✅ |
| 👥 Quản lý người dùng | ✅ | ❌ | ❌ |
| 🛡️ Phân quyền | ✅ | ❌ | ❌ |

---

## 👤 CHI TIẾT TỪNG ROLE

### 🔴 Admin (Quản trị viên)

**Quyền hạn:**
- ✅ Toàn quyền truy cập tất cả tính năng
- ✅ Quản lý người dùng (thêm, sửa, xóa)
- ✅ Phân quyền cho users
- ✅ Upload và xử lý file CSV
- ✅ Xem tất cả báo cáo
- ✅ Xem lịch sử của tất cả users
- ✅ Sử dụng AI Chat
- ✅ Xem Dashboard với đầy đủ thống kê

**Màu badge:** 🔴 Đỏ (#e74c3c)

**Icon:** `fa-user-shield`

---

### 🟠 Manager (Giám đốc)

**Quyền hạn:**
- ✅ Xem Dashboard
- ✅ Xem báo cáo đối soát
- ✅ Xem lịch sử xử lý
- ✅ Sử dụng AI Chat để hỗ trợ
- ❌ **KHÔNG** upload file
- ❌ **KHÔNG** quản lý người dùng
- ❌ **KHÔNG** phân quyền

**Màu badge:** 🟠 Cam (#f39c12)

**Icon:** `fa-user-tie`

**Lý do thiết kế:**
- Giám đốc chỉ cần xem báo cáo và giám sát
- Không cần thao tác upload (do nhân viên làm)
- Không cần quản lý user (do admin làm)

---

### 🔵 User (Người dùng)

**Quyền hạn:**
- ✅ Xem Dashboard
- ✅ Upload file CSV để đối soát
- ✅ Xem báo cáo của mình
- ✅ Xem lịch sử của mình
- ✅ Sử dụng AI Chat
- ❌ **KHÔNG** quản lý người dùng
- ❌ **KHÔNG** phân quyền

**Màu badge:** 🔵 Xanh (#3498db)

**Icon:** `fa-user`

**Lý do thiết kế:**
- User thực hiện công việc đối soát hàng ngày
- Có quyền upload file để xử lý
- Chỉ xem được dữ liệu của mình

---

## ⚙️ CÀI ĐẶT VÀ CẤU HÌNH

### Bước 1: Cập nhật Database

Chạy script cập nhật role:

```
http://localhost/Code_Fes_2025%20(3)/Fontend/update_roles.php
```

Script này sẽ:
- ✅ Kiểm tra và tạo cột `role` nếu chưa có
- ✅ Cập nhật role cho các user mẫu
- ✅ Hiển thị danh sách users hiện tại

### Bước 2: Kiểm tra File Auth

File `Fontend/includes/auth.php` chứa:
- Hàm kiểm tra đăng nhập
- Hàm kiểm tra quyền truy cập
- Định nghĩa permissions cho từng trang

### Bước 3: Kiểm tra Sidebar

File `Fontend/includes/sidebar.php` đã được cập nhật:
- Hiển thị thông tin user và role
- Ẩn/hiện menu theo quyền
- Badge màu sắc theo role

### Bước 4: Kiểm tra các Page

Tất cả các page đã được cập nhật:
- `dashboard.php` - Tất cả
- `upload.php` - Admin, User
- `report.php` - Tất cả
- `history.php` - Tất cả
- `ai_chat.php` - Tất cả
- `users.php` - Chỉ Admin
- `permission.php` - Chỉ Admin

---

## 📖 HƯỚNG DẪN SỬ DỤNG

### Đăng nhập

1. Vào: `http://localhost/Code_Fes_2025%20(3)/Fontend/login.php`
2. Nhập username và password
3. Hệ thống tự động nhận diện role
4. Chuyển đến Dashboard

### Kiểm tra Role

Sau khi đăng nhập, bạn sẽ thấy:
- **Sidebar trái**: Hiển thị tên user và badge role
- **Menu**: Chỉ hiển thị các mục bạn có quyền truy cập
- **Màu badge**: 
  - 🔴 Đỏ = Admin
  - 🟠 Cam = Manager
  - 🔵 Xanh = User

### Thử truy cập trang không có quyền

Nếu bạn cố gắng truy cập trang không có quyền:
1. Hệ thống sẽ chặn
2. Hiển thị thông báo lỗi: "Bạn không có quyền truy cập trang này!"
3. Tự động chuyển về Dashboard

---

## 🧪 TÀI KHOẢN TEST

### Admin
```
Username: admin
Password: admin
```
**Test:**
- ✅ Thấy tất cả menu
- ✅ Vào được Users
- ✅ Vào được Permission
- ✅ Upload được file

### Manager (Giám đốc)
```
Username: giamdoc
Password: 1111
```
**Test:**
- ✅ Thấy Dashboard, Report, History, AI Chat
- ❌ KHÔNG thấy Upload File
- ❌ KHÔNG thấy Users
- ❌ KHÔNG thấy Permission
- ❌ Nếu gõ URL trực tiếp `/users.php` → Bị chặn

### User
```
Username: user1
Password: 1234
```
**Test:**
- ✅ Thấy Dashboard, Upload, Report, History, AI Chat
- ❌ KHÔNG thấy Users
- ❌ KHÔNG thấy Permission
- ❌ Nếu gõ URL trực tiếp `/permission.php` → Bị chặn

---

## 🔧 CẤU TRÚC CODE

### File Auth (`includes/auth.php`)

```php
// Kiểm tra đăng nhập
checkLogin();

// Lấy role
$role = getUserRole();

// Kiểm tra quyền
if (hasPermission(['admin', 'user'])) {
    // Cho phép
}

// Yêu cầu quyền (tự động redirect nếu không có)
requirePermission(['admin']);

// Kiểm tra admin
if (isAdmin()) {
    // Code chỉ admin
}
```

### Sidebar (`includes/sidebar.php`)

```php
<?php if (hasPermission(['admin', 'user'])): ?>
    <a href="upload.php">Upload File</a>
<?php endif; ?>

<?php if (isAdmin()): ?>
    <a href="users.php">Người dùng</a>
<?php endif; ?>
```

### Page (`page/users.php`)

```php
<?php
require_once '../includes/auth.php';
checkPagePermission(); // Tự động kiểm tra
?>
```

---

## 🎨 DEMO

Xem demo trực quan:
```
http://localhost/Code_Fes_2025%20(3)/Fontend/demo_phan_quyen.html
```

---

## ✅ CHECKLIST

- [x] Tạo file `auth.php` với đầy đủ functions
- [x] Cập nhật `login.php` lưu role vào session
- [x] Cập nhật `sidebar.php` hiển thị role và ẩn/hiện menu
- [x] Cập nhật tất cả pages sử dụng `auth.php`
- [x] Tạo script `update_roles.php` cập nhật database
- [x] Tạo trang `demo_phan_quyen.html`
- [x] Viết tài liệu hướng dẫn

---

## 🚀 HOÀN THÀNH!

Hệ thống phân quyền đã sẵn sàng sử dụng!

**Các bước tiếp theo:**
1. Chạy `update_roles.php` để cập nhật database
2. Đăng nhập với 3 tài khoản khác nhau để test
3. Kiểm tra menu hiển thị đúng theo role
4. Thử truy cập URL trực tiếp để test bảo mật

---

**Developed by The Conquerors Team** 🏆

