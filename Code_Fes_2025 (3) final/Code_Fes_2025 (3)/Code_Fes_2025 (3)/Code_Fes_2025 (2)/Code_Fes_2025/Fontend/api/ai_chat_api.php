<?php
/**
 * API xử lý AI Chat
 * Trả lời câu hỏi, phân tích dữ liệu, tìm kiếm giao dịch
 */

session_start();
require_once '../db.php';

header('Content-Type: application/json');

// Kiểm tra đăng nhập
if (!isset($_SESSION['logged_in']) || $_SESSION['logged_in'] !== true) {
    echo json_encode(['error' => 'Unauthorized']);
    exit();
}

// Lấy input
$input = json_decode(file_get_contents('php://input'), true);
$message = $input['message'] ?? '';
$action = $input['action'] ?? 'chat';

if (empty($message) && $action === 'chat') {
    echo json_encode(['error' => 'Message is required']);
    exit();
}

// Xử lý theo action
switch ($action) {
    case 'chat':
        $response = handleChat($message);
        break;
    case 'analyze':
        $response = analyzeData();
        break;
    case 'search':
        $response = searchTransaction($message);
        break;
    case 'help':
        $response = getHelp($message);
        break;
    default:
        $response = ['error' => 'Invalid action'];
}

echo json_encode($response);

/**
 * Xử lý chat chính
 */
function handleChat($message) {
    $message = strtolower(trim($message));
    
    // Phân tích intent
    if (containsKeywords($message, ['upload', 'tải', 'file'])) {
        return getUploadHelp();
    }
    
    if (containsKeywords($message, ['fx', 'tỷ giá', 'ngoại tệ', 'currency'])) {
        return getFXHelp();
    }
    
    if (containsKeywords($message, ['đối soát', 'reconcile', 'matching'])) {
        return getReconcileHelp();
    }
    
    if (containsKeywords($message, ['báo cáo', 'report', 'kết quả'])) {
        return getReportHelp();
    }
    
    if (containsKeywords($message, ['lỗi', 'error', 'sai', 'không khớp'])) {
        return getErrorHelp();
    }
    
    if (containsKeywords($message, ['phân quyền', 'role', 'permission', 'quyền'])) {
        return getPermissionHelp();
    }
    
    if (containsKeywords($message, ['quên mật khẩu', 'reset password', 'otp'])) {
        return getPasswordHelp();
    }
    
    if (containsKeywords($message, ['thống kê', 'dashboard', 'số liệu'])) {
        return getDashboardHelp();
    }
    
    // Câu hỏi chung
    return getGeneralResponse($message);
}

/**
 * Kiểm tra keywords
 */
function containsKeywords($text, $keywords) {
    foreach ($keywords as $keyword) {
        if (strpos($text, strtolower($keyword)) !== false) {
            return true;
        }
    }
    return false;
}

/**
 * Hướng dẫn upload
 */
function getUploadHelp() {
    return [
        'type' => 'help',
        'message' => '📤 **Hướng dẫn Upload File**

Để upload file đối soát, bạn làm theo các bước sau:

**Bước 1:** Vào trang **Upload File** từ menu bên trái

**Bước 2:** Chuẩn bị 3 file CSV:
• **Bank Statement** (Bắt buộc) - Dữ liệu giao dịch ngân hàng
• **GL Transactions** (Bắt buộc) - Dữ liệu sổ cái kế toán  
• **FX Rates** (Tùy chọn) - Tỷ giá ngoại tệ

**Bước 3:** Chọn từng file và nhấn **Upload Files**

**Bước 4:** Nhấn **Chạy Pipeline Python** để xử lý

**Bước 5:** Xem kết quả tại trang **Báo cáo**

💡 **Lưu ý:** File CSV tối đa 10MB',
        'actions' => [
            ['label' => 'Đến trang Upload', 'url' => 'upload.php', 'icon' => 'cloud-upload-alt'],
            ['label' => 'Xem file mẫu', 'url' => '../data/fx_rates_sample.csv', 'icon' => 'download']
        ]
    ];
}

/**
 * Hướng dẫn FX
 */
