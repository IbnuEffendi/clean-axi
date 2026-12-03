@echo off
title Install clean-axi and AI Skill

echo ========================================================
echo Installing clean-axi CLI globally via pip...
echo ========================================================
pip install -e .
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install clean-axi via pip. Please ensure Python and pip are installed.
    pause
    exit /b 1
)

echo.
echo ========================================================
echo Registering clean-axi skill for detected AI agents...
echo ========================================================
set "INSTALLED_ANY=0"

if exist "%USERPROFILE%\.gemini" (
    set "GEMINI_SKILL=%USERPROFILE%\.gemini\config\skills\clean-axi"
    if not exist "%GEMINI_SKILL%" mkdir "%GEMINI_SKILL%"
    copy /y "SKILL.md" "%GEMINI_SKILL%\SKILL.md" >nul
    echo [OK] Antigravity / Gemini skill installed to %GEMINI_SKILL%\SKILL.md
    set "INSTALLED_ANY=1"
)

if exist "%USERPROFILE%\.claude" (
    set "CLAUDE_SKILL=%USERPROFILE%\.claude\skills\clean-axi"
    if not exist "%CLAUDE_SKILL%" mkdir "%CLAUDE_SKILL%"
    copy /y "SKILL.md" "%CLAUDE_SKILL%\SKILL.md" >nul
    echo [OK] Claude Code skill installed to %CLAUDE_SKILL%\SKILL.md
    set "INSTALLED_ANY=1"
)

if exist "%USERPROFILE%\.agents" (
    set "AGENTS_SKILL=%USERPROFILE%\.agents\skills\clean-axi"
    if not exist "%AGENTS_SKILL%" mkdir "%AGENTS_SKILL%"
    copy /y "SKILL.md" "%AGENTS_SKILL%\SKILL.md" >nul
    echo [OK] Generic .agents skill installed to %AGENTS_SKILL%\SKILL.md
    set "INSTALLED_ANY=1"
)

if "%INSTALLED_ANY%"=="0" (
    echo [INFO] No .gemini, .claude, or .agents directory found in %USERPROFILE%.
    echo Copy SKILL.md manually to your AI agent's skills directory.
)

echo.
echo ========================================================
echo INSTALLATION COMPLETE!
echo Try running:
echo   clean-axi status
echo   clean-axi map --format table
echo   clean-axi audit-ram
echo ========================================================
pause
