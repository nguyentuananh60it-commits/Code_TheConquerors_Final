# PowerShell script để khởi động Streamlit ở background
# Sử dụng bởi PHP API start_streamlit.php

param(
    [string]$WorkingDir = ".",
    [string]$Port = "8501"
)

# Chuyển vào thư mục làm việc
Set-Location $WorkingDir

# Kiểm tra Streamlit đã được cài đặt chưa
$streamlitCmd = Get-Command streamlit -ErrorAction SilentlyContinue
if (-not $streamlitCmd) {
    Write-Host "ERROR: Streamlit chua duoc cai dat" -ForegroundColor Red
    exit 1
}

# Kiểm tra file app.py có tồn tại không
if (-not (Test-Path "app.py")) {
    Write-Host "ERROR: File app.py khong ton tai trong thu muc: $WorkingDir" -ForegroundColor Red
    exit 1
}

# Kiểm tra port đã được sử dụng chưa
$portInUse = Test-NetConnection -ComputerName localhost -Port $Port -WarningAction SilentlyContinue -InformationLevel Quiet
if ($portInUse) {
    Write-Host "INFO: Port $Port da duoc su dung - Streamlit co the da dang chay" -ForegroundColor Yellow
    exit 0
}

# Khởi động Streamlit ở background
Write-Host "INFO: Dang khoi dong Streamlit server tren port $Port..." -ForegroundColor Green

try {
    # Sử dụng Start-Process để chạy ở background
    $processInfo = New-Object System.Diagnostics.ProcessStartInfo
    $processInfo.FileName = "streamlit"
    $processInfo.Arguments = "run app.py --server.headless true --server.port $Port --server.address localhost"
    $processInfo.WorkingDirectory = $WorkingDir
    $processInfo.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $processInfo.CreateNoWindow = $true
    $processInfo.UseShellExecute = $false
    $processInfo.RedirectStandardOutput = $true
    $processInfo.RedirectStandardError = $true
    
    $process = [System.Diagnostics.Process]::Start($processInfo)
    
    # Đợi một chút để server khởi động
    Start-Sleep -Seconds 3
    
    # Kiểm tra process còn chạy không
    if (-not $process.HasExited) {
        Write-Host "SUCCESS: Streamlit server da duoc khoi dong (PID: $($process.Id))" -ForegroundColor Green
        Write-Host "URL: http://localhost:$Port" -ForegroundColor Cyan
        exit 0
    } else {
        Write-Host "ERROR: Streamlit server da dung ngay sau khi khoi dong" -ForegroundColor Red
        exit 1
    }
} catch {
    Write-Host "ERROR: Khong the khoi dong Streamlit: $_" -ForegroundColor Red
    exit 1
}


