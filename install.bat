@echo off
rem Double-click to install Mock Interviewer on Windows. Runs install.ps1 without changing your PowerShell settings.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
