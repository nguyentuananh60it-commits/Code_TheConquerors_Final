<?php
session_start();

// Nếu đã đăng nhập, tự động chuyển đến giao diện chính (dashboard)
if (isset($_SESSION['logged_in']) && $_SESSION['logged_in'] === true) {
    header('Location: page/dashboard.php');
    exit();
}
?>
<!doctype html>
<html lang="vi">

<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Chào mừng - Smart Bank GL Reconcile AI</title>
    <link rel="stylesheet" href="assets/css/style.css">
</head>

<body>
    <header class="site-header">
        <div class="topbar">
            <div class="container">

            </div>
        </div>
        <div class="nav">
            <div class="container nav-inner">
                <div class="brand">
                    <a href="index.php"><img src="assets/images/logo.jpg" alt="The Conquerors"></a>
                    <div class="brand-text">Smart Bank&ndash;GL Reconcile AI</div>
                </div>
                <nav class="menu">
                    <a href="index.php">Trang chủ</a>
                    <a href="#about">Giới thiệu</a>
                    <a href="#contact">Liên hệ</a>
                    <a href="login.php" class="menu-login">Đăng nhập</a>
                </nav>
            </div>
        </div>
    </header>

    <main>
        <section class="hero">
            <div class="container" style="text-align:center; padding:60px 0;">
                  <video src="Smart_Bank_–_GL_Reconcile_AI.mp4" autoplay muted loop playsinline
                    style="max-width:960px; width:100%; height:auto; display:inline-block; border-radius:18px; box-shadow:0 22px 45px rgba(15,23,42,0.6);">
                    Trình duyệt của bạn không hỗ trợ phát video.
                </video>
            </div>
        </section>

        <section id="about" class="container section">
            <h2>Giới thiệu</h2>
            <p>
                Smart Bank&ndash;GL Reconcile AI là hệ thống đối chiếu tự động giữa sổ kê ngân hàng (Bank Statement)
                và sổ cái kế toán (General Ledger &ndash; GL). Hệ thống giúp làm sạch, chuẩn hóa dữ liệu từ nhiều
                nguồn, sau đó so khớp giao dịch theo ngày, số tiền, mã tờ và mã tham chiếu.
            </p>
            <p>
                Điểm nổi bật là hệ thống ứng dụng trí tuệ nhân tạo (AI) và xử lý ngôn ngữ tự nhiên (NLP) để nhận diện
                các mã, mô tả giao dịch dù có cách viết khác nhau. Kết quả được phân loại thành ba nhóm:
                matched, review và unmatched, giúp kế toán dễ dàng kiểm tra và xác nhận.
            </p>
        </section>

        <section id="contact" class="container section">
            <h2>Liên hệ</h2>
            <p>Địa chỉ: Số 1 Đại Cồ Việt, Phường Bách Khoa, Quận Hai Bà Trưng, Thành phố Hà Nội</p>
            <p>Email: theconqueror@gmail.com &ndash; Điện thoại: 0886 293 288</p>
        </section>

        <section id="features" class="container section">
            <h2>Tính năng nổi bật</h2>
            <div class="features-list" style="display:flex;flex-wrap:wrap;gap:30px;justify-content:center;">
                <div class="feature-box"
                    style="flex:1 1 220px;min-width:220px;max-width:300px;background:#f8f9fa;padding:20px;border-radius:10px;text-align:center;">
                    <i class="fas fa-robot" style="font-size:2rem;color:#0d6efd;"></i>
                    <h4>AI &amp; NLP thông minh</h4>
                    <p>Tự động nhận diện và so khớp giao dịch ngay cả khi mô tả, mã khác nhau.</p>
                </div>
                <div class="feature-box"
                    style="flex:1 1 220px;min-width:220px;max-width:300px;background:#f8f9fa;padding:20px;border-radius:10px;text-align:center;">
                    <i class="fas fa-sync-alt" style="font-size:2rem;color:#6610f2;"></i>
                    <h4>Đối chiếu tự động</h4>
                    <p>Làm sạch, chuẩn hóa và đối chiếu dữ liệu ngân hàng &amp; kế toán chỉ với vài thao tác.</p>
                </div>
                <div class="feature-box"
                    style="flex:1 1 220px;min-width:220px;max-width:300px;background:#f8f9fa;padding:20px;border-radius:10px;text-align:center;">
                    <i class="fas fa-chart-line" style="font-size:2rem;color:#fd7e14;"></i>
                    <h4>Báo cáo trực quan</h4>
                    <p>Kết quả phân loại rõ ràng, hỗ trợ xuất file và xem chi tiết từng giao dịch.</p>
                </div>
            </div>
        </section>

    </main>

    <script>
        // Âm thanh click cho các nút trên trang chào mừng
        document.addEventListener('DOMContentLoaded', function () {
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
                    // Trình duyệt không hỗ trợ AudioContext thì bỏ qua
                }
            }

            document.addEventListener('click', function (e) {
                const target = e.target.closest('button, .btn, .menu-login, a[href], input[type="submit"], input[type="button"]');
                if (!target) return;
                if (target.disabled || target.getAttribute('aria-disabled') === 'true') return;
                playClickSound();
            });
        });
    </script>

    <footer class="site-footer">
        <div class="container footer-contact">
            <div class="contact-info">

            </div>

            <div style="clear:both"></div>
            <div class="copyright">
                <p>&copy; <?php echo date('Y'); ?> The Conquerors</p>
            </div>
        </div>
    </footer>
</body>

</html>
