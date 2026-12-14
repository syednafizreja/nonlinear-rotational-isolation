@echo off
setlocal
if not exist "ground_motions\elcentro_NS.dat" goto missing_record
where.exe uv >nul 2>&1
if not errorlevel 1 goto use_uv
goto use_python

:use_uv
uv run --python 3.12 --with-requirements requirements.txt python rotational_isolation.py --record "ground_motions\elcentro_NS.dat" --out "results_elcentro"
if errorlevel 1 goto failed
goto done

:use_python
py -3.12 --version >nul 2>&1
if errorlevel 1 (
  echo Install uv or Python 3.12, then try again.
  goto failed
)
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" rotational_isolation.py --record "ground_motions\elcentro_NS.dat" --out "results_elcentro"
if errorlevel 1 goto failed
goto done

:failed
echo The analysis returned an error. Check the terminal output above.
pause
exit /b 1

:missing_record
echo The raw accelerogram is not included in this repository.
echo Download and verify it using the "Reproduce the analysis" section in README.md.
pause
exit /b 1

:done
echo Analysis complete. Results are in results_elcentro.
pause
exit /b 0
