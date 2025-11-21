<style>
    .sidebar {
        width: 260px;
        background: linear-gradient(180deg, rgba(15, 23, 42, 0.95) 0%, rgba(30, 41, 59, 0.98) 50%, rgba(30, 27, 75, 0.95) 100%);
        backdrop-filter: blur(20px);
        color: #e0e7ff;
        position: fixed;
        height: 100vh;
        left: 0;
        top: 0;
        overflow-y: auto;
        box-shadow: 
            4px 0 30px rgba(0, 0, 0, 0.5),
            0 0 0 1px rgba(59, 130, 246, 0.2);
        z-index: 1000;
        border-right: 1px solid rgba(59, 130, 246, 0.3);
    }

    .sidebar-header {
        padding: 25px 20px;
        background: rgba(59, 130, 246, 0.1);
        border-bottom: 1px solid rgba(59, 130, 246, 0.3);
        backdrop-filter: blur(10px);
        position: relative;
    }

    .sidebar-header::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 2px;
        background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.6), transparent);
    }

    .sidebar-logo {
        display: flex;
        align-items: center;
        gap: 16px;
        text-decoration: none;
        color: white;
    }

    .sidebar-logo img {
        width: 65px;
        height: 65px;
        border-radius: 12px;
        box-shadow: 
            0 0 25px rgba(59, 130, 246, 0.5),
            0 4px 15px rgba(0, 0, 0, 0.3),
            inset 0 1px 0 rgba(255, 255, 255, 0.2);
        border: 2px solid rgba(59, 130, 246, 0.3);
        transition: all 0.3s ease;
    }

    .sidebar-logo:hover img {
        transform: scale(1.05);
        box-shadow: 
            0 0 35px rgba(59, 130, 246, 0.7),
            0 6px 20px rgba(0, 0, 0, 0.4),
            inset 0 1px 0 rgba(255, 255, 255, 0.3);
        border-color: rgba(59, 130, 246, 0.5);
    }

    .sidebar-logo-text h2 {
        font-size: 22px;
        font-weight: 700;
        margin-bottom: 3px;
        color: #60a5fa;
        text-shadow: 0 0 20px rgba(96, 165, 250, 0.6);
        letter-spacing: -0.3px;
    }

    .sidebar-logo-text p {
        font-size: 13px;
        color: rgba(147, 197, 253, 0.9);
        font-weight: 500;
    }

    .sidebar-menu {
        padding: 20px 0;
    }

    .menu-section {
        margin-bottom: 25px;
    }

    .menu-section-title {
        padding: 0 20px;
        font-size: 11px;
        text-transform: uppercase;
        letter-spacing: 1.2px;
        color: rgba(147, 197, 253, 0.7);
        margin-bottom: 10px;
        font-weight: 600;
    }

    .menu-item {
        display: flex;
        align-items: center;
        gap: 14px;
        padding: 14px 20px;
        color: rgba(224, 231, 255, 0.9);
        text-decoration: none;
        transition: all 0.3s ease;
        border-left: 3px solid transparent;
        border-radius: 0 12px 12px 0;
        margin: 4px 0;
        font-weight: 500;
        position: relative;
    }

    .menu-item::before {
        content: '';
        position: absolute;
        left: 0;
        top: 0;
        bottom: 0;
        width: 3px;
        background: linear-gradient(180deg, #60a5fa 0%, #3b82f6 100%);
        opacity: 0;
        transition: opacity 0.3s ease;
        border-radius: 0 3px 3px 0;
        box-shadow: 0 0 10px rgba(96, 165, 250, 0.6);
    }

    .menu-item:hover {
        background: rgba(59, 130, 246, 0.15);
        color: #e0e7ff;
        border-left-color: #60a5fa;
        transform: translateX(4px);
        box-shadow: 
            0 2px 8px rgba(0, 0, 0, 0.2),
            0 0 15px rgba(59, 130, 246, 0.2);
    }

    .menu-item:hover::before {
        opacity: 1;
    }

    .menu-item.active {
        background: rgba(59, 130, 246, 0.25);
        color: #ffffff;
        border-left-color: #3b82f6;
        font-weight: 600;
        box-shadow: 
            0 2px 10px rgba(0, 0, 0, 0.3),
            0 0 20px rgba(59, 130, 246, 0.3),
            inset 0 1px 0 rgba(255, 255, 255, 0.1);
    }

    .menu-item.active::before {
        opacity: 1;
    }

    .menu-item i {
        width: 24px;
        text-align: center;
        font-size: 20px;
        color: rgba(147, 197, 253, 0.8);
        transition: all 0.3s ease;
        flex-shrink: 0;
    }

    .menu-item:hover i {
        color: #60a5fa;
        transform: scale(1.1);
        text-shadow: 0 0 10px rgba(96, 165, 250, 0.6);
    }

    .menu-item.active i {
        color: #60a5fa;
        text-shadow: 0 0 15px rgba(96, 165, 250, 0.8);
    }

    .menu-item span {
        font-size: 16px;
        font-weight: 500;
        letter-spacing: -0.2px;
    }

    .menu-item-child {
        padding-left: 36px;
        font-size: 13px;
    }

    .menu-item-toggle {
        cursor: pointer;
    }

    .menu-badge {
        margin-left: auto;
        background: #e74c3c;
        color: white;
        padding: 2px 8px;
        border-radius: 10px;
        font-size: 11px;
        font-weight: 600;
    }

    .submenu {
        display: none;
    }

    .submenu.open {
        display: block;
    }

    /* Scrollbar */
    .sidebar::-webkit-scrollbar {
        width: 6px;
    }

    .sidebar::-webkit-scrollbar-track {
        background: rgba(30, 41, 59, 0.5);
        border-radius: 10px;
    }

    .sidebar::-webkit-scrollbar-thumb {
        background: linear-gradient(180deg, rgba(59, 130, 246, 0.6) 0%, rgba(99, 102, 241, 0.6) 100%);
        border-radius: 10px;
        box-shadow: 0 0 10px rgba(59, 130, 246, 0.4);
    }

    .sidebar::-webkit-scrollbar-thumb:hover {
        background: linear-gradient(180deg, rgba(59, 130, 246, 0.8) 0%, rgba(99, 102, 241, 0.8) 100%);
        box-shadow: 0 0 15px rgba(59, 130, 246, 0.6);
    }
</style>

<?php
// Lấy thông tin user từ auth.php
$userRole = getUserRole();
$username = getUsername();
$roleDisplay = getRoleDisplayName();
$roleBadgeColor = getRoleBadgeColor();
$roleIcon = getRoleIcon();
?>

<aside class="sidebar">
    <div class="sidebar-header">
        <a href="dashboard.php" class="sidebar-logo">
            <img src="../assets/images/logo.jpg" alt="Logo">
            <div class="sidebar-logo-text">
                <h2>The Conquerors</h2>
                <p>Smart Reconcile AI</p>
            </div>
        </a>
    </div>

    <!-- User Info -->
    <div style="padding: 16px 20px; background: rgba(59, 130, 246, 0.15); border-bottom: 1px solid rgba(59, 130, 246, 0.3); backdrop-filter: blur(10px); box-shadow: 0 2px 8px rgba(0, 0, 0, 0.2), 0 0 20px rgba(59, 130, 246, 0.1);">
        <div style="display: flex; align-items: center; gap: 12px;">
            <div style="width: 45px; height: 45px; border-radius: 12px; background: linear-gradient(135deg, rgba(59, 130, 246, 0.3) 0%, rgba(99, 102, 241, 0.2) 100%); display: flex; align-items: center; justify-content: center; box-shadow: 0 0 20px rgba(59, 130, 246, 0.4), 0 2px 8px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2); border: 1px solid rgba(59, 130, 246, 0.3);">
                <i class="fas <?php echo $roleIcon; ?>" style="font-size: 20px; color: #60a5fa; text-shadow: 0 0 10px rgba(96, 165, 250, 0.6);"></i>
            </div>
            <div style="flex: 1;">
                <div style="font-weight: 700; font-size: 15px; color: #ffffff; margin-bottom: 4px; text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);"><?php echo htmlspecialchars($username); ?></div>
                <div style="font-size: 12px;">
                    <span style="background: <?php echo $roleBadgeColor; ?>; padding: 3px 10px; border-radius: 12px; color: white; font-weight: 600; box-shadow: 0 0 15px rgba(0, 0, 0, 0.3), 0 2px 8px rgba(0, 0, 0, 0.2); display: inline-block;">
                        <?php echo $roleDisplay; ?>
                    </span>
                </div>
            </div>
        </div>
    </div>

    <nav class="sidebar-menu">
        <!-- Tổng quan -->
        <div class="menu-section">
            <div class="menu-section-title">Tổng quan</div>
            <a href="dashboard.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'dashboard.php' ? 'active' : ''; ?>">
                <i class="fas fa-chart-line"></i>
                <span>Dashboard</span>
            </a>
        </div>

        <!-- Đối soát + Xử lý - Admin, User, Manager -->
        <?php if (hasPermission(['admin', 'user', 'manager'])): ?>
        <div class="menu-section">
            <div class="menu-section-title">Đối soát</div>

            <?php if (hasPermission(['admin', 'user'])): ?>
            <a href="upload.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'upload.php' ? 'active' : ''; ?>">
                <i class="fas fa-cloud-upload-alt"></i>
                <span>Upload File</span>
            </a>
            <?php endif; ?>

            <a href="report.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'report.php' ? 'active' : ''; ?>">
                <i class="fas fa-file-alt"></i>
                <span>Báo cáo</span>
            </a>

            <a href="filter.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'filter.php' ? 'active' : ''; ?>">
                <i class="fas fa-filter"></i>
                <span>Bộ lọc</span>
            </a>

            <a href="history.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'history.php' ? 'active' : ''; ?>">
                <i class="fas fa-history"></i>
                <span>Lịch sử</span>
            </a>

            <?php
            $processPages = ['score.php', 'silver_layer.php', 'gold_layer.php'];
            $isProcessActive = in_array(basename($_SERVER['PHP_SELF']), $processPages);
            ?>
            <a href="#"
                class="menu-item menu-item-toggle <?php echo $isProcessActive ? 'active' : ''; ?>"
                data-submenu-toggle="process-submenu">
                <i class="fas fa-cogs"></i>
                <span>Xử lý</span>
                <i class="fas fa-chevron-down" style="margin-left:auto;font-size:12px;"></i>
            </a>
            <div id="process-submenu" class="submenu <?php echo $isProcessActive ? 'open' : ''; ?>">
                <a href="score.php"
                    class="menu-item menu-item-child <?php echo basename($_SERVER['PHP_SELF']) == 'score.php' ? 'active' : ''; ?>">
                    <i class="fas fa-star-half-alt"></i>
                    <span>Chấm điểm</span>
                </a>
                <a href="silver_layer.php"
                    class="menu-item menu-item-child <?php echo basename($_SERVER['PHP_SELF']) == 'silver_layer.php' ? 'active' : ''; ?>">
                    <i class="fas fa-layer-group"></i>
                    <span>Silver Layer</span>
                </a>
                <a href="gold_layer.php"
                    class="menu-item menu-item-child <?php echo basename($_SERVER['PHP_SELF']) == 'gold_layer.php' ? 'active' : ''; ?>">
                    <i class="fas fa-crown"></i>
                    <span>Gold Layer</span>
                </a>
            </div>
        </div>
        <?php endif; ?>

        <!-- AI & Hỗ trợ -->
        <div class="menu-section">
            <div class="menu-section-title">AI & Hỗ trợ</div>
            <a href="ai_chat.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'ai_chat.php' ? 'active' : ''; ?>">
                <i class="fas fa-robot"></i>
                <span>AI Chat</span>
                <span class="menu-badge">New</span>
            </a>
        </div>

        <!-- Quản lý - chỉ Admin -->
        <?php if (isAdmin()): ?>
        <div class="menu-section">
            <div class="menu-section-title">Quản lý</div>
            <a href="users.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'users.php' ? 'active' : ''; ?>">
                <i class="fas fa-users"></i>
                <span>Người dùng</span>
            </a>
            <a href="permission.php"
                class="menu-item <?php echo basename($_SERVER['PHP_SELF']) == 'permission.php' ? 'active' : ''; ?>">
                <i class="fas fa-shield-alt"></i>
                <span>Phân quyền</span>
            </a>
        </div>
        <?php endif; ?>
    </nav>
</aside>

<script>
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.menu-item-toggle[data-submenu-toggle]').forEach(function(toggle) {
        toggle.addEventListener('click', function(e) {
            e.preventDefault();
            var id = this.getAttribute('data-submenu-toggle');
            var submenu = document.getElementById(id);
            if (submenu) {
                submenu.classList.toggle('open');
            }
        });
    });
});
</script>
