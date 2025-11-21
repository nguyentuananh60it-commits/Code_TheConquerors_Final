<?php
/**
 * API gọi Ollama để chat - Phiên bản thông minh với RAG
 * Trả lời câu hỏi về pipeline và dữ liệu với khả năng truy vấn dữ liệu thực tế
 */

session_start();
require_once '../db.php';

header('Content-Type: application/json; charset=utf-8');

// Kiểm tra đăng nhập
if (!isset($_SESSION['logged_in']) || $_SESSION['logged_in'] !== true) {
    echo json_encode(['error' => 'Unauthorized'], JSON_UNESCAPED_UNICODE);
    exit();
}

// Lấy input
$input = json_decode(file_get_contents('php://input'), true);
$message = trim($input['message'] ?? '');
$conversation_history = $input['history'] ?? [];

if (empty($message)) {
    echo json_encode(['error' => 'Message is required'], JSON_UNESCAPED_UNICODE);
    exit();
}

// Phân tích intent và lấy dữ liệu liên quan
$context_data = analyzeQuestionAndGetData($message);

// Gọi Ollama với context data
$response = callOllama($message, $conversation_history, $context_data);

echo json_encode($response, JSON_UNESCAPED_UNICODE);

/**
 * Phân tích câu hỏi và lấy dữ liệu liên quan (RAG)
 */
function analyzeQuestionAndGetData($message) {
    $message_lower = mb_strtolower($message, 'UTF-8');
    $context = [];
    
    // Tìm đường dẫn output
    $currentDir = realpath(__DIR__);
    $fontendDir = dirname($currentDir);
    $rootDir = dirname($fontendDir);
    $outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;
    
    // Kiểm tra câu hỏi về KPI
    if (preg_match('/\b(kpi|precision|recall|f1|f1-score|match rate|auto match|latency|throughput|health score)\b/i', $message)) {
        $kpi_data = getKPIData($outputDir);
        if ($kpi_data) {
            $context['kpi'] = $kpi_data;
        }
    }
    
    // Kiểm tra câu hỏi về số lượng giao dịch
    if (preg_match('/\b(có bao nhiêu|số lượng|tổng|count|total|matched|unmatched|match|mismatch)\b/i', $message)) {
        $stats = getTransactionStats($outputDir);
        if ($stats) {
            $context['statistics'] = $stats;
        }
    }
    
    // Kiểm tra câu hỏi về giao dịch cụ thể
    if (preg_match('/\b(txn-|ref-|doc-|giao dịch|transaction)\b/i', $message)) {
        $txn_data = getTransactionDetails($message, $outputDir);
        if ($txn_data) {
            $context['transaction'] = $txn_data;
        }
    }
    
    // Kiểm tra câu hỏi về pipeline steps
    if (preg_match('/\b(bước|step|pipeline|bước \d+|buoc)\b/i', $message)) {
        $pipeline_info = getPipelineInfo($message);
        if ($pipeline_info) {
            $context['pipeline'] = $pipeline_info;
        }
    }
    
    // Kiểm tra câu hỏi về match type
    if (preg_match('/\b(tuition|salary|fee|adjustment|service|refund|fx|other|match_type|loại)\b/i', $message)) {
        $match_types = getMatchTypeStats($outputDir);
        if ($match_types) {
            $context['match_types'] = $match_types;
        }
    }
    
    return $context;
}

/**
 * Lấy dữ liệu KPI
 */
function getKPIData($outputDir) {
    $kpi_files = ['kpi_summary.json', 'kpi_metrics.json', 'kpi_log.csv'];
    
    foreach ($kpi_files as $file) {
        $path = $outputDir . $file;
        if (file_exists($path)) {
            if (strpos($file, '.json') !== false) {
                $data = json_decode(file_get_contents($path), true);
                if ($data) {
                    return $data;
                }
            } else {
                // Đọc CSV - lấy dòng cuối cùng
                $handle = fopen($path, 'r');
                if ($handle) {
                    $headers = fgetcsv($handle);
                    $last_row = null;
                    while (($row = fgetcsv($handle)) !== false) {
                        $last_row = $row;
                    }
                    fclose($handle);
                    
                    if ($last_row && $headers) {
                        return array_combine($headers, $last_row);
                    }
                }
            }
        }
    }
    
    return null;
}

