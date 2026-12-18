param([string]$Cli="arduino-cli")
$ErrorActionPreference='Stop'
$stage=Join-Path ([IO.Path]::GetTempPath()) ("ly-b02-"+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item -Recurse -LiteralPath "$PSScriptRoot/firmware/mother_bridge" -Destination "$stage/mother_bridge"
& $Cli version
& $Cli core list
& $Cli compile --jobs 4 --fqbn 'esp32:esp32:esp32s3:CDCOnBoot=default,FlashSize=8M,PartitionScheme=default' --build-path "$stage/build" --output-dir "$stage/out" "$stage/mother_bridge"
if ($LASTEXITCODE) { throw "Build failed" }
$files=Get-ChildItem "$stage/out" -Filter '*.bin'
if ($files.Count -ne 4) { throw "Expected bootloader, partitions, application and merged images" }
New-Item -ItemType Directory -Force -Path "$PSScriptRoot/build/mother-bridge" | Out-Null
foreach ($file in $files) {
    Copy-Item -LiteralPath $file.FullName -Destination "$PSScriptRoot/build/mother-bridge"
    Write-Output "$($file.Name) $($file.Length) $((Get-FileHash $file.FullName).Hash)"
}
