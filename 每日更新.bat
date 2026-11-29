@echo off
rem Update daily market data and recalculate scores (SQLite mode)
cd /d "%~dp0"
set DB_URL=sqlite:///dev.db

echo [1/2] Updating daily prices and valuation data ...
python scripts/update_daily.py
if errorlevel 1 goto :fail

echo [2/2] Recalculating scores and signals ...
python scripts/calculate_scores.py
if errorlevel 1 goto :fail

echo.
echo Update finished successfully.
pause
exit /b 0

:fail
echo.
echo Update FAILED. Check the log messages above, then rerun.
pause
exit /b 1
