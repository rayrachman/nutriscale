@echo off
REM Build Nutriscale.exe (PyInstaller onefile, jendela desktop pywebview)
setlocal
cd /d "%~dp0"

python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name Nutriscale ^
    --icon "assets\icon_nutriscale.ico" ^
    --add-data "app.py;." ^
    --add-data "style.css;." ^
    --add-data "calculator.py;." ^
    --add-data "database.py;." ^
    --add-data "exporter.py;." ^
    --add-data "assets;assets" ^
    --add-data "dataset;dataset" ^
    --add-data ".streamlit;.streamlit" ^
    --hidden-import exporter --hidden-import calculator --hidden-import database ^
    --hidden-import docx --collect-all docx ^
    --hidden-import PIL --collect-all PIL ^
    --hidden-import pandas --hidden-import matplotlib --hidden-import matplotlib.pyplot ^
    --hidden-import matplotlib.backends.backend_agg ^
    --collect-data matplotlib ^
    --collect-all streamlit ^
    --collect-all webview ^
    --hidden-import webview.platforms.winforms ^
    --hidden-import streamlit.web.cli ^
    --exclude-module tensorflow --exclude-module keras --exclude-module torch ^
    --exclude-module torchvision --exclude-module jax --exclude-module jaxlib ^
    --exclude-module pyproj --exclude-module geopandas --exclude-module shapely ^
    --exclude-module scipy --exclude-module sklearn --exclude-module cv2 ^
    --exclude-module IPython --exclude-module notebook ^
    desktop.py

if errorlevel 1 (
    echo GAGAL: build Nutriscale.exe tidak selesai.
    exit /b 1
)
echo SELESAI: dist\Nutriscale.exe
