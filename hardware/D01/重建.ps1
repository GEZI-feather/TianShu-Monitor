param(
    [Parameter(Mandatory=$true)][string] $Destination,
    [string] $FreeCAD = "$env:USERPROFILE\Apps\FreeCAD-1.1.4",
    [string] $Blender = "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
)
$ErrorActionPreference='Stop'
if((Test-Path -LiteralPath $Destination) -and (Get-ChildItem -LiteralPath $Destination -Force)) { throw '请选择全新或空白目录。' }
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$Destination = (Resolve-Path -LiteralPath $Destination).Path
foreach($n in @('build.py','render.py','LY.spec.json')){Copy-Item -LiteralPath (Join-Path $PSScriptRoot $n) -Destination $Destination}
$env:Path = (Join-Path $FreeCAD 'bin')+';'+$env:Path
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_PLUGIN_PATH=Join-Path $FreeCAD 'lib\qt6\plugins'
$env:PYTHONIOENCODING='utf-8'
& (Join-Path $FreeCAD 'bin\python.exe') (Join-Path $Destination 'build.py')
if($LASTEXITCODE -ne 0){throw 'FreeCAD 生成或核验失败。'}
& $Blender --background --factory-startup --python-exit-code 1 -P (Join-Path $Destination 'render.py')
if($LASTEXITCODE -ne 0){throw 'Blender 渲染失败。'}
Write-Output "已生成概念外观与展示图，路径 $Destination"
