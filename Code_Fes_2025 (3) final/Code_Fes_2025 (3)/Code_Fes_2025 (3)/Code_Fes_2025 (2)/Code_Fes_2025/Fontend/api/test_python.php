<?php
/**
 * API test Python integration
 */

header('Content-Type: application/json');

$input = json_decode(file_get_contents('php://input'), true);
$action = $input['action'] ?? 'test_python';

// Tìm thư mục Python
$possibleDirs = [
    __DIR__ . '/../python_demo/',
    __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/Code_Fes_2025/',
    __DIR__ . '/../../python_backend/',
];

$pythonDir = null;
foreach ($possibleDirs as $dir) {
    if (is_dir($dir)) {
        $pythonDir = $dir;
        break;
    }
}

switch ($action) {
    case 'test_python':
        testPythonVersion();
        break;
    case 'test_pipeline':
        testPipeline($pythonDir);
        break;
    case 'check_files':
        checkFiles($pythonDir);
        break;
    default:
        echo json_encode(['error' => 'Invalid action']);
}

function testPythonVersion() {
    $commands = ['python --version', 'python3 --version', 'py --version'];
    
    foreach ($commands as $cmd) {
        exec("$cmd 2>&1", $output, $returnCode);
        if ($returnCode === 0) {
            echo json_encode([
                'success' => true,
                'command' => $cmd,
                'output' => implode("\n", $output)
            ]);
            return;
        }
    }
    
    echo json_encode([
        'success' => false,
        'error' => 'Python not found. Please install Python 3.8+'
    ]);
}

function testPipeline($pythonDir) {
    if (!$pythonDir) {
        echo json_encode([
            'success' => false,
            'error' => 'Python directory not found'
        ]);
        return;
    }
    
    // Tìm Python command
    $pythonCmd = findPythonCommand();
    if (!$pythonCmd) {
        echo json_encode([
            'success' => false,
            'error' => 'Python executable not found'
        ]);
        return;
    }
    
    // Tìm main script
    $mainScript = $pythonDir . 'main.py';
    if (!file_exists($mainScript)) {
        echo json_encode([
            'success' => false,
            'error' => 'main.py not found in ' . $pythonDir
        ]);
        return;
    }
    
    // Chạy script
    $command = sprintf(
        'cd %s && %s %s 2>&1',
        escapeshellarg($pythonDir),
        $pythonCmd,
        escapeshellarg($mainScript)
    );
    
    exec($command, $output, $returnCode);
    
    echo json_encode([
        'success' => $returnCode === 0,
        'command' => $command,
        'output' => implode("\n", $output),
        'return_code' => $returnCode
    ]);
}

function checkFiles($pythonDir) {
    if (!$pythonDir) {
        echo json_encode([
            'success' => false,
            'error' => 'Python directory not found'
        ]);
        return;
    }
    
    $dataDir = $pythonDir . 'data/';
    $outputDir = $pythonDir . 'output/';
    
    $inputFiles = [
        'bank_stmt.csv',
        'gl_entries.csv',
        'fx_rates.csv'
    ];
    
    $outputFiles = [
        'matched_transactions.csv',
        'unmatched_bank.csv',
        'unmatched_gl.csv',
        'discrepancies.csv',
        'kpi_metrics.json',
        'progress.json'
    ];
    
    $inputFileStatus = [];
    foreach ($inputFiles as $file) {
        $inputFileStatus[] = [
            'name' => $file,
            'exists' => file_exists($dataDir . $file),
            'size' => file_exists($dataDir . $file) ? filesize($dataDir . $file) : 0
        ];
    }
    
    $outputFileStatus = [];
    foreach ($outputFiles as $file) {
        $outputFileStatus[] = [
            'name' => $file,
            'exists' => file_exists($outputDir . $file),
            'size' => file_exists($outputDir . $file) ? filesize($outputDir . $file) : 0
        ];
    }
    
    echo json_encode([
        'success' => true,
        'python_dir' => $pythonDir,
        'data_dir' => $dataDir,
        'output_dir' => $outputDir,
        'input_files' => $inputFileStatus,
        'output_files' => $outputFileStatus
    ]);
}

function findPythonCommand() {
    $commands = ['python', 'python3', 'py'];
    
    foreach ($commands as $cmd) {
        exec("$cmd --version 2>&1", $output, $returnCode);
        if ($returnCode === 0) {
            return $cmd;
        }
    }
    
    return null;
}
?>

