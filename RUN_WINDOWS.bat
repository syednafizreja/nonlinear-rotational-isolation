@echo off
setlocal
set "EXPECTED_SHA256=FD6E0EC6EC0D8EB8FF01152CE86B8F2A815F18FD95BDC32FC7A655CD70DD45B0"
if not exist "ground_motions\elcentro_NS.dat" goto missing_record
set "ACTUAL_SHA256="
for /f "skip=1 tokens=*" %%H in ('certutil -hashfile "ground_motions\elcentro_NS.dat" SHA256') do if not defined ACTUAL_SHA256 set "ACTUAL_SHA256=%%H"
if /I not "%ACTUAL_SHA256%"=="%EXPECTED_SHA256%" goto invalid_record
where.exe uv >nul 2>&1
if not errorlevel 1 goto use_uv
goto use_python

:use_uv
uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover -s tests -v
if errorlevel 1 goto failed
uv run --python 3.12 --with-requirements requirements.txt python rotational_isolation.py --record "ground_motions\elcentro_NS.dat" --out "results_elcentro"
if errorlevel 1 goto failed
uv run --python 3.12 --with-requirements requirements.txt python opensees_rotational_isolation.py --record "ground_motions\elcentro_NS.dat" --out "results_opensees_elcentro"
if errorlevel 1 goto failed
uv run --python 3.12 --with-requirements requirements.txt python scripts\make_readme_board.py
if errorlevel 1 goto failed
uv run --python 3.12 --with-requirements requirements.txt python scripts\build_interview_materials.py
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
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 goto failed
".venv\Scripts\python.exe" rotational_isolation.py --record "ground_motions\elcentro_NS.dat" --out "results_elcentro"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" opensees_rotational_isolation.py --record "ground_motions\elcentro_NS.dat" --out "results_opensees_elcentro"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" scripts\make_readme_board.py
if errorlevel 1 goto failed
".venv\Scripts\python.exe" scripts\build_interview_materials.py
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

:invalid_record
echo The El Centro record does not match the documented SHA-256 checksum.
echo Expected: %EXPECTED_SHA256%
echo Actual:   %ACTUAL_SHA256%
pause
exit /b 1

:done
echo Tests, analyses, and presentation materials are complete.
pause
exit /b 0
