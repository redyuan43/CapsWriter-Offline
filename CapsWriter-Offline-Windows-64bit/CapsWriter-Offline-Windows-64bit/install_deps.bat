@echo off
echo 安装CapsWriter GUI所需的依赖包...
echo.

echo 正在安装依赖包，请稍候...
pip install numpy keyboard websockets rich pillow sounddevice watchdog pydub

if %errorlevel% equ 0 (
    echo.
    echo 依赖包安装成功！
    echo 现在可以运行 start_gui_simple.bat 启动GUI
) else (
    echo.
    echo 依赖包安装失败，请检查网络连接或Python环境
)

echo.
pause