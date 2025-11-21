<?php
/**
 * File kiểm tra xác thực và phân quyền
 * Include file này ở đầu mỗi trang cần bảo vệ
 */

// Bắt đầu session nếu chưa có
if (session_status() === PHP_SESSION_NONE) {
    session_start();
}

/**
 * Kiểm tra đăng nhập
 */
function checkLogin() {
    if (!isset($_SESSION['logged_in']) || $_SESSION['logged_in'] !== true) {
        header("Location: ../login.php");
        exit();
    }
}

/**
 * Lấy role của user hiện tại
 */
function getUserRole() {
    return isset($_SESSION['user_role']) ? $_SESSION['user_role'] : 'user';
}

/**
 * Lấy username
 */
function getUsername() {
    return isset($_SESSION['username']) ? $_SESSION['username'] : '';
}

/**
 * Lấy user ID
 */
function getUserId() {
    return isset($_SESSION['user_id']) ? $_SESSION['user_id'] : 0;
}

/**
 * Lấy email
 */
function getUserEmail() {
    return isset($_SESSION['user_email']) ? $_SESSION['user_email'] : '';
}

/**
 * Kiểm tra quyền truy cập
 * 
 * @param array $allowedRoles Mảng các role được phép truy cập
 * @return bool
 */
function hasPermission($allowedRoles = []) {
    $userRole = getUserRole();
    
    // Admin có quyền truy cập tất cả
    if ($userRole === 'admin') {
        return true;
    }
    
    // Kiểm tra role có trong danh sách cho phép không
    return in_array($userRole, $allowedRoles);
}

/**
 * Kiểm tra quyền và chuyển hướng nếu không có quyền
 * 
 * @param array $allowedRoles Mảng các role được phép truy cập
 * @param string $redirectUrl URL chuyển hướng nếu không có quyền
 */
function requirePermission($allowedRoles = [], $redirectUrl = 'dashboard.php') {
    if (!hasPermission($allowedRoles)) {
        $_SESSION['error_message'] = 'Bạn không có quyền truy cập trang này!';
        header("Location: $redirectUrl");
        exit();
    }
}

/**
 * Kiểm tra có phải admin không
 */
function isAdmin() {
    return getUserRole() === 'admin';
}

/**
 * Kiểm tra có phải manager (giám đốc) không
 */
function isManager() {
    return getUserRole() === 'manager';
}

/**
 * Kiểm tra có phải user thường không
 */
function isUser() {
    return getUserRole() === 'user';
}

/**
 * Lấy tên hiển thị của role
 */
function getRoleDisplayName($role = null) {
    if ($role === null) {
        $role = getUserRole();
    }
    
    $roleNames = [
        'admin' => 'Quản trị viên',
        'manager' => 'Giám đốc',
        'user' => 'Người dùng'
    ];
    
    return isset($roleNames[$role]) ? $roleNames[$role] : 'Không xác định';
}

/**
 * Lấy màu badge của role
 */
function getRoleBadgeColor($role = null) {
    if ($role === null) {
        $role = getUserRole();
    }
    
    $colors = [
        'admin' => '#e74c3c',      // Đỏ
        'manager' => '#f39c12',    // Cam
        'user' => '#3498db'        // Xanh
    ];
    
    return isset($colors[$role]) ? $colors[$role] : '#95a5a6';
}

/**
 * Lấy icon của role
 */
function getRoleIcon($role = null) {
    if ($role === null) {
        $role = getUserRole();
    }
    
    $icons = [
        'admin' => 'fa-user-shield',
        'manager' => 'fa-user-tie',
        'user' => 'fa-user'
    ];
    
    return isset($icons[$role]) ? $icons[$role] : 'fa-user';
}

/**
 * Định nghĩa quyền cho từng trang
 * 
 * Cấu trúc:
 * - admin: Toàn quyền
 * - manager: Xem báo cáo, lịch sử, dashboard, AI chat
 * - user: Upload, xem báo cáo của mình, AI chat
 */
function getPagePermissions() {
    return [
        // Tất cả đều truy cập được
        'dashboard.php' => ['admin', 'manager', 'user'],
        'ai_chat.php' => ['admin', 'manager', 'user'],
        
        // Upload và xử lý
        'upload.php' => ['admin', 'user'],
        
        // Báo cáo và lịch sử
        'report.php' => ['admin', 'manager', 'user'],
        'history.php' => ['admin', 'manager', 'user'],
        
        // Chỉ admin
        'users.php' => ['admin'],
        'permission.php' => ['admin'],
    ];
}

/**
 * Kiểm tra quyền truy cập trang hiện tại
 */
function checkPagePermission() {
    $currentPage = basename($_SERVER['PHP_SELF']);
    $permissions = getPagePermissions();
    
    // Nếu trang không có trong danh sách, cho phép tất cả
    if (!isset($permissions[$currentPage])) {
        return true;
    }
    
    $allowedRoles = $permissions[$currentPage];
    
    if (!hasPermission($allowedRoles)) {
        $_SESSION['error_message'] = 'Bạn không có quyền truy cập trang này!';
        header("Location: dashboard.php");
        exit();
    }
    
    return true;
}

/**
 * Hiển thị thông báo lỗi nếu có
 */
function showErrorMessage() {
    if (isset($_SESSION['error_message'])) {
        $message = $_SESSION['error_message'];
        unset($_SESSION['error_message']);
        return $message;
    }
    return null;
}

/**
 * Hiển thị thông báo thành công nếu có
 */
function showSuccessMessage() {
    if (isset($_SESSION['success_message'])) {
        $message = $_SESSION['success_message'];
        unset($_SESSION['success_message']);
        return $message;
    }
    return null;
}

// Tự động kiểm tra đăng nhập khi include file này
checkLogin();
?>

