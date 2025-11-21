<?php
header('Content-Type: application/json');
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra đăng nhập và quyền admin
if (!isLoggedIn()) {
    echo json_encode(['success' => false, 'message' => 'Chưa đăng nhập']);
    exit;
}

if (!hasPermission(['admin'])) {
    echo json_encode(['success' => false, 'message' => 'Không có quyền']);
    exit;
}

// Đọc dữ liệu
$input = json_decode(file_get_contents('php://input'), true);
$id = intval($input['id'] ?? 0);

if ($id <= 0) {
    echo json_encode(['success' => false, 'message' => 'ID không hợp lệ']);
    exit;
}

// Xóa
$sql = "DELETE FROM reconcile_history WHERE id = ?";
$stmt = $conn->prepare($sql);
$stmt->bind_param('i', $id);

if ($stmt->execute()) {
    echo json_encode(['success' => true, 'message' => 'Đã xóa']);
} else {
    echo json_encode(['success' => false, 'message' => 'Lỗi database: ' . $conn->error]);
}

$stmt->close();

