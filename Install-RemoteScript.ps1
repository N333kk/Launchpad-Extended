param([string]$UserLibrary)
$ErrorActionPreference='Stop'
if(!$UserLibrary){
    $cfg=Join-Path $env:APPDATA 'Ableton\Live 13.0b26\Preferences\Library.cfg'
    [xml]$xml=Get-Content -LiteralPath $cfg -Raw -Encoding UTF8
    $lib=$xml.SelectSingleNode('//UserLibrary/LibraryProject')
    $UserLibrary=Join-Path $lib.ProjectPath.Value $lib.ProjectName.Value
}
if(!(Test-Path -LiteralPath $UserLibrary -PathType Container)){throw 'Choose an existing User Library.'}
$root=Join-Path $UserLibrary 'Remote Scripts'
$dest=Join-Path $root 'LPP3_NativeLab'
if(Test-Path -LiteralPath $dest){throw "Already present. No changes: $dest"}
$source=Join-Path $PSScriptRoot 'LPP3_NativeLab'
$files='__init__.py','protocol.py'
foreach($file in $files){Get-FileHash -LiteralPath (Join-Path $source $file) | Out-Null}
[IO.Directory]::CreateDirectory($root) | Out-Null
New-Item -ItemType Directory -Path $dest | Out-Null
foreach($file in $files){
    $src=Join-Path $source $file
    $dst=Join-Path $dest $file
    [IO.File]::Copy($src,$dst,$false)
    if((Get-FileHash -LiteralPath $src).Hash -ne (Get-FileHash -LiteralPath $dst).Hash){throw 'Copy verification failed'}
}
Write-Output "Installed and verified: $dest. Restart Live. No firmware was sent."
