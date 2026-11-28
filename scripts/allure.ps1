param(
    [Parameter(Position = 0, Mandatory = $true)]
    [string] $Command,
    [Parameter(Position = 1)]
    [string] $ResultsDirectory,
    [switch] $Clean,
    [Alias("o")]
    [string] $Output
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$javaHome = (Get-ChildItem "$projectRoot\.tools\jre" -Directory | Select-Object -First 1).FullName
$allureHome = (Get-ChildItem "$projectRoot\.tools\allure" -Directory | Select-Object -First 1).FullName

if (-not $javaHome -or -not $allureHome) {
    throw "Portable Allure or Java installation is missing from .tools."
}

$env:JAVA_HOME = $javaHome
$env:Path = "$javaHome\bin;$env:Path"
$allureArguments = @($Command)
if ($ResultsDirectory) {
    $allureArguments += $ResultsDirectory
}
if ($Clean) {
    $allureArguments += "--clean"
}
if ($Output) {
    $allureArguments += "-o", $Output
}
& "$allureHome\bin\allure.bat" @AllureArguments
exit $LASTEXITCODE
