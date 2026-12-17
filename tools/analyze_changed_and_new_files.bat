@echo off
call "%~dp0analyze_code_config.bat"
if not exist "%CLI_ANALYZER_PATH%\venv\Scripts\python.exe" (
    echo ERROR: no cli-code-analyzer with a venv at "%CLI_ANALYZER_PATH%".
    echo Set the CLI_ANALYZER_PATH environment variable to your cli-code-analyzer checkout.
    exit /b 1
)
cd /d "%~dp0.."

"%CLI_ANALYZER_PATH%\venv\Scripts\python.exe" "%CLI_ANALYZER_PATH%\main.py" --language %LANGUAGE% --path "." --only-changed --fail-on-warnings --verbosity minimal --output "code_analysis_results" --rules "code_analysis_rules.json"
exit /b %ERRORLEVEL%
