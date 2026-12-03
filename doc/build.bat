@echo off
pushd "%~dp0.."
.\env\Scripts\python.exe SCRIPTS\build_docs.py
popd
