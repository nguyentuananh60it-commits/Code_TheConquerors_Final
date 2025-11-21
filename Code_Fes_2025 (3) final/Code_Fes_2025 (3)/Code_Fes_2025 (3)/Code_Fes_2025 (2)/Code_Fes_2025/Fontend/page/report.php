<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập
checkPagePermission();

$username = getUsername();

// Đọc kết quả từ Python output - tìm thư mục output
// Từ Fontend/page/ -> lên Fontend/ -> lên root -> vào output/
$currentDir = realpath(__DIR__); // Fontend/page/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root (Code_Fes_2025)
$outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

// Kiểm tra và tìm đường dẫn đúng nếu không tìm thấy
if (!is_dir($outputDir)) {
    // Thử các đường dẫn khác
    $possibleOutputDirs = [
        $outputDir,
        __DIR__ . '/../../../output/',
        __DIR__ . '/../../output/',
        __DIR__ . '/../output/',
        realpath(__DIR__ . '/../../..') . '/output/',
        realpath(__DIR__ . '/../../') . '/output/',
    ];
    
    foreach ($possibleOutputDirs as $dir) {
        $dir = realpath($dir);
        if ($dir && is_dir($dir)) {
            $outputDir = $dir . DIRECTORY_SEPARATOR;
            break;
        }
    }
}

// Đảm bảo outputDir có DIRECTORY_SEPARATOR ở cuối
if ($outputDir && substr($outputDir, -1) !== DIRECTORY_SEPARATOR) {
    $outputDir .= DIRECTORY_SEPARATOR;
}

// Khởi tạo biến
$reconcileData = [];
$unmatchedBankData = [];
$unmatchedGLData = [];
$discrepanciesData = [];
$summaryData = null;
$kpiData = [];
$kpiJson = null;

