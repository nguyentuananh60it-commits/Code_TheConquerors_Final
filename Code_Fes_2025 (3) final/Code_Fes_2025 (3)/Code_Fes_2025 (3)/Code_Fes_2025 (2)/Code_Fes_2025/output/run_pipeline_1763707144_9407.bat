@echo off
chcp 65001 >nul
cd /d "D:\xampp\htdocs\Code_Fes_2025 (3) final\Code_Fes_2025 (3) final\Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025"
set PYTHONIOENCODING=utf-8
set PYTHONUNBUFFERED=1
"python" "D:\xampp\htdocs\Code_Fes_2025 (3) final\Code_Fes_2025 (3) final\Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025\src\run_full_pipeline.py" >> "D:\xampp\htdocs\Code_Fes_2025 (3) final\Code_Fes_2025 (3) final\Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025\output\pipeline_log_20251121073904.txt" 2>&1
