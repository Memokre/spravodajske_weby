@echo off
pushd "%~dp0.."
if exist ".\env\Scripts\python.exe" (
    .\env\Scripts\python.exe SCRIPTS\build_docs.py
) else (
    python SCRIPTS\build_docs.py
)
popd
