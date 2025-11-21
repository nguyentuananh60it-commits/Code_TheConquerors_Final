<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập (chỉ admin)
checkPagePermission();

$username = getUsername();

// Giả lập dữ liệu phân quyền
$roles = [
    [
        'id' => 1,
        'name' => 'Admin',
        'description' => 'Toàn quyền quản trị hệ thống',
        'users_count' => 1,
        'color' => 'danger'
    ],
    [
        'id' => 2,
        'name' => 'Manager',
        'description' => 'Quản lý và giám sát hoạt động',
        'users_count' => 1,
        'color' => 'warning'
    ],
    [
        'id' => 3,
        'name' => 'User',
        'description' => 'Người dùng thông thường',
        'users_count' => 2,
        'color' => 'info'
    ],
];

$permissions = [
    'Dashboard' => ['view_dashboard', 'view_statistics'],
    'Upload' => ['upload_files', 'delete_files'],
    'Report' => ['view_reports', 'export_reports', 'edit_reports'],
    'History' => ['view_history', 'delete_history'],
    'AI Chat' => ['use_ai_chat'],
    'Users' => ['view_users', 'create_users', 'edit_users', 'delete_users'],
    'Permissions' => ['view_permissions', 'edit_permissions'],
];

$pageTitle = 'Phân quyền';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>🛡️ Phân quyền</h1>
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
        <div class="permission-container">
            <div class="permission-header">
                <div>
                    <h2>Quản lý phân quyền</h2>
                    <p>Cấu hình quyền truy cập cho từng vai trò</p>
                </div>
                <button class="btn-add-role" onclick="showAddRoleModal()">
                    <i class="fas fa-plus"></i> Thêm vai trò
                </button>
            </div>
            
            <!-- Roles Grid -->
            <div class="roles-grid">
                <?php foreach ($roles as $role): ?>
                <div class="role-card <?php echo $role['color']; ?>">
                    <div class="role-card-header">
                        <div class="role-icon">
                            <i class="fas fa-shield-alt"></i>
                        </div>
                        <div class="role-actions">
                            <button class="btn-role-action" onclick="editRole(<?php echo $role['id']; ?>)">
                                <i class="fas fa-edit"></i>
                            </button>
                            <button class="btn-role-action" onclick="deleteRole(<?php echo $role['id']; ?>)">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                    </div>
                    <h3><?php echo $role['name']; ?></h3>
                    <p class="role-description"><?php echo $role['description']; ?></p>
                    <div class="role-stats">
                        <i class="fas fa-users"></i>
                        <span><?php echo $role['users_count']; ?> người dùng</span>
                    </div>
                    <button class="btn-manage-permissions" onclick="managePermissions(<?php echo $role['id']; ?>, '<?php echo $role['name']; ?>')">
                        <i class="fas fa-cog"></i> Quản lý quyền
                    </button>
                </div>
                <?php endforeach; ?>
            </div>
            
            <!-- Permissions Matrix -->
            <div class="permissions-section">
                <h3>Ma trận phân quyền</h3>
                <div class="permissions-matrix">
                    <table class="matrix-table">
                        <thead>
                            <tr>
                                <th>Chức năng</th>
                                <th>Admin</th>
                                <th>Manager</th>
                                <th>User</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($permissions as $module => $perms): ?>
                            <tr class="module-row">
                                <td colspan="4" class="module-name">
                                    <i class="fas fa-folder"></i> <?php echo $module; ?>
                                </td>
                            </tr>
                            <?php foreach ($perms as $perm): ?>
                            <tr>
                                <td class="permission-name"><?php echo ucwords(str_replace('_', ' ', $perm)); ?></td>
                                <td>
                                    <label class="checkbox-container">
                                        <input type="checkbox" checked>
                                        <span class="checkmark"></span>
                                    </label>
                                </td>
                                <td>
                                    <label class="checkbox-container">
                                        <input type="checkbox" <?php echo in_array($perm, ['delete_users', 'edit_permissions']) ? '' : 'checked'; ?>>
                                        <span class="checkmark"></span>
                                    </label>
                                </td>
                                <td>
                                    <label class="checkbox-container">
                                        <input type="checkbox" <?php echo strpos($perm, 'view') === 0 || $perm === 'upload_files' || $perm === 'use_ai_chat' ? 'checked' : ''; ?>>
                                        <span class="checkmark"></span>
                                    </label>
                                </td>
                            </tr>
                            <?php endforeach; ?>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                </div>
                
                <div class="save-permissions">
                    <button class="btn-save">
                        <i class="fas fa-save"></i> Lưu thay đổi
                    </button>
                </div>
            </div>
        </div>
    </div>

<!-- Add Role Modal -->
<div id="addRoleModal" class="modal">
    <div class="modal-content">
        <div class="modal-header">
            <h3>Thêm vai trò mới</h3>
            <button class="btn-close" onclick="closeModal()">
                <i class="fas fa-times"></i>
            </button>
        </div>
        <div class="modal-body">
            <div class="form-group">
                <label>Tên vai trò</label>
                <input type="text" class="form-input" placeholder="Nhập tên vai trò">
            </div>
            <div class="form-group">
                <label>Mô tả</label>
                <textarea class="form-input" rows="3" placeholder="Nhập mô tả vai trò"></textarea>
            </div>
            <div class="form-group">
                <label>Màu sắc</label>
                <select class="form-input">
                    <option value="primary">Xanh dương</option>
                    <option value="success">Xanh lá</option>
                    <option value="warning">Vàng</option>
                    <option value="danger">Đỏ</option>
                    <option value="info">Xanh nhạt</option>
                </select>
            </div>
        </div>
        <div class="modal-footer">
            <button class="btn-cancel" onclick="closeModal()">Hủy</button>
            <button class="btn-submit">Thêm vai trò</button>
        </div>
    </div>
