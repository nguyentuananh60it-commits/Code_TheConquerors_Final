<?php
require_once '../includes/auth.php';
require_once '../db.php';

checkPagePermission();

$username = getUsername();
$message = '';
$messageType = '';
$uploadProgress = 0;
$currentStep = '';

// === XỬ LÝ UPLOAD ===
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_FILES['bank_file']) && isset($_FILES['gl_file'])) {
    $uploadDir = __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/Code_Fes_2025/data/';
    // Kiểm tra và thiết lập thư mục upload
    if (!is_dir($uploadDir)) {
        $uploadDir = __DIR__ . '/../data/';
    }
    if (!file_exists($uploadDir)) {
        mkdir($uploadDir, 0777, true);
    }

    $bankFile = $_FILES['bank_file'];
    $glFile = $_FILES['gl_file'];
    $fxFile = isset($_FILES['fx_file']) ? $_FILES['fx_file'] : null;
    $answerKeyFile = isset($_FILES['answer_key_file']) ? $_FILES['answer_key_file'] : null;

    // Kiểm tra lỗi upload
    if ($bankFile['error'] !== UPLOAD_ERR_OK || $glFile['error'] !== UPLOAD_ERR_OK) {
        $message = 'Lỗi khi upload file. Vui lòng thử lại.';
        $messageType = 'danger';
    } else {
        // === TÊN FILE CHUẨN ===
        $expectedBank = 'bank_stmt.csv';
        $expectedGL = 'gl_entries.csv';
        // FX file: giữ nguyên tên file gốc, không yêu cầu tên cụ thể

        $bankName = strtolower($bankFile['name']);
        $glName = strtolower($glFile['name']);

        // === KIỂM TRA TÊN FILE ===
        if ($bankName !== $expectedBank || $glName !== $expectedGL) {
            $message = 'Tên file không đúng!<br>';
            $message .= '• Bank: <code>bank_stmt.csv</code><br>';
            $message .= '• GL: <code>gl_entries.csv</code>';
            $messageType = 'danger';
        } else {
            // Kiểm tra đuôi CSV
            $bankExt = strtolower(pathinfo($bankFile['name'], PATHINFO_EXTENSION));
            $glExt = strtolower(pathinfo($glFile['name'], PATHINFO_EXTENSION));
            $fxExt = $fxFile && $fxFile['error'] === UPLOAD_ERR_OK ? strtolower(pathinfo($fxFile['name'], PATHINFO_EXTENSION)) : 'csv';

            if ($bankExt !== 'csv' || $glExt !== 'csv' || ($fxFile && $fxFile['error'] === UPLOAD_ERR_OK && $fxExt !== 'csv')) {
                $message = 'Chỉ chấp nhận file định dạng CSV!';
                $messageType = 'warning';
            } else {
                // Kiểm tra kích thước
                $maxSize = 50 * 1024 * 1024;
                $sizeValid = $bankFile['size'] <= $maxSize && $glFile['size'] <= $maxSize;
                if ($fxFile && $fxFile['error'] === UPLOAD_ERR_OK) {
                    $sizeValid = $sizeValid && $fxFile['size'] <= $maxSize;
                }

                if (!$sizeValid) {
                    $message = 'File quá lớn! Tối đa 50MB.';
                    $messageType = 'warning';
                } else {
                    // === LƯU FILE VỚI TÊN CHUẨN ===
                    $bankPath = $uploadDir . 'bank_stmt.csv';
                    $glPath = $uploadDir . 'gl_entries.csv';
                    // FX file: giữ nguyên tên file gốc
                    $fxOriginalName = $fxFile && $fxFile['error'] === UPLOAD_ERR_OK ? $fxFile['name'] : null;
                    $fxPath = $fxOriginalName ? $uploadDir . $fxOriginalName : null;

                    @unlink($bankPath);
                    @unlink($glPath);
                    if ($fxPath) {
                        @unlink($fxPath);
                    }

                    $uploadSuccess = move_uploaded_file($bankFile['tmp_name'], $bankPath) &&
                        move_uploaded_file($glFile['tmp_name'], $glPath);

                    $fxUploaded = false;
                    if ($fxFile && $fxFile['error'] === UPLOAD_ERR_OK && $fxPath) {
                        $fxUploaded = move_uploaded_file($fxFile['tmp_name'], $fxPath);
                    }
                    $answerKeyUploaded = false;

                    if ($uploadSuccess) {
                        // Copy sang python_demo
                        $pythonDemoData = __DIR__ . '/../python_demo/data/';
                        if (is_dir($pythonDemoData)) {
                            @copy($bankPath, $pythonDemoData . 'bank_stmt.csv');
                            @copy($glPath, $pythonDemoData . 'gl_entries.csv');
                            if ($fxUploaded && $fxPath) {
                                @copy($fxPath, $pythonDemoData . $fxOriginalName);
                            }
                        }

                        // X��- lA� Answer Key (tA1y ch��?n)
                        if ($answerKeyFile && $answerKeyFile['error'] === UPLOAD_ERR_OK) {
                            $answerKeyExt = strtolower(pathinfo($answerKeyFile['name'], PATHINFO_EXTENSION));
                            if ($answerKeyExt === 'csv') {
                                $answerKeyPath = $uploadDir . 'answer_key_sample.csv';
                                if (file_exists($answerKeyPath)) {
                                    @unlink($answerKeyPath);
                                }
                                $answerKeyUploaded = move_uploaded_file($answerKeyFile['tmp_name'], $answerKeyPath);
                                if ($answerKeyUploaded && isset($pythonDemoData) && is_dir($pythonDemoData)) {
                                    @copy($answerKeyPath, $pythonDemoData . 'answer_key_sample.csv');
                                }
                            }
                        }

                        // Lưu DB
                        $userId = $_SESSION['user_id'] ?? 0;
                        $fxFileName = $fxUploaded ? $fxFile['name'] : null;
                        $sql = "INSERT INTO reconcile_history (user_id, bank_file, gl_file, fx_file, status, created_at)
                                VALUES (?, ?, ?, ?, 'uploaded', NOW())";
                        $stmt = $conn->prepare($sql);
                        if ($stmt) {
                            $stmt->bind_param('isss', $userId, $bankFile['name'], $glFile['name'], $fxFileName);
                            $stmt->execute();
                            $stmt->close();
                        }

                        $message = 'Upload thành công!<br>';
                        $message .= 'Bank: ' . htmlspecialchars($bankFile['name']) . '<br>';
                        $message .= 'GL: ' . htmlspecialchars($glFile['name']) . '<br>';
                        if ($fxUploaded) $message .= 'FX: ' . htmlspecialchars($fxFile['name']) . '<br>';
                        if ($answerKeyUploaded && $answerKeyFile && !empty($answerKeyFile['name'])) {
                            $message .= 'Answer Key: ' . htmlspecialchars($answerKeyFile['name']) . '<br>';
                        }
                        $messageType = 'success';
                    } else {
                        $message = 'Lỗi lưu file. Kiểm tra quyền ghi.';
                        $messageType = 'danger';
                    }
                }
            }
        }
    }
}

// === LẤY FILE ĐÃ UPLOAD ===
$uploadedFiles = [];
$dataDir = __DIR__ . '/../python_demo/data/';
if (!is_dir($dataDir)) $dataDir = __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/Code_Fes_2025/data/';
if (!is_dir($dataDir)) $dataDir = __DIR__ . '/../data/';

