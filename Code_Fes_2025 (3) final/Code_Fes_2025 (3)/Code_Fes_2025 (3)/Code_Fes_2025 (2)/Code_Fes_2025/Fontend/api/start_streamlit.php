<?php
/**
 * API để tự động khởi động Streamlit server
 * Kiểm tra và start Streamlit nếu chưa chạy
 */

session_start();
require_once '../db.php';

header('Content-Type: application/json; charset=utf-8');

// Kiểm tra đăng nhập (tùy chọn - có thể cho phép không đăng nhập)
// Uncomment dòng dưới nếu muốn yêu cầu đăng nhập
// if (!isset($_SESSION['logged_in']) || $_SESSION['logged_in'] !== true) {
//     echo json_encode(['error' => 'Unauthorized']);
//     exit();
// }

// Lấy action từ request
$input = json_decode(file_get_contents('php://input'), true);
$action = $input['action'] ?? 'check';

// Tìm thư mục src/
$currentDir = realpath(__DIR__); // Fontend/api/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root
$srcDir = $rootDir . DIRECTORY_SEPARATOR . 'src';

// Kiểm tra và tìm đường dẫn đúng nếu không tìm thấy
if (!is_dir($srcDir)) {
    $possiblePaths = [
        __DIR__ . '/../../src/',
        __DIR__ . '/../../../src/',
        dirname(__DIR__) . '/../src/',
    ];
    
    foreach ($possiblePaths as $dir) {
        $dir = realpath($dir);
        if ($dir && is_dir($dir)) {
            $srcDir = $dir;
            break;
        }
    }
}

$appPy = $srcDir . DIRECTORY_SEPARATOR . 'app.py';

// Kiểm tra file app.py có tồn tại không
if (!file_exists($appPy)) {
    echo json_encode([
        'error' => 'File app.py not found',
        'searched_path' => $appPy,
        'src_dir' => $srcDir
    ], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
    exit();
}

switch ($action) {
    case 'check':
        // Chỉ kiểm tra status
        $result = checkStreamlitStatus();
        echo json_encode($result, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
        break;
        
    case 'start':
        // Start Streamlit server
        $result = startStreamlit($srcDir, $appPy);
        echo json_encode($result, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
        break;
        
    case 'check_and_start':
        // Kiểm tra và tự động start nếu cần
        $status = checkStreamlitStatus();
        if (!$status['running']) {
            $result = startStreamlit($srcDir, $appPy);
            echo json_encode($result, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
        } else {
            echo json_encode($status, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
        }
        break;
        
    default:
        echo json_encode(['error' => 'Invalid action']);
}

/**
 * Kiểm tra Streamlit server đã chạy chưa
 */
function checkStreamlitStatus() {
    // Kiểm tra port 8501 có đang được sử dụng không
    $connection = @fsockopen('localhost', 8501, $errno, $errstr, 1);
    
    if ($connection) {
        fclose($connection);
        return [
            'running' => true,
            'status' => 'active',
            'message' => 'Streamlit server đang chạy',
            'url' => 'http://localhost:8501'
        ];
    } else {
        return [
            'running' => false,
            'status' => 'stopped',
            'message' => 'Streamlit server chưa chạy',
            'url' => null
        ];
    }
}

/**
 * Khởi động Streamlit server ở background
 */
function startStreamlit($srcDir, $appPy) {
    // Kiểm tra lại status trước khi start
    $currentStatus = checkStreamlitStatus();
    if ($currentStatus['running']) {
        return [
            'success' => true,
            'already_running' => true,
            'message' => 'Streamlit server đã đang chạy',
            'url' => 'http://localhost:8501'
        ];
    }
    
    // Trên Windows, sử dụng PowerShell để start process ở background
    $os = strtoupper(substr(PHP_OS, 0, 3));
    
    if ($os === 'WIN') {
        // Windows: Sử dụng PowerShell script
        $psScript = $srcDir . DIRECTORY_SEPARATOR . 'start_streamlit_background.ps1';
        
        // Nếu PowerShell script không tồn tại, tạo command đơn giản
        if (file_exists($psScript)) {
            $srcDirEscaped = escapeshellarg($srcDir);
            $command = "powershell -NoProfile -ExecutionPolicy Bypass -File " . escapeshellarg($psScript) . " -WorkingDir $srcDirEscaped -Port 8501";
        } else {
            // Fallback: Sử dụng Start-Process trực tiếp
            $srcDirEscaped = escapeshellarg($srcDir);
            $appPyEscaped = escapeshellarg($appPy);
            $command = "powershell -NoProfile -ExecutionPolicy Bypass -Command \"Start-Process -FilePath 'streamlit' -ArgumentList 'run', $appPyEscaped, '--server.headless', 'true', '--server.port', '8501', '--server.address', 'localhost' -WorkingDirectory $srcDirEscaped -WindowStyle Hidden\"";
        }
        
        // Chạy command ở background
        // Sử dụng start /B để chạy ở background trên Windows
        $command = "start /B \"\" " . $command . " >nul 2>&1";
        
        // Execute command
        exec($command, $output, $returnCode);
        
        // Đợi một chút để server khởi động
        sleep(3);
        
        // Kiểm tra lại sau khi start
        $newStatus = checkStreamlitStatus();
        
        if ($newStatus['running']) {
            return [
                'success' => true,
                'message' => 'Đã khởi động Streamlit server thành công',
                'url' => 'http://localhost:8501',
                'pid' => null, // Trên Windows khó lấy PID khi chạy background
                'status' => $newStatus
            ];
        } else {
            return [
                'success' => false,
                'message' => 'Không thể khởi động Streamlit server. Vui lòng kiểm tra lại.',
                'error' => 'Server không phản hồi sau khi khởi động',
                'command_executed' => $command,
                'return_code' => $returnCode
            ];
        }
    } else {
        // Linux/Mac: Sử dụng nohup hoặc &
        $command = "cd " . escapeshellarg($srcDir) . " && nohup streamlit run app.py --server.headless true --server.port 8501 --server.address localhost > /dev/null 2>&1 &";
        exec($command, $output, $returnCode);
        
        sleep(3);
        
        $newStatus = checkStreamlitStatus();
        
        if ($newStatus['running']) {
            return [
                'success' => true,
                'message' => 'Đã khởi động Streamlit server thành công',
                'url' => 'http://localhost:8501',
                'status' => $newStatus
            ];
        } else {
            return [
                'success' => false,
                'message' => 'Không thể khởi động Streamlit server',
                'error' => 'Server không phản hồi sau khi khởi động'
            ];
        }
    }
}

