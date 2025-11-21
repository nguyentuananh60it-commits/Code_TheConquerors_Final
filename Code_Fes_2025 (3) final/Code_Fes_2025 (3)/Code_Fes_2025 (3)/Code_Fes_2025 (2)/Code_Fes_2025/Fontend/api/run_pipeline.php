<?php
/**
 * API chạy Python Pipeline
 * Thực thi script Python để xử lý đối soát
 */

session_start();
require_once '../db.php';

header('Content-Type: application/json');

// Kiểm tra đăng nhập
if (!isset($_SESSION['logged_in']) || $_SESSION['logged_in'] !== true) {
    echo json_encode(['error' => 'Unauthorized', 'step' => 'auth']);
    exit();
}

// Kiểm tra quyền (chỉ admin và user)
$userRole = $_SESSION['user_role'] ?? 'user';
if ($userRole === 'manager') {
    echo json_encode(['error' => 'Permission denied. Manager cannot run pipeline.', 'step' => 'permission']);
    exit();
}

// Đường dẫn đến thư mục Python - tìm thư mục src/ chứa run_full_pipeline.py
// Từ Fontend/api/ -> lên 2 cấp -> vào src/
$currentDir = realpath(__DIR__); // Fontend/api/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root (Code_Fes_2025)
$srcDir = $rootDir . DIRECTORY_SEPARATOR . 'src';
$mainScript = $srcDir . DIRECTORY_SEPARATOR . 'run_full_pipeline.py';

// Kiểm tra và tìm đường dẫn đúng nếu không tìm thấy
if (!file_exists($mainScript)) {
    // Thử các đường dẫn khác
    $possiblePaths = [
        $srcDir,
        __DIR__ . '/../../src/',
        __DIR__ . '/../../../src/',
        dirname(__DIR__) . '/../src/',
    ];
    
    foreach ($possiblePaths as $dir) {
        $dir = realpath($dir);
        if ($dir && is_dir($dir)) {
            $scriptPath = $dir . DIRECTORY_SEPARATOR . 'run_full_pipeline.py';
            if (file_exists($scriptPath)) {
                $srcDir = $dir;
                $rootDir = dirname($dir);
                $mainScript = $scriptPath;
                break;
            }
        }
    }
}

// Kiểm tra lại sau khi tìm
if (!file_exists($mainScript)) {
    echo json_encode([
        'error' => 'Python backend not found',
        'step' => 'setup',
        'message' => 'Không tìm thấy file run_full_pipeline.py trong thư mục src/.',
        'expected_path' => $mainScript,
        'current_dir' => __DIR__,
        'checked_root' => $rootDir ?? 'not found',
        'checked_src' => $srcDir ?? 'not found'
    ], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);
    exit();
}

// Đảm bảo rootDir là thư mục gốc chứa src/ và Fontend/
$rootDir = realpath($rootDir);
$srcDir = realpath($srcDir);
$mainScript = realpath($mainScript);

// Đường dẫn đến data và output - từ thư mục root
$dataDir = $rootDir . DIRECTORY_SEPARATOR . 'Fontend' . DIRECTORY_SEPARATOR . 'data' . DIRECTORY_SEPARATOR;
$outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

// Kiểm tra file đã upload chưa
$bankFile = $dataDir . 'bank_stmt.csv';
$glFile = $dataDir . 'gl_entries.csv';

if (!file_exists($bankFile) || !file_exists($glFile)) {
    echo json_encode([
        'error' => 'Files not found',
        'step' => 'validation',
        'message' => 'Vui lòng upload file Bank Statement và GL Transactions trước.'
    ]);
    exit();
}

// Tạo thư mục output nếu chưa có
if (!is_dir($outputDir)) {
    mkdir($outputDir, 0777, true);
}

// Lấy action từ request
$input = json_decode(file_get_contents('php://input'), true);
$action = $input['action'] ?? 'start';

// Xử lý theo action
switch ($action) {
    case 'start':
        // Bắt đầu chạy pipeline
        $result = startPipeline($rootDir, $srcDir, $mainScript, $dataDir, $outputDir);
        echo json_encode($result);
        break;
        
    case 'status':
        // Kiểm tra trạng thái
        $result = checkStatus($outputDir);
        echo json_encode($result);
        break;
        
    default:
        echo json_encode(['error' => 'Invalid action']);
}

/**
 * Bắt đầu chạy pipeline
 */
