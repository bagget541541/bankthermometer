@echo off
setlocal
rem Update daily market data and recalculate scores (SQLite mode)
cd /d "%~dp0"
set "DB_URL=sqlite:///dev.db"
set "UPDATE_LOG=logs\daily_update.log"
set "SUCCESS_LOG=logs\daily_update_last_success.log"
if not exist "logs" mkdir "logs"
if not exist "logs" goto :logfail

echo Last successful update:
if exist "%SUCCESS_LOG%" (
    type "%SUCCESS_LOG%"
) else (
    echo No successful update recorded yet.
)
echo.
>>"%UPDATE_LOG%" echo [%date% %time%] START
if errorlevel 1 goto :logfail

set "UPDATE_STEP=1/3 daily prices and valuation"
echo [1/3] Updating daily prices and valuation data ...
python scripts/update_daily.py
if errorlevel 1 goto :fail

set "UPDATE_STEP=2/3 scores and signals"
echo [2/3] Recalculating scores and signals ...
python scripts/calculate_scores.py
if errorlevel 1 goto :fail

set "UPDATE_STEP=3/3 month-end historical scores"
echo [3/3] Backfilling month-end historical scores (idempotent) ...
python scripts/backfill_history_scores.py
if errorlevel 1 goto :fail

>"%SUCCESS_LOG%" echo [%date% %time%] SUCCESS - all 3 steps completed
if errorlevel 1 goto :logfail
>>"%UPDATE_LOG%" type "%SUCCESS_LOG%"
if errorlevel 1 goto :logfail
echo.
echo Update finished successfully.
echo Last successful update saved to: %SUCCESS_LOG%
echo Run history: %UPDATE_LOG%
pause
exit /b 0

:fail
>>"%UPDATE_LOG%" echo [%date% %time%] FAILED - %UPDATE_STEP%
echo.
echo Update FAILED. Check the log messages above, then rerun.
echo Failed step recorded in: %UPDATE_LOG%
pause
exit /b 1

:logfail
echo.
echo Cannot write update timestamps. Check the logs directory permissions and free space.
pause
exit /b 1
