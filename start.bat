@echo off
rem Change the URL if umbrel.local does not resolve on your network (use the node IP).
cd /d "%~dp0"
python server.py --mempool http://umbrel.local:3006
pause