function startPipeline($rootDir, $srcDir, $mainScript, $dataDir, $outputDir) {
    // Tìm Python executable
    $pythonCmd = findPythonCommand();
    
    if (!$pythonCmd) {
        return [
            'error' => 'Python not found',
            'step' => 'setup',
            'message' => 'Không tìm thấy Python. Vui lòng cài đặt Python 3.8+',
            'suggestion' => 'Tải Python tại: https://www.python.org/downloads/'
        ];
    }
    
    if (!file_exists($mainScript)) {
        return [
            'error' => 'Script not found',
            'step' => 'setup',
            'message' => 'Không tìm thấy script run_full_pipeline.py',
            'expected_path' => $mainScript
        ];
    }
    
    // Tạo thư mục output nếu chưa có
    if (!is_dir($outputDir)) {
        mkdir($outputDir, 0777, true);
    }
    
    // Tạo file log
    $logFile = $outputDir . 'pipeline_log_' . date('YmdHis') . '.txt';
    
    // Loại bỏ dấu ngoặc kép thừa từ pythonCmd nếu có
    $pythonCmdClean = trim($pythonCmd, '"\'');
    
    // Chạy Python script TRỰC TIẾP trong môi trường (không qua terminal/batch file)
    // Sử dụng start /B trên Windows hoặc nohup trên Linux để chạy background
    
    // Chuẩn bị environment variables
    $env = $_ENV;
    $env['PYTHONIOENCODING'] = 'utf-8';
    $env['PYTHONUNBUFFERED'] = '1';  // Disable Python output buffering
    
    // Tạo log file với header
    $logHandle = fopen($logFile, 'w');
    if (!$logHandle) {
        return [
            'error' => 'Cannot create log file',
            'step' => 'setup',
            'message' => 'Không thể tạo file log',
            'log_file' => $logFile
        ];
    }
    
    // Ghi header vào log
    fwrite($logHandle, "=== PIPELINE STARTED ===\n");
    fwrite($logHandle, "Time: " . date('Y-m-d H:i:s') . "\n");
    fwrite($logHandle, "Python: $pythonCmdClean\n");
    fwrite($logHandle, "Script: $mainScript\n");
    fwrite($logHandle, "Working Dir: $rootDir\n");
    fwrite($logHandle, "=======================\n\n");
    fclose($logHandle);
    
    // Trên Windows - chạy trực tiếp với start /B (không qua batch file)
    if (strtoupper(substr(PHP_OS, 0, 3)) === 'WIN') {
        // Normalize đường dẫn cho Windows
        $rootDirWin = str_replace('/', '\\', $rootDir);
        $mainScriptWin = str_replace('/', '\\', $mainScript);
        $logFileWin = str_replace('/', '\\', $logFile);
        $pythonCmdWin = str_replace('/', '\\', $pythonCmdClean);
        
        // Tạo command để chạy Python script trong background
        // Sử dụng cách đơn giản: tạo file batch tạm thời và chạy nó
        $batchFile = $outputDir . 'run_pipeline_' . time() . '_' . rand(1000, 9999) . '.bat';
        $batchFileWin = str_replace('/', '\\', $batchFile);
        
        // Tạo nội dung batch file
        $batchContent = "@echo off\r\n";
        $batchContent .= "chcp 65001 >nul\r\n";
        $batchContent .= "cd /d \"" . $rootDirWin . "\"\r\n";
        $batchContent .= "set PYTHONIOENCODING=utf-8\r\n";
        $batchContent .= "set PYTHONUNBUFFERED=1\r\n";
        $batchContent .= "\"" . $pythonCmdWin . "\" \"" . $mainScriptWin . "\" >> \"" . $logFileWin . "\" 2>&1\r\n";
        
        // Ghi batch file
        file_put_contents($batchFile, $batchContent);
        
        // Chạy batch file trong background với start /MIN (minimized)
        $fullCommand = 'start /MIN "" "' . $batchFileWin . '"';
        
        // Chạy command (không đợi kết quả)
        $handle = @popen($fullCommand, 'r');
        if ($handle) {
            pclose($handle);
        } else {
            // Fallback: Thử cách khác
            exec($fullCommand . ' >nul 2>&1', $output, $returnCode);
        }
        
    } else {
        // Linux/Unix - chạy trực tiếp với nohup
        $cmdLine = sprintf(
            'cd %s && PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1 nohup %s %s >> %s 2>&1 & echo $!',
            escapeshellarg($rootDir),
            escapeshellarg($pythonCmdClean),
            escapeshellarg($mainScript),
            escapeshellarg($logFile)
        );
        
        $output = [];
        $returnCode = 0;
        exec($cmdLine, $output, $returnCode);
    }
    
    // Lưu thông tin vào session
    $_SESSION['pipeline_running'] = true;
    $_SESSION['pipeline_start_time'] = time();
    $_SESSION['pipeline_log_file'] = $logFile;
    $_SESSION['pipeline_root_dir'] = $rootDir;
    
    // Đợi một chút để process khởi động và file log được tạo
    sleep(2); // Đợi 2 giây để đảm bảo process đã khởi động
    
    // Kiểm tra file log đã được tạo chưa
    $logExists = file_exists($logFile);
    $batchExists = isset($batchFile) ? file_exists($batchFile) : false;
    
    // Kiểm tra progress file có được tạo không (sau khi script bắt đầu)
    $progressFile = $outputDir . 'progress.json';
    $progressExists = file_exists($progressFile);
    
    // Đọc một phần log file nếu có để kiểm tra
    $logPreview = '';
    $logSize = 0;
    if ($logExists && filesize($logFile) > 0) {
        $logSize = filesize($logFile);
        $logHandle = fopen($logFile, 'r');
        if ($logHandle) {
            $logPreview = fread($logHandle, 1000); // Đọc 1000 ký tự đầu
            fclose($logHandle);
        }
    }
    
    // Kiểm tra xem có process Python đang chạy không (trên Windows)
    $processRunning = false;
    if (strtoupper(substr(PHP_OS, 0, 3)) === 'WIN') {
        exec('tasklist /FI "IMAGENAME eq python.exe" 2>NUL', $taskOutput);
        $processRunning = !empty($taskOutput) && count($taskOutput) > 1;
    } else {
        exec('ps aux | grep python | grep -v grep', $taskOutput);
        $processRunning = !empty($taskOutput);
    }
    
    return [
        'success' => true,
        'step' => 'started',
        'message' => 'Pipeline đã bắt đầu chạy. Kiểm tra log file để theo dõi tiến trình.',
        'log_file' => basename($logFile),
        'log_path' => $logFile,
        'log_exists' => $logExists,
        'log_preview' => $logPreview,
        'log_size' => $logSize,
        'progress_file' => basename($progressFile),
        'progress_exists' => $progressExists,
        'python_cmd' => $pythonCmdClean,
        'script' => basename($mainScript),
        'script_path' => $mainScript,
        'root_dir' => $rootDir,
        'data_dir' => $dataDir,
        'output_dir' => $outputDir,
        'batch_file' => isset($batchFile) ? basename($batchFile) : null,
        'batch_exists' => $batchExists,
        'command_executed' => isset($fullCommand) ? $fullCommand : (isset($cmdLine) ? $cmdLine : 'N/A'),
        'process_running' => $processRunning,
        'debug_info' => [
            'python_found' => !empty($pythonCmd),
            'script_exists' => file_exists($mainScript),
            'output_dir_writable' => is_writable($outputDir),
            'root_dir_exists' => is_dir($rootDir),
            'data_dir_exists' => is_dir($dataDir),
            'log_file_writable' => is_writable(dirname($logFile))
        ]
    ];
}

