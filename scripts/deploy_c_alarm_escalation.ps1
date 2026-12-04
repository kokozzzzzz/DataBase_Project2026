#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateScript({ $_ -gt 0 })]
    [long]$SupervisorId,
    [ValidateRange(1, 1440)]
    [int]$ResponseTimeoutMinutes = 5,
    [ValidateRange(1, 60)]
    [int]$IntervalMinutes = 1,
    [string]$TaskName = 'ChargingPlatform-C-Alarm-Escalation',
    [string]$CredentialPath,
    [switch]$ConfirmEnable
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envPath = Join-Path $repoRoot '.env'
$taskRunner = Join-Path $PSScriptRoot 'run_c_alarm_escalation_task.ps1'
$taskUser = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$credentialDirectory = Join-Path $env:LOCALAPPDATA 'ChargingPlatform\CAlarmEscalation'
$logPath = Join-Path $credentialDirectory 'scan.log'

function Get-DotEnvValue {
    param(
        [string]$Name,
        [string]$DefaultValue = ''
    )

    foreach ($line in [IO.File]::ReadAllLines($envPath)) {
        if ($line -match ('^\s*' + [regex]::Escape($Name) + '\s*=\s*(.*)$')) {
            $value = $Matches[1].Trim()
            if ($value.Length -ge 2 -and
                (($value.StartsWith('"') -and $value.EndsWith('"')) -or
                ($value.StartsWith("'") -and $value.EndsWith("'")))) {
                return $value.Substring(1, $value.Length - 2)
            }
            return $value
        }
    }

    return $DefaultValue
}

if (-not (Test-Path -LiteralPath $envPath)) {
    throw "Missing $envPath. Create the local .env before deploying."
}
if (-not (Test-Path -LiteralPath $taskRunner)) {
    throw "Missing task runner: $taskRunner"
}

if (-not $CredentialPath) {
    $CredentialPath = Join-Path $env:LOCALAPPDATA 'ChargingPlatform\CHeartbeatScan\scanner.credential.xml'
}
if (-not (Test-Path -LiteralPath $CredentialPath)) {
    throw "Protected database credentials not found: $CredentialPath. Deploy the heartbeat task first or provide a current-user DPAPI credential file."
}
$CredentialPath = (Resolve-Path -LiteralPath $CredentialPath).Path

$databaseCredential = Import-Clixml -LiteralPath $CredentialPath
if ($databaseCredential -isnot [System.Management.Automation.PSCredential]) {
    throw "The protected database credential file is invalid: $CredentialPath"
}

$dbHost = Get-DotEnvValue -Name 'DB_HOST' -DefaultValue '127.0.0.1'
$dbPortText = Get-DotEnvValue -Name 'DB_PORT' -DefaultValue '3306'
$dbName = Get-DotEnvValue -Name 'DB_NAME' -DefaultValue 'charging_platform'
$sslCa = Get-DotEnvValue -Name 'DB_SSL_CA'
if ($dbHost -ne '127.0.0.1') {
    throw 'This local deployment only supports DB_HOST=127.0.0.1.'
}
if ($dbName -ne 'charging_platform') {
    throw 'DB_NAME must be charging_platform.'
}
$dbPort = 0
if (-not [int]::TryParse($dbPortText, [ref]$dbPort) -or $dbPort -lt 1 -or $dbPort -gt 65535) {
    throw 'DB_PORT must be an integer from 1 through 65535.'
}
if ($sslCa -and -not [IO.Path]::IsPathRooted($sslCa)) {
    $sslCa = Join-Path $repoRoot $sslCa
}

$pythonPath = Join-Path $repoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw 'python.exe was not found. Activate the project environment or create .venv.'
    }
    $pythonPath = $pythonCommand.Source
}
$pythonPath = (Resolve-Path -LiteralPath $pythonPath).Path
Push-Location $repoRoot
try {
    & $pythonPath -c 'import pymysql, dotenv' 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "The selected Python interpreter cannot import pymysql and python-dotenv: $pythonPath"
    }
}
finally {
    Pop-Location
}

Write-Warning "This task uses database account '$($databaseCredential.UserName)'. It must be allowed to execute sp_c_scan_alarm_escalations, update alarm levels, and insert c_alarm_escalation_notification rows. The heartbeat-only role does not grant these permissions."
Write-Host "This will register '$TaskName' to scan every $IntervalMinutes minute(s) as $taskUser while that user is logged on."
Write-Host "Open alarms may be escalated and supervisor notifications queued; this task does not send SMS or email."
if ($ConfirmEnable) {
    Write-Host "Proceeding with explicit -ConfirmEnable for supervisor ID $SupervisorId."
}
else {
    $confirmation = Read-Host "Confirm database, supervisor ID $SupervisorId, and timeout $ResponseTimeoutMinutes minute(s) by typing ENABLE"
    if ($confirmation -cne 'ENABLE') {
        throw 'Deployment cancelled before making changes.'
    }
}

New-Item -ItemType Directory -Path $credentialDirectory -Force | Out-Null
$escapedTaskArguments = [Security.SecurityElement]::Escape((
    '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -RepoRoot "{1}" -PythonPath "{2}" -CredentialPath "{3}" -LogPath "{4}" -DbHost "{5}" -DbPort {6} -DbName "{7}" -ResponseTimeoutMinutes {8} -SupervisorId {9}' -f `
        $taskRunner, $repoRoot, $pythonPath, $CredentialPath, $logPath, $dbHost, $dbPort, $dbName, $ResponseTimeoutMinutes, $SupervisorId
))
if ($sslCa) {
    $escapedTaskArguments = [Security.SecurityElement]::Escape((
        '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -RepoRoot "{1}" -PythonPath "{2}" -CredentialPath "{3}" -LogPath "{4}" -DbHost "{5}" -DbPort {6} -DbName "{7}" -ResponseTimeoutMinutes {8} -SupervisorId {9} -SslCa "{10}"' -f `
            $taskRunner, $repoRoot, $pythonPath, $CredentialPath, $logPath, $dbHost, $dbPort, $dbName, $ResponseTimeoutMinutes, $SupervisorId, $sslCa
    ))
}
$escapedUser = [Security.SecurityElement]::Escape($taskUser)
$escapedRepoRoot = [Security.SecurityElement]::Escape($repoRoot)
$escapedPowershell = [Security.SecurityElement]::Escape((Join-Path $PSHOME 'powershell.exe'))
$startBoundary = (Get-Date).AddMinutes(1).ToString('s')
$interval = "PT${IntervalMinutes}M"
$taskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Run the C alarm escalation scan and queue supervisor notifications.</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>$startBoundary</StartBoundary>
      <Repetition>
        <Interval>$interval</Interval>
        <Duration>P1D</Duration>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$escapedUser</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <Enabled>true</Enabled>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$escapedPowershell</Command>
      <Arguments>$escapedTaskArguments</Arguments>
      <WorkingDirectory>$escapedRepoRoot</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@

Register-ScheduledTask -TaskName $TaskName -Xml $taskXml -Force -ErrorAction Stop | Out-Null
Write-Host "Deployment configured. Task: $TaskName"
Write-Host "Task log: $logPath"
Write-Host "Supervisor ID: $SupervisorId; response timeout: $ResponseTimeoutMinutes minute(s)."
Write-Host "The first scheduled scan is due after $startBoundary."
