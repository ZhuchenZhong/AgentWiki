@echo off
setlocal
rem Place this file beside the app environment and data directory.
rem Optional overrides: AGENTWIKI_PYTHON and AGENTWIKI_HOME.
if not defined AGENTWIKI_PYTHON set "AGENTWIKI_PYTHON=%~dp0app\Scripts\python.exe"
if not defined AGENTWIKI_HOME set "AGENTWIKI_HOME=%~dp0data"

if not exist "%AGENTWIKI_PYTHON%" (
    echo AgentWiki Python was not found. Set AGENTWIKI_PYTHON to the installed python.exe.
    pause
    exit /b 1
)

echo AgentWiki dashboard - keep this window open while using the dashboard.
echo Press Ctrl+C or close this window to stop the server. Wiki data is preserved.
"%AGENTWIKI_PYTHON%" -m agentwiki --instance "%AGENTWIKI_HOME%" serve %*
set "AGENTWIKI_EXIT_CODE=%ERRORLEVEL%"
if not "%AGENTWIKI_EXIT_CODE%"=="0" (
    echo AgentWiki exited with code %AGENTWIKI_EXIT_CODE%.
    pause
)
exit /b %AGENTWIKI_EXIT_CODE%