/**
 * Kiểm tra trạng thái pipeline
 */
function checkStatus($outputDir) {
    // Đọc file progress.json nếu có (từ Python script) - ƯU TIÊN
    $progressFile = $outputDir . 'progress.json';
    if (file_exists($progressFile)) {
        $progressContent = file_get_contents($progressFile);
        $progressData = json_decode($progressContent, true);
        
        if ($progressData && isset($progressData['progress'])) {
            // Kiểm tra xem đã hoàn thành chưa
            $progress = floatval($progressData['progress']);
            $isCompleted = $progress >= 100;
            
            if ($isCompleted) {
                $_SESSION['pipeline_running'] = false;
                // Đảm bảo file reconcile_result.csv đã tồn tại
                // Chỉ cập nhật database một lần
                if (file_exists($outputDir . 'reconcile_result.csv') && 
                    !isset($_SESSION['pipeline_completed_updated'])) {
                    updateHistoryOnComplete($outputDir);
                    $_SESSION['pipeline_completed_updated'] = true;
                }
            }

            return [
                'success' => true,
                'progress' => $progress,
                'step' => $progressData['message'] ?? 'Đang xử lý...',
                'current_step' => $progressData['step'] ?? 0,
                'total_steps' => $progressData['total_steps'] ?? 12,
                'timestamp' => $progressData['timestamp'] ?? date('Y-m-d H:i:s'),
                'running' => $_SESSION['pipeline_running'] ?? (!$isCompleted),
                'source' => 'progress_file',
                'completed' => $isCompleted,
                'reconcile_result_exists' => file_exists($outputDir . 'reconcile_result.csv')
            ];
        }
    }

    // Fallback: Kiểm tra file kết quả từ các bước pipeline (12 bước)
    // Mỗi bước tạo file output riêng, dựa vào đó để tính progress
    $resultFiles = [
        'reconcile_result.csv',  // Bước 11 - File cuối cùng quan trọng nhất
        'kpi_log.csv',  // Bước 10
        'gold_layer_output.json',  // Bước 9
        'silver_candidates.csv',  // Bước 8
        'adjusted_pairs.csv',  // Bước 7
        'matched_pairs.csv',  // Bước 6
        'scored_candidates_full.csv',  // Bước 5
        'candidate_pairs.csv',  // Bước 4
        'bank_fx.csv',  // Bước 3
        'bank_clean.csv',  // Bước 2
        'DQ_report.csv',  // Bước 1
    ];

    $completedFiles = [];
    $totalFiles = count($resultFiles);

    foreach ($resultFiles as $file) {
        if (file_exists($outputDir . $file)) {
            $completedFiles[] = $file;
        }
    }

    // Tính progress dựa trên số file đã tạo
    // Mỗi file tương ứng với ~9% progress (100% / 11 files, nhưng có 12 bước)
    $progress = min(100, (count($completedFiles) / $totalFiles) * 100);

    // Đọc log file nếu có để lấy thông tin chi tiết
    $logContent = '';
    $lastLogLines = [];
    if (isset($_SESSION['pipeline_log_file']) && file_exists($_SESSION['pipeline_log_file'])) {
        $logContent = file_get_contents($_SESSION['pipeline_log_file']);
        $logLines = explode("\n", $logContent);
        $lastLogLines = array_slice($logLines, -10); // Lấy 10 dòng cuối
        $logContent = implode("\n", $lastLogLines);
    }

    // Xác định step hiện tại dựa trên file và log
    $numFiles = count($completedFiles);
    $currentStep = '🔄 Đang khởi động pipeline...';
    
    // Kiểm tra trong log để biết bước nào đang chạy
    foreach (array_reverse($lastLogLines) as $line) {
        if (strpos($line, 'Bước') !== false || strpos($line, '🚀') !== false) {
            // Lấy tên bước từ log
            $currentStep = trim($line);
            break;
        }
    }
    
    // Nếu có file kết quả cuối cùng (reconcile_result.csv), pipeline đã hoàn thành
    $reconcileResultExists = file_exists($outputDir . 'reconcile_result.csv');
    // Kiểm tra cả kpi_summary.json và kpi_metrics.json (fallback)
    $kpiSummaryExists = file_exists($outputDir . 'kpi_summary.json') || 
                        file_exists($outputDir . 'kpi_metrics.json') ||
                        file_exists($outputDir . 'kpi_log.csv');
    
    // Nếu có reconcile_result.csv, coi như pipeline đã hoàn thành (bước 11 đã tạo file này)
    // Bước 12 (audit) có thể chưa tạo kpi_summary.json nhưng reconcile_result.csv là đủ
    if ($reconcileResultExists) {
        // Pipeline đã hoàn thành (ít nhất là bước 11)
        $currentStep = '🎉 Pipeline đã hoàn thành!';
        $progress = 100;
        $_SESSION['pipeline_running'] = false;

        // Cập nhật database khi hoàn thành (chỉ một lần)
        if (!isset($_SESSION['pipeline_completed_updated'])) {
            updateHistoryOnComplete($outputDir);
            $_SESSION['pipeline_completed_updated'] = true;
        }
    } elseif ($numFiles > 0) {
        // Có một số file nhưng chưa hoàn thành
        $currentStep = sprintf('🔄 Đang xử lý... (%d/%d bước)', $numFiles, $totalFiles);
        // Ước tính progress dựa trên số file đã tạo
        // File cuối cùng (reconcile_result.csv) = 100%, các file khác = progress tương ứng
        if ($reconcileResultExists) {
            $progress = 95; // Gần hoàn thành
        } else {
            $progress = min(90, ($numFiles / $totalFiles) * 90); // Tối đa 90% cho đến khi có reconcile_result.csv
        }
    } else {
        $progress = 0;
        $currentStep = '🔄 Đang khởi động pipeline...';
    }

    return [
        'success' => true,
        'progress' => round($progress, 2),
        'step' => $currentStep,
        'current_step' => $numFiles,
        'total_steps' => $totalFiles,
        'completed_files' => $completedFiles,
        'total_files' => $totalFiles,
        'log' => $logContent,
        'running' => $_SESSION['pipeline_running'] ?? ($progress < 100),
        'source' => 'file_check',
        'completed' => $progress >= 100,
        'reconcile_result_exists' => $reconcileResultExists,
        'timestamp' => date('Y-m-d H:i:s')
    ];
}

