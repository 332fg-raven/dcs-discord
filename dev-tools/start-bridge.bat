@echo off
rem A running installed app would be a second bridge to the same overlay, so stop it first.
tasklist /fi "imagename eq DCS-Discord.exe" | find /i "DCS-Discord.exe" >nul && taskkill /f /im DCS-Discord.exe
py "%~dp0..\bridge\dcs_discord.py" %*
pause
