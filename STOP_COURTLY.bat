@echo off
REM ===========================================================================
REM  Courtly - one-command stop (Windows)
REM  Stops ONLY the Courtly launcher-owned backend + frontend + local 7B
REM  evaluator. Ollama ("ollama serve") is left running by default because it is
REM  a shared, long-lived service; pass -StopOllama to stop it too:
REM      STOP_COURTLY.bat -StopOllama
REM  Never terminates unrelated processes - ownership is verified before stopping.
REM ===========================================================================
setlocal
set "SCRIPT_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%scripts\stop_courtly_local.ps1" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [Courtly] Stop reported exit code %RC%. Review the messages above.
)
exit /b %RC%