if ($outputDir) {
    // Ưu tiên: Đọc reconcile_result.csv từ thư mục logs gần nhất
    $reconcileFile = null;
    
    // Tìm thư mục logs và lấy file reconcile_result.csv gần nhất
    $possibleLogsDirs = [
        dirname($outputDir) . DIRECTORY_SEPARATOR . 'logs' . DIRECTORY_SEPARATOR,
        __DIR__ . '/../../logs/',
        __DIR__ . '/../../../logs/',
        __DIR__ . '/../../../../logs/',
        __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/logs/',
        __DIR__ . '/../../../../Code_Fes_2025 (2)/Code_Fes_2025/logs/'
    ];
    
    $logsDir = null;
    foreach ($possibleLogsDirs as $dir) {
        if (is_dir($dir)) {
            $logsDir = $dir;
            break;
        }
    }
    
    // Tìm file reconcile_result.csv gần nhất trong logs
    if ($logsDir && is_dir($logsDir)) {
        $logDirs = [];
        $dirs = scandir($logsDir);
        foreach ($dirs as $dir) {
            if ($dir !== '.' && $dir !== '..' && is_dir($logsDir . $dir)) {
                $reconcileInLog = $logsDir . $dir . DIRECTORY_SEPARATOR . 'reconcile_result.csv';
                if (file_exists($reconcileInLog)) {
                    $logDirs[] = $dir;
                }
            }
        }
        
        // Sắp xếp theo tên (giảm dần để lấy mới nhất)
        rsort($logDirs);
        
        if (!empty($logDirs)) {
            $latestLogDir = $logsDir . $logDirs[0] . DIRECTORY_SEPARATOR;
            $reconcileFile = $latestLogDir . 'reconcile_result.csv';
        }
    }
    
    // Fallback: Đọc từ output directory nếu không có trong logs
    if (!$reconcileFile || !file_exists($reconcileFile)) {
        $reconcileFile = $outputDir . 'reconcile_result.csv';
    }
    
    // Đọc reconcile_result.csv để hiển thị trong bảng chính
    if (file_exists($reconcileFile)) {
        // Mở file với encoding UTF-8
        $file = fopen($reconcileFile, 'r');
        if ($file) {
            // Bỏ qua BOM nếu có
            $bom = fread($file, 3);
            if ($bom !== "\xEF\xBB\xBF") {
                rewind($file);
            }
            
            $headers = fgetcsv($file);
            // Normalize header names (trim spaces)
            if ($headers) {
                $headers = array_map('trim', $headers);
            }
            
            // Đọc bank_fx.csv và gl_entries.csv để merge thêm thông tin (amount, date, etc.)
            $bankData = [];
            $glData = [];
            
            // Tìm data dir
            $dataDir = null;
            $possibleDataDirs = [
                dirname($outputDir) . DIRECTORY_SEPARATOR . 'Fontend' . DIRECTORY_SEPARATOR . 'data' . DIRECTORY_SEPARATOR,
                dirname($outputDir) . DIRECTORY_SEPARATOR . 'data' . DIRECTORY_SEPARATOR,
            ];
            
            foreach ($possibleDataDirs as $dir) {
                if (is_dir($dir)) {
                    $dataDir = $dir;
                    break;
                }
            }
            
            // Đọc bank_fx.csv nếu có (để lấy amount, date)
            $bankFxFile = $outputDir . 'bank_fx.csv';
            if (file_exists($bankFxFile)) {
                $bankFx = fopen($bankFxFile, 'r');
                if ($bankFx) {
                    // Bỏ qua BOM nếu có
                    $bom = fread($bankFx, 3);
                    if ($bom !== "\xEF\xBB\xBF") {
                        rewind($bankFx);
                    }
                    
                    $bankHeaders = fgetcsv($bankFx);
                    if ($bankHeaders) {
                        // Normalize header names (trim spaces)
                        $bankHeaders = array_map('trim', $bankHeaders);
                        
                        while (($row = fgetcsv($bankFx)) !== false) {
                            if (count($row) >= count($bankHeaders)) {
                                $bankRow = array_combine($bankHeaders, array_slice($row, 0, count($bankHeaders)));
                                // Normalize dữ liệu
                                foreach ($bankRow as $key => $value) {
                                    $bankRow[$key] = trim($value ?? '');
                                }
                                // Lưu theo ref_clean, root_ref để dễ merge
                                $refClean = $bankRow['ref_clean'] ?? '';
                                $rootRef = $bankRow['root_ref'] ?? '';
                                if (!empty($refClean)) {
                                    $bankData[$refClean] = $bankRow;
                                    // Cũng lưu với uppercase để dễ match
                                    $bankData[strtoupper($refClean)] = $bankRow;
                                }
                                // Lưu theo root_ref nếu khác với ref_clean
                                if (!empty($rootRef) && $rootRef !== $refClean) {
                                    $bankData[$rootRef] = $bankRow;
                                    $bankData[strtoupper($rootRef)] = $bankRow;
                                }
                            }
                        }
                    }
                    fclose($bankFx);
                }
            }
            
            // Đọc gl_entries.csv nếu có (để lấy amount, date)
            if ($dataDir && file_exists($dataDir . 'gl_entries.csv')) {
                $glFile = fopen($dataDir . 'gl_entries.csv', 'r');
                $glHeaders = fgetcsv($glFile);
                while (($row = fgetcsv($glFile)) !== false) {
                    if (count($row) >= count($glHeaders)) {
                        $glRow = array_combine($glHeaders, array_slice($row, 0, count($glHeaders)));
                        $docNo = trim($glRow['doc_no'] ?? '');
                        if (!empty($docNo)) {
                            $glData[$docNo] = $glRow;
                        }
                    }
                }
                fclose($glFile);
            }
            
            $totalCount = 0;
            $matchedCount = 0;
            $unmatchedCount = 0;
            
            while (($row = fgetcsv($file)) !== false) {
                // Bỏ qua dòng trống
                if (empty(array_filter($row))) {
                    continue;
                }
                
                // Đảm bảo số cột khớp với header (hoặc ít nhất là hợp lệ)
                if (count($row) >= count($headers)) {
                    // Chỉ lấy số cột bằng với số headers
                    $row = array_slice($row, 0, count($headers));
                    $data = array_combine($headers, $row);
                } elseif (count($row) > 0) {
                    // Nếu ít cột hơn, điền các cột còn lại bằng rỗng
                    $row = array_pad($row, count($headers), '');
                    $data = array_combine($headers, $row);
                } else {
                    continue;
                }
                
                // Normalize dữ liệu (trim spaces)
                foreach ($data as $key => $value) {
                    $data[$key] = trim($value ?? '');
                }
                
                // Đếm tổng số và phân loại
                $totalCount++;
                $matchStatus = strtoupper(trim($data['match_status'] ?? ''));
                $bankRef = trim($data['bank_ref'] ?? '');
                $glDoc = trim($data['gl_doc'] ?? '');
                
                // Merge thêm thông tin từ bank_fx và gl_entries
                // Thử match theo bank_ref trước, nếu không có thì thử các cách khác
                $bankInfo = null;
                if (!empty($bankRef)) {
                    // Thử match chính xác trước
                    $bankInfo = $bankData[$bankRef] ?? null;
                    // Thử với uppercase
                    if (!$bankInfo) {
                        $bankInfo = $bankData[strtoupper($bankRef)] ?? null;
                    }
                    // Thử với lowercase
                    if (!$bankInfo) {
                        $bankInfo = $bankData[strtolower($bankRef)] ?? null;
                    }
                    // Thử tìm với các biến thể khác (partial match)
                    if (!$bankInfo) {
                        foreach ($bankData as $key => $value) {
                            if (strcasecmp($key, $bankRef) === 0 || 
                                strcasecmp(trim($key), trim($bankRef)) === 0) {
                                $bankInfo = $value;
                                break;
                            }
                        }
                    }
                }
                
                $glInfo = null;
                if (!empty($glDoc)) {
                    // Thử match chính xác trước
                    $glInfo = $glData[$glDoc] ?? null;
                    // Thử với uppercase
                    if (!$glInfo) {
                        $glInfo = $glData[strtoupper($glDoc)] ?? null;
                    }
                    // Thử với lowercase
                    if (!$glInfo) {
                        $glInfo = $glData[strtolower($glDoc)] ?? null;
                    }
                }
            
                $rowData = [
                    // Các cột từ reconcile_result.csv
                    'bank_ref' => $bankRef,
                    'gl_doc' => $glDoc,
                    'match_score' => (isset($data['match_score']) && $data['match_score'] !== '' && is_numeric($data['match_score'])) ? floatval($data['match_score']) : null,
                    'match_status' => $matchStatus,
                    'match_type' => trim($data['match_type'] ?? ''),
                    'business_type' => trim($data['business_type'] ?? ''),
                    'explanation' => trim($data['explanation'] ?? ''),
                    'mismatch_type' => trim($data['mismatch_type'] ?? ''),
                    'note' => trim($data['note'] ?? ''),
                    'qa_status' => trim($data['qa_status'] ?? ''),
                    'f_text' => trim($data['f_text'] ?? ''),
                    '_priority' => isset($data['_priority']) && $data['_priority'] !== '' && is_numeric($data['_priority']) ? intval($data['_priority']) : null,
                    'source' => trim($data['source'] ?? 'CORE'),
                    // Thêm thông tin từ bank_fx.csv (merge để bổ sung)
                    'bank_amount' => '',
                    'bank_date' => '',
                    'bank_currency' => '',
                    'bank_desc' => '',
                    // Thêm thông tin từ gl_entries.csv (merge để bổ sung)
                    'gl_amount' => '',
                    'gl_date' => '',
                    'gl_currency' => '',
                    'gl_partner' => ''
                ];
                
                // Merge thông tin từ bank_fx
                if ($bankInfo) {
                    $rowData['bank_amount'] = isset($bankInfo['amount_vnd']) ? $bankInfo['amount_vnd'] : (isset($bankInfo['amount']) ? $bankInfo['amount'] : '');
                    $rowData['bank_date'] = $bankInfo['txn_date'] ?? '';
                    $rowData['bank_currency'] = $bankInfo['currency'] ?? '';
                    $rowData['bank_desc'] = $bankInfo['desc_clean'] ?? ($bankInfo['desc'] ?? '');
                }
                
                // Merge thông tin từ gl_entries
                if ($glInfo) {
                    $rowData['gl_amount'] = isset($glInfo['amount (VND)']) ? $glInfo['amount (VND)'] : (isset($glInfo['amount']) ? $glInfo['amount'] : '');
                    $rowData['gl_date'] = $glInfo['post_date'] ?? '';
                    $rowData['gl_currency'] = $glInfo['currency'] ?? '';
                    $rowData['gl_partner'] = $glInfo['partner'] ?? '';
                }
                
                if ($matchStatus === 'MATCH') {
                    $matchedCount++;
                    // Thêm vào reconcileData để hiển thị
                    $reconcileData[] = $rowData;
                } else {
                    // UNMATCHED - phân loại thành unmatched bank hoặc unmatched GL
                    $unmatchedCount++;
                    
                    // Phân loại: nếu có bank_ref nhưng không có gl_doc -> unmatched bank
                    // Nếu có gl_doc nhưng không có bank_ref -> unmatched GL
                    if (!empty($bankRef) && empty($glDoc)) {
                        // Unmatched Bank
                        $unmatchedBankData[] = $rowData;
                    } elseif (empty($bankRef) && !empty($glDoc)) {
                        // Unmatched GL
                        $unmatchedGLData[] = $rowData;
                    } elseif (!empty($bankRef) && !empty($glDoc)) {
                        // Cả hai đều có nhưng status là UNMATCHED - hiển thị ở cả hai (hoặc chỉ bank)
                        $unmatchedBankData[] = $rowData;
                    }
                    // Nếu cả hai đều rỗng, bỏ qua
                }
            }
            fclose($file);
        }
        
        // Tạo summary data từ reconcile_result.csv
        $matchRate = $totalCount > 0 ? ($matchedCount / $totalCount) * 100 : 0;
        $summaryData = [
            'total_transactions' => $totalCount,
            'matched' => $matchedCount,
            'unmatched' => $unmatchedCount,
            'match_rate' => $matchRate
        ];
    }

    // Ưu tiên: Lấy KPI từ thư mục logs gần nhất (sau khi xử lý pipeline)
    $kpiJson = null;
    $latestLogDir = null;
    
    // Tìm thư mục logs
    $possibleLogsDirs = [
        dirname($outputDir) . DIRECTORY_SEPARATOR . 'logs' . DIRECTORY_SEPARATOR,
        __DIR__ . '/../../logs/',
        __DIR__ . '/../../../logs/',
        __DIR__ . '/../../../../logs/',
        __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/logs/',
        __DIR__ . '/../../../../Code_Fes_2025 (2)/Code_Fes_2025/logs/'
    ];
    
    $logsDir = null;
    foreach ($possibleLogsDirs as $dir) {
        if (is_dir($dir)) {
            $logsDir = $dir;
            break;
        }
    }
    
    // Tìm thư mục logs gần nhất
    if ($logsDir && is_dir($logsDir)) {
        $logDirs = [];
        $dirs = scandir($logsDir);
        foreach ($dirs as $dir) {
            if ($dir !== '.' && $dir !== '..' && is_dir($logsDir . $dir)) {
                // Kiểm tra xem có file audit_log.json hoặc reconcile_summary.json không
                if (file_exists($logsDir . $dir . '/audit_log.json') || 
                    file_exists($logsDir . $dir . '/reconcile_summary.json')) {
                    $logDirs[] = $dir;
                }
            }
        }
        
        // Sắp xếp theo tên (tên thư mục có format YYYY-MM-DD_XXX, sắp xếp giảm dần để lấy mới nhất)
        rsort($logDirs);
        
        if (!empty($logDirs)) {
            $latestLogDir = $logsDir . $logDirs[0] . DIRECTORY_SEPARATOR;
            
            // Đọc từ audit_log.json (ưu tiên)
            $auditLogFile = $latestLogDir . 'audit_log.json';
            if (file_exists($auditLogFile)) {
                $auditLog = json_decode(file_get_contents($auditLogFile), true);
                if ($auditLog && isset($auditLog['kpi'])) {
                    // Chuyển đổi từ audit_log format sang format KPI
                    $kpiFromLog = $auditLog['kpi'];
                    $kpiJson = [
                        'metrics' => [
                            'Auto-match rate' => $auditLog['auto_match_rate'] ?? ($kpiFromLog['auto_match_rate'] ?? 0),
                            'Precision' => $auditLog['precision'] ?? ($kpiFromLog['Precision'] ?? 0),
                            'Recall' => $auditLog['recall'] ?? ($kpiFromLog['Recall'] ?? 0),
                            'Latency_500rows' => floatval(str_replace('s', '', $auditLog['latency'] ?? '0')),
                            'Recall@3' => $kpiFromLog['Recall@3'] ?? 0,
                            'Acceptance Rate' => $kpiFromLog['Acceptance Rate'] ?? 0,
                            'Throughput' => $kpiFromLog['Throughput'] ?? 0,
                            'Automation Health Score' => $kpiFromLog['Automation Health Score'] ?? 0
                        ],
                        'timestamp' => $auditLog['created_at'] ?? date('Y-m-d H:i:s'),
                        'total_bank' => $kpiFromLog['total_bank'] ?? $kpiFromLog['Total bank'] ?? 0,
                        'total_gl' => $kpiFromLog['total_gl'] ?? $kpiFromLog['Total GL'] ?? 0,
                        'total_matched' => $kpiFromLog['matched'] ?? $kpiFromLog['Matched'] ?? 0
                    ];
                }
            }
            
            // Nếu không có từ audit_log.json, thử đọc từ reconcile_summary.json
            if (!$kpiJson) {
                $summaryFile = $latestLogDir . 'reconcile_summary.json';
                if (file_exists($summaryFile)) {
                    $summary = json_decode(file_get_contents($summaryFile), true);
                    if ($summary && isset($summary['kpi'])) {
                        $kpiFromSummary = $summary['kpi'];
                        $kpiJson = [
                            'metrics' => [
                                'Auto-match rate' => $kpiFromSummary['auto_match_rate'] ?? 0,
                                'Precision' => $kpiFromSummary['Precision'] ?? 0,
                                'Recall' => $kpiFromSummary['Recall'] ?? 0,
                                'Latency_500rows' => $kpiFromSummary['Latency_500rows'] ?? 0,
                                'Recall@3' => $kpiFromSummary['Recall@3'] ?? 0,
                                'Acceptance Rate' => $kpiFromSummary['Acceptance Rate'] ?? 0,
                                'Throughput' => $kpiFromSummary['Throughput'] ?? 0,
                                'Automation Health Score' => $kpiFromSummary['Automation Health Score'] ?? 0
                            ],
                            'timestamp' => $summary['generated_at'] ?? date('Y-m-d H:i:s'),
                            'total_bank' => $kpiFromSummary['total_bank'] ?? $kpiFromSummary['Total bank'] ?? 0,
                            'total_gl' => $kpiFromSummary['total_gl'] ?? $kpiFromSummary['Total GL'] ?? 0,
                            'total_matched' => $kpiFromSummary['matched'] ?? $kpiFromSummary['Matched'] ?? 0
                        ];
                    }
                }
            }
        }
    }
    
    // Fallback: Đọc từ output directory nếu không có từ logs
    if (!$kpiJson) {
        $kpiFile = $outputDir . 'kpi_summary.json';
        if (!file_exists($kpiFile)) {
            $kpiFile = $outputDir . 'kpi_metrics.json';
        }
        
        if (file_exists($kpiFile)) {
            $kpiJson = json_decode(file_get_contents($kpiFile), true);
        }
    }
    
    if ($kpiJson) {

        // Cập nhật summary data nếu có KPI metrics
        if ($kpiJson) {
            // Lấy từ metrics nếu có (kpi_summary.json format)
            if (isset($kpiJson['metrics'])) {
                $metrics = $kpiJson['metrics'];
                $summaryData['total_transactions'] = $summaryData['total_transactions'] ?? 0;
                $summaryData['matched'] = $summaryData['matched'] ?? 0;
                $summaryData['unmatched'] = $summaryData['unmatched'] ?? 0;
                $summaryData['match_rate'] = ($metrics['Auto-match rate'] ?? 0) * 100;
                
                // Lấy từ reconcile_summary.json nếu có
                $reconcileSummaryFile = $outputDir . 'reconcile_summary.json';
                if (file_exists($reconcileSummaryFile)) {
                    $reconcileSummary = json_decode(file_get_contents($reconcileSummaryFile), true);
                    if ($reconcileSummary && isset($reconcileSummary['summary'])) {
                        $summaryData['total_transactions'] = $reconcileSummary['summary']['total_pairs'] ?? $summaryData['total_transactions'];
                        $summaryData['matched'] = $reconcileSummary['summary']['matched'] ?? $summaryData['matched'];
                        $summaryData['unmatched'] = $reconcileSummary['summary']['unmatched'] ?? $summaryData['unmatched'];
                        $summaryData['match_rate'] = ($reconcileSummary['summary']['auto_match_rate'] ?? 0) * 100;
                    }
                }
            } else {
                // Format cũ (kpi_metrics.json)
                $summaryData['total_transactions'] = $kpiJson['total_bank'] ?? $summaryData['total_transactions'];
                $summaryData['matched'] = $kpiJson['total_matched'] ?? $summaryData['matched'];
                $summaryData['unmatched'] = ($kpiJson['total_unmatched_bank'] ?? 0) + ($kpiJson['total_unmatched_gl'] ?? 0);
                $summaryData['match_rate'] = ($kpiJson['auto_match_rate'] ?? 0) * 100;
            }

            // Tạo KPI data array để hiển thị
            if (isset($kpiJson['metrics'])) {
                $metrics = $kpiJson['metrics'];
                $kpiData = [
                    'auto_match_rate' => ($metrics['Auto-match rate'] ?? 0) * 100,
                    'precision' => ($metrics['Precision'] ?? 0) * 100,
                    'recall' => ($metrics['Recall'] ?? 0) * 100,
                    'f1_score' => 0,
                    'latency_ms' => ($metrics['Latency_500rows'] ?? 0) * 1000,
                    'recall_at_3' => ($metrics['Recall@3'] ?? 0) * 100,
                    'acceptance_rate' => ($metrics['Acceptance Rate'] ?? 0) * 100,
                    'throughput' => $metrics['Throughput'] ?? 0,
                    'health_score' => ($metrics['Automation Health Score'] ?? 0) * 100,
                    'total_bank' => $summaryData['total_transactions'] ?? 0,
                    'total_gl' => $summaryData['total_transactions'] ?? 0,
                    'total_matched' => $summaryData['matched'] ?? 0,
                    'timestamp' => $kpiJson['timestamp'] ?? date('Y-m-d H:i:s')
                ];
                
                // Tính F1 score nếu có precision và recall
                if ($kpiData['precision'] > 0 && $kpiData['recall'] > 0) {
                    $kpiData['f1_score'] = 2 * ($kpiData['precision'] * $kpiData['recall']) / ($kpiData['precision'] + $kpiData['recall']);
                }
            } else {
                // Format cũ
                $kpiData = [
                    'auto_match_rate' => ($kpiJson['auto_match_rate'] ?? 0) * 100,
                    'precision' => ($kpiJson['precision'] ?? 0) * 100,
                    'recall' => ($kpiJson['recall'] ?? 0) * 100,
                    'f1_score' => ($kpiJson['f1_score'] ?? 0) * 100,
                    'latency_ms' => $kpiJson['latency_ms'] ?? 0,
                    'total_bank' => $kpiJson['total_bank'] ?? 0,
                    'total_gl' => $kpiJson['total_gl'] ?? 0,
                    'total_matched' => $kpiJson['total_matched'] ?? 0,
                    'timestamp' => $kpiJson['timestamp'] ?? date('Y-m-d H:i:s')
                ];
            }
        }
    }
    
    // Đọc reconcile_summary.json để lấy thêm thông tin nếu chưa có
    $reconcileSummaryFile = $outputDir . 'reconcile_summary.json';
    if (file_exists($reconcileSummaryFile)) {
        $reconcileSummary = json_decode(file_get_contents($reconcileSummaryFile), true);
        if ($reconcileSummary && isset($reconcileSummary['summary'])) {
            // Cập nhật summary data từ reconcile_summary.json (ưu tiên hơn)
            if (!isset($summaryData) || empty($summaryData['total_transactions'])) {
                $summaryData = $summaryData ?? [];
                $summaryData['total_transactions'] = $reconcileSummary['summary']['total_pairs'] ?? $summaryData['total_transactions'] ?? 0;
                $summaryData['matched'] = $reconcileSummary['summary']['matched'] ?? $summaryData['matched'] ?? 0;
                $summaryData['unmatched'] = $reconcileSummary['summary']['unmatched'] ?? $summaryData['unmatched'] ?? 0;
                $summaryData['match_rate'] = ($reconcileSummary['summary']['auto_match_rate'] ?? 0) * 100;
            }
            
            // Lấy KPI từ reconcile_summary nếu chưa có từ kpi_summary.json
            if (empty($kpiData) && isset($reconcileSummary['kpi_metrics'])) {
                $kpiData = [
                    'auto_match_rate' => 0,
                    'latency_ms' => 0,
                    'recall_at_3' => 0,
                    'acceptance_rate' => 0,
                    'throughput' => 0,
                    'health_score' => 0,
                    'total_bank' => $summaryData['total_transactions'] ?? 0,
                    'total_gl' => $summaryData['total_transactions'] ?? 0,
                    'total_matched' => $summaryData['matched'] ?? 0,
                    'timestamp' => $reconcileSummary['generated_at'] ?? date('Y-m-d H:i:s')
                ];
                
                foreach ($reconcileSummary['kpi_metrics'] as $key => $value) {
                    if (is_array($value) && isset($value['value'])) {
                        $val = is_numeric($value['value']) ? floatval($value['value']) : 0;
                        $keyLower = strtolower(str_replace([' ', '-', '@'], ['_', '_', '_'], $key));
                        
                        if ($keyLower === 'auto_match_rate') {
                            $kpiData['auto_match_rate'] = $val * 100;
                        } elseif ($keyLower === 'latency_500rows') {
                            $kpiData['latency_ms'] = $val * 1000; // Convert seconds to milliseconds
                        } elseif ($keyLower === 'recall_3') {
                            $kpiData['recall_at_3'] = $val * 100;
                        } elseif ($keyLower === 'acceptance_rate') {
                            $kpiData['acceptance_rate'] = $val * 100;
                        } elseif ($keyLower === 'throughput') {
                            $kpiData['throughput'] = $val;
                        } elseif ($keyLower === 'automation_health_score') {
                            $kpiData['health_score'] = $val * 100;
                        } elseif ($keyLower === 'precision') {
                            $kpiData['precision'] = $val * 100;
                        } elseif ($keyLower === 'recall') {
                            $kpiData['recall'] = $val * 100;
                        }
                    }
                }
            }
        }
    }
    
    // Nếu vẫn chưa có summaryData, tạo mặc định
    if (!isset($summaryData)) {
        $summaryData = [
            'total_transactions' => 0,
            'matched' => 0,
            'unmatched' => 0,
            'match_rate' => 0
        ];
    }
}

