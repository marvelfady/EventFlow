@echo off
cd /d "%~dp0"
if not exist bin mkdir bin
where g++ >nul 2>&1
if not errorlevel 1 goto gcc
if exist "D:\Qt\Tools\mingw1510_64\bin\g++.exe" set "PATH=D:\Qt\Tools\mingw1510_64\bin;%PATH%"
if exist "C:\Qt\Tools\mingw1510_64\bin\g++.exe" set "PATH=C:\Qt\Tools\mingw1510_64\bin;%PATH%"
where g++ >nul 2>&1
if not errorlevel 1 goto gcc
where cl >nul 2>&1
if errorlevel 1 goto missing
cl /nologo /EHsc /std:c++17 /O2 /Fe:bin\EventFlow.exe main.cpp
exit /b %errorlevel%
:gcc
g++ -std=c++17 -O2 -static main.cpp -o bin\EventFlow.exe
exit /b %errorlevel%
:missing
echo Install a C++17 compiler or build EventFlow.sln in Visual Studio.
exit /b 1
