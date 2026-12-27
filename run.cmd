@echo off
setlocal
cd /d "%~dp0"
if "%JAVA_HOME%"=="" (java -jar pvpn-next.jar %*) else ("%JAVA_HOME%\bin\java.exe" -jar pvpn-next.jar %*)