$pageTitle = 'Báo cáo Đối soát';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>📊 Báo cáo Đối soát</h1>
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
        <div class="report-container">
            <!-- Summary Cards -->
            <?php if ($summaryData): ?>
            <div class="summary-grid">
                <div class="summary-card primary">
                    <div class="summary-icon">
                        <i class="fas fa-check-double"></i>
                    </div>
                    <div class="summary-content">
                        <div class="summary-label">Tổng số giao dịch</div>
                        <div class="summary-value"><?php echo number_format($summaryData['total_transactions'] ?? 0); ?></div>
                    </div>
                </div>
                
                <div class="summary-card success">
                    <div class="summary-icon">
                        <i class="fas fa-check-circle"></i>
                    </div>
                    <div class="summary-content">
                        <div class="summary-label">Đối soát thành công</div>
                        <div class="summary-value"><?php echo number_format($summaryData['matched'] ?? 0); ?></div>
                    </div>
                </div>
                
                <div class="summary-card warning">
                    <div class="summary-icon">
                        <i class="fas fa-exclamation-circle"></i>
                    </div>
                    <div class="summary-content">
                        <div class="summary-label">Chưa đối soát</div>
                        <div class="summary-value"><?php echo number_format($summaryData['unmatched'] ?? 0); ?></div>
                    </div>
                </div>
                
                <div class="summary-card info">
                    <div class="summary-icon">
                        <i class="fas fa-percentage"></i>
                    </div>
                    <div class="summary-content">
                        <div class="summary-label">Tỷ lệ thành công</div>
                        <div class="summary-value"><?php echo number_format($summaryData['match_rate'] ?? 0, 1); ?>%</div>
                    </div>
                </div>
                <?php else: ?>
                <div id="kpi-content" style="padding: 40px; text-align: center; background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%); border-radius: 16px; box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3), 0 10px 25px rgba(0, 0, 0, 0.4), 0 0 0 1px rgba(59, 130, 246, 0.2); backdrop-filter: blur(10px);">
                    <i class="fas fa-chart-bar" style="font-size: 48px; color: rgba(96, 165, 250, 0.5); margin-bottom: 15px; text-shadow: 0 0 20px rgba(96, 165, 250, 0.3);"></i>
                    <p style="color: rgba(147, 197, 253, 0.8); margin: 0 0 15px 0;">Chưa có dữ liệu KPI. Nhấn "Cập nhật KPI" để tính toán.</p>
                    <button class="btn-refresh-kpi" onclick="refreshKPI()">
                        <i class="fas fa-sync-alt"></i>
                        <span>Tính toán KPI</span>
                    </button>
                </div>
                <?php endif; ?>
            </div>
            
            <!-- Action Buttons -->
            <div class="report-actions">
                <button onclick="exportCSV()" class="btn-action">
                    <i class="fas fa-file-csv"></i> Xuất CSV
                </button>
                <button onclick="exportPDF()" class="btn-action">
                    <i class="fas fa-file-pdf"></i> Xuất PDF
                </button>
                <button onclick="window.print()" class="btn-action">
                    <i class="fas fa-print"></i> In báo cáo
                </button>
                <a href="upload.php" class="btn-action">
                    <i class="fas fa-upload"></i> Upload mới
                </a>
            </div>
            
            <!-- Reconcile Results Table -->
            <div class="table-container">
                <h3><i class="fas fa-table"></i> Kết quả đối soát chi tiết (<?php echo count($reconcileData); ?> bản ghi MATCHED)</h3>

                <?php if (count($reconcileData) > 0): ?>
                <div class="table-wrapper">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>STT</th>
                                <th>Bank Ref</th>
                                <th>GL Doc</th>
                                <th>Ngày Bank</th>
                                <th>Số tiền Bank</th>
                                <th>Ngày GL</th>
                                <th>Số tiền GL</th>
                                <th>Điểm khớp</th>
                                <th>Trạng thái</th>
                                <th>Loại khớp</th>
                                <th>Loại nghiệp vụ</th>
                                <th>Giải thích</th>
                                <th>Ghi chú</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($reconcileData as $index => $row): ?>
                            <tr>
                                <td><?php echo $index + 1; ?></td>
                                <td><?php echo htmlspecialchars($row['bank_ref'] ?? ''); ?></td>
                                <td><?php echo htmlspecialchars($row['gl_doc'] ?? ''); ?></td>
                                <td><?php echo htmlspecialchars($row['bank_date'] ?? '-'); ?></td>
                                <td class="amount">
                                    <?php 
                                    if (!empty($row['bank_amount'])) {
                                        echo number_format(floatval($row['bank_amount']), 0, ',', '.');
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td><?php echo htmlspecialchars($row['gl_date'] ?? '-'); ?></td>
                                <td class="amount">
                                    <?php 
                                    if (!empty($row['gl_amount'])) {
                                        echo number_format(floatval($row['gl_amount']), 0, ',', '.');
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td class="match-score">
                                    <?php 
                                    if (isset($row['match_score']) && $row['match_score'] !== null) {
                                        echo number_format($row['match_score'], 3);
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td>
                                    <span class="status-badge <?php echo ($row['match_status'] ?? '') === 'MATCH' ? 'success' : 'warning'; ?>">
                                        <?php echo htmlspecialchars($row['match_status'] ?? 'UNKNOWN'); ?>
                                    </span>
                                </td>
                                <td><?php echo htmlspecialchars($row['match_type'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['business_type'] ?? '-'); ?></td>
                                <td class="explanation"><?php echo htmlspecialchars($row['explanation'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['note'] ?? '-'); ?></td>
                            </tr>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                </div>
                <?php else: ?>
                <div class="no-data">
                    <i class="fas fa-inbox"></i>
                    <p>Chưa có dữ liệu đối soát. Vui lòng <a href="upload.php">upload file</a> để bắt đầu.</p>
                </div>
                <?php endif; ?>
            </div>
            
            <!-- Unmatched Bank Transactions -->
            <?php if (count($unmatchedBankData) > 0): ?>
            <div class="table-container">
                <h3><i class="fas fa-exclamation-triangle"></i> Bank chưa khớp (<?php echo count($unmatchedBankData); ?>)</h3>
                <div class="table-wrapper">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>STT</th>
                                <th>Bank Ref</th>
                                <th>GL Doc</th>
                                <th>Ngày Bank</th>
                                <th>Số tiền Bank</th>
                                <th>Mô tả Bank</th>
                                <th>Điểm khớp</th>
                                <th>Trạng thái</th>
                                <th>Loại khớp</th>
                                <th>Loại nghiệp vụ</th>
                                <th>Giải thích</th>
                                <th>Loại không khớp</th>
                                <th>Ghi chú</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($unmatchedBankData as $index => $row): ?>
                            <tr>
                                <td><?php echo $index + 1; ?></td>
                                <td><?php echo htmlspecialchars($row['bank_ref'] ?? ''); ?></td>
                                <td><?php echo htmlspecialchars($row['gl_doc'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['bank_date'] ?? '-'); ?></td>
                                <td class="amount">
                                    <?php 
                                    if (!empty($row['bank_amount'])) {
                                        echo number_format(floatval($row['bank_amount']), 0, ',', '.');
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td class="explanation" style="max-width: 200px;">
                                    <?php echo htmlspecialchars($row['bank_desc'] ?? '-'); ?>
                                </td>
                                <td class="match-score">
                                    <?php 
                                    if (isset($row['match_score']) && $row['match_score'] !== '' && $row['match_score'] !== null) {
                                        echo number_format(floatval($row['match_score']), 3);
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td>
                                    <span class="status-badge warning">
                                        <?php echo htmlspecialchars($row['match_status'] ?? 'UNMATCHED'); ?>
                                    </span>
                                </td>
                                <td><?php echo htmlspecialchars($row['match_type'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['business_type'] ?? '-'); ?></td>
                                <td class="explanation"><?php echo htmlspecialchars($row['explanation'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['mismatch_type'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['note'] ?? '-'); ?></td>
                            </tr>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                </div>
            </div>
            <?php endif; ?>

            <!-- Unmatched GL Transactions -->
            <?php if (count($unmatchedGLData) > 0): ?>
            <div class="table-container">
                <h3><i class="fas fa-exclamation-triangle"></i> GL chưa khớp (<?php echo count($unmatchedGLData); ?>)</h3>
                <div class="table-wrapper">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>STT</th>
                                <th>Bank Ref</th>
                                <th>GL Doc</th>
                                <th>Ngày GL</th>
                                <th>Số tiền GL</th>
                                <th>Đối tác GL</th>
                                <th>Điểm khớp</th>
                                <th>Trạng thái</th>
                                <th>Loại khớp</th>
                                <th>Loại nghiệp vụ</th>
                                <th>Giải thích</th>
                                <th>Loại không khớp</th>
                                <th>Ghi chú</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($unmatchedGLData as $index => $row): ?>
                            <tr>
                                <td><?php echo $index + 1; ?></td>
                                <td><?php echo htmlspecialchars($row['bank_ref'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['gl_doc'] ?? ''); ?></td>
                                <td><?php echo htmlspecialchars($row['gl_date'] ?? '-'); ?></td>
                                <td class="amount">
                                    <?php 
                                    if (!empty($row['gl_amount'])) {
                                        echo number_format(floatval($row['gl_amount']), 0, ',', '.');
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td class="explanation" style="max-width: 200px;">
                                    <?php echo htmlspecialchars($row['gl_partner'] ?? '-'); ?>
                                </td>
                                <td class="match-score">
                                    <?php 
                                    if (isset($row['match_score']) && $row['match_score'] !== '' && $row['match_score'] !== null) {
                                        echo number_format(floatval($row['match_score']), 3);
                                    } else {
                                        echo '-';
                                    }
                                    ?>
                                </td>
                                <td>
                                    <span class="status-badge warning">
                                        <?php echo htmlspecialchars($row['match_status'] ?? 'UNMATCHED'); ?>
                                    </span>
                                </td>
                                <td><?php echo htmlspecialchars($row['match_type'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['business_type'] ?? '-'); ?></td>
                                <td class="explanation"><?php echo htmlspecialchars($row['explanation'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['mismatch_type'] ?? '-'); ?></td>
                                <td><?php echo htmlspecialchars($row['note'] ?? '-'); ?></td>
                            </tr>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                </div>
            </div>
            <?php endif; ?>


            <!-- Charts Section -->
            <?php
            // Sử dụng API endpoint để serve file ảnh
            $apiBaseUrl = '../api/get_output_file.php';
            
            $charts = [];
            
            // Đọc biểu đồ từ dashboard_charts/
            $chartDir = $outputDir . 'dashboard_charts' . DIRECTORY_SEPARATOR;
            if (is_dir($chartDir)) {
                $chartFiles = ['match_score_distribution.png', 'match_type_distribution.png'];
                foreach ($chartFiles as $chartFile) {
                    if (file_exists($chartDir . $chartFile)) {
                        $charts[] = [
                            'name' => $chartFile,
                            'path' => $apiBaseUrl . '?file=dashboard_charts/' . urlencode($chartFile),
                            'title' => ucwords(str_replace(['_', '.png'], [' ', ''], $chartFile))
                        ];
                    }
                }
            }
            
            // Đọc biểu đồ từ output/ (các biểu đồ từ Bước 1)
            $outputChartFiles = [
                'txn_type_pie_chart.png' => 'Phân bố loại giao dịch',
                'currency_pie_chart.png' => 'Phân bố loại tiền tệ',
                'amount_histogram.png' => 'Phân bố số tiền',
                'txn_timeline.png' => 'Timeline giao dịch',
                'cumulative_zigzag.png' => 'Biểu đồ tích lũy'
            ];
            
            foreach ($outputChartFiles as $chartFile => $chartTitle) {
                if (file_exists($outputDir . $chartFile)) {
                    $charts[] = [
                        'name' => $chartFile,
                        'path' => $apiBaseUrl . '?file=' . urlencode($chartFile),
                        'title' => $chartTitle
                    ];
                }
            }
            ?>
            
            <?php if (!empty($charts)): ?>
            <div class="table-container">
                <h3><i class="fas fa-chart-pie"></i> Biểu đồ phân tích</h3>
                <div class="charts-grid">
                    <?php foreach ($charts as $chart): ?>
                    <div class="chart-item">
                        <h4><?php echo htmlspecialchars($chart['title']); ?></h4>
                        <img src="<?php echo htmlspecialchars($chart['path']); ?>" alt="<?php echo htmlspecialchars($chart['title']); ?>" style="max-width: 100%; height: auto; border-radius: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.3), 0 0 20px rgba(59, 130, 246, 0.2);" onerror="this.style.display='none'; this.parentElement.innerHTML='<p style=\'color: rgba(147, 197, 253, 0.7); padding: 20px; text-align: center; background: rgba(30, 41, 59, 0.5); border-radius: 12px; border: 1px solid rgba(59, 130, 246, 0.2);\'>Không thể tải biểu đồ: <?php echo htmlspecialchars($chart['name']); ?></p>';">
                    </div>
                    <?php endforeach; ?>
                </div>
            </div>
            <?php endif; ?>

            <!-- KPI Metrics -->
            <div class="kpi-container">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px;">
                    <h3 style="margin: 0;"><i class="fas fa-chart-bar"></i> Chỉ số KPI</h3>
                    <button id="refresh-kpi-btn" class="btn-refresh-kpi" onclick="refreshKPI()" title="Cập nhật KPI">
                        <i class="fas fa-sync-alt" id="kpi-refresh-icon"></i>
                        <span>Cập nhật KPI</span>
                    </button>
                </div>
                <div id="kpi-loading" style="display: none; text-align: center; padding: 20px; background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%); border-radius: 16px; margin-bottom: 15px; box-shadow: 0 4px 6px rgba(0, 0, 0, 0.3), 0 10px 25px rgba(0, 0, 0, 0.4), 0 0 0 1px rgba(59, 130, 246, 0.2); backdrop-filter: blur(10px);">
                    <div class="spinner" style="width: 40px; height: 40px; border: 4px solid rgba(30, 41, 59, 0.6); border-top: 4px solid #3b82f6; border-radius: 50%; animation: spin 1s linear infinite; margin: 0 auto 10px; box-shadow: 0 0 20px rgba(59, 130, 246, 0.4);"></div>
                    <p style="margin: 0; color: rgba(147, 197, 253, 0.8);">Đang tính toán KPI...</p>
                </div>
                <div id="kpi-error" style="display: none; padding: 15px; background: linear-gradient(135deg, rgba(239, 68, 68, 0.2) 0%, rgba(220, 38, 38, 0.15) 100%); border-left: 4px solid rgba(239, 68, 68, 0.5); border-radius: 12px; margin-bottom: 15px; color: #f87171; backdrop-filter: blur(10px); box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2), 0 4px 12px rgba(239, 68, 68, 0.15);"></div>
                <?php if (!empty($kpiData)): ?>
                <div class="kpi-grid-full" id="kpi-content">
                    <?php if (isset($kpiData['auto_match_rate'])): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #10b981 0%, #059669 100%); box-shadow: 0 0 30px rgba(16, 185, 129, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Auto Match Rate</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['auto_match_rate'], 2); ?>%</div>
                        <div class="kpi-desc">Tỷ lệ tự động khớp</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['precision']) && $kpiData['precision'] > 0): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #3b82f6 0%, #2563eb 100%); box-shadow: 0 0 30px rgba(59, 130, 246, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Precision</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['precision'], 2); ?>%</div>
                        <div class="kpi-desc">Độ chính xác</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['recall']) && $kpiData['recall'] > 0): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #8b5cf6 0%, #7c3aed 100%); box-shadow: 0 0 30px rgba(139, 92, 246, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Recall</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['recall'], 2); ?>%</div>
                        <div class="kpi-desc">Độ phủ</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['f1_score']) && $kpiData['f1_score'] > 0): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%); box-shadow: 0 0 30px rgba(245, 158, 11, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">F1 Score</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['f1_score'], 2); ?>%</div>
                        <div class="kpi-desc">Điểm tổng hợp</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['latency_ms'])): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #ec4899 0%, #db2777 100%); box-shadow: 0 0 30px rgba(236, 72, 153, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Latency</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['latency_ms'], 0); ?>ms</div>
                        <div class="kpi-desc">Thời gian xử lý</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['recall_at_3'])): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #06b6d4 0%, #0891b2 100%); box-shadow: 0 0 30px rgba(6, 182, 212, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Recall@3</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['recall_at_3'], 2); ?>%</div>
                        <div class="kpi-desc">Độ phủ top 3</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['acceptance_rate'])): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #14b8a6 0%, #0d9488 100%); box-shadow: 0 0 30px rgba(20, 184, 166, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Acceptance Rate</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['acceptance_rate'], 2); ?>%</div>
                        <div class="kpi-desc">Tỷ lệ chấp nhận</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['throughput'])): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%); box-shadow: 0 0 30px rgba(99, 102, 241, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Throughput</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['throughput'], 1); ?></div>
                        <div class="kpi-desc">Giao dịch/giây</div>
                    </div>
                    <?php endif; ?>
                    <?php if (isset($kpiData['health_score'])): ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #f97316 0%, #ea580c 100%); box-shadow: 0 0 30px rgba(249, 115, 22, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Health Score</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['health_score'], 2); ?>%</div>
                        <div class="kpi-desc">Điểm sức khỏe hệ thống</div>
                    </div>
                    <?php endif; ?>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); box-shadow: 0 0 30px rgba(102, 126, 234, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Total Bank</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['total_bank'] ?? $summaryData['total_transactions'] ?? 0); ?></div>
                        <div class="kpi-desc">Tổng GD Bank</div>
                    </div>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); box-shadow: 0 0 30px rgba(102, 126, 234, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Total GL</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['total_gl'] ?? $summaryData['total_transactions'] ?? 0); ?></div>
                        <div class="kpi-desc">Tổng GD GL</div>
                    </div>
                    <div class="kpi-card" style="background: linear-gradient(135deg, #10b981 0%, #059669 100%); box-shadow: 0 0 30px rgba(16, 185, 129, 0.5), 0 4px 15px rgba(0, 0, 0, 0.3), inset 0 1px 0 rgba(255, 255, 255, 0.2);">
                        <div class="kpi-label">Matched</div>
                        <div class="kpi-value"><?php echo number_format($kpiData['total_matched'] ?? $summaryData['matched'] ?? 0); ?></div>
                        <div class="kpi-desc">Đã khớp</div>
                    </div>
                </div>

                <div style="margin-top: 20px; padding: 15px; background: rgba(30, 41, 59, 0.6); border-radius: 12px; border: 1px solid rgba(59, 130, 246, 0.2);">
                    <strong style="color: #60a5fa;"><i class="fas fa-clock"></i> Thời gian xử lý:</strong>
                    <?php 
                    $timestamp = $kpiData['timestamp'] ?? null;
                    if ($timestamp) {
                        try {
                            $date = new DateTime($timestamp);
                            echo $date->format('d/m/Y H:i:s');
                        } catch (Exception $e) {
                            echo htmlspecialchars($timestamp);
                        }
                    } else {
                        echo 'N/A';
                    }
                    ?>
                </div>
            </div>
            <?php endif; ?>
        </div>
    </div>

