@echo off
rem Start the Bank Thermometer Streamlit app (SQLite mode)
cd /d "%~dp0"
set DB_URL=sqlite:///dev.db
echo Starting Bank Thermometer at http://localhost:8501 ...
python -m streamlit run app/main.py --server.port 8501
pause
