<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập (chỉ admin)
checkPagePermission();

$username = getUsername();

// Giả lập dữ liệu users (trong thực tế sẽ lấy từ DB)
$users = [
    ['id' => 1, 'username' => 'admin', 'email' => 'admin@theconquerors.com', 'role' => 'Admin', 'status' => 'active', 'last_login' => '2024-01-15 14:30:00'],
    ['id' => 2, 'username' => 'giamdoc', 'email' => 'giamdoc@theconquerors.com', 'role' => 'Manager', 'status' => 'active', 'last_login' => '2024-01-15 10:20:00'],
    ['id' => 3, 'username' => 'user1', 'email' => 'user1@theconquerors.com', 'role' => 'User', 'status' => 'active', 'last_login' => '2024-01-14 16:45:00'],
    ['id' => 4, 'username' => 'user2', 'email' => 'user2@theconquerors.com', 'role' => 'User', 'status' => 'inactive', 'last_login' => '2024-01-10 09:15:00'],
];

$pageTitle = 'Quản lý Người dùng';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>👥 Quản lý Người dùng</h1>
        <div class="user-menu">
            <div class="user-info">
                <div class="user-avatar"><?php echo strtoupper(substr($username, 0, 1)); ?></div>
                <span class="user-name"><?php echo htmlspecialchars($username); ?></span>
            </div>
            <a href="../logout.php" class="logout-btn">
                <i class="fas fa-sign-out-alt"></i> Đăng xuất
            </a>
        </div>
    </div>
    
    <div class="page-content">
        <div class="users-container">
            <div class="users-header">
                <div>
                    <h2>Danh sách người dùng</h2>
                    <p>Quản lý tài khoản và phân quyền người dùng</p>
                </div>
                <button class="btn-add-user" onclick="showAddUserModal()">
                    <i class="fas fa-user-plus"></i> Thêm người dùng
                </button>
            </div>
            
            <!-- Search and Filter -->
            <div class="search-filter">
                <div class="search-box">
                    <i class="fas fa-search"></i>
                    <input type="text" placeholder="Tìm kiếm theo tên, email...">
                </div>
                <select class="filter-select">
                    <option value="">Tất cả vai trò</option>
                    <option value="admin">Admin</option>
                    <option value="manager">Manager</option>
                    <option value="user">User</option>
                </select>
                <select class="filter-select">
                    <option value="">Tất cả trạng thái</option>
                    <option value="active">Hoạt động</option>
                    <option value="inactive">Không hoạt động</option>
                </select>
            </div>
            
            <!-- Users Table -->
            <div class="table-container">
                <table class="users-table">
                    <thead>
                        <tr>
                            <th>
                                <input type="checkbox" id="selectAll">
                            </th>
                            <th>Người dùng</th>
                            <th>Email</th>
                            <th>Vai trò</th>
                            <th>Trạng thái</th>
                            <th>Đăng nhập cuối</th>
                            <th>Thao tác</th>
                        </tr>
                    </thead>
                    <tbody>
                        <?php foreach ($users as $user): ?>
                        <tr>
                            <td>
                                <input type="checkbox" class="user-checkbox">
                            </td>
                            <td>
                                <div class="user-cell">
                                    <div class="user-avatar-small">
                                        <?php echo strtoupper(substr($user['username'], 0, 1)); ?>
                                    </div>
                                    <div>
                                        <div class="user-name-cell"><?php echo htmlspecialchars($user['username']); ?></div>
                                        <div class="user-id">ID: <?php echo $user['id']; ?></div>
                                    </div>
                                </div>
                            </td>
                            <td><?php echo htmlspecialchars($user['email']); ?></td>
                            <td>
                                <span class="role-badge <?php echo strtolower($user['role']); ?>">
                                    <?php echo $user['role']; ?>
                                </span>
                            </td>
                            <td>
                                <span class="status-badge <?php echo $user['status']; ?>">
                                    <?php echo $user['status'] === 'active' ? 'Hoạt động' : 'Không hoạt động'; ?>
                                </span>
                            </td>
                            <td><?php echo date('d/m/Y H:i', strtotime($user['last_login'])); ?></td>
                            <td>
                                <div class="action-buttons">
                                    <button class="btn-action-icon" title="Chỉnh sửa" onclick="editUser(<?php echo $user['id']; ?>)">
                                        <i class="fas fa-edit"></i>
                                    </button>
                                    <button class="btn-action-icon" title="Xóa" onclick="deleteUser(<?php echo $user['id']; ?>)">
                                        <i class="fas fa-trash"></i>
                                    </button>
                                    <button class="btn-action-icon" title="Phân quyền" onclick="setPermission(<?php echo $user['id']; ?>)">
                                        <i class="fas fa-shield-alt"></i>
                                    </button>
                                </div>
                            </td>
                        </tr>
                        <?php endforeach; ?>
                    </tbody>
                </table>
            </div>
            
            <!-- Pagination -->
            <div class="pagination">
                <button class="page-btn"><i class="fas fa-chevron-left"></i></button>
                <button class="page-btn active">1</button>
                <button class="page-btn">2</button>
                <button class="page-btn">3</button>
                <button class="page-btn"><i class="fas fa-chevron-right"></i></button>
            </div>
        </div>
    </div>

