param([string]$Cli="arduino-cli", [string]$Out="$PSScriptRoot/build")
$ErrorActionPreference='Stop'
$stage=Join-Path ([IO.Path]::GetTempPath()) ("ts-monitor-"+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage -Force | Out-Null
Copy-Item -Recurse -LiteralPath "$PSScriptRoot/firmware/monitor" -Destination "$stage/monitor"
& $Cli version
& $Cli core list
& $Cli compile --clean --jobs 4 --fqbn 'esp32:esp32:esp32s3:CDCOnBoot=default,FlashSize=8M,PartitionScheme=default' --build-path "$stage/build" --output-dir "$stage/artifacts" "$stage/monitor"
if ($LASTEXITCODE) { throw "Arduino compile failed: $LASTEXITCODE" }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
Get-ChildItem "$stage/artifacts" -Filter '*.bin' | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $Out
    Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName | Select-Object Hash,@{name='Binary';expression={Split-Path $_.Path -Leaf}}
}
