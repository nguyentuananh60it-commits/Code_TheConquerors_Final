<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title><?php echo isset($pageTitle) ? $pageTitle : 'Smart Bank-GL Reconcile AI'; ?></title>

    <!-- CSS -->
    <link rel="stylesheet" href="../assets/css/style.css">
    <link rel="stylesheet" href="../assets/css/dashboard.css">
    <link rel="stylesheet" href="../assets/css/components.css">

    <!-- Font Awesome -->
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css">

    <!-- Chart.js -->
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

    <style>
        /* Alert Messages */
        .alert-message {
            padding: 15px 20px;
            margin: 20px 30px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            gap: 12px;
            animation: slideDown 0.3s ease;
        }

        @keyframes slideDown {
            from {
                opacity: 0;
                transform: translateY(-20px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        .alert-error {
            background: linear-gradient(135deg, rgba(239, 68, 68, 0.15) 0%, rgba(220, 38, 38, 0.1) 100%);
            color: #b91c1c;
            border-left: 4px solid rgba(239, 68, 68, 0.5);
            backdrop-filter: blur(10px);
            border: 1px solid rgba(239, 68, 68, 0.3);
            box-shadow: 
                0 2px 4px rgba(0, 0, 0, 0.05),
                0 4px 12px rgba(239, 68, 68, 0.15);
        }

        .alert-success {
            background: linear-gradient(135deg, rgba(16, 185, 129, 0.15) 0%, rgba(5, 150, 105, 0.1) 100%);
            color: #047857;
            border-left: 4px solid rgba(16, 185, 129, 0.5);
            backdrop-filter: blur(10px);
            border: 1px solid rgba(16, 185, 129, 0.3);
            box-shadow: 
                0 2px 4px rgba(0, 0, 0, 0.05),
                0 4px 12px rgba(16, 185, 129, 0.15);
        }

        .alert-message i {
            font-size: 20px;
        }

        .alert-close {
            margin-left: auto;
            cursor: pointer;
            opacity: 0.7;
            transition: opacity 0.3s;
        }

        .alert-close:hover {
            opacity: 1;
        }
    </style>

    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            background: linear-gradient(135deg, #0f172a 0%, #1e293b 30%, #1e1b4b 60%, #312e81 100%);
            background-attachment: fixed;
            color: #e0e7ff;
            min-height: 100vh;
            position: relative;
        }

        body::before {
            content: '';
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: 
                radial-gradient(circle at 20% 30%, rgba(14, 165, 233, 0.15) 0%, transparent 50%),
                radial-gradient(circle at 80% 70%, rgba(59, 130, 246, 0.12) 0%, transparent 50%),
                radial-gradient(circle at 50% 50%, rgba(99, 102, 241, 0.08) 0%, transparent 70%);
            pointer-events: none;
            z-index: 0;
        }
        
        .main-container {
            display: flex;
            min-height: 100vh;
            position: relative;
            z-index: 1;
        }
        
        .content-wrapper {
            flex: 1;
            margin-left: 260px;
            transition: margin-left 0.3s ease;
            background: transparent;
        }
        
        .top-navbar {
            background: rgba(15, 23, 42, 0.85);
            backdrop-filter: blur(20px);
            padding: 15px 30px;
            box-shadow: 
                0 4px 20px rgba(0, 0, 0, 0.3),
                0 0 0 1px rgba(59, 130, 246, 0.2),
                inset 0 1px 0 rgba(255, 255, 255, 0.05);
            display: flex;
            justify-content: space-between;
            align-items: center;
            position: sticky;
            top: 0;
            z-index: 100;
            border-bottom: 1px solid rgba(59, 130, 246, 0.3);
        }

        .top-navbar::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 2px;
            background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.6), transparent);
        }
        
        .top-navbar h1 {
            font-size: 24px;
            color: #60a5fa;
            font-weight: 700;
            letter-spacing: -0.5px;
            text-shadow: 0 0 20px rgba(96, 165, 250, 0.5);
        }
        
        .user-menu {
            display: flex;
            align-items: center;
            gap: 20px;
        }
        
        .user-info {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 8px 15px;
            background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
            border-radius: 25px;
            cursor: pointer;
            transition: all 0.3s ease;
            border: 1px solid rgba(59, 130, 246, 0.3);
            backdrop-filter: blur(10px);
        }
        
        .user-info:hover {
            background: linear-gradient(135deg, rgba(59, 130, 246, 0.25) 0%, rgba(99, 102, 241, 0.15) 100%);
            transform: translateY(-2px);
            box-shadow: 
                0 4px 15px rgba(59, 130, 246, 0.3),
                0 0 20px rgba(59, 130, 246, 0.2);
            border-color: rgba(59, 130, 246, 0.5);
        }
        
        .user-avatar {
            width: 35px;
            height: 35px;
            border-radius: 50%;
            background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
            box-shadow: 
                0 0 20px rgba(59, 130, 246, 0.5),
                0 2px 10px rgba(0, 0, 0, 0.3);
        }
        
        .user-name {
            font-weight: 600;
            color: #e0e7ff;
        }
        
        .logout-btn {
            padding: 8px 20px;
            background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
            color: white;
            border: none;
            border-radius: 20px;
            cursor: pointer;
            font-weight: 500;
            transition: all 0.3s ease;
            text-decoration: none;
            display: inline-block;
            box-shadow: 
                0 0 20px rgba(59, 130, 246, 0.4),
                0 2px 10px rgba(0, 0, 0, 0.3);
        }
        
        .logout-btn:hover {
            transform: translateY(-2px);
            box-shadow: 
                0 0 30px rgba(59, 130, 246, 0.6),
                0 4px 20px rgba(0, 0, 0, 0.4);
            background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
        }
        
        .page-content {
            padding: 30px;
            background: transparent;
        }
        
        /* Responsive */
        @media (max-width: 768px) {
            .content-wrapper {
                margin-left: 0;
            }
            
            .top-navbar h1 {
                font-size: 18px;
            }
            
            .user-name {
                display: none;
            }
        }
    </style>

    <script>
        // Auto close alerts after 5 seconds
        document.addEventListener('DOMContentLoaded', function() {
            const alerts = document.querySelectorAll('.alert-message');
            alerts.forEach(alert => {
                setTimeout(() => {
                    alert.style.animation = 'slideUp 0.3s ease';
                    setTimeout(() => alert.remove(), 300);
                }, 5000);
            });
        });

        function closeAlert(element) {
            element.parentElement.style.animation = 'slideUp 0.3s ease';
            setTimeout(() => element.parentElement.remove(), 300);
        }

        // Click sound on UI actions
        document.addEventListener('DOMContentLoaded', function() {
            let audioCtx = null;

            function playClickSound() {
                try {
                    if (!audioCtx) {
                        audioCtx = new (window.AudioContext || window.webkitAudioContext)();
                    }

                    const now = audioCtx.currentTime;
                    const osc = audioCtx.createOscillator();
                    const gain = audioCtx.createGain();

                    osc.type = 'square';
                    osc.frequency.setValueAtTime(280, now);
                    osc.frequency.exponentialRampToValueAtTime(160, now + 0.08);

                    gain.gain.setValueAtTime(0.12, now);
                    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.09);

                    osc.connect(gain);
                    gain.connect(audioCtx.destination);

                    osc.start(now);
                    osc.stop(now + 0.1);
                } catch (e) {
                    // Nếu trình duyệt không hỗ trợ AudioContext thì bỏ qua
                }
            }

            document.addEventListener('click', function (e) {
                const target = e.target.closest('button, .btn, .logout-btn, .menu a, .sidebar-link, input[type=\"submit\"], input[type=\"button\"]');
                if (!target) return;

                // Bỏ qua nếu phần tử bị disabled
                if (target.disabled || target.getAttribute('aria-disabled') === 'true') return;

                playClickSound();
            });
        });
    </script>
</head>
<body>
    <div class="main-container">
        <?php
        // Hiển thị thông báo lỗi nếu có
        $errorMessage = showErrorMessage();
        if ($errorMessage):
        ?>
        <div class="alert-message alert-error" style="position: fixed; top: 20px; right: 20px; z-index: 9999; max-width: 400px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);">
            <i class="fas fa-exclamation-circle"></i>
            <span><?php echo htmlspecialchars($errorMessage); ?></span>
            <i class="fas fa-times alert-close" onclick="closeAlert(this)"></i>
        </div>
        <?php endif; ?>

        <?php
        // Hiển thị thông báo thành công nếu có
        $successMessage = showSuccessMessage();
        if ($successMessage):
        ?>
        <div class="alert-message alert-success" style="position: fixed; top: 20px; right: 20px; z-index: 9999; max-width: 400px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);">
            <i class="fas fa-check-circle"></i>
            <span><?php echo htmlspecialchars($successMessage); ?></span>
            <i class="fas fa-times alert-close" onclick="closeAlert(this)"></i>
        </div>
        <?php endif; ?>