<style>
.report-container {
    max-width: 1400px;
    margin: 0 auto;
}

.summary-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 20px;
    margin-bottom: 30px;
}

.summary-card {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 25px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2),
        inset 0 1px 0 rgba(255, 255, 255, 0.05);
    display: flex;
    align-items: center;
    gap: 20px;
    border-left: 4px solid;
    backdrop-filter: blur(10px);
    position: relative;
    overflow: hidden;
}

.summary-card::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 2px;
    background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.6), transparent);
    opacity: 0;
    transition: opacity 0.3s ease;
}

.summary-card:hover::before {
    opacity: 1;
}

.summary-card.primary { 
    border-left-color: #3b82f6; 
}

.summary-card.success { 
    border-left-color: #10b981; 
}

.summary-card.warning { 
    border-left-color: #f59e0b; 
}

.summary-card.info { 
    border-left-color: #3b82f6; 
}

.summary-icon {
    width: 60px;
    height: 60px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 28px;
    color: white;
    box-shadow: 
        0 0 25px rgba(0, 0, 0, 0.3),
        0 4px 15px rgba(0, 0, 0, 0.2),
        inset 0 1px 0 rgba(255, 255, 255, 0.2);
    position: relative;
}

.summary-icon::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    border-radius: 12px;
    background: linear-gradient(135deg, rgba(255, 255, 255, 0.3) 0%, transparent 50%);
    pointer-events: none;
}

