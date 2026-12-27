@echo off
REM ===========================================================================
REM  Courtly - one-command start (Windows)
REM  Launches Ollama (3B simulation) + local 7B evaluator (lazy) + backend +
REM  production frontend. Idempotent: re-running when a healthy stack is already
REM  up simply reuses it. Fully offline - no Kaggle / cloud calls.
REM  Pass-through args are forwarded, e.g.  START_COURTLY.bat -Build
REM ===========================================================================
setlocal
set "SCRIPT_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%scripts\start_courtly_local.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [Courtly] Startup failed with exit code %RC%. Review the messages above.
) else (
  echo.
  echo [Courtly] Ready. Open http://127.0.0.1:3000  ^(stop with STOP_COURTLY.bat^)
)
exit /b %RC%
