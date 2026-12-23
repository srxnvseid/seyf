<#
Builds dist\Seyf\Seyf.exe and dist\Seyf-Setup-<version>.exe.

  packaging\build.ps1 -PgBin "C:\Program Files\PostgreSQL\17\bin"

Needs the project's .venv with: pip install -e .[build]
#>
param([Parameter(Mandatory)][string]$PgBin)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$inno = @{ Version = '6.7.3'; Sha256 = 'F780898E402FF80612CC8D9FCB8C6E02932BD1CB4C900FFDAA31F9341CFB49F4' }

function Assert-Success($what) { if ($LASTEXITCODE) { throw "$what failed" } }

Push-Location $root
$path = $env:PATH
$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"  # or PyInstaller takes libraries from Git, Java and others
try {
    & $python packaging\prepare.py $PgBin; Assert-Success 'Preparing'
    & $python -m PyInstaller packaging\seyf.spec --noconfirm --log-level ERROR --distpath dist --workpath build\work; Assert-Success 'PyInstaller'
    Copy-Item build\pgsql dist\Seyf\pgsql -Recurse -Force

    $test = Start-Process dist\Seyf\Seyf.exe '--self-test build\self-test.txt' -Wait -PassThru
    Get-Content build\self-test.txt
    if ($test.ExitCode) { throw 'Something is missing from the built app.' }

    # Inno Setup, from its NuGet package, only if it is exactly the file we expect
    $compiler = "build\inno-$($inno.Version)\tools\ISCC.exe"
    if (-not (Test-Path $compiler)) {
        $zip = "build\inno-$($inno.Version).zip"
        [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
        Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/tools.innosetup/$($inno.Version)/tools.innosetup.$($inno.Version).nupkg" -OutFile $zip -UseBasicParsing
        if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $inno.Sha256) { Remove-Item $zip; throw 'The Inno Setup download is not the expected file.' }
        Expand-Archive $zip "build\inno-$($inno.Version)" -Force
    }
    $version = & $python -c 'import seyf; print(seyf.__version__)'
    & $compiler /Qp "/DVersion=$version" packaging\installer.iss; Assert-Success 'Inno Setup'
    Get-Item "dist\Seyf-Setup-$version.exe" | Select-Object Name, @{ n = 'MB'; e = { [math]::Round($_.Length / 1MB) } }, @{ n = 'SHA256'; e = { (Get-FileHash $_).Hash } } | Format-List
} finally { $env:PATH = $path; Pop-Location }
