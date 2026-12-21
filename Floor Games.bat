@echo off
setlocal
title Steamoji floor games
cd /d "%~dp0"

rem ===== Settings =====
rem SCREEN: which screen the projector is (0 = main screen, 1 = usually the projector)
set SCREEN=1
rem PORT: auto finds the LiDAR by itself; or put e.g. COM4
set PORT=auto
rem ====================

:menu
cls
echo.
echo   =============================================
echo      STEAMOJI VICTORIA  -  FLOOR GAMES
echo   =============================================
echo.
echo     1   Bubbles
echo     2   Bubble Blitz   (15-second challenge)
echo     3   Football
echo     4   Footprints
echo     5   Brick breaker
echo     6   Santa's Sleigh Jump   (everyone jumps over the logs)
echo     7   Chimney Drop          (15-second present delivery)
echo     8   Floor Paint           (paint with your feet)
echo     9   Scratch mouse  - move only      (feet steer the pointer)
echo     0   Scratch mouse  - move + click   (stomping also clicks)
echo.
echo     C   Calibrate      (do this after moving the projector or LiDAR)
echo     Q   Quit           (also stops the LiDAR)
echo.
echo   In a game:  Esc = back to this menu,  R = reset,  D = show feet,  C = targets
echo.
choice /c 1234567890CQ /n /m "  Choose: "
set PICK=%errorlevel%
if "%PICK%"=="12" goto quit
if "%PICK%"=="11" goto calibrate

if not exist calibration.json (
  echo.
  echo   Not calibrated yet on this computer - starting calibration first.
  timeout /t 3 >nul
  goto calibrate
)
call :start_bridge
if "%PICK%"=="1" call :game bubble_game.py
if "%PICK%"=="2" call :game bubble_blitz.py
if "%PICK%"=="3" call :game football_game.py
if "%PICK%"=="4" call :game footprints.py
if "%PICK%"=="5" call :game brick_breaker.py
if "%PICK%"=="6" call :game santa_jump.py
if "%PICK%"=="7" call :game chimney_drop.py
if "%PICK%"=="8" call :game floor_paint.py
if "%PICK%"=="9" call :mouse
if "%PICK%"=="10" call :mouse --click
goto menu

rem ----------------------------------------------------------------
:game
py %1 --display %SCREEN%
if errorlevel 1 pause
exit /b

:mouse
taskkill /fi "windowtitle eq LiDAR mouse*" /f >nul 2>&1
start "LiDAR mouse" cmd /k py lidar_mouse.py %1
echo.
echo   Scratch mouse is running in its own window. Close that window to stop it.
timeout /t 4 >nul
exit /b

:start_bridge
tasklist /v /fi "imagename eq cmd.exe" | find /i "LiDAR bridge" >nul
if errorlevel 1 (
  start "LiDAR bridge" /min cmd /k py lidar_bridge.py run --port %PORT%
  timeout /t 3 /nobreak >nul
)
exit /b

:stop_bridge
taskkill /fi "windowtitle eq LiDAR bridge*" /t /f >nul 2>&1
taskkill /fi "windowtitle eq LiDAR mouse*" /t /f >nul 2>&1
exit /b

rem ----------------------------------------------------------------
:calibrate
call :stop_bridge
cls
echo.
echo   CALIBRATION  -  step 1 of 2: the empty room
echo   ------------------------------------------
py lidar_bridge.py background --port %PORT%
if errorlevel 1 goto failed
echo.
echo   CALIBRATION  -  step 2 of 2: the 4 targets
echo   ------------------------------------------
echo   The targets are opening on the projector...
start "targets" py bubble_game.py --display %SCREEN% --targets
timeout /t 4 /nobreak >nul
py lidar_bridge.py calibrate --port %PORT%
if errorlevel 1 goto failed
taskkill /fi "windowtitle eq Stomp the Steamoji bubbles*" /f >nul 2>&1
echo.
echo   Calibration done.
pause
goto menu

:failed
echo.
echo   Something went wrong - read the message above.
echo   (LiDAR plugged in? RoboStudio closed? Run calibration again from the menu.)
pause
goto menu

:quit
call :stop_bridge
endlocal
exit /b