<!-- Add User Modal -->
<div id="addUserModal" class="modal">
    <div class="modal-content">
        <div class="modal-header">
            <h3>Thêm người dùng mới</h3>
            <button class="btn-close" onclick="closeModal()">
                <i class="fas fa-times"></i>
            </button>
        </div>
        <div class="modal-body">
            <div class="form-group">
                <label>Tên đăng nhập</label>
                <input type="text" class="form-input" placeholder="Nhập tên đăng nhập">
            </div>
            <div class="form-group">
                <label>Email</label>
                <input type="email" class="form-input" placeholder="Nhập email">
            </div>
            <div class="form-group">
                <label>Mật khẩu</label>
                <input type="password" class="form-input" placeholder="Nhập mật khẩu">
            </div>
            <div class="form-group">
                <label>Vai trò</label>
                <select class="form-input">
                    <option value="user">User</option>
                    <option value="manager">Manager</option>
                    <option value="admin">Admin</option>
                </select>
            </div>
        </div>
        <div class="modal-footer">
            <button class="btn-cancel" onclick="closeModal()">Hủy</button>
            <button class="btn-submit">Thêm người dùng</button>
        </div>
    </div>
</div>

<style>
.users-container {
    max-width: 1400px;
    margin: 0 auto;
}

.users-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 30px;
}

.users-header h2 {
    font-size: 24px;
    color: #2c3e50;
    margin-bottom: 5px;
}

.users-header p {
    color: #6c757d;
    font-size: 14px;
}

.btn-add-user {
    padding: 12px 25px;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    font-weight: 500;
    transition: all 0.3s ease;
    display: flex;
    align-items: center;
    gap: 8px;
}

.btn-add-user:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.search-filter {
    display: flex;
    gap: 15px;
    margin-bottom: 20px;
    flex-wrap: wrap;
}

.search-box {
    flex: 1;
    min-width: 250px;
    position: relative;
}

.search-box i {
    position: absolute;
    left: 15px;
    top: 50%;
    transform: translateY(-50%);
    color: #6c757d;
}

.search-box input {
    width: 100%;
    padding: 12px 15px 12px 45px;
    border: 1px solid #e9ecef;
    border-radius: 8px;
    font-size: 14px;
    outline: none;
}

.search-box input:focus {
    border-color: #667eea;
}

.filter-select {
    padding: 12px 15px;
    border: 1px solid #e9ecef;
    border-radius: 8px;
    font-size: 14px;
    outline: none;
    cursor: pointer;
}

.table-container {
    background: white;
    border-radius: 12px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    overflow: hidden;
    margin-bottom: 20px;
}

.users-table {
    width: 100%;
    border-collapse: collapse;
}

.users-table thead {
    background: #f8f9fa;
}

.users-table th {
    padding: 15px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
    color: #495057;
    border-bottom: 2px solid #e9ecef;
}

.users-table td {
    padding: 15px;
    font-size: 14px;
    color: #495057;
    border-bottom: 1px solid #f1f3f5;
}

.users-table tbody tr:hover {
    background: #f8f9fa;
}

