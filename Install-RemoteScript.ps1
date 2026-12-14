param([string]$UserLibrary)
$ErrorActionPreference='Stop'
if(!$UserLibrary){
    $abletonDir=Join-Path $env:APPDATA 'Ableton'
    $cfg=Get-ChildItem -LiteralPath $abletonDir -Filter 'Library.cfg' -Recurse -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if($cfg){
        [xml]$xml=Get-Content -LiteralPath $cfg.FullName -Raw -Encoding UTF8
        $lib=$xml.SelectSingleNode('//UserLibrary/LibraryProject')
        if($lib){
            $UserLibrary=Join-Path $lib.ProjectPath.Value $lib.ProjectName.Value
        }
    }
    if(!$UserLibrary){
        $UserLibrary=Join-Path $HOME 'Documents\Ableton\User Library'
    }
}
if(!(Test-Path -LiteralPath $UserLibrary -PathType Container)){throw 'Choose an existing User Library.'}
$root=Join-Path $UserLibrary 'Remote Scripts'
$dest=Join-Path $root 'Launchpad_Extended'
if(Test-Path -LiteralPath $dest){throw "Already present. No changes: $dest"}
$source=Join-Path $PSScriptRoot 'Launchpad_Extended'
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
