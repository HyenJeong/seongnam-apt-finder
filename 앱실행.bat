@echo off
chcp 65001 >nul
REM 성남 아파트 대출 진단 웹앱 실행기 (더블클릭)
REM 이 창을 닫으면 앱 서버도 꺼집니다. 계속 쓰려면 창을 열어두세요.

set PYTHONUTF8=1
set PY=C:\Users\MUSINSA\AppData\Local\Programs\Python\Python312\python.exe

cd /d "%~dp0"

echo.
echo  성남 아파트 대출 진단기를 실행합니다...
echo  잠시 후 브라우저가 자동으로 열립니다. (안 열리면 http://localhost:8501 접속)
echo  종료하려면 이 창에서 Ctrl+C 를 누르거나 창을 닫으세요.
echo.

"%PY%" -m streamlit run app.py --server.port=8501 --browser.gatherUsageStats=false

pause
