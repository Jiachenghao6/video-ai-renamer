# 在桌面与开始菜单创建带图标的快捷方式（用 pythonw，无控制台黑窗）。
# 用法：右键“用 PowerShell 运行”，或 powershell -ExecutionPolicy Bypass -File scripts\create_shortcuts.ps1
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $pythonw)) { $pythonw = 'pythonw.exe' }
$icon = Join-Path $root 'assets\icon.ico'
$name = '视频素材AI重命名工具.lnk'

$targets = @(
  [Environment]::GetFolderPath('Desktop'),
  (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs')
)

$ws = New-Object -ComObject WScript.Shell
foreach ($dir in $targets) {
  if (-not (Test-Path $dir)) { continue }
  $lnk = Join-Path $dir $name
  $sc = $ws.CreateShortcut($lnk)
  $sc.TargetPath = $pythonw
  $sc.Arguments = '-m app.main'
  $sc.WorkingDirectory = $root
  if (Test-Path $icon) { $sc.IconLocation = $icon }
  $sc.Description = '视频素材 AI 重命名工具'
  $sc.Save()
  Write-Output "已创建: $lnk"
}
Write-Output '完成。以后双击桌面图标即可启动（无黑窗）。'
