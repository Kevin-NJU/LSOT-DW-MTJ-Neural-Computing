@echo off
title COMSOL Desktop Bridge (Micromagnetics)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\comsol_session.ps1" -Action Listen
pause