.user-cell {
    display: flex;
    align-items: center;
    gap: 12px;
}

.user-avatar-small {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    color: white;
    font-weight: 600;
}

.user-name-cell {
    font-weight: 600;
    color: #2c3e50;
}

.user-id {
    font-size: 12px;
    color: #6c757d;
}

.role-badge {
    padding: 4px 12px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
}

.role-badge.admin {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.1) 0%, rgba(220, 38, 38, 0.1) 100%);
    color: #dc2626;
}

.role-badge.manager {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.1) 0%, rgba(217, 119, 6, 0.1) 100%);
    color: #d97706;
}

.role-badge.user {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.1) 0%, rgba(37, 99, 235, 0.1) 100%);
    color: #2563eb;
}

.status-badge {
    padding: 4px 12px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
}

.status-badge.active {
    background: #d1fae5;
    color: #065f46;
}

.status-badge.inactive {
    background: #fee2e2;
    color: #991b1b;
}

.action-buttons {
    display: flex;
    gap: 8px;
}

.btn-action-icon {
    width: 32px;
    height: 32px;
    border-radius: 6px;
    border: 1px solid #e9ecef;
    background: white;
    color: #6c757d;
    cursor: pointer;
    transition: all 0.3s ease;
}

.btn-action-icon:hover {
    background: #667eea;
    color: white;
    border-color: #667eea;
}

.btn-action-icon:nth-child(2):hover {
    background: #ef4444;
    border-color: #ef4444;
}

/* Modal */
.modal {
    display: none;
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: rgba(0,0,0,0.5);
    z-index: 9999;
    align-items: center;
    justify-content: center;
}

.modal.show {
    display: flex;
}

.modal-content {
    background: white;
    border-radius: 12px;
    width: 90%;
    max-width: 500px;
    box-shadow: 0 10px 40px rgba(0,0,0,0.2);
}

.modal-header {
    padding: 20px 25px;
    border-bottom: 1px solid #e9ecef;
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.modal-header h3 {
    font-size: 18px;
    color: #2c3e50;
    margin: 0;
}

.btn-close {
    width: 30px;
    height: 30px;
    border-radius: 50%;
    border: none;
    background: transparent;
    color: #6c757d;
    cursor: pointer;
    transition: all 0.3s ease;
}

.btn-close:hover {
    background: #f8f9fa;
    color: #ef4444;
}

.modal-body {
    padding: 25px;
}

.form-group {
    margin-bottom: 20px;
}

.form-group label {
    display: block;
    margin-bottom: 8px;
    font-size: 14px;
    font-weight: 500;
    color: #495057;
}

.form-input {
    width: 100%;
    padding: 12px 15px;
    border: 1px solid #e9ecef;
    border-radius: 8px;
    font-size: 14px;
    outline: none;
}

.form-input:focus {
    border-color: #667eea;
}

.modal-footer {
    padding: 20px 25px;
    border-top: 1px solid #e9ecef;
    display: flex;
    justify-content: flex-end;
    gap: 10px;
}

.btn-cancel, .btn-submit {
    padding: 10px 20px;
    border-radius: 8px;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.3s ease;
}

.btn-cancel {
    background: white;
    border: 1px solid #e9ecef;
    color: #495057;
}

.btn-cancel:hover {
    background: #f8f9fa;
}

.btn-submit {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border: none;
    color: white;
}

.btn-submit:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}
</style>

<script>
function showAddUserModal() {
    document.getElementById('addUserModal').classList.add('show');
}

function closeModal() {
    document.getElementById('addUserModal').classList.remove('show');
}

function editUser(id) {
    alert('Chỉnh sửa người dùng #' + id);
}

function deleteUser(id) {
    if (confirm('Bạn có chắc muốn xóa người dùng này?')) {
        alert('Đã xóa người dùng #' + id);
    }
}

function setPermission(id) {
    window.location.href = 'permission.php?user_id=' + id;
}

// Select all checkbox
document.getElementById('selectAll').addEventListener('change', function() {
    const checkboxes = document.querySelectorAll('.user-checkbox');
    checkboxes.forEach(cb => cb.checked = this.checked);
});
</script>

<?php include '../includes/footer.php'; ?>

