@echo off
rem Orange Dots - desktop. Connects to mempool.space by default; switch to "My node" in the page.
rem If umbrel.local does not resolve on your network, put your node's IP below.
cd /d "%~dp0"
python server.py --node http://umbrel.local:3006
pause