function getFXHelp() {
    return [
        'type' => 'help',
        'message' => '💱 **Hướng dẫn FX Rates (Tỷ giá)**

File FX Rates giúp hệ thống tự động quy đổi các giao dịch ngoại tệ về VND.

**Định dạng file CSV:**
```
Date,Currency,Rate
2024-01-15,USD,23500
2024-01-15,EUR,25800
2024-01-15,JPY,165
```

**Các cột:**
• `Date` - Ngày áp dụng (YYYY-MM-DD)
• `Currency` - Mã tiền tệ (USD, EUR, JPY...)
• `Rate` - Tỷ giá quy đổi sang VND

**Tiền tệ hỗ trợ:**
USD, EUR, GBP, JPY, AUD, CNY, SGD, THB, KRW, HKD

💡 **Lưu ý:** File FX là tùy chọn, không bắt buộc',
        'actions' => [
            ['label' => 'Xem hướng dẫn chi tiết', 'url' => '../fx_rates_guide.html', 'icon' => 'book'],
            ['label' => 'Tải file mẫu', 'url' => '../data/fx_rates_sample.csv', 'icon' => 'download']
        ]
    ];
}

/**
 * Hướng dẫn đối soát
 */
function getReconcileHelp() {
    return [
        'type' => 'help',
        'message' => '🔄 **Quy trình Đối soát tự động**

Hệ thống sử dụng AI để đối soát Bank Statement và GL Transactions:

**1. Phân tích chất lượng dữ liệu**
   - Kiểm tra định dạng file
   - Phát hiện dữ liệu thiếu/sai

**2. Chuẩn hóa dữ liệu**
   - Chuẩn hóa ngày tháng
   - Chuẩn hóa số tiền
   - Xử lý ký tự đặc biệt

**3. Chuyển đổi tiền tệ**
   - Quy đổi ngoại tệ về VND
   - Sử dụng tỷ giá từ file FX

**4. Tạo cặp ứng viên**
   - Tìm các giao dịch có thể khớp
   - Tính điểm tương đồng

**5. Gán cặp tối ưu**
   - Sử dụng thuật toán Hungarian
   - Tối ưu hóa matching

**6. Tạo báo cáo**
   - Matched, Unmatched, Discrepancies
   - Xuất file CSV kết quả',
        'actions' => [
            ['label' => 'Xem báo cáo', 'url' => 'report.php', 'icon' => 'file-alt'],
            ['label' => 'Xem lịch sử', 'url' => 'history.php', 'icon' => 'history']
        ]
    ];
}

/**
 * Hướng dẫn báo cáo
 */
function getReportHelp() {
    return [
        'type' => 'help',
        'message' => '📊 **Hướng dẫn xem Báo cáo**

Sau khi chạy pipeline, bạn có thể xem báo cáo chi tiết:

**Các loại giao dịch:**

🟢 **Matched** - Giao dịch khớp hoàn toàn
   - Bank và GL khớp 100%
   - Số tiền, ngày, mô tả giống nhau

🟡 **Unmatched** - Giao dịch chưa khớp
   - Có trong Bank nhưng không có trong GL
   - Hoặc ngược lại

🔴 **Discrepancies** - Giao dịch có sai lệch
   - Khớp một phần
   - Có chênh lệch về số tiền hoặc ngày

**Chỉ số KPI:**
• Auto Match Rate - Tỷ lệ tự động khớp
• Precision - Độ chính xác
• Recall - Độ phủ
• Latency - Thời gian xử lý',
        'actions' => [
            ['label' => 'Xem báo cáo', 'url' => 'report.php', 'icon' => 'file-alt'],
            ['label' => 'Dashboard', 'url' => 'dashboard.php', 'icon' => 'chart-line']
        ]
    ];
}

/**
 * Hướng dẫn xử lý lỗi
 */
function getErrorHelp() {
    return [
        'type' => 'help',
        'message' => '🔧 **Xử lý lỗi thường gặp**

**1. Lỗi upload file:**
   - Kiểm tra định dạng CSV
   - Kiểm tra kích thước < 10MB
   - Kiểm tra quyền ghi thư mục

**2. Lỗi không khớp dữ liệu:**
   - Kiểm tra định dạng ngày tháng
   - Kiểm tra định dạng số tiền
   - Kiểm tra mã tiền tệ

**3. Lỗi database:**
   - Chạy script cập nhật DB
   - Kiểm tra kết nối MySQL

**4. Lỗi phân quyền:**
   - Kiểm tra role của user
   - Liên hệ admin để cấp quyền

**5. Lỗi quên mật khẩu:**
   - Sử dụng tính năng "Quên mật khẩu"
   - Nhập OTP từ email',
        'actions' => [
            ['label' => 'Cập nhật Database', 'url' => '../update_roles.php', 'icon' => 'database'],
            ['label' => 'Quên mật khẩu', 'url' => '../forgot_password.php', 'icon' => 'key']
        ]
    ];
}