.summary-card.primary .summary-icon { 
    background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%); 
    box-shadow: 
        0 0 30px rgba(59, 130, 246, 0.5),
        0 4px 15px rgba(0, 0, 0, 0.3),
        inset 0 1px 0 rgba(255, 255, 255, 0.2);
}

.summary-card.success .summary-icon { 
    background: linear-gradient(135deg, #10b981 0%, #059669 100%); 
    box-shadow: 
        0 0 30px rgba(16, 185, 129, 0.5),
        0 4px 15px rgba(0, 0, 0, 0.3),
        inset 0 1px 0 rgba(255, 255, 255, 0.2);
}

.summary-card.warning .summary-icon { 
    background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%); 
    box-shadow: 
        0 0 30px rgba(245, 158, 11, 0.5),
        0 4px 15px rgba(0, 0, 0, 0.3),
        inset 0 1px 0 rgba(255, 255, 255, 0.2);
}

.summary-card.info .summary-icon { 
    background: linear-gradient(135deg, #3b82f6 0%, #2563eb 100%); 
    box-shadow: 
        0 0 30px rgba(59, 130, 246, 0.5),
        0 4px 15px rgba(0, 0, 0, 0.3),
        inset 0 1px 0 rgba(255, 255, 255, 0.2);
}

.summary-label {
    font-size: 13px;
    color: rgba(147, 197, 253, 0.7);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 5px;
    font-weight: 600;
}

.summary-value {
    font-size: 28px;
    font-weight: 700;
    color: #ffffff;
    text-shadow: 0 0 15px rgba(96, 165, 250, 0.3);
}

.report-actions {
    display: flex;
    gap: 15px;
    margin-bottom: 30px;
    flex-wrap: wrap;
}

.btn-action {
    padding: 12px 25px;
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    border: 2px solid rgba(59, 130, 246, 0.3);
    border-radius: 12px;
    color: #60a5fa;
    text-decoration: none;
    font-weight: 500;
    cursor: pointer;
    transition: all 0.3s ease;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    backdrop-filter: blur(10px);
    box-shadow: 
        0 2px 4px rgba(0, 0, 0, 0.3),
        0 0 15px rgba(59, 130, 246, 0.2);
}

.btn-action:hover {
    border-color: rgba(59, 130, 246, 0.6);
    color: #93c5fd;
    transform: translateY(-2px);
    box-shadow: 
        0 4px 8px rgba(0, 0, 0, 0.4),
        0 0 25px rgba(59, 130, 246, 0.4);
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
}

.table-container {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 25px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2),
        inset 0 1px 0 rgba(255, 255, 255, 0.05);
    margin-bottom: 30px;
    backdrop-filter: blur(10px);
    position: relative;
}