/**
 * Tìm Python command
 */
function findPythonCommand() {
    $commands = ['python', 'python3', 'py'];
    
    foreach ($commands as $cmd) {
        // Test command
        exec("$cmd --version 2>&1", $output, $returnCode);
        if ($returnCode === 0) {
            return $cmd;
        }
    }
    
    // Thử tìm Python trong các đường dẫn phổ biến trên Windows
    if (strtoupper(substr(PHP_OS, 0, 3)) === 'WIN') {
        $paths = [
            'C:\\Python39\\python.exe',
            'C:\\Python38\\python.exe',
            'C:\\Python310\\python.exe',
            'C:\\Python311\\python.exe',
            'C:\\Users\\' . get_current_user() . '\\AppData\\Local\\Programs\\Python\\Python39\\python.exe',
            'C:\\Users\\' . get_current_user() . '\\AppData\\Local\\Programs\\Python\\Python310\\python.exe',
            'C:\\Users\\' . get_current_user() . '\\AppData\\Local\\Programs\\Python\\Python311\\python.exe',
        ];
        
        foreach ($paths as $path) {
            if (file_exists($path)) {
                return '"' . $path . '"';
            }
        }
    }

    return null;
}

/**
 * Cập nhật lịch sử khi pipeline hoàn thành
 */
