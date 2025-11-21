@echo off
chcp 65001 >nul
cd /d "C:\xampp\htdocs\Code_Fes_2025 (3) final\Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025"
set PYTHONIOENCODING=utf-8
set PYTHONUNBUFFERED=1
"python" "C:\xampp\htdocs\Code_Fes_2025 (3) final\Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025\src\run_full_pipeline.py" >> "C:\xampp\htdocs\Code_Fes_2025 (3) final\Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025\output\pipeline_log_20251116053238.txt" 2>&1