.table-container::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 2px;
    background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.6), transparent);
    border-radius: 16px 16px 0 0;
}

.table-container h3 {
    font-size: 18px;
    color: #60a5fa;
    margin-bottom: 20px;
    text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);
    font-weight: 600;
}

.table-wrapper {
    overflow-x: auto;
}

.data-table {
    width: 100%;
    border-collapse: collapse;
}

.data-table thead {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
}

.data-table th {
    padding: 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
    color: #60a5fa;
    border-bottom: 2px solid rgba(59, 130, 246, 0.3);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.data-table td {
    padding: 12px;
    font-size: 14px;
    color: rgba(224, 231, 255, 0.9);
    border-bottom: 1px solid rgba(59, 130, 246, 0.15);
}

.data-table tbody tr:hover {
    background: rgba(59, 130, 246, 0.1);
    box-shadow: 0 0 15px rgba(59, 130, 246, 0.1);
}

.amount {
    font-weight: 600;
    color: #ffffff;
}

.match-score {
    font-weight: 600;
    color: #60a5fa;
    font-family: 'Courier New', monospace;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.explanation {
    max-width: 300px;
    word-wrap: break-word;
    font-size: 13px;
    color: rgba(147, 197, 253, 0.7);
}

.status-badge {
    padding: 4px 12px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.2);
}

.status-badge.success {
    background: linear-gradient(135deg, rgba(16, 185, 129, 0.2) 0%, rgba(5, 150, 105, 0.15) 100%);
    color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.3);
    box-shadow: 
        0 2px 6px rgba(16, 185, 129, 0.3),
        0 0 15px rgba(16, 185, 129, 0.2);
}