if (is_dir($dataDir)) {
    $files = glob($dataDir . '*.csv');
    $fileData = [];
    foreach ($files as $filePath) {
        $fileData[] = [
            'name' => basename($filePath),
            'size' => filesize($filePath),
            'time' => filemtime($filePath)
        ];
    }
    usort($fileData, fn($a, $b) => $b['time'] - $a['time']);
    $uploadedFiles = array_slice($fileData, 0, 10);
    foreach ($uploadedFiles as &$file) {
        $file['date'] = date('d/m/Y H:i:s', $file['time']);
        unset($file['time']);
    }
}

$pageTitle = 'Upload File - Đối soát';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>Upload File</h1>
        <div class="user-menu">
            <div class="user-info">
                <div class="user-avatar"><?php echo strtoupper(substr($username, 0, 1)); ?></div>
                <span class="user-name"><?php echo htmlspecialchars($username); ?></span>
            </div>
            <a href="../logout.php" class="logout-btn">Đăng xuất</a>
        </div>
    </div>

    <div class="page-content">
        <?php if ($message): ?>
            <div class="alert alert-<?php echo $messageType; ?>">
                <?php echo $message; ?>
            </div>
        <?php endif; ?>

        <div class="upload-container">
            <div class="upload-header">
                <h2>Upload File Đối Soát</h2>
                <p>Tải lên file đúng tên để hệ thống xử lý chính xác</p>
            </div>

            <form method="POST" enctype="multipart/form-data" class="upload-form">
                <div class="upload-grid">
                    <!-- Bank -->
                    <div class="upload-box">
                        <div class="upload-icon"><i class="fas fa-university"></i></div>
                        <h3>Bank Statement *</h3>
                        <p class="upload-desc">File CSV giao dịch ngân hàng</p>
                        <p style="color:rgba(147, 197, 253, 0.8); font-weight:bold; font-size:12px;">
                            Tên file: <code>bank_stmt.csv</code>
                        </p>
                          <div class="file-input-wrapper" style="margin-top:8px;">
                            <input type="file" name="bank_file" id="bank_file" accept=".csv" required>
                            <label for="bank_file" class="file-label">
                                <i class="fas fa-cloud-upload-alt"></i> Chọn file
                            </label>
                            <div class="file-name" id="bank_file_name">Chưa chọn file</div>
                            <div class="file-error">Tên file không đúng định dạng</div>
                        </div>
                    </div>

                    <!-- GL -->
                    <div class="upload-box">
                        <div class="upload-icon"><i class="fas fa-book"></i></div>
                        <h3>GL Transactions *</h3>
                        <p class="upload-desc">File CSV sổ cái kế toán</p>
                        <p style="color:rgba(147, 197, 253, 0.8); font-weight:bold; font-size:12px;">
                            Tên file: <code>gl_entries.csv</code>
                        </p>
                        <div class="file-input-wrapper">
                            <input type="file" name="gl_file" id="gl_file" accept=".csv" required>
                            <label for="gl_file" class="file-label">
                                <i class="fas fa-cloud-upload-alt"></i> Chọn file
                            </label>
                            <div class="file-name" id="gl_file_name">Chưa chọn file</div>
                            <div class="file-error">Tên file không đúng định dạng</div>
                        </div>
                    </div>

                    <!-- FX -->
                    <div class="upload-box" style="border:2px dashed #f39c12;">
                        <div class="upload-icon" style="background:linear-gradient(135deg,#f39c12,#e67e22);">
                            <i class="fas fa-exchange-alt"></i>
                        </div>
                        <h3>FX Rates <span style="color:#fbbf24;">(Tùy chọn)</span></h3>
                        <p class="upload-desc">File CSV tỷ giá ngoại tệ</p>
                        <p style="color:rgba(251, 191, 36, 0.9); font-weight:bold; font-size:12px;">
                            Tên file: Bất kỳ (giữ nguyên tên gốc)
                        </p>
                        <div class="file-input-wrapper">
                            <input type="file" name="fx_file" id="fx_file" accept=".csv">
                            <label for="fx_file" class="file-label">
                                <i class="fas fa-cloud-upload-alt"></i> Chọn file
                            </label>
                            <div class="file-name" id="fx_file_name">Chưa chọn file</div>
                            <div class="file-error">Tên file không đúng định dạng</div>
                        </div>
                    </div>
                </div>

                <!-- Answer Key (tùy chọn) -->
                    <div class="upload-grid" style="display:none;">
                      <div class="upload-box" style="border:1px dashed #16a34a; max-width:420px; margin:0; padding:8px; font-size:11px; transform:scale(0.2); transform-origin:bottom right;">
                          <div class="upload-icon" style="background:linear-gradient(135deg,#22c55e,#16a34a); width:70px; height:70px;">
                            <i class="fas fa-key"></i>
                        </div>
                        <h3>Answer Key <span style="color:#16a34a;">(tA1y ch��?n)</span></h3>
                        <p class="upload-desc">File CSV answer_key_sample �`��� tA�nh KPI</p>
                        <p style="color:#16a34a; font-weight:bold; font-size:12px;">
                            L��u vA�o h��� th��`ng thA�nh: <code>answer_key_sample.csv</code>
                        </p>
                        <div class="file-input-wrapper">
                            <input type="file" name="answer_key_file" id="answer_key_file" accept=".csv"
                                   onchange="(function(el){var f=el.files[0];var label=document.getElementById('answer_key_file_name');if(label){label.textContent=f?f.name:'Ch��a ch��?n file';}})(this)">
                            <label for="answer_key_file" class="file-label">
                                <i class="fas fa-cloud-upload-alt"></i> Ch��?n file
                            </label>
                            <div class="file-name" id="answer_key_file_name">Ch��a ch��?n file</div>
                            <div class="file-error">File ph���i cA3 �`uA'i .csv</div>
                        </div>
                    </div>
                </div>

                <div class="upload-actions">
                    <button type="submit" class="btn-upload">Upload Files</button>
                    <button type="button" class="btn-run-pipeline" onclick="runPipeline()">Chạy Pipeline</button>
                </div>
            </form>

            <!-- Hướng dẫn -->
            <div class="instructions">
                <h3>Hướng dẫn</h3>
                <ol>
                    <li>Chuẩn bị file đúng tên: <code>bank_stmt.csv</code>, <code>gl_entries.csv</code></li>
                    <li>File FX là tùy chọn (giữ nguyên tên file gốc)</li>
                    <li>Upload → Chạy Pipeline → Xem báo cáo</li>
                </ol>
            </div>

            <!-- Pipeline Status -->
            <div class="pipeline-status" id="pipelineStatus" style="display:none;">
                <h3>Đang xử lý...</h3>
                <div class="progress-bar">
                    <div class="progress-fill" id="progressFill"></div>
                </div>
                <div class="status-info">
                    <p class="status-text" id="statusText">Khởi động...</p>
                    <div class="timer-container">
                        <i class="fas fa-clock"></i>
                        <span class="timer-label">Thời gian:</span>
                        <span class="timer-value" id="timerDisplay">00:00:00</span>
                    </div>
                </div>
            </div>

            <!-- Danh sách file -->
            <?php if ($uploadedFiles): ?>
                <div class="uploaded-files">
                    <h3>File đã upload (<?php echo count($uploadedFiles); ?>)</h3>
                    <div class="files-list">
                        <?php foreach ($uploadedFiles as $file): ?>
                            <div class="file-item">
                                <div class="file-icon"><i class="fas fa-file-csv"></i></div>
                                <div class="file-info">
                                    <div class="file-name"><?php echo htmlspecialchars($file['name']); ?></div>
                                    <div class="file-meta">
                                        <span><?php echo number_format($file['size'] / 1024, 2); ?> KB</span>
                                        <span><?php echo $file['date']; ?></span>
                                    </div>
                                </div>
                                <div class="file-actions">
                                    <a href="download.php?file=<?php echo urlencode($file['name']); ?>" class="btn-file-action">
                                        <i class="fas fa-download"></i>
                                    </a>
                                    <button class="btn-file-action"
                                        onclick="viewFile('<?php echo htmlspecialchars($file['name']); ?>')">
                                        <i class="fas fa-eye"></i>
                                    </button>
                                    <button class="btn-file-action danger"
                                        onclick="deleteFile('<?php echo htmlspecialchars($file['name']); ?>')">
                                        <i class="fas fa-trash"></i>
                                    </button>
                                </div>
                            </div>
                        <?php endforeach; ?>
                    </div>
                </div>
            <?php endif; ?>
        </div>
    </div>
</div>

<!-- CSS & JS với Dark Theme -->
<style>
    /* Upload Container - Dark Theme */
    .upload-container {
        max-width: 1200px;
        margin: 0 auto;
        padding: 0 20px;
        width: 100%;
        box-sizing: border-box;
    }

    .upload-header {
        text-align: center;
        margin-bottom: 30px;
        padding: 0 15px;
    }

    .upload-header h2 {
        color: #60a5fa;
        text-shadow: 0 0 20px rgba(96, 165, 250, 0.5);
        margin-bottom: 10px;
    }

    .upload-header p {
        color: rgba(147, 197, 253, 0.8);
    }

    .upload-form {
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
        padding: 30px;
        border-radius: 16px;
        box-shadow: 
            0 4px 6px rgba(0, 0, 0, 0.3),
            0 10px 25px rgba(0, 0, 0, 0.4),
            0 0 0 1px rgba(59, 130, 246, 0.2),
            inset 0 1px 0 rgba(255, 255, 255, 0.05);
        width: 100%;
        box-sizing: border-box;
        backdrop-filter: blur(10px);
        position: relative;
    }

    .upload-form::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 2px;
        background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.6), transparent);
        border-radius: 16px 16px 0 0;
    }

    .upload-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
        gap: 20px;
        width: 100%;
        box-sizing: border-box;
    }

    .upload-box {
        text-align: center;
        padding: 25px;
        border: 2px dashed rgba(59, 130, 246, 0.3);
        border-radius: 16px;
        min-width: 0;
        width: 100%;
        box-sizing: border-box;
        background: rgba(30, 41, 59, 0.5);
        transition: all 0.3s ease;
        position: relative;
    }

    .upload-box:hover {
        border-color: rgba(59, 130, 246, 0.6);
        background: rgba(59, 130, 246, 0.1);
        box-shadow: 0 0 20px rgba(59, 130, 246, 0.2);
        transform: translateY(-2px);
    }

    .upload-box h3 {
        color: #ffffff;
        margin: 15px 0 10px;
        font-size: 18px;
        font-weight: 600;
    }

    .upload-desc {
        color: rgba(147, 197, 253, 0.7);
        font-size: 13px;
        margin-bottom: 10px;
    }

    .upload-box code {
        background: rgba(59, 130, 246, 0.2);
        color: #60a5fa;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
        border: 1px solid rgba(59, 130, 246, 0.3);
        box-shadow: 0 0 10px rgba(59, 130, 246, 0.2);
    }

    .upload-icon {
        width: 80px;
        height: 80px;
        margin: 0 auto 20px;
        background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        color: white;
        font-size: 35px;
        box-shadow: 
            0 0 30px rgba(59, 130, 246, 0.5),
            0 4px 15px rgba(0, 0, 0, 0.3),
            inset 0 1px 0 rgba(255, 255, 255, 0.2);
        position: relative;
    }

    .upload-icon::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        border-radius: 50%;
        background: linear-gradient(135deg, rgba(255, 255, 255, 0.3) 0%, transparent 50%);
        pointer-events: none;
    }

    /* FX Box - Orange accent */
    .upload-box[style*="border:2px dashed #f39c12"] {
        border-color: rgba(245, 158, 11, 0.4) !important;
        background: rgba(30, 41, 59, 0.5);
    }

    .upload-box[style*="border:2px dashed #f39c12"]:hover {
        border-color: rgba(245, 158, 11, 0.6) !important;
        background: rgba(245, 158, 11, 0.1);
        box-shadow: 0 0 20px rgba(245, 158, 11, 0.2);
    }

    .upload-box[style*="border:2px dashed #f39c12"] .upload-icon[style*="background:linear-gradient(135deg,#f39c12"] {
        background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%) !important;
        box-shadow: 
            0 0 30px rgba(245, 158, 11, 0.5),
            0 4px 15px rgba(0, 0, 0, 0.3),
            inset 0 1px 0 rgba(255, 255, 255, 0.2);
    }

    /* File List Styling - Dark Theme */
    .files-list {
        margin-top: 30px;
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
        border-radius: 16px;
        box-shadow: 
            0 4px 6px rgba(0, 0, 0, 0.3),
            0 10px 25px rgba(0, 0, 0, 0.4),
            0 0 0 1px rgba(59, 130, 246, 0.2);
        overflow: hidden;
        backdrop-filter: blur(10px);
    }

    .file-item {
        display: flex;
        align-items: center;
        padding: 15px 20px;
        border-bottom: 1px solid rgba(59, 130, 246, 0.15);
        transition: all 0.2s ease;
    }

    .file-item:last-child {
        border-bottom: none;
    }

    .file-item:hover {
        background-color: rgba(59, 130, 246, 0.1);
        box-shadow: 0 0 15px rgba(59, 130, 246, 0.1);
    }

    .file-icon {
        width: 40px;
        height: 40px;
        background: rgba(59, 130, 246, 0.2);
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        margin-right: 15px;
        border: 1px solid rgba(59, 130, 246, 0.3);
    }

    .file-icon i {
        font-size: 20px;
        color: #60a5fa;
    }

    .file-info {
        flex: 1;
        min-width: 0;
    }

    .file-name {
        font-size: 14px;
        font-weight: 500;
        color: #ffffff;
        margin-bottom: 4px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }

    .file-meta {
        display: flex;
        align-items: center;
        gap: 15px;
        font-size: 12px;
        color: rgba(147, 197, 253, 0.7);
    }

    .file-meta span {
        display: flex;
        align-items: center;
        gap: 5px;
    }

    .file-actions {
        display: flex;
        gap: 8px;
        margin-left: 20px;
    }

    .btn-file-action {
        width: 32px;
        height: 32px;
        display: flex;
        align-items: center;
        justify-content: center;
        border: none;
        background: rgba(59, 130, 246, 0.15);
        color: #60a5fa;
        border-radius: 6px;
        cursor: pointer;
        transition: all 0.2s ease;
        border: 1px solid rgba(59, 130, 246, 0.3);
    }

    .btn-file-action:hover {
        background: rgba(59, 130, 246, 0.3);
        color: #93c5fd;
        border-color: rgba(59, 130, 246, 0.5);
        box-shadow: 0 0 10px rgba(59, 130, 246, 0.3);
    }

    .btn-file-action.danger:hover {
        background: rgba(239, 68, 68, 0.3);
        color: #f87171;
        border-color: rgba(239, 68, 68, 0.5);
        box-shadow: 0 0 10px rgba(239, 68, 68, 0.3);
    }

    .file-input-wrapper {
        position: relative;
        margin-top: 15px;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 10px;
    }

    /* Đảm bảo label luôn ở trên file name */
    .file-input-wrapper>* {
        z-index: 1;
    }

    /* Ẩn hoàn toàn input file gốc */
    input[type="file"] {
        width: 0.1px !important;
        height: 0.1px !important;
        opacity: 0 !important;
        overflow: hidden !important;
        position: absolute !important;
        z-index: -1 !important;
        pointer-events: none !important;
        padding: 0 !important;
        margin: 0 !important;
        clip: rect(0, 0, 0, 0) !important;
        border: 0 !important;
    }

    /* Ẩn nút Choose File mặc định trên tất cả các trình duyệt */
    input[type="file"]::-webkit-file-upload-button,
    input[type="file"]::file-selector-button {
        display: none !important;
    }

    /* Ẩn text "No file chosen" */
    input[type="file"]::before,
    input[type="file"]::after {
        display: none !important;
    }

    .file-label {
        padding: 12px 30px;
        background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
        color: white;
        border-radius: 25px;
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        transition: all 0.3s ease;
        font-size: 14px;
        font-weight: 500;
        box-shadow: 
            0 2px 4px rgba(0, 0, 0, 0.3),
            0 0 20px rgba(59, 130, 246, 0.4);
        min-width: 160px;
        text-align: center;
        user-select: none;
        position: relative;
        overflow: hidden;
    }

    .file-label::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background: linear-gradient(135deg, rgba(255, 255, 255, 0.2) 0%, transparent 100%);
        opacity: 0;
        transition: opacity 0.3s ease;
    }

    .file-label:active {
        transform: translateY(1px);
    }

    .file-label:hover {
        transform: translateY(-2px);
        box-shadow: 
            0 4px 8px rgba(0, 0, 0, 0.4),
            0 0 30px rgba(59, 130, 246, 0.6);
        background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
    }

    .file-label:hover::before {
        opacity: 1;
    }

    .file-label i {
        margin-right: 8px;
    }

    .file-name {
        margin-top: 10px;
        padding: 8px;
        font-size: 13px;
        color: rgba(147, 197, 253, 0.8);
        background: rgba(30, 41, 59, 0.6);
        border-radius: 8px;
        word-break: break-all;
        max-width: 100%;
        border: 1px solid rgba(59, 130, 246, 0.2);
    }

    .file-name.selected {
        color: #34d399;
        background: rgba(16, 185, 129, 0.15);
        border-color: rgba(16, 185, 129, 0.3);
        font-weight: 500;
        box-shadow: 0 0 10px rgba(16, 185, 129, 0.2);
    }

    .upload-actions {
        display: flex;
        gap: 15px;
        justify-content: center;
        padding-top: 20px;
        margin-top: 20px;
        border-top: 1px solid rgba(59, 130, 246, 0.2);
    }

    /* Hiệu ứng khi kéo file vào */
    .upload-box.dragging {
        border-color: rgba(59, 130, 246, 0.6);
        background-color: rgba(59, 130, 246, 0.15);
        box-shadow: 0 0 25px rgba(59, 130, 246, 0.3);
    }

    /* Style cho thông báo lỗi */
    .file-error {
        color: #f87171;
        font-size: 12px;
        margin-top: 5px;
        display: none;
    }

    .file-input-wrapper.invalid .file-error {
        display: block;
    }

    .file-input-wrapper.invalid .file-label {
        background: linear-gradient(135deg, #ef4444, #dc2626);
        box-shadow: 
            0 2px 4px rgba(0, 0, 0, 0.3),
            0 0 20px rgba(239, 68, 68, 0.4);
    }

    .btn-upload,
    .btn-run-pipeline {
        padding: 15px 40px;
        border: none;
        border-radius: 25px;
        font-weight: 600;
        cursor: pointer;
        transition: all 0.3s ease;
        position: relative;
        overflow: hidden;
    }

    .btn-upload {
        background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
        color: white;
        box-shadow: 
            0 2px 4px rgba(0, 0, 0, 0.3),
            0 0 20px rgba(59, 130, 246, 0.4);
    }

    .btn-upload:hover {
        transform: translateY(-2px);
        box-shadow: 
            0 4px 8px rgba(0, 0, 0, 0.4),
            0 0 30px rgba(59, 130, 246, 0.6);
        background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
    }

    .btn-run-pipeline {
        background: linear-gradient(135deg, #10b981 0%, #059669 100%);
        color: white;
        box-shadow: 
            0 2px 4px rgba(0, 0, 0, 0.3),
            0 0 20px rgba(16, 185, 129, 0.4);
    }

    .btn-run-pipeline:hover {
        transform: translateY(-2px);
        box-shadow: 
            0 4px 8px rgba(0, 0, 0, 0.4),
            0 0 30px rgba(16, 185, 129, 0.6);
        background: linear-gradient(135deg, #059669 0%, #047857 100%);
    }

    .progress-bar {
        height: 30px;
        background: rgba(30, 41, 59, 0.6);
        border-radius: 15px;
        overflow: hidden;
        margin: 20px 0;
        border: 1px solid rgba(59, 130, 246, 0.2);
        box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.2);
    }

    .progress-fill {
        height: 100%;
        background: linear-gradient(90deg, #3b82f6, #6366f1);
        width: 0%;
        transition: width 0.5s;
        box-shadow: 0 0 20px rgba(59, 130, 246, 0.5);
    }

    /* Uploaded Files Styling - Dark Theme */
    .uploaded-files {
        margin-top: 40px;
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
        border-radius: 16px;
        box-shadow: 
            0 4px 6px rgba(0, 0, 0, 0.3),
            0 10px 25px rgba(0, 0, 0, 0.4),
            0 0 0 1px rgba(59, 130, 246, 0.2);
        overflow: hidden;
        backdrop-filter: blur(10px);
    }

    .uploaded-files h3 {
        color: #60a5fa;
        text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);
        padding: 20px;
        margin: 0;
        border-bottom: 1px solid rgba(59, 130, 246, 0.2);
    }

    .instructions {
        margin-top: 30px;
        padding: 25px;
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
        border-radius: 16px;
        box-shadow: 
            0 4px 6px rgba(0, 0, 0, 0.3),
            0 10px 25px rgba(0, 0, 0, 0.4),
            0 0 0 1px rgba(59, 130, 246, 0.2);
        backdrop-filter: blur(10px);
    }

    .instructions h3 {
        color: #60a5fa;
        text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);
        margin-bottom: 15px;
    }

    .instructions ol {
        color: rgba(224, 231, 255, 0.9);
        padding-left: 20px;
    }

    .instructions li {
        margin-bottom: 10px;
        line-height: 1.6;
    }

    .instructions code {
        background: rgba(59, 130, 246, 0.2);
        color: #60a5fa;
        padding: 4px 10px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
        border: 1px solid rgba(59, 130, 246, 0.3);
        box-shadow: 0 0 10px rgba(59, 130, 246, 0.2);
    }

    .pipeline-status {
        margin-top: 30px;
        padding: 25px;
        background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
        border-radius: 16px;
        box-shadow: 
            0 4px 6px rgba(0, 0, 0, 0.3),
            0 10px 25px rgba(0, 0, 0, 0.4),
            0 0 0 1px rgba(59, 130, 246, 0.2);
        backdrop-filter: blur(10px);
    }

    .pipeline-status h3 {
        color: #60a5fa;
        text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);
        margin-bottom: 15px;
    }

    .status-info {
        margin-top: 15px;
    }

    .status-text {
        color: rgba(224, 231, 255, 0.9);
        margin-bottom: 12px;
        line-height: 1.6;
    }

    .timer-container {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 12px 16px;
        background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
        border-radius: 12px;
        border: 1px solid rgba(59, 130, 246, 0.3);
        box-shadow: 
            0 0 15px rgba(59, 130, 246, 0.2),
            inset 0 1px 0 rgba(255, 255, 255, 0.1);
        backdrop-filter: blur(5px);
    }

    .timer-container i {
        font-size: 18px;
        color: #60a5fa;
        text-shadow: 0 0 10px rgba(96, 165, 250, 0.6);
    }

    .timer-label {
        color: rgba(147, 197, 253, 0.8);
        font-size: 14px;
        font-weight: 500;
    }

    .timer-value {
        color: #60a5fa;
        font-size: 18px;
        font-weight: 700;
        font-family: 'Courier New', monospace;
        text-shadow: 
            0 0 15px rgba(96, 165, 250, 0.6),
            0 0 30px rgba(96, 165, 250, 0.3);
        letter-spacing: 2px;
    }

    @media (max-width:768px) {
        .upload-grid {
            grid-template-columns: 1fr;
        }

        .file-item-main {
            flex-wrap: wrap;
        }

        .file-actions {
            width: 100%;
            justify-content: flex-end;
            margin-top: 10px;
        }
    }
</style>

<script>
    // Xử lý file upload
    function handleFileSelect(inputId, expectedName) {
        const input = document.getElementById(inputId);
        const wrapper = input.closest('.file-input-wrapper');
        const nameDisplay = document.getElementById(inputId + '_name');

        input.addEventListener('change', e => {
            const file = e.target.files[0];
            if (file) {
                const name = file.name.toLowerCase();
                nameDisplay.textContent = name;

                if (name === expectedName) {
                    wrapper.classList.remove('invalid');
                    nameDisplay.classList.add('selected');
                    const size = (file.size / 1024).toFixed(2);
                    nameDisplay.innerHTML = `
                        <i class="fas fa-check-circle" style="color: #198754;"></i> 
                        ${name} (${size} KB)
                    `;
                } else {
                    wrapper.classList.add('invalid');
                    nameDisplay.classList.remove('selected');
                    nameDisplay.innerHTML = `
                        <i class="fas fa-exclamation-circle" style="color: #dc3545;"></i> 
                        ${name}
                    `;
                }
            } else {
                nameDisplay.textContent = 'Chưa chọn file';
                nameDisplay.classList.remove('selected');
                wrapper.classList.remove('invalid');
            }

            updateSubmitButton();
        });
    }

    // Khởi tạo xử lý cho từng input
    handleFileSelect('bank_file', 'bank_stmt.csv');
    handleFileSelect('gl_file', 'gl_entries.csv');
    // FX file: không yêu cầu tên cụ thể, chỉ cần là CSV
    const fxInput = document.getElementById('fx_file');
    if (fxInput) {
        fxInput.addEventListener('change', e => {
            const file = e.target.files[0];
            const wrapper = fxInput.closest('.file-input-wrapper');
            const nameDisplay = document.getElementById('fx_file_name');
            if (file) {
                const name = file.name.toLowerCase();
                const ext = name.split('.').pop();
                nameDisplay.textContent = name;
                if (ext === 'csv') {
                    wrapper.classList.remove('invalid');
                    nameDisplay.classList.add('selected');
                    const size = (file.size / 1024).toFixed(2);
                    nameDisplay.innerHTML = `
                        <i class="fas fa-check-circle" style="color: #198754;"></i> 
                        ${name} (${size} KB)
                    `;
                } else {
                    wrapper.classList.add('invalid');
                    nameDisplay.classList.remove('selected');
                    nameDisplay.innerHTML = `
                        <i class="fas fa-exclamation-circle" style="color: #dc3545;"></i> 
                        ${name} (File phải có đuôi .csv)
                    `;
                }
            } else {
                nameDisplay.textContent = 'Chưa chọn file';
                nameDisplay.classList.remove('selected');
                wrapper.classList.remove('invalid');
            }
            updateSubmitButton();
        });
    }

    // Cập nhật trạng thái nút Submit
    function updateSubmitButton() {
        const bankValid = document.getElementById('bank_file').files[0]?.name.toLowerCase() === 'bank_stmt.csv';
        const glValid = document.getElementById('gl_file').files[0]?.name.toLowerCase() === 'gl_entries.csv';
        const fxInput = document.getElementById('fx_file');
        // FX file: chỉ cần là CSV, không yêu cầu tên cụ thể
        const fxFile = fxInput.files[0];
        const fxValid = !fxFile || fxFile.name.toLowerCase().endsWith('.csv');

        const submitBtn = document.querySelector('.btn-upload');
        submitBtn.disabled = !(bankValid && glValid && fxValid);

        if (bankValid && glValid && fxValid) {
            submitBtn.style.opacity = '1';
            submitBtn.style.cursor = 'pointer';
        } else {
            submitBtn.style.opacity = '0.6';
            submitBtn.style.cursor = 'not-allowed';
        }
    } // Pipeline
    // Xử lý xem và xóa file
    function viewFile(fileName) {
        const fileItems = document.querySelectorAll('.file-preview');
        fileItems.forEach(item => item.classList.remove('active'));

        const previewId = 'preview-' + MD5(fileName);
        const previewDiv = document.getElementById(previewId);

        if (previewDiv.classList.contains('active')) {
            previewDiv.classList.remove('active');
            return;
        }

        fetch('view_file.php?file=' + encodeURIComponent(fileName))
            .then(response => response.text())
            .then(content => {
                previewDiv.innerHTML = `
                    <div class="file-preview-content">
                        <pre>${content}</pre>
                    </div>
                `;
                previewDiv.classList.add('active');
            })
            .catch(error => {
                previewDiv.innerHTML = `
                    <div class="file-preview-error">
                        Không thể đọc nội dung file. Error: ${error.message}
                    </div>
                `;
                previewDiv.classList.add('active');
            });
    }

    function confirmDelete(fileName) {
        if (confirm(`Bạn có chắc muốn xóa file "${fileName}"?`)) {
            deleteFile(fileName);
        }
    }

    function deleteFile(fileName) {
        fetch('delete_file.php', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    file: fileName
                })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    const fileItem = document.querySelector(`.file-item:has([onclick*="${fileName}"])`);
                    fileItem.style.height = fileItem.offsetHeight + 'px';
                    setTimeout(() => {
                        fileItem.style.height = '0';
                        fileItem.style.opacity = '0';
                        setTimeout(() => fileItem.remove(), 300);
                    }, 0);
                } else {
                    alert('Lỗi khi xóa file: ' + data.message);
                }
            })
            .catch(error => {
                alert('Lỗi khi xóa file: ' + error.message);
            });
    }

    // MD5 function (for generating preview IDs)
    function MD5(string) {
        function RotateLeft(lValue, iShiftBits) {
            return (lValue << iShiftBits) | (lValue >>> (32 - iShiftBits));
        }

        function AddUnsigned(lX, lY) {
            var lX4, lY4, lX8, lY8, lResult;
            lX8 = (lX & 0x80000000);
            lY8 = (lY & 0x80000000);
            lX4 = (lX & 0x40000000);
            lY4 = (lY & 0x40000000);
            lResult = (lX & 0x3FFFFFFF) + (lY & 0x3FFFFFFF);
            if (lX4 & lY4) {
                return (lResult ^ 0x80000000 ^ lX8 ^ lY8);
            }
            if (lX4 | lY4) {
                if (lResult & 0x40000000) {
                    return (lResult ^ 0xC0000000 ^ lX8 ^ lY8);
                } else {
                    return (lResult ^ 0x40000000 ^ lX8 ^ lY8);
                }
            } else {
                return (lResult ^ lX8 ^ lY8);
            }
        }

        function F(x, y, z) {
            return (x & y) | ((~x) & z);
        }

        function G(x, y, z) {
            return (x & z) | (y & (~z));
        }

        function H(x, y, z) {
            return (x ^ y ^ z);
        }

        function I(x, y, z) {
            return (y ^ (x | (~z)));
        }

        function FF(a, b, c, d, x, s, ac) {
            a = AddUnsigned(a, AddUnsigned(AddUnsigned(F(b, c, d), x), ac));
            return AddUnsigned(RotateLeft(a, s), b);
        }

        function GG(a, b, c, d, x, s, ac) {
            a = AddUnsigned(a, AddUnsigned(AddUnsigned(G(b, c, d), x), ac));
            return AddUnsigned(RotateLeft(a, s), b);
        }

        function HH(a, b, c, d, x, s, ac) {
            a = AddUnsigned(a, AddUnsigned(AddUnsigned(H(b, c, d), x), ac));
            return AddUnsigned(RotateLeft(a, s), b);
        }

        function II(a, b, c, d, x, s, ac) {
            a = AddUnsigned(a, AddUnsigned(AddUnsigned(I(b, c, d), x), ac));
            return AddUnsigned(RotateLeft(a, s), b);
        }

        function ConvertToWordArray(string) {
            var lWordCount;
            var lMessageLength = string.length;
            var lNumberOfWords_temp1 = lMessageLength + 8;
            var lNumberOfWords_temp2 = (lNumberOfWords_temp1 - (lNumberOfWords_temp1 % 64)) / 64;
            var lNumberOfWords = (lNumberOfWords_temp2 + 1) * 16;
            var lWordArray = Array(lNumberOfWords - 1);
            var lBytePosition = 0;
            var lByteCount = 0;
            while (lByteCount < lMessageLength) {
                lWordCount = (lByteCount - (lByteCount % 4)) / 4;
                lBytePosition = (lByteCount % 4) * 8;
                lWordArray[lWordCount] = (lWordArray[lWordCount] | (string.charCodeAt(lByteCount) << lBytePosition));
                lByteCount++;
            }
            lWordCount = (lByteCount - (lByteCount % 4)) / 4;
            lBytePosition = (lByteCount % 4) * 8;
            lWordArray[lWordCount] = lWordArray[lWordCount] | (0x80 << lBytePosition);
            lWordArray[lNumberOfWords - 2] = lMessageLength << 3;
            lWordArray[lNumberOfWords - 1] = lMessageLength >>> 29;
            return lWordArray;
        }

        function WordToHex(lValue) {
            var WordToHexValue = "",
                WordToHexValue_temp = "",
                lByte, lCount;
            for (lCount = 0; lCount <= 3; lCount++) {
                lByte = (lValue >>> (lCount * 8)) & 255;
                WordToHexValue_temp = "0" + lByte.toString(16);
                WordToHexValue = WordToHexValue + WordToHexValue_temp.substr(WordToHexValue_temp.length - 2, 2);
            }
            return WordToHexValue;
        }

        function Utf8Encode(string) {
            string = string.replace(/\r\n/g, "\n");
            var utftext = "";
            for (var n = 0; n < string.length; n++) {
                var c = string.charCodeAt(n);
                if (c < 128) {
                    utftext += String.fromCharCode(c);
                } else if ((c > 127) && (c < 2048)) {
                    utftext += String.fromCharCode((c >> 6) | 192);
                    utftext += String.fromCharCode((c & 63) | 128);
                } else {
                    utftext += String.fromCharCode((c >> 12) | 224);
                    utftext += String.fromCharCode(((c >> 6) & 63) | 128);
                    utftext += String.fromCharCode((c & 63) | 128);
                }
            }
            return utftext;
        }
        var x = Array();
        var k, AA, BB, CC, DD, a, b, c, d;
        var S11 = 7,
            S12 = 12,
            S13 = 17,
            S14 = 22;
        var S21 = 5,
            S22 = 9,
            S23 = 14,
            S24 = 20;
        var S31 = 4,
            S32 = 11,
            S33 = 16,
            S34 = 23;
        var S41 = 6,
            S42 = 10,
            S43 = 15,
            S44 = 21;
        string = Utf8Encode(string);
        x = ConvertToWordArray(string);
        a = 0x67452301;
        b = 0xEFCDAB89;
        c = 0x98BADCFE;
        d = 0x10325476;
        for (k = 0; k < x.length; k += 16) {
            AA = a;
            BB = b;
            CC = c;
            DD = d;
            a = FF(a, b, c, d, x[k + 0], S11, 0xD76AA478);
            d = FF(d, a, b, c, x[k + 1], S12, 0xE8C7B756);
            c = FF(c, d, a, b, x[k + 2], S13, 0x242070DB);
            b = FF(b, c, d, a, x[k + 3], S14, 0xC1BDCEEE);
            a = FF(a, b, c, d, x[k + 4], S11, 0xF57C0FAF);
            d = FF(d, a, b, c, x[k + 5], S12, 0x4787C62A);
            c = FF(c, d, a, b, x[k + 6], S13, 0xA8304613);
            b = FF(b, c, d, a, x[k + 7], S14, 0xFD469501);
            a = FF(a, b, c, d, x[k + 8], S11, 0x698098D8);
            d = FF(d, a, b, c, x[k + 9], S12, 0x8B44F7AF);
            c = FF(c, d, a, b, x[k + 10], S13, 0xFFFF5BB1);
            b = FF(b, c, d, a, x[k + 11], S14, 0x895CD7BE);
            a = FF(a, b, c, d, x[k + 12], S11, 0x6B901122);
            d = FF(d, a, b, c, x[k + 13], S12, 0xFD987193);
            c = FF(c, d, a, b, x[k + 14], S13, 0xA679438E);
            b = FF(b, c, d, a, x[k + 15], S14, 0x49B40821);
            a = GG(a, b, c, d, x[k + 1], S21, 0xF61E2562);
            d = GG(d, a, b, c, x[k + 6], S22, 0xC040B340);
            c = GG(c, d, a, b, x[k + 11], S23, 0x265E5A51);
            b = GG(b, c, d, a, x[k + 0], S24, 0xE9B6C7AA);
            a = GG(a, b, c, d, x[k + 5], S21, 0xD62F105D);
            d = GG(d, a, b, c, x[k + 10], S22, 0x2441453);
            c = GG(c, d, a, b, x[k + 15], S23, 0xD8A1E681);
            b = GG(b, c, d, a, x[k + 4], S24, 0xE7D3FBC8);
            a = GG(a, b, c, d, x[k + 9], S21, 0x21E1CDE6);
            d = GG(d, a, b, c, x[k + 14], S22, 0xC33707D6);
            c = GG(c, d, a, b, x[k + 3], S23, 0xF4D50D87);
            b = GG(b, c, d, a, x[k + 8], S24, 0x455A14ED);
            a = GG(a, b, c, d, x[k + 13], S21, 0xA9E3E905);
            d = GG(d, a, b, c, x[k + 2], S22, 0xFCEFA3F8);
            c = GG(c, d, a, b, x[k + 7], S23, 0x676F02D9);
            b = GG(b, c, d, a, x[k + 12], S24, 0x8D2A4C8A);
            a = HH(a, b, c, d, x[k + 5], S31, 0xFFFA3942);
            d = HH(d, a, b, c, x[k + 8], S32, 0x8771F681);
            c = HH(c, d, a, b, x[k + 11], S33, 0x6D9D6122);
            b = HH(b, c, d, a, x[k + 14], S34, 0xFDE5380C);
            a = HH(a, b, c, d, x[k + 1], S31, 0xA4BEEA44);
            d = HH(d, a, b, c, x[k + 4], S32, 0x4BDECFA9);
            c = HH(c, d, a, b, x[k + 7], S33, 0xF6BB4B60);
            b = HH(b, c, d, a, x[k + 10], S34, 0xBEBFBC70);
            a = HH(a, b, c, d, x[k + 13], S31, 0x289B7EC6);
            d = HH(d, a, b, c, x[k + 0], S32, 0xEAA127FA);
            c = HH(c, d, a, b, x[k + 3], S33, 0xD4EF3085);
            b = HH(b, c, d, a, x[k + 6], S34, 0x4881D05);
            a = HH(a, b, c, d, x[k + 9], S31, 0xD9D4D039);
            d = HH(d, a, b, c, x[k + 12], S32, 0xE6DB99E5);
            c = HH(c, d, a, b, x[k + 15], S33, 0x1FA27CF8);
            b = HH(b, c, d, a, x[k + 2], S34, 0xC4AC5665);
            a = II(a, b, c, d, x[k + 0], S41, 0xF4292244);
            d = II(d, a, b, c, x[k + 7], S42, 0x432AFF97);
            c = II(c, d, a, b, x[k + 14], S43, 0xAB9423A7);
            b = II(b, c, d, a, x[k + 5], S44, 0xFC93A039);
            a = II(a, b, c, d, x[k + 12], S41, 0x655B59C3);
            d = II(d, a, b, c, x[k + 3], S42, 0x8F0CCC92);
            c = II(c, d, a, b, x[k + 10], S43, 0xFFEFF47D);
            b = II(b, c, d, a, x[k + 1], S44, 0x85845DD1);
            a = II(a, b, c, d, x[k + 8], S41, 0x6FA87E4F);
            d = II(d, a, b, c, x[k + 15], S42, 0xFE2CE6E0);
            c = II(c, d, a, b, x[k + 6], S43, 0xA3014314);
            b = II(b, c, d, a, x[k + 13], S44, 0x4E0811A1);
            a = II(a, b, c, d, x[k + 4], S41, 0xF7537E82);
            d = II(d, a, b, c, x[k + 11], S42, 0xBD3AF235);
            c = II(c, d, a, b, x[k + 2], S43, 0x2AD7D2BB);
            b = II(b, c, d, a, x[k + 9], S44, 0xEB86D391);
            a = AddUnsigned(a, AA);
            b = AddUnsigned(b, BB);
            c = AddUnsigned(c, CC);
            d = AddUnsigned(d, DD);
        }
        var temp = WordToHex(a) + WordToHex(b) + WordToHex(c) + WordToHex(d);
        return temp.toLowerCase();
    }

    async function runPipeline() {
        const status = document.getElementById('pipelineStatus');
        const fill = document.getElementById('progressFill');
        const text = document.getElementById('statusText');
        const timerDisplay = document.getElementById('timerDisplay');
        status.style.display = 'block';
        fill.style.width = '0%';
        text.textContent = 'Khởi động...';
        
        // Khởi tạo timer
        let startTime = Date.now();
        let timerInterval = null;
        
        // Hàm format thời gian
        function formatTime(seconds) {
            const hrs = Math.floor(seconds / 3600);
            const mins = Math.floor((seconds % 3600) / 60);
            const secs = seconds % 60;
            return `${String(hrs).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
        }
        
        // Cập nhật timer mỗi giây
        function updateTimer() {
            const elapsed = Math.floor((Date.now() - startTime) / 1000);
            timerDisplay.textContent = formatTime(elapsed);
        }
        
        // Bắt đầu timer
        timerInterval = setInterval(updateTimer, 1000);
        updateTimer(); // Cập nhật ngay lập tức

        try {
            const res = await fetch('../api/run_pipeline.php', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    action: 'start'
                })
            });
            const data = await res.json();
            
            // Hiển thị thông tin debug nếu có
            console.log('Pipeline start response:', data);
            
            if (data.error) {
                console.error('Pipeline error:', data);
                throw new Error(data.message || data.error);
            }

            // Hiển thị thông tin chi tiết
            let statusMsg = `${data.message}<br>Script: ${data.script}`;
            if (data.debug_info) {
                statusMsg += `<br>Python: ${data.debug_info.python_found ? '✓' : '✗'}`;
                statusMsg += ` Script: ${data.debug_info.script_exists ? '✓' : '✗'}`;
                statusMsg += ` Log: ${data.log_exists ? '✓' : '✗'}`;
            }
            text.innerHTML = statusMsg;
            fill.style.width = '5%';
            
            // Hiển thị log preview nếu có
            if (data.log_preview) {
                console.log('Log preview:', data.log_preview);
            }

            let count = 0;
            let maxChecks = 600; // Tối đa 600 lần (10 phút với interval 1 giây)
            let lastProgress = 0;
            let stuckCount = 0;
            let completionDetected = false;
            
            const interval = setInterval(async () => {
                count++;
                
                // Kiểm tra timeout
                if (count > maxChecks) {
                    clearInterval(interval);
                    if (timerInterval) {
                        clearInterval(timerInterval);
                    }
                    const totalTime = Math.floor((Date.now() - startTime) / 1000);
                    text.innerHTML = `⚠️ Đã kiểm tra quá 10 phút. <a href="report.php">Xem báo cáo</a> hoặc <a href="check_progress.php">Kiểm tra tiến trình</a><br><small>Thời gian đã trôi qua: ${formatTime(totalTime)}</small>`;
                    return;
                }
                
                try {
                    const sres = await fetch('../api/run_pipeline.php', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify({
                            action: 'status'
                        })
                    });
                    
                    if (!sres.ok) {
                        console.error('Status check failed:', sres.status);
                        // Tiếp tục thử, không dừng polling
                        return;
                    }
                    
                    const sdata = await sres.json();
                    
                    if (sdata.success) {
                        const currentProgress = parseFloat(sdata.progress) || 0;
                        fill.style.width = currentProgress + '%';
                        
                        // Hiển thị thông tin chi tiết
                        let statusMsg = `<strong>${sdata.step || 'Đang xử lý...'}</strong><br>Tiến độ: ${currentProgress.toFixed(1)}%`;
                        if (sdata.current_step && sdata.total_steps) {
                            statusMsg += ` (Bước ${sdata.current_step}/${sdata.total_steps})`;
                        }
                        if (sdata.timestamp) {
                            statusMsg += `<br><small>Cập nhật: ${sdata.timestamp}</small>`;
                        }
                        text.innerHTML = statusMsg;
                        
                        // Kiểm tra nếu progress không thay đổi (có thể bị stuck)
                        if (Math.abs(currentProgress - lastProgress) < 0.1 && currentProgress < 100) {
                            stuckCount++;
                            if (stuckCount > 120) { // 2 phút không thay đổi
                                console.warn('Progress appears stuck at', currentProgress, '%');
                                // Hiển thị cảnh báo nhưng vẫn tiếp tục
                                if (stuckCount === 121) {
                                    statusMsg += `<br><small style="color: #f59e0b;">⚠️ Tiến trình có vẻ bị chậm...</small>`;
                                    text.innerHTML = statusMsg;
                                }
                            }
                        } else {
                            stuckCount = 0;
                        }
                        lastProgress = currentProgress;
                        
                        // Kiểm tra hoàn thành - nhiều điều kiện
                        const isCompleted = currentProgress >= 100 || 
                                          sdata.completed === true ||
                                          (sdata.reconcile_result_exists && sdata.current_step >= 12);
                        
                        if (isCompleted && !completionDetected) {
                            completionDetected = true;
                            clearInterval(interval);
                            if (timerInterval) {
                                clearInterval(timerInterval);
                            }
                            fill.style.background = 'linear-gradient(135deg,#10b981,#059669)';
                            fill.style.width = '100%';
                            const totalTime = Math.floor((Date.now() - startTime) / 1000);
                            text.innerHTML = `🎉 Pipeline đã hoàn thành! Đang tải kết quả...<br><small>Thời gian xử lý: ${formatTime(totalTime)}</small>`;
                            
                            // Đợi một chút để đảm bảo file đã được ghi xong, sau đó chuyển đến report
                            setTimeout(() => {
                                window.location.href = 'report.php';
                            }, 2000);
                            return;
                        }
                        
                        // Nếu có reconcile_result.csv và kpi_summary.json nhưng progress chưa 100%
                        // Có thể progress.json chưa được cập nhật kịp
                        if (sdata.reconcile_result_exists && sdata.current_step >= 11 && currentProgress < 100) {
                            // Đánh dấu là đã hoàn thành nhưng chờ progress.json được cập nhật
                            console.log('Pipeline appears completed (reconcile_result exists) but progress.json not updated yet');
                            if (count > 30) { // Sau 30 giây, coi như hoàn thành
                                completionDetected = true;
                                clearInterval(interval);
                                if (timerInterval) {
                                    clearInterval(timerInterval);
                                }
                                fill.style.background = 'linear-gradient(135deg,#10b981,#059669)';
                                fill.style.width = '100%';
                                const totalTime = Math.floor((Date.now() - startTime) / 1000);
                                text.innerHTML = `🎉 Pipeline đã hoàn thành! Đang tải kết quả...<br><small>Thời gian xử lý: ${formatTime(totalTime)}</small>`;
                                setTimeout(() => {
                                    window.location.href = 'report.php';
                                }, 2000);
                                return;
                            }
                        }
                    } else {
                        console.error('Status check returned error:', sdata);
                        // Nếu có lỗi nhưng đã có reconcile_result.csv, vẫn coi như hoàn thành
                        if (count > 60) { // Sau 1 phút, kiểm tra file trực tiếp
                            try {
                                const checkRes = await fetch('../api/check_backend_progress.php');
                                const checkData = await checkRes.json();
                                if (checkData.progress && checkData.progress.exists && 
                                    checkData.progress.data && checkData.progress.data.progress >= 100) {
                                    completionDetected = true;
                                    clearInterval(interval);
                                    if (timerInterval) {
                                        clearInterval(timerInterval);
                                    }
                                    fill.style.background = 'linear-gradient(135deg,#10b981,#059669)';
                                    fill.style.width = '100%';
                                    const totalTime = Math.floor((Date.now() - startTime) / 1000);
                                    text.innerHTML = `🎉 Pipeline đã hoàn thành! Đang tải kết quả...<br><small>Thời gian xử lý: ${formatTime(totalTime)}</small>`;
                                    setTimeout(() => {
                                        window.location.href = 'report.php';
                                    }, 2000);
                                    return;
                                }
                            } catch (e) {
                                console.error('Error checking progress directly:', e);
                            }
                        }
                    }
                } catch (error) {
                    console.error('Error checking status:', error);
                    // Không dừng polling, tiếp tục thử
                }
            }, 1000); // Kiểm tra mỗi 1 giây để giảm tải server

            // Timeout sau 15 phút (900 giây) - tăng lên để đảm bảo pipeline có đủ thời gian
            setTimeout(() => {
                if (!completionDetected && parseFloat(fill.style.width.replace('%', '')) < 100) {
                    clearInterval(interval);
                    if (timerInterval) {
                        clearInterval(timerInterval);
                    }
                    const totalTime = Math.floor((Date.now() - startTime) / 1000);
                    text.innerHTML = `⚠️ Đã chạy quá 15 phút. Pipeline có thể đang chạy trong background.<br>` +
                                    `<a href="report.php">Xem báo cáo</a> hoặc ` +
                                    `<a href="check_progress.php">Kiểm tra tiến trình chi tiết</a><br>` +
                                    `<small>Thời gian đã trôi qua: ${formatTime(totalTime)}</small>`;
                }
            }, 900000); // 15 phút
        } catch (e) {
            if (timerInterval) {
                clearInterval(timerInterval);
            }
            text.innerHTML = `Lỗi: ${e.message}`;
            fill.style.background = '#ef4444';
        }
    }

    // Thêm nút "Kiểm tra hệ thống" ở góc dưới bên phải khu vực nút upload
    document.addEventListener('DOMContentLoaded', function () {
        const actions = document.querySelector('.upload-actions');
        if (!actions) return;

        actions.style.display = 'flex';
        actions.style.alignItems = 'center';
        actions.style.gap = '12px';

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn-run-pipeline';
        btn.textContent = 'Kiểm tra hệ thống';
        btn.style.marginLeft = 'auto';
        btn.style.background = '#0ea5e9';
        btn.onclick = function () {
            window.location.href = 'check_progress.php';
        };

        actions.appendChild(btn);
    });

    // Biến nút cuối cùng thành nơi upload Answer Key
    document.addEventListener('DOMContentLoaded', function () {
        const actions = document.querySelector('.upload-actions');
        const answerInput = document.getElementById('answer_key_file');
        if (!actions || !answerInput) return;

        const buttons = actions.getElementsByClassName('btn-run-pipeline');
        const checkBtn = buttons[buttons.length - 1] || null;
        if (!checkBtn) return;

        checkBtn.textContent = 'Kiểm tra hệ thống';
        checkBtn.style.marginLeft = 'auto';
        checkBtn.style.background = '#0ea5e9';
        checkBtn.onclick = function () {
            answerInput.click();
        };

        const info = document.createElement('span');
        info.id = 'answer_key_file_name_display';
        info.style.fontSize = '12px';
        info.style.marginLeft = '8px';
        info.textContent = 'Chưa chọn Answer Key';
        actions.appendChild(info);

        answerInput.addEventListener('change', function (e) {
            const file = e.target.files[0];
            if (file) {
                const lower = file.name.toLowerCase();
                const ext = lower.split('.').pop();
                if (ext === 'csv') {
                    info.textContent = 'Đã chọn Answer Key: ' + file.name;
                    info.style.color = '#16a34a';
                } else {
                    info.textContent = 'File Answer Key phải là .csv';
                    info.style.color = '#dc2626';
                }
            } else {
                info.textContent = 'Chưa chọn Answer Key';
                info.style.color = '';
            }
        });
    });
</script>

<?php include '../includes/footer.php'; ?>