/**
 * Lấy thống kê giao dịch
 */
function getTransactionStats($outputDir) {
    $reconcile_file = $outputDir . 'reconcile_result.csv';
    if (!file_exists($reconcile_file)) {
        return null;
    }
    
    $handle = fopen($reconcile_file, 'r');
    if (!$handle) return null;
    
    $headers = fgetcsv($handle);
    $stats = [
        'total' => 0,
        'matched' => 0,
        'unmatched' => 0,
        'review' => 0,
        'pending' => 0
    ];
    
    $status_idx = array_search('match_status', $headers);
    if ($status_idx === false) {
        fclose($handle);
        return null;
    }
    
    while (($row = fgetcsv($handle)) !== false) {
        $stats['total']++;
        $status = strtoupper(trim($row[$status_idx] ?? ''));
        if ($status === 'MATCH') $stats['matched']++;
        elseif ($status === 'UNMATCHED') $stats['unmatched']++;
        elseif ($status === 'REVIEW') $stats['review']++;
        elseif ($status === 'PENDING') $stats['pending']++;
    }
    
    fclose($handle);
    return $stats;
}

/**
 * Lấy chi tiết giao dịch
 */
function getTransactionDetails($message, $outputDir) {
    // Tìm mã giao dịch trong câu hỏi
    if (preg_match('/(?:txn-|ref-|doc-|bank_ref|gl_doc)[\s:]*([A-Z0-9\-]+)/i', $message, $matches)) {
        $txn_id = strtoupper(trim($matches[1]));
        
        $reconcile_file = $outputDir . 'reconcile_result.csv';
        if (!file_exists($reconcile_file)) {
            return null;
        }
        
        $handle = fopen($reconcile_file, 'r');
        if (!$handle) return null;
        
        $headers = fgetcsv($handle);
        $bank_ref_idx = array_search('bank_ref', $headers);
        $gl_doc_idx = array_search('gl_doc', $headers);
        
        while (($row = fgetcsv($handle)) !== false) {
            $bank_ref = strtoupper(trim($row[$bank_ref_idx] ?? ''));
            $gl_doc = strtoupper(trim($row[$gl_doc_idx] ?? ''));
            
            if ($bank_ref === $txn_id || $gl_doc === $txn_id) {
                $data = array_combine($headers, $row);
                fclose($handle);
                return $data;
            }
        }
        
        fclose($handle);
    }
    
    return null;
}

/**
 * Lấy thông tin pipeline step
 */
function getPipelineInfo($message) {
    $steps = [
        'bước 1' => 'Phân tích dữ liệu: Kiểm tra chất lượng, format, encoding của bank statement và GL entries',
        'bước 2' => 'Chuẩn hóa dữ liệu: Làm sạch, chuẩn hóa format, loại bỏ ký tự đặc biệt',
        'bước 3' => 'Chính sách FX: Xử lý giao dịch ngoại tệ, quy đổi về VND',
        'bước 4a' => 'CORE MATCHING: Khớp chính xác theo reference number, amount, date',
        'bước 4' => 'Sinh viên ứng: Xử lý các trường hợp đặc biệt của sinh viên',
        'bước 5' => 'Chấm điểm: Tính điểm khớp cho các cặp giao dịch',
        'bước 6' => 'Ghép cặp tối ưu: Sử dụng thuật toán để tìm cặp tối ưu',
        'bước 7' => 'Hậu xử lý: Xử lý các trường hợp đặc biệt, partial payment, split',
        'bước 8' => 'Silver Layer: Hybrid matching (BM25 + Embedding) để tìm candidates',
        'bước 9' => 'Gold Layer: SLM (Ollama) phân loại và chuẩn hóa',
        'bước 10' => 'KPI: Tính toán các chỉ số hiệu suất',
        'bước 11' => 'Tổng hợp kết quả: Kết hợp tất cả các layer',
        'bước 12' => 'Audit & Monitoring: Giám sát và kiểm tra'
    ];
    
    foreach ($steps as $key => $desc) {
        if (stripos($message, $key) !== false) {
            return ['step' => $key, 'description' => $desc];
        }
    }
    
    return null;
}

