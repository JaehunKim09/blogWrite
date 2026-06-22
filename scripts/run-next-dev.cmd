@echo off
cd /d C:\workspace
call npm.cmd run dev 1>>C:\workspace\.server-logs\server.stdout.log 2>>C:\workspace\.server-logs\server.stderr.log
