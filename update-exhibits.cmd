@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
title 전시 정보 업데이트
echo 전시 정보를 문화포털에서 새로 받습니다. 1~5분 걸립니다(10초에 1번만 부를 수 있음).
echo.
python scripts\build_exhibits.py
if errorlevel 1 goto fail
git add docs/data/exhibit.json data/exhibit/sites.json
git diff --cached --quiet
if not errorlevel 1 (
  echo.
  echo 바뀐 전시가 없습니다. 사이트는 그대로입니다.
  goto end
)
git commit -q -m "전시 정보 갱신 %date%"
if errorlevel 1 goto fail
git push -q
if errorlevel 1 goto fail
echo.
echo 완료했습니다. 1~2분 뒤 사이트에 반영됩니다.
goto end
:fail
echo.
echo 실패했습니다. 이 창의 메시지를 Claude에게 보여 주세요.
:end
echo.
pause
