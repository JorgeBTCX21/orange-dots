@echo off
rem Orange Dots - Windows. Connects to mempool.space by default; switch to "My node" in the page.
rem If umbrel.local does not resolve on your network, put your node's IP below.
cd /d "%~dp0"
set "NODE=http://umbrel.local:3006"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python 3 is required: https://www.python.org/downloads/
  echo Or download the standalone orange-dots.exe from the GitHub Releases page.
  pause
  exit /b 1
)
%PY% server.py --node %NODE%
pause
