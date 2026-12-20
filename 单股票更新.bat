@echo off
rem Update daily price data for ONE stock (rate-limit probe; single attempt, no auto-retry)
rem Usage: double-click and enter a code, or drag this bat file ... or run: 单股票更新.bat 601398
cd /d "%~dp0"
set DB_URL=sqlite:///dev.db

set CODE=%1
if "%CODE%"=="" (
    set /p CODE=Enter stock code ^(6 digits, default 600036^):
)
if "%CODE%"=="" set CODE=600036

echo Updating %CODE% (single attempt, no auto-retry) ...
python scripts/update_single.py %CODE%
if errorlevel 1 goto :fail

echo.
echo OK. If this passed, run the full daily update bat.
pause
exit /b 0

:fail
echo.
echo FAILED. If it is an Eastmoney push2 rate-limit error:
echo   do NOT rerun repeatedly - wait 2+ hours silently, or switch network (mobile hotspot).
pause
exit /b 1