.status-badge.warning {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.2) 0%, rgba(217, 119, 6, 0.15) 100%);
    color: #fbbf24;
    border: 1px solid rgba(245, 158, 11, 0.3);
    box-shadow: 
        0 2px 6px rgba(245, 158, 11, 0.3),
        0 0 15px rgba(245, 158, 11, 0.2);
}

.no-data {
    text-align: center;
    padding: 60px 20px;
    color: rgba(147, 197, 253, 0.7);
}

.no-data i {
    font-size: 64px;
    margin-bottom: 20px;
    opacity: 0.3;
    color: #60a5fa;
}

.no-data a {
    color: #60a5fa;
    text-decoration: none;
    font-weight: 600;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.5);
}

.kpi-container {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 25px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    backdrop-filter: blur(10px);
}

.kpi-container h3 {
    font-size: 18px;
    color: #60a5fa;
    margin-bottom: 20px;
    text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);
}

.kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 20px;
}

.kpi-grid-full {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 15px;
}

.charts-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
    gap: 20px;
    margin-top: 20px;
}

.chart-item {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 20px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    backdrop-filter: blur(10px);
}

.chart-item h4 {
    margin: 0 0 15px 0;
    font-size: 16px;
    color: #60a5fa;
    font-weight: 600;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.kpi-card {
    background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
    padding: 20px;
    border-radius: 12px;
    text-align: center;
    color: white;
    box-shadow: 
        0 0 25px rgba(59, 130, 246, 0.5),
        0 4px 15px rgba(0, 0, 0, 0.3),
        inset 0 1px 0 rgba(255, 255, 255, 0.2);
    position: relative;
}

.kpi-card::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    bottom: 0;
    border-radius: 12px;
    background: linear-gradient(135deg, rgba(255, 255, 255, 0.2) 0%, transparent 50%);
    pointer-events: none;
}

.kpi-label {
    font-size: 13px;
    opacity: 0.9;
    margin-bottom: 8px;
}

.kpi-value {
    font-size: 32px;
    font-weight: 700;
    text-shadow: 0 0 15px rgba(255, 255, 255, 0.3);
}

.kpi-desc {
    font-size: 11px;
    opacity: 0.8;
    margin-top: 5px;
}

@media print {
    .top-navbar, .report-actions, .btn-action {
        display: none;
    }
}
</style>

<script src="https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.5.31/jspdf.plugin.autotable.min.js"></script>

<style>
.btn-refresh-kpi {
    padding: 8px 16px;
    background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
    color: white;
    border: none;
    border-radius: 12px;
    cursor: pointer;
    font-size: 13px;
    font-weight: 500;
    transition: all 0.3s ease;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    box-shadow: 
        0 2px 4px rgba(0, 0, 0, 0.3),
        0 0 20px rgba(59, 130, 246, 0.4);
}

.btn-refresh-kpi:hover {
    transform: translateY(-2px);
    box-shadow: 
        0 4px 8px rgba(0, 0, 0, 0.4),
        0 0 30px rgba(59, 130, 246, 0.6);
    background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
}

.btn-refresh-kpi:disabled {
    opacity: 0.6;
    cursor: not-allowed;
    transform: none;
}

.btn-refresh-kpi i {
    transition: transform 0.3s ease;
}

.btn-refresh-kpi.loading i {
    animation: spin 1s linear infinite;
}

@keyframes spin {
    from { transform: rotate(0deg); }
    to { transform: rotate(360deg); }
}
</style>

<script>
// Auto refresh KPI on page load if not available
document.addEventListener('DOMContentLoaded', function() {
    const kpiContent = document.getElementById('kpi-content');
    const kpiError = document.getElementById('kpi-error');
    
    // Kiểm tra nếu không có KPI data
    if (kpiContent && kpiContent.textContent.trim() === '' || 
        (kpiContent && kpiContent.querySelector('.kpi-card') === null)) {
        // Tự động tính KPI sau 1 giây
        setTimeout(() => {
            refreshKPI(true); // auto = true để không hiển thị thông báo
        }, 1000);
    }
});