function updateHistoryOnComplete($outputDir) {
    global $conn;

    // Đọc KPI metrics - thử nhiều file
    $kpiData = null;
    
    // Thử đọc từ JSON files trước
    $jsonFiles = ['kpi_summary.json', 'kpi_metrics.json'];
    foreach ($jsonFiles as $jsonFile) {
        $kpiPath = $outputDir . $jsonFile;
        if (file_exists($kpiPath)) {
            $kpiData = json_decode(file_get_contents($kpiPath), true);
            if ($kpiData && !empty($kpiData)) {
                break;
            }
        }
    }
    
    // Nếu không có JSON, thử đọc từ CSV (kpi_log.csv)
    if (!$kpiData && file_exists($outputDir . 'kpi_log.csv')) {
        $csvFile = fopen($outputDir . 'kpi_log.csv', 'r');
        if ($csvFile) {
            $headers = fgetcsv($csvFile);
            $lastRow = null;
            while (($row = fgetcsv($csvFile)) !== false) {
                $lastRow = $row;
            }
            fclose($csvFile);
            
            if ($lastRow && $headers) {
                $kpiData = array_combine($headers, $lastRow);
                // Chuyển đổi các giá trị số
                foreach ($kpiData as $key => $value) {
                    if (is_numeric($value)) {
                        $kpiData[$key] = floatval($value);
                    }
                }
            }
        }
    }
    
    // Nếu vẫn không có KPI data, đọc từ reconcile_result.csv để tính toán
    if (!$kpiData && file_exists($outputDir . 'reconcile_result.csv')) {
        $csvFile = fopen($outputDir . 'reconcile_result.csv', 'r');
        if ($csvFile) {
            $headers = fgetcsv($csvFile);
            $totalRows = 0;
            $matchedRows = 0;
            $unmatchedBankRows = 0;
            $unmatchedGLRows = 0;
            
            $statusIndex = array_search('match_status', $headers);
            $bankRefIndex = array_search('bank_ref', $headers);
            $glDocIndex = array_search('gl_doc', $headers);
            
            // Tính max index cần thiết (chỉ tính các index hợp lệ)
            $maxIndex = -1;
            if ($statusIndex !== false) $maxIndex = max($maxIndex, $statusIndex);
            if ($bankRefIndex !== false) $maxIndex = max($maxIndex, $bankRefIndex);
            if ($glDocIndex !== false) $maxIndex = max($maxIndex, $glDocIndex);
            
            while (($row = fgetcsv($csvFile)) !== false) {
                if (empty($row) || ($maxIndex >= 0 && count($row) <= $maxIndex)) {
                    continue;
                }
                
                $totalRows++;
                if ($statusIndex !== false && isset($row[$statusIndex])) {
                    $status = strtoupper(trim($row[$statusIndex]));
                    if ($status === 'MATCHED') {
                        $matchedRows++;
                    } elseif ($status === 'UNMATCHED') {
                        // Kiểm tra xem là bank hay GL unmatched
                        if ($bankRefIndex !== false && isset($row[$bankRefIndex]) && !empty(trim($row[$bankRefIndex]))) {
                            if ($glDocIndex === false || !isset($row[$glDocIndex]) || empty(trim($row[$glDocIndex]))) {
                                $unmatchedBankRows++;
                            }
                        }
                        if ($glDocIndex !== false && isset($row[$glDocIndex]) && !empty(trim($row[$glDocIndex]))) {
                            if ($bankRefIndex === false || !isset($row[$bankRefIndex]) || empty(trim($row[$bankRefIndex]))) {
                                $unmatchedGLRows++;
                            }
                        }
                    }
                }
            }
            fclose($csvFile);
            
            $kpiData = [
                'Auto-match count' => $matchedRows,
                'Matched' => $matchedRows,
                'total_matched' => $matchedRows,
                'Unmatched bank count' => $unmatchedBankRows,
                'Unmatched GL count' => $unmatchedGLRows,
                'total_unmatched_bank' => $unmatchedBankRows,
                'total_unmatched_gl' => $unmatchedGLRows,
                'Auto-match rate' => $totalRows > 0 ? ($matchedRows / $totalRows) : 0,
                'auto_match_rate' => $totalRows > 0 ? ($matchedRows / $totalRows) : 0,
                'Total Pairs' => $totalRows
            ];
        }
    }
    
    // Nếu vẫn không có KPI data, sử dụng giá trị mặc định
    if (!$kpiData) {
        $kpiData = [
            'Auto-match count' => 0,
            'Matched' => 0,
            'total_matched' => 0,
            'Unmatched bank count' => 0,
            'Unmatched GL count' => 0,
            'total_unmatched_bank' => 0,
            'total_unmatched_gl' => 0,
            'Auto-match rate' => 0,
            'auto_match_rate' => 0,
            'Total Pairs' => 0
        ];
    }

    // Lấy các metrics từ kpiData với nhiều tên key khác nhau
    $totalMatched = $kpiData['Auto-match count'] ?? 
                    $kpiData['Matched'] ?? 
                    $kpiData['total_matched'] ?? 
                    0;
    
    $matchRate = $kpiData['Auto-match rate'] ?? 
                 $kpiData['auto_match_rate'] ?? 
                 0;
    
    // Xử lý matchRate nếu là chuỗi phần trăm
    if (is_string($matchRate)) {
        $matchRate = floatval(str_replace(['%', ','], '', $matchRate));
        if ($matchRate > 1) {
            $matchRate = $matchRate / 100; // Chuyển từ phần trăm sang decimal
        }
    }
    
    // Tính total unmatched
    $totalUnmatched = 0;
    if (isset($kpiData['Unmatched bank count'])) {
        $totalUnmatched += floatval($kpiData['Unmatched bank count']);
    }
    if (isset($kpiData['Unmatched GL count'])) {
        $totalUnmatched += floatval($kpiData['Unmatched GL count']);
    }
    if ($totalUnmatched == 0) {
        $totalUnmatched = (floatval($kpiData['total_unmatched_bank'] ?? 0)) + 
                          (floatval($kpiData['total_unmatched_gl'] ?? 0));
    }

    // Tính thời gian xử lý
    $startTime = $_SESSION['pipeline_start_time'] ?? time();
    $duration = time() - $startTime;

    // Cập nhật record mới nhất của user
    $userId = $_SESSION['user_id'] ?? 0;

    $sql = "UPDATE reconcile_history
            SET status = 'completed',
                processed_at = NOW(),
                result_summary = ?
            WHERE user_id = ?
            AND status = 'uploaded'
            ORDER BY created_at DESC
            LIMIT 1";

    $resultSummary = json_encode([
        'total_matched' => $totalMatched,
        'total_unmatched' => $totalUnmatched,
        'match_rate' => $matchRate,
        'duration_seconds' => $duration,
        'kpi' => $kpiData
    ]);

    $stmt = $conn->prepare($sql);
    if ($stmt) {
        $stmt->bind_param('si', $resultSummary, $userId);
        $stmt->execute();
        $stmt->close();
    }
}
?>