/**
 * Hướng dẫn phân quyền
 */
function getPermissionHelp() {
    return [
        'type' => 'help',
        'message' => '🔐 **Hệ thống Phân quyền**

Hệ thống có 3 cấp độ phân quyền:

**🔴 Admin (Quản trị viên)**
   ✅ Toàn quyền truy cập
   ✅ Quản lý người dùng
   ✅ Phân quyền hệ thống
   ✅ Upload & xử lý file
   ✅ Xem tất cả báo cáo

**🟠 Manager (Giám đốc)**
   ✅ Xem Dashboard
   ✅ Xem báo cáo
   ✅ Xem lịch sử
   ✅ Sử dụng AI Chat
   ❌ Không upload file
   ❌ Không quản lý user

**🔵 User (Người dùng)**
   ✅ Upload file
   ✅ Xem báo cáo của mình
   ✅ Xem lịch sử của mình
   ✅ Sử dụng AI Chat
   ❌ Không quản lý user',
        'actions' => [
            ['label' => 'Xem demo phân quyền', 'url' => '../demo_phan_quyen.html', 'icon' => 'shield-alt'],
            ['label' => 'Tài liệu', 'url' => '../HUONG_DAN_PHAN_QUYEN.md', 'icon' => 'book']
        ]
    ];
}

/**
 * Hướng dẫn mật khẩu
 */
function getPasswordHelp() {
    return [
        'type' => 'help',
        'message' => '🔑 **Quên mật khẩu & OTP**

Hệ thống hỗ trợ khôi phục mật khẩu qua email:

**Quy trình:**

1. Vào trang "Quên mật khẩu"
2. Nhập username hoặc email
3. Hệ thống gửi mã OTP (6 số) qua email
4. Nhập mã OTP (có hiệu lực 5 phút)
5. Nhập mật khẩu mới
6. Hoàn thành!

**Cấu hình email:**
- Sử dụng Gmail SMTP
- Cần App Password (16 ký tự)
- Vào trang "Cấu hình Email" để setup

💡 **Lưu ý:** Mã OTP chỉ có hiệu lực 5 phút',
        'actions' => [
            ['label' => 'Quên mật khẩu', 'url' => '../forgot_password.php', 'icon' => 'key'],
            ['label' => 'Cấu hình Email', 'url' => '../setup_email.php', 'icon' => 'cog']
        ]
    ];
}

/**
 * Hướng dẫn Dashboard
 */
function getDashboardHelp() {
    return [
        'type' => 'help',
        'message' => '📈 **Dashboard & Thống kê**

Dashboard hiển thị các chỉ số quan trọng:

**KPI chính:**

📊 **Auto Match Rate** - Tỷ lệ tự động khớp
   - Mục tiêu: > 85%
   - Hiện tại: 85.5%

🎯 **Precision** - Độ chính xác
   - Tỷ lệ matching đúng
   - Hiện tại: 92.3%

🔍 **Recall** - Độ phủ
   - Tỷ lệ phát hiện được
   - Hiện tại: 88.7%

⚡ **Latency** - Thời gian xử lý
   - Thời gian trung bình
   - Hiện tại: 250ms

**Biểu đồ:**
- Matching Trend - Xu hướng theo thời gian
- Transaction Distribution - Phân bố giao dịch
- Error Analysis - Phân tích lỗi',
        'actions' => [
            ['label' => 'Xem Dashboard', 'url' => 'dashboard.php', 'icon' => 'chart-line']
        ]
    ];
}

/**
 * Phản hồi chung
 */
function getGeneralResponse($message) {
    $responses = [
        'Xin chào! Tôi có thể giúp gì cho bạn? Hãy hỏi tôi về upload file, đối soát, báo cáo, phân quyền, hoặc bất kỳ vấn đề nào khác.',
        'Tôi sẵn sàng hỗ trợ bạn! Bạn có thể hỏi tôi về cách sử dụng hệ thống, xử lý lỗi, hoặc giải thích các chỉ số.',
        'Tôi là AI Assistant của hệ thống Smart Reconcile. Hãy cho tôi biết bạn cần giúp đỡ về vấn đề gì nhé!'
    ];
    
    return [
        'type' => 'general',
        'message' => $responses[array_rand($responses)],
        'suggestions' => [
            'Hướng dẫn upload file',
            'Giải thích FX Rates',
            'Quy trình đối soát',
            'Xem báo cáo',
            'Phân quyền hệ thống',
            'Xử lý lỗi'
        ]
    ];
}
?>