</div>

<style>
.permission-container {
    max-width: 1400px;
    margin: 0 auto;
}

.permission-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 30px;
}

.permission-header h2 {
    font-size: 24px;
    color: #2c3e50;
    margin-bottom: 5px;
}

.permission-header p {
    color: #6c757d;
    font-size: 14px;
}

.btn-add-role {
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

.btn-add-role:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.roles-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
    gap: 20px;
    margin-bottom: 40px;
}

.role-card {
    background: white;
    padding: 25px;
    border-radius: 12px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
    border-left: 4px solid;
    transition: all 0.3s ease;
}

.role-card:hover {
    transform: translateY(-5px);
    box-shadow: 0 8px 20px rgba(0,0,0,0.12);
}

.role-card.danger { border-left-color: #ef4444; }
.role-card.warning { border-left-color: #f59e0b; }
.role-card.info { border-left-color: #3b82f6; }
.role-card.success { border-left-color: #10b981; }

.role-card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 15px;
}

.role-icon {
    width: 50px;
    height: 50px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 24px;
    color: white;
}

.role-card.danger .role-icon { background: linear-gradient(135deg, #ef4444 0%, #dc2626 100%); }
.role-card.warning .role-icon { background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%); }
.role-card.info .role-icon { background: linear-gradient(135deg, #3b82f6 0%, #2563eb 100%); }

.role-actions {
    display: flex;
    gap: 5px;
}

.btn-role-action {
    width: 30px;
    height: 30px;
    border-radius: 6px;
    border: 1px solid #e9ecef;
    background: white;
    color: #6c757d;
    cursor: pointer;
    transition: all 0.3s ease;
}

.btn-role-action:hover {
    background: #667eea;
    color: white;
    border-color: #667eea;
}

.role-card h3 {
    font-size: 20px;
    color: #2c3e50;
    margin-bottom: 8px;
}

.role-description {
    font-size: 14px;
    color: #6c757d;
    margin-bottom: 15px;
    line-height: 1.5;
}

.role-stats {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: #495057;
    margin-bottom: 15px;
    padding: 10px;
    background: #f8f9fa;
    border-radius: 8px;
}

.btn-manage-permissions {
    width: 100%;
    padding: 10px;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    font-weight: 500;
    transition: all 0.3s ease;
}

.btn-manage-permissions:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.permissions-section {
    background: white;
    padding: 30px;
    border-radius: 12px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.08);
}

.permissions-section h3 {
    font-size: 20px;
    color: #2c3e50;
    margin-bottom: 20px;
}

.permissions-matrix {
    overflow-x: auto;
    margin-bottom: 20px;
}

.matrix-table {
    width: 100%;
    border-collapse: collapse;
}

.matrix-table thead {
    background: #f8f9fa;
}

.matrix-table th {
    padding: 15px;
    text-align: left;
    font-size: 14px;
    font-weight: 600;
    color: #495057;
    border-bottom: 2px solid #e9ecef;
}

.matrix-table td {
    padding: 12px 15px;
    font-size: 14px;
    border-bottom: 1px solid #f1f3f5;
}

.module-row {
    background: #f8f9fa;
}

.module-name {
    font-weight: 600;
    color: #2c3e50;
    padding: 12px 15px !important;
}

.permission-name {
    color: #495057;
    padding-left: 30px !important;
}

.checkbox-container {
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
}

.checkbox-container input {
    display: none;
}

.checkmark {
    width: 24px;
    height: 24px;
    border: 2px solid #e9ecef;
    border-radius: 6px;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.3s ease;
}

.checkbox-container input:checked + .checkmark {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border-color: #667eea;
}

.checkbox-container input:checked + .checkmark::after {
    content: '\f00c';
    font-family: 'Font Awesome 5 Free';
    font-weight: 900;
    color: white;
    font-size: 12px;
}

.save-permissions {
    display: flex;
    justify-content: flex-end;
    padding-top: 20px;
    border-top: 1px solid #e9ecef;
}

.btn-save {
    padding: 12px 30px;
    background: linear-gradient(135deg, #10b981 0%, #059669 100%);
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

.btn-save:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(16, 185, 129, 0.4);
}

/* Modal styles (reuse from users.php) */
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
    font-family: inherit;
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
}

.btn-cancel {
    background: white;
    border: 1px solid #e9ecef;
    color: #495057;
}

.btn-submit {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border: none;
    color: white;
}
</style>

<script>
function showAddRoleModal() {
    document.getElementById('addRoleModal').classList.add('show');
}

function closeModal() {
    document.getElementById('addRoleModal').classList.remove('show');
}

function editRole(id) {
    alert('Chỉnh sửa vai trò #' + id);
}

function deleteRole(id) {
    if (confirm('Bạn có chắc muốn xóa vai trò này?')) {
        alert('Đã xóa vai trò #' + id);
    }
}

function managePermissions(id, name) {
    alert('Quản lý quyền cho vai trò: ' + name);
}
</script>

<?php include '../includes/footer.php'; ?>