// Refresh KPI
async function refreshKPI(auto = false) {
    const refreshBtn = document.getElementById('refresh-kpi-btn');
    const refreshIcon = document.getElementById('kpi-refresh-icon');
    const kpiLoading = document.getElementById('kpi-loading');
    const kpiError = document.getElementById('kpi-error');
    const kpiContent = document.getElementById('kpi-content');
    
    // Disable button và show loading
    if (refreshBtn) {
        refreshBtn.disabled = true;
        refreshBtn.classList.add('loading');
    }
    if (kpiLoading) kpiLoading.style.display = 'block';
    if (kpiError) kpiError.style.display = 'none';
    
    try {
        const response = await fetch('../api/calculate_kpi.php', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        
        const data = await response.json();
        
        if (data.error) {
            if (!auto) {
                if (kpiError) {
                    kpiError.innerHTML = '<i class="fas fa-exclamation-circle"></i> ' + data.error;
                    kpiError.style.display = 'block';
                }
            }
        } else if (data.success && data.kpi) {
            // Reload page để hiển thị KPI mới
            if (!auto) {
                // Show success message
                if (kpiError) {
                    kpiError.innerHTML = '<i class="fas fa-check-circle"></i> KPI đã được cập nhật thành công!';
                    kpiError.style.background = '#d1fae5';
                    kpiError.style.borderLeftColor = '#10b981';
                    kpiError.style.color = '#065f46';
                    kpiError.style.display = 'block';
                }
                
                // Reload sau 1 giây
                setTimeout(() => {
                    window.location.reload();
                }, 1000);
            } else {
                // Auto refresh - reload ngay
                window.location.reload();
            }
        }
    } catch (error) {
        console.error('Error refreshing KPI:', error);
        if (!auto && kpiError) {
            kpiError.innerHTML = '<i class="fas fa-exclamation-circle"></i> Lỗi khi tính toán KPI: ' + error.message;
            kpiError.style.display = 'block';
        }
    } finally {
        // Re-enable button
        if (refreshBtn) {
            refreshBtn.disabled = false;
            refreshBtn.classList.remove('loading');
        }
        if (kpiLoading) kpiLoading.style.display = 'none';
    }
}
</script>

<script>
function exportCSV() {
    // Lấy dữ liệu từ bảng
    const table = document.querySelector('.data-table');
    if (!table) {
        alert('Không có dữ liệu để xuất! Vui lòng upload file và chạy pipeline trước.');
        return;
    }

    let csv = [];
    const rows = table.querySelectorAll('tr');

    // Lấy header
    const headerCells = rows[0].querySelectorAll('th');
    let headerRow = [];
    headerCells.forEach(cell => {
        headerRow.push('"' + cell.textContent.trim() + '"');
    });
    csv.push(headerRow.join(','));

    // Lấy data rows
    for (let i = 1; i < rows.length; i++) {
        const cells = rows[i].querySelectorAll('td');
        let row = [];
        cells.forEach(cell => {
            // Loại bỏ các ký tự đặc biệt và format
            let text = cell.textContent.trim().replace(/"/g, '""');
            row.push('"' + text + '"');
        });
        csv.push(row.join(','));
    }

    // Tạo file và download
    const csvContent = '\uFEFF' + csv.join('\n'); // \uFEFF for UTF-8 BOM
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);

    const timestamp = new Date().toISOString().slice(0, 10);
    link.setAttribute('href', url);
    link.setAttribute('download', `bao_cao_doi_soat_${timestamp}.csv`);
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    // Hiển thị thông báo
    showNotification('✅ Đã xuất file CSV thành công!', 'success');
}

function exportPDF() {
    const { jsPDF } = window.jspdf;
    const doc = new jsPDF('l', 'mm', 'a4'); // landscape, mm, A4

    // Thêm font hỗ trợ tiếng Việt (sử dụng font mặc định)
    doc.setFont('helvetica');

    // Tiêu đề
    doc.setFontSize(18);
    doc.text('BAO CAO DOI SOAT NGAN HANG - GL', 148, 15, { align: 'center' });

    // Thông tin tóm tắt
    doc.setFontSize(10);
    const summaryY = 25;

    <?php if ($summaryData): ?>
    doc.text('Tong so giao dich: <?php echo $summaryData['total_transactions']; ?>', 20, summaryY);
    doc.text('Doi soat thanh cong: <?php echo $summaryData['matched']; ?>', 20, summaryY + 5);
    doc.text('Chua doi soat: <?php echo $summaryData['unmatched']; ?>', 20, summaryY + 10);
    doc.text('Ty le thanh cong: <?php echo number_format($summaryData['match_rate'], 2); ?>%', 20, summaryY + 15);
    <?php endif; ?>

    // Lấy dữ liệu từ bảng
    const table = document.querySelector('.data-table');
    if (!table) {
        alert('Khong co du lieu de xuat! Vui long upload file va chay pipeline truoc.');
        return;
    }

    // Chuẩn bị dữ liệu cho autoTable
    const headers = [];
    const headerCells = table.querySelectorAll('thead th');
    headerCells.forEach(cell => {
        headers.push(cell.textContent.trim());
    });

    const data = [];
    const rows = table.querySelectorAll('tbody tr');
    rows.forEach(row => {
        const rowData = [];
        const cells = row.querySelectorAll('td');
        cells.forEach(cell => {
            rowData.push(cell.textContent.trim());
        });
        data.push(rowData);
    });

    // Tạo bảng với autoTable
    doc.autoTable({
        head: [headers],
        body: data,
        startY: summaryY + 25,
        theme: 'grid',
        styles: {
            fontSize: 8,
            cellPadding: 2,
            font: 'helvetica'
        },
        headStyles: {
            fillColor: [102, 126, 234],
            textColor: 255,
            fontStyle: 'bold'
        },
        alternateRowStyles: {
            fillColor: [245, 247, 250]
        },
        margin: { top: 10, right: 10, bottom: 10, left: 10 }
    });

    // Thêm KPI metrics nếu có
    <?php if ($kpiJson): ?>
    const finalY = doc.lastAutoTable.finalY + 10;
    doc.setFontSize(12);
    doc.text('CHI SO KPI', 20, finalY);

    doc.setFontSize(9);
    doc.text('Auto Match Rate: <?php echo number_format($kpiJson['auto_match_rate'] ?? 0, 2); ?>%', 20, finalY + 7);
    doc.text('Precision: <?php echo number_format($kpiJson['precision'] ?? 0, 2); ?>%', 80, finalY + 7);
    doc.text('Recall: <?php echo number_format($kpiJson['recall'] ?? 0, 2); ?>%', 140, finalY + 7);
    doc.text('F1 Score: <?php echo number_format($kpiJson['f1_score'] ?? 0, 2); ?>%', 200, finalY + 7);
    doc.text('Latency: <?php echo $kpiJson['latency_ms'] ?? 0; ?>ms', 20, finalY + 14);
    <?php endif; ?>

    // Thêm footer
    const pageCount = doc.internal.getNumberOfPages();
    for (let i = 1; i <= pageCount; i++) {
        doc.setPage(i);
        doc.setFontSize(8);
        doc.text('Trang ' + i + ' / ' + pageCount, 148, 200, { align: 'center' });
        doc.text('Ngay xuat: ' + new Date().toLocaleDateString('vi-VN'), 260, 200);
    }

    // Lưu file
    const timestamp = new Date().toISOString().slice(0, 10);
    doc.save(`bao_cao_doi_soat_${timestamp}.pdf`);

    // Hiển thị thông báo
    showNotification('✅ Da xuat file PDF thanh cong!', 'success');
}

function showNotification(message, type) {
    const notification = document.createElement('div');
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        padding: 15px 25px;
        background: ${type === 'success' ? '#10b981' : '#ef4444'};
        color: white;
        border-radius: 8px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        z-index: 10000;
        font-weight: 500;
        animation: slideIn 0.3s ease;
    `;
    notification.textContent = message;
    document.body.appendChild(notification);

    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease';
        setTimeout(() => {
            document.body.removeChild(notification);
        }, 300);
    }, 3000);
}

// Thêm CSS animation
const style = document.createElement('style');
style.textContent = `
    @keyframes slideIn {
        from {
            transform: translateX(400px);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }
    @keyframes slideOut {
        from {
            transform: translateX(0);
            opacity: 1;
        }
        to {
            transform: translateX(400px);
            opacity: 0;
        }
    }
`;
document.head.appendChild(style);
</script>

<?php include '../includes/footer.php'; ?>

