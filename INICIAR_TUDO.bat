@echo off
title F1 PitWall - Iniciar Completo
echo ========================================================
echo       F1 TELEMETRY PITWALL LIVE - INICIANDO SISTEMA
echo ========================================================
start "F1 PitWall Backend" "E:\IdeaForge\projects\f1-telemetry-pitwall-live\1_INICIAR_BACKEND.bat"
timeout /t 3 /nobreak >nul
start "F1 PitWall Frontend" "E:\IdeaForge\projects\f1-telemetry-pitwall-live\2_INICIAR_FRONTEND.bat"
timeout /t 2 /nobreak >nul
start http://localhost:5174
echo Sistema iniciado! Abrindo http://localhost:5174 no navegador.