/**
 * Lấy thống kê match types
 */
function getMatchTypeStats($outputDir) {
    $reconcile_file = $outputDir . 'reconcile_result.csv';
    if (!file_exists($reconcile_file)) {
        return null;
    }
    
    $handle = fopen($reconcile_file, 'r');
    if (!$handle) return null;
    
    $headers = fgetcsv($handle);
    $type_idx = array_search('match_type', $headers);
    if ($type_idx === false) {
        fclose($handle);
        return null;
    }
    
    $types = [];
    while (($row = fgetcsv($handle)) !== false) {
        $type = strtoupper(trim($row[$type_idx] ?? ''));
        if (!empty($type)) {
            $types[$type] = ($types[$type] ?? 0) + 1;
        }
    }
    
    fclose($handle);
    return $types;
}

/**
 * Gọi Ollama API với RAG context
 */
function callOllama($message, $history = [], $context_data = []) {
    $ollama_url = 'http://127.0.0.1:11434/api/generate';
    $model = 'qwen2.5:3b'; // Hoặc qwen2:7b nếu có
    
    // Tạo system prompt thông minh hơn
    $system_prompt = "Bạn là trợ lý AI chuyên sâu về hệ thống đối chiếu ngân hàng (Bank-GL Reconciliation).

**NHIỆM VỤ CỦA BẠN:**
1. Trả lời CHÍNH XÁC và TẬP TRUNG vào câu hỏi cụ thể
2. Sử dụng dữ liệu thực tế được cung cấp để trả lời
3. Không trả lời lan man, chỉ trả lời đúng câu hỏi được hỏi
4. Nếu có số liệu cụ thể, hãy sử dụng chúng
5. Trả lời bằng tiếng Việt, ngắn gọn, rõ ràng

**KIẾN THỨC VỀ HỆ THỐNG:**
- Hệ thống có 12 bước pipeline xử lý đối chiếu
- Các loại giao dịch: TUITION (Học phí), SALARY (Lương), FEE (Phí), ADJUSTMENT (Điều chỉnh), SERVICE (Dịch vụ), REFUND (Hoàn tiền), FX_RECEIPT (Giao dịch ngoại tệ), OTHER (Khác)
- Trạng thái: MATCH (Khớp), UNMATCHED (Không khớp), REVIEW (Cần xem xét), PENDING (Đang chờ)
- KPI metrics: Precision (Độ chính xác), Recall (Độ phủ), F1-Score, Auto Match Rate, Latency, Throughput, Health Score";

    // Xây dựng prompt với context data
    $prompt = $system_prompt . "\n\n";
    
    // Thêm dữ liệu context nếu có
    if (!empty($context_data)) {
        $prompt .= "**DỮ LIỆU THỰC TẾ HIỆN TẠI:**\n";
        
        if (isset($context_data['kpi'])) {
            $prompt .= "KPI Metrics:\n";
            $kpi = $context_data['kpi'];
            if (isset($kpi['metrics'])) {
                foreach ($kpi['metrics'] as $key => $value) {
                    $prompt .= "- $key: " . (is_numeric($value) ? number_format($value * 100, 2) . '%' : $value) . "\n";
                }
            } else {
                foreach ($kpi as $key => $value) {
                    if (is_numeric($value) && $value < 1 && $value > 0) {
                        $prompt .= "- $key: " . number_format($value * 100, 2) . "%\n";
                    } else {
                        $prompt .= "- $key: $value\n";
                    }
                }
            }
            $prompt .= "\n";
        }
        
        if (isset($context_data['statistics'])) {
            $stats = $context_data['statistics'];
            $prompt .= "Thống kê giao dịch:\n";
            $prompt .= "- Tổng số: " . ($stats['total'] ?? 0) . "\n";
            $prompt .= "- Đã khớp (MATCH): " . ($stats['matched'] ?? 0) . "\n";
            $prompt .= "- Chưa khớp (UNMATCHED): " . ($stats['unmatched'] ?? 0) . "\n";
            $prompt .= "- Cần xem xét (REVIEW): " . ($stats['review'] ?? 0) . "\n";
            $prompt .= "- Đang chờ (PENDING): " . ($stats['pending'] ?? 0) . "\n\n";
        }
        
        if (isset($context_data['transaction'])) {
            $txn = $context_data['transaction'];
            $prompt .= "Chi tiết giao dịch:\n";
            foreach ($txn as $key => $value) {
                if (!empty($value)) {
                    $prompt .= "- $key: $value\n";
                }
            }
            $prompt .= "\n";
        }
        
        if (isset($context_data['pipeline'])) {
            $pipeline = $context_data['pipeline'];
            $prompt .= "Thông tin Pipeline:\n";
            $prompt .= "- " . $pipeline['step'] . ": " . $pipeline['description'] . "\n\n";
        }
        
        if (isset($context_data['match_types'])) {
            $types = $context_data['match_types'];
            $prompt .= "Phân bố loại giao dịch:\n";
            foreach ($types as $type => $count) {
                $prompt .= "- $type: $count giao dịch\n";
            }
            $prompt .= "\n";
        }
    }
    
    // Thêm lịch sử hội thoại (tối đa 3 cặp cuối để tập trung)
    $recent_history = array_slice($history, -6);
    if (!empty($recent_history)) {
        $prompt .= "**LỊCH SỬ HỘI THOẠI:**\n";
        foreach ($recent_history as $item) {
            if (isset($item['role']) && isset($item['content'])) {
                $role = $item['role'] === 'user' ? 'Người dùng' : 'AI';
                $prompt .= $role . ": " . $item['content'] . "\n";
            }
        }
        $prompt .= "\n";
    }
    
    $prompt .= "**CÂU HỎI HIỆN TẠI:**\n";
    $prompt .= "Người dùng: " . $message . "\n\n";
    $prompt .= "**YÊU CẦU:**\n";
    $prompt .= "Hãy trả lời CHÍNH XÁC và TẬP TRUNG vào câu hỏi này. Sử dụng dữ liệu thực tế ở trên nếu có. Trả lời ngắn gọn, rõ ràng.\n\n";
    $prompt .= "AI: ";
    
    // Payload cho Ollama - điều chỉnh để tập trung hơn
    $payload = [
        'model' => $model,
        'prompt' => $prompt,
        'stream' => false,
        'options' => [
            'temperature' => 0.3, // Giảm temperature để tập trung hơn
            'top_p' => 0.85,     // Giảm top_p để ít lan man hơn
            'num_predict' => 800, // Giảm độ dài để trả lời ngắn gọn hơn
            'repeat_penalty' => 1.1 // Tránh lặp lại
        ]
    ];
    
    // Gọi API
    $ch = curl_init($ollama_url);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_POST, true);
    curl_setopt($ch, CURLOPT_POSTFIELDS, json_encode($payload));
    curl_setopt($ch, CURLOPT_HTTPHEADER, [
        'Content-Type: application/json'
    ]);
    curl_setopt($ch, CURLOPT_TIMEOUT, 60);
    
    $response = curl_exec($ch);
    $http_code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curl_error = curl_error($ch);
    curl_close($ch);
    
    if ($curl_error) {
        return [
            'error' => 'Không thể kết nối đến Ollama: ' . $curl_error,
            'suggestion' => 'Hãy đảm bảo Ollama đang chạy tại http://127.0.0.1:11434'
        ];
    }
    
    if ($http_code !== 200) {
        return [
            'error' => 'Ollama trả về lỗi: HTTP ' . $http_code,
            'suggestion' => 'Kiểm tra xem model ' . $model . ' đã được tải chưa'
        ];
    }
    
    $result = json_decode($response, true);
    
    if (!$result || !isset($result['response'])) {
        return [
            'error' => 'Không thể phân tích phản hồi từ Ollama',
            'raw_response' => substr($response, 0, 200)
        ];
    }
    
    return [
        'message' => trim($result['response']),
        'model' => $model,
        'done' => $result['done'] ?? true
    ];
}

