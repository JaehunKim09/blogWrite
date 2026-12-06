@echo off
cd /d D:\workspace
call npm.cmd run dev 1>>D:\workspace\.server-logs\server.stdout.log 2>>D:\workspace\.server-logs\server.stderr.log
