#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$RepoRoot,
    [Parameter(Mandatory = $true)]
    [string]$PythonPath,
    [Parameter(Mandatory = $true)]
    [string]$CredentialPath,
    [Parameter(Mandatory = $true)]
    [string]$LogPath,
    [Parameter(Mandatory = $true)]
    [string]$DbHost,
    [Parameter(Mandatory = $true)]
    [ValidateRange(1, 65535)]
    [int]$DbPort,
    [Parameter(Mandatory = $true)]
    [string]$DbName,
    [Parameter(Mandatory = $true)]
    [ValidateRange(1, 1440)]
    [int]$ResponseTimeoutMinutes,
    [Parameter(Mandatory = $true)]
    [ValidateScript({ $_ -gt 0 })]
    [long]$SupervisorId,
    [string]$SslCa
)

$ErrorActionPreference = 'Stop'
$passwordPointer = [IntPtr]::Zero
$startedAt = Get-Date
$exitCode = 1
$outputLines = @()

try {
    if (-not (Test-Path -LiteralPath $PythonPath)) {
        throw "Python executable not found: $PythonPath"
    }
    if (-not (Test-Path -LiteralPath $RepoRoot)) {
        throw "Repository root not found: $RepoRoot"
    }

    $databaseCredential = Import-Clixml -LiteralPath $CredentialPath
    if ($databaseCredential -isnot [System.Management.Automation.PSCredential]) {
        throw 'The protected database credential file is invalid.'
    }

    $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($databaseCredential.Password)
    $env:DB_HOST = $DbHost
    $env:DB_PORT = [string]$DbPort
    $env:DB_NAME = $DbName
    $env:DB_USER = $databaseCredential.UserName
    $env:DB_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    $env:DB_CHARSET = 'utf8mb4'
    if ($SslCa) {
        $env:DB_SSL_CA = $SslCa
    }
    else {
        Remove-Item Env:DB_SSL_CA -ErrorAction SilentlyContinue
    }

    Push-Location $RepoRoot
    try {
        $outputLines = & $PythonPath -m app.run_c_alarm_escalation `
            --response-timeout-minutes $ResponseTimeoutMinutes `
            --supervisor-id $SupervisorId 2>&1
        $exitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }
}
catch {
    $outputLines += $_.Exception.Message
    $exitCode = 1
}
finally {
    Remove-Item Env:DB_HOST, Env:DB_PORT, Env:DB_NAME, Env:DB_USER, Env:DB_PASSWORD, Env:DB_CHARSET, Env:DB_SSL_CA -ErrorAction SilentlyContinue
    if ($passwordPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
    $output = @($outputLines | ForEach-Object { "$_" }) -join ' | '
    Add-Content -LiteralPath $LogPath -Value ('{0:yyyy-MM-dd HH:mm:ss zzz} exit={1} {2}' -f $startedAt, $exitCode, $output) -Encoding UTF8
}

exit $exitCode
