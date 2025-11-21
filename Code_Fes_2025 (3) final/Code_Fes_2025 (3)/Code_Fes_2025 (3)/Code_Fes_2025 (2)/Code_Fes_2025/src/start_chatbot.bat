@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ======================================================================
echo === KHOI DONG CHAT BOT ===
echo ======================================================================
echo.
echo Dang kiem tra Ollama...
python -c "import requests; r = requests.get('http://localhost:11434/api/tags', timeout=2); print('✓ Ollama dang chay'); models = [m.get('name') for m in r.json().get('models', [])]; print('✓ qwen2:7b san sang' if 'qwen2:7b' in models else '⚠ Can pull: ollama pull qwen2:7b')" 2>nul
if errorlevel 1 (
    echo ⚠ Ollama chua chay - Vui long khoi dong Ollama truoc
    pause
    exit /b 1
)
echo.
echo Dang khoi dong Streamlit app...
echo.
streamlit run app.py
pause
