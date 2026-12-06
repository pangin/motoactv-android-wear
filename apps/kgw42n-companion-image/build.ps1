param(
    [Parameter(Mandatory)][string]$Framework,
    [Parameter(Mandatory)][string]$Output,
    [string]$Tools = (Join-Path $PSScriptRoot '../../../actv-private/tools')
)
$ErrorActionPreference = 'Stop'
function Run([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}
$framework = (Resolve-Path -LiteralPath $Framework).Path
$toolDir = (Resolve-Path -LiteralPath $Tools).Path
$aapt = Join-Path $toolDir 'aapt2.exe'
$api = Join-Path $toolDir 'android-4.1.1.4.jar'
$r8 = Join-Path $toolDir 'r8-8.5.35.jar'
$key = Join-Path $toolDir 'oem-image.jks'
$pass = 'actvoemimage'
$work = Join-Path (Split-Path -Parent $toolDir) ('work/oem-image-build-' + [Guid]::NewGuid().ToString('N'))
$res = Join-Path $work 'res.zip'
$apk = Join-Path $work 'OemImage.apk'
$classes = Join-Path $work 'classes'
$dex = Join-Path $work 'dex'
$gen = Join-Path $work 'gen'
New-Item -ItemType Directory -Path $classes,$dex,$gen -Force | Out-Null
if (!(Test-Path -LiteralPath $key)) {
    Run keytool @('-genkeypair','-keystore',$key,'-storepass',$pass,'-keypass',$pass,'-alias','oemimage','-keyalg','RSA','-keysize','2048','-validity','10950','-dname','CN=MOTOACTV OEM image')
}
Run $aapt @('compile','--dir',(Join-Path $PSScriptRoot 'res'),'-o',$res)
Run $aapt @('link','-o',$apk,'--manifest',(Join-Path $PSScriptRoot 'AndroidManifest.xml'),'-I',$framework,'--java',$gen,$res)
Run javac @('--release','8','-cp',$api,'-d',$classes,(Join-Path $gen 'actv/oemimage/R.java'),(Join-Path $PSScriptRoot 'src/actv/oemimage/SetupImageReceiver.java'))
$inputs = @(Get-ChildItem -LiteralPath $classes -Recurse -Filter '*.class' | ForEach-Object FullName)
Run java (@('-cp',$r8,'com.android.tools.r8.D8','--min-api','19','--lib',$api,'--output',$dex) + $inputs)
Run jar @('uf',$apk,'-C',$dex,'classes.dex')
Run jarsigner @('-keystore',$key,'-storepass',$pass,'-keypass',$pass,'-sigalg','SHA256withRSA','-digestalg','SHA-256',$apk,'oemimage')
Run jarsigner @('-verify',$apk)
Copy-Item -LiteralPath $apk -Destination $Output
