@echo off
chcp 65001 >nul
REM ============================================================
REM  注册「简播」到系统"打开方式"列表（当前用户，无需管理员）
REM  请把本脚本放在 简播.exe 同级目录后运行
REM  说明：Win10/11 默认应用仍需在 设置-应用-默认应用 中最终确认
REM  缩略图：复用系统自带属性缩略图处理器，关联后仍显示视频封面
REM ============================================================

setlocal
set "EXE=%~dp0简播.exe"
if not exist "%EXE%" (
    echo [错误] 未找到 简播.exe，请将本脚本放在 exe 同级目录。
    pause
    exit /b 1
)

set "PROGID=JianBo.Player"
set "KEY=HKCU\Software\Classes\%PROGID%"
set "THUMB_GUID={BB2E617C-0920-11d1-9A0B-00C04FC2D6C1}"
set "THUMB_CLSID={9DBD2C50-62AD-11D0-B806-00C04FD706EC}"

echo 注册程序标识...
reg add "%KEY%" /ve /d "简播" /f >nul
reg add "%KEY%\DefaultIcon" /ve /d "\"%EXE%\",0" /f >nul
reg add "%KEY%\shell\open\command" /ve /d "\"%EXE%\" \"%%1\"" /f >nul

echo 注册缩略图处理器（复用系统属性缩略图提供程序）...
reg add "%KEY%\ShellEx\%THUMB_GUID%" /ve /d "%THUMB_CLSID%" /f >nul

echo 关联视频格式...
for %%F in (.mp4 .mkv .mov .avi .flv .webm .m4v .ts .m2ts .wmv .mpg .mpeg .rmvb .3gp) do (
    reg add "HKCU\Software\Classes\%%F\OpenWithProgIds" /v "%PROGID%" /reg:64 /d "" /f >nul
    reg add "HKCU\Software\Classes\%%F\ShellEx\%THUMB_GUID%" /ve /d "%THUMB_CLSID%" /f >nul
)

echo.
echo 完成！右键视频文件 - 打开方式 中即可选择"简播"。
echo 如需设为默认：设置 - 应用 - 默认应用，按格式选择本播放器。
echo 若缩略图未立即刷新：按 F5 刷新资源管理器，或重启资源管理器后查看。
pause
endlocal
