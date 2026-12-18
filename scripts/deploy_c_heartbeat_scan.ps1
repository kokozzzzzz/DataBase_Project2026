#requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateRange(30, 86400)]
    [int]$OfflineThresholdSeconds = 180,
    [ValidateRange(1, 60)]
    [int]$IntervalMinutes = 1,
    [string]$TaskName = 'ChargingPlatform-C-Heartbeat-OfflineScan',
    [string]$MysqlClient,
    [switch]$UseProjectDatabaseAccount
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envPath = Join-Path $repoRoot '.env'
$taskRunner = Join-Path $PSScriptRoot 'run_c_heartbeat_scan_task.ps1'
$taskUser = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$credentialDirectory = Join-Path $env:LOCALAPPDATA 'ChargingPlatform\CHeartbeatScan'
$credentialPath = Join-Path $credentialDirectory 'scanner.credential.xml'
$logPath = Join-Path $credentialDirectory 'scan.log'
$mysqlOptionPath = $null
$scannerOptionPath = $null
$scannerPassword = $null
$adminPassword = $null
$configuredDbPassword = $null
$adminPasswordPointer = [IntPtr]::Zero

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
                $value = $value.Substring(1, $value.Length - 2)
            }
            return $value
        }
    }

    return $DefaultValue
}

function Test-PrivateDirectoryAcl {
    param(
        [string]$Path,
        [string[]]$Principals
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
        return $false
    }
    $existing = Get-Acl -LiteralPath $Path
    if ($existing.Owner -ne $taskUser -or -not $existing.AreAccessRulesProtected) {
        return $false
    }
    $rules = @($existing.Access)
    if ($rules.Count -ne $Principals.Count) {
        return $false
    }
    $requiredInheritance = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor
        [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
    foreach ($rule in $rules) {
        if ($rule.AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow -or
            $rule.IsInherited -or
            $rule.FileSystemRights -ne [System.Security.AccessControl.FileSystemRights]::FullControl -or
            $rule.InheritanceFlags -ne $requiredInheritance -or
            $Principals -notcontains $rule.IdentityReference.Value) {
            return $false
        }
    }
    return $true
}

function Set-PrivateDirectoryAcl {
    param([string]$Path)

    $inheritance = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor
        [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
    $systemPrincipal = (New-Object System.Security.Principal.SecurityIdentifier('S-1-5-18')).Translate(
        [System.Security.Principal.NTAccount]
    ).Value
    $administratorsPrincipal = (New-Object System.Security.Principal.SecurityIdentifier('S-1-5-32-544')).Translate(
        [System.Security.Principal.NTAccount]
    ).Value
    $principals = @($taskUser, $systemPrincipal, $administratorsPrincipal)

    if (Test-PrivateDirectoryAcl -Path $Path -Principals $principals) {
        return
    }

    $directorySecurity = New-Object System.Security.AccessControl.DirectorySecurity
    $directorySecurity.SetAccessRuleProtection($true, $false)
    $directorySecurity.SetOwner((New-Object System.Security.Principal.NTAccount($taskUser)))

    foreach ($principal in $principals) {
        $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
            $principal,
            [System.Security.AccessControl.FileSystemRights]::FullControl,
            $inheritance,
            [System.Security.AccessControl.PropagationFlags]::None,
            [System.Security.AccessControl.AccessControlType]::Allow
        )
        $directorySecurity.AddAccessRule($rule)
    }

    Set-Acl -LiteralPath $Path -AclObject $directorySecurity
}

function ConvertTo-MySqlOptionValue {
    param([string]$Value)

    if ($Value.Contains("`r") -or $Value.Contains("`n")) {
        throw 'Credential values cannot contain line breaks for the temporary MySQL option file.'
    }
    return '"' + $Value.Replace('\', '\\').Replace('"', '\"') + '"'
}

function Write-MySqlOptionFile {
    param(
        [string]$Path,
        [string]$User,
        [string]$Password,
        [string]$HostName,
        [int]$Port,
        [string]$SslCa
    )

    $lines = @(
        '[client]'
        ('user=' + (ConvertTo-MySqlOptionValue $User))
        ('password=' + (ConvertTo-MySqlOptionValue $Password))
        ('host=' + (ConvertTo-MySqlOptionValue $HostName))
        ('port=' + $Port)
        'protocol=TCP'
        'default-character-set=utf8mb4'
    )
    if ($SslCa) {
        $lines += 'ssl-mode=VERIFY_CA'
        $lines += 'ssl-ca=' + (ConvertTo-MySqlOptionValue $SslCa)
    }
    $contents = $lines -join "`r`n"
    [IO.File]::WriteAllText($Path, $contents, (New-Object System.Text.UTF8Encoding($false)))
}

function Invoke-MySql {
    param(
        [string]$OptionFile,
        [string[]]$ClientArguments
    )

    $output = & $mysqlPath ('--defaults-extra-file=' + $OptionFile) @ClientArguments 2>&1
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "MySQL client failed with exit code ${exitCode}: $($output -join [Environment]::NewLine)"
    }
    return $output
}

function Assert-ScannerAccountGrants {
    param(
        [string[]]$GrantLines,
        [string]$User,
        [string]$HostName,
        [string]$Role,
        [switch]$RequireScannerRole
    )

    $account = "'$User'@'$HostName'"
    $allowed = @(
        "GRANT USAGE ON *.* TO $account"
        "GRANT '$Role'@'%' TO $account"
        "SET DEFAULT ROLE '$Role'@'%' TO $account"
    )
    $unexpected = @($GrantLines | Where-Object { $allowed -notcontains $_.Trim() })
    if ($unexpected.Count -gt 0) {
        throw "The scanner account has unexpected direct privileges or roles. Review this account before continuing: $($unexpected -join '; ')"
    }

    if ($GrantLines -notcontains "GRANT USAGE ON *.* TO $account") {
        throw 'MySQL did not confirm the scanner account.'
    }
    if ($RequireScannerRole -and (
        $GrantLines -notcontains "GRANT '$Role'@'%' TO $account" -or
        $GrantLines -notcontains "SET DEFAULT ROLE '$Role'@'%' TO $account"
    )) {
        throw 'The scanner account does not have only the expected default role.'
    }
}

if (-not (Test-Path -LiteralPath $envPath)) {
    throw "Missing $envPath. Create the local .env before deploying."
}
if (-not (Test-Path -LiteralPath $taskRunner)) {
    throw "Missing task runner: $taskRunner"
}

$dbHost = Get-DotEnvValue -Name 'DB_HOST' -DefaultValue '127.0.0.1'
$dbPortText = Get-DotEnvValue -Name 'DB_PORT' -DefaultValue '3306'
$dbName = Get-DotEnvValue -Name 'DB_NAME' -DefaultValue 'charging_platform'
$configuredDbUser = Get-DotEnvValue -Name 'DB_USER'
$configuredDbPassword = Get-DotEnvValue -Name 'DB_PASSWORD'
$sslCa = Get-DotEnvValue -Name 'DB_SSL_CA'
if ($sslCa -and -not [IO.Path]::IsPathRooted($sslCa)) {
    $sslCa = Join-Path $repoRoot $sslCa
}
$configuredMysqlClient = Get-DotEnvValue -Name 'DB_MYSQL_CLIENT'

if ($dbHost -ne '127.0.0.1') {
    throw 'This local deployment only supports DB_HOST=127.0.0.1 so the scanner account is not exposed to remote hosts.'
}
if ($dbName -ne 'charging_platform') {
    throw 'DB_NAME must be charging_platform.'
}
if ($UseProjectDatabaseAccount -and
    ([string]::IsNullOrWhiteSpace($configuredDbUser) -or
    [string]::IsNullOrWhiteSpace($configuredDbPassword) -or
    $configuredDbPassword -eq '请填写本机MySQL密码')) {
    throw 'The existing project database account is not configured in .env.'
}
$dbPort = 0
if (-not [int]::TryParse($dbPortText, [ref]$dbPort) -or $dbPort -lt 1 -or $dbPort -gt 65535) {
    throw 'DB_PORT must be an integer from 1 through 65535.'
}

if (-not $MysqlClient) {
    $MysqlClient = $configuredMysqlClient
}
if (-not $MysqlClient -or -not (Test-Path -LiteralPath $MysqlClient)) {
    $defaultMysqlClient = 'D:\APP\MySQL8.4.13\bin\mysql.exe'
    if (Test-Path -LiteralPath $defaultMysqlClient) {
        $MysqlClient = $defaultMysqlClient
    }
    else {
        $mysqlCommand = Get-Command mysql.exe -ErrorAction SilentlyContinue
        if ($mysqlCommand) {
            $MysqlClient = $mysqlCommand.Source
        }
    }
}
if (-not $MysqlClient -or -not (Test-Path -LiteralPath $MysqlClient)) {
    throw 'mysql.exe was not found. Set DB_MYSQL_CLIENT in .env or pass -MysqlClient.'
}
$mysqlPath = (Resolve-Path -LiteralPath $MysqlClient).Path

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

if ($UseProjectDatabaseAccount) {
    Write-Warning "The scan task will use DB_USER '$configuredDbUser' from .env. No dedicated scanner account or role will be created; the task will inherit all privileges this account has on $dbName."
}
else {
    Write-Host 'The scan task will use a dedicated account with the C heartbeat-scanner role.'
}
Write-Host "This will register '$TaskName' to run every $IntervalMinutes minute(s) as $taskUser while that user is logged on, and enable the scan."
Write-Host "The first run may mark stale charging piles OFFLINE and create offline todo records in $dbName."
$confirmation = Read-Host "Confirm this target database and threshold of $OfflineThresholdSeconds seconds by typing ENABLE"
if ($confirmation -cne 'ENABLE') {
    throw 'Deployment cancelled before making changes.'
}

if (-not $UseProjectDatabaseAccount) {
    $adminCredential = Get-Credential -Message 'Enter a MySQL administrator account (the password is used only locally).'
    if (-not $adminCredential -or [string]::IsNullOrWhiteSpace($adminCredential.UserName)) {
        throw 'A MySQL administrator account is required.'
    }
}

try {
    New-Item -ItemType Directory -Path $credentialDirectory -Force | Out-Null
    Set-PrivateDirectoryAcl -Path $credentialDirectory

    $mysqlOptionPath = Join-Path $credentialDirectory 'mysql-admin.tmp.cnf'
    $scannerOptionPath = Join-Path $credentialDirectory 'mysql-scanner.tmp.cnf'
    Remove-Item -LiteralPath $mysqlOptionPath, $scannerOptionPath -Force -ErrorAction SilentlyContinue
    if ($UseProjectDatabaseAccount) {
        $scannerUser = $configuredDbUser
        $scannerPassword = $configuredDbPassword
        Write-MySqlOptionFile -Path $scannerOptionPath -User $scannerUser -Password $scannerPassword -HostName $dbHost -Port $dbPort -SslCa $sslCa
        $scannerGrants = Invoke-MySql -OptionFile $scannerOptionPath -ClientArguments @(
            '--batch',
            '--skip-column-names',
            '--execute=SHOW GRANTS'
        )
        $grantText = $scannerGrants -join "`n"
        if ($grantText -notmatch 'ALL PRIVILEGES ON `?charging_platform`?\.\*') {
            throw 'The .env database account does not have the expected database-wide privileges; cannot use it for the scanner.'
        }

        $loginCheck = Invoke-MySql -OptionFile $scannerOptionPath -ClientArguments @(
            '--batch',
            '--skip-column-names',
            '--execute=SELECT CURRENT_USER()'
        )
        if (($loginCheck -join "`n") -notmatch [regex]::Escape($scannerUser)) {
            throw 'The configured .env database account failed its local login check.'
        }
    }
    else {
        $adminPasswordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($adminCredential.Password)
        $adminPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($adminPasswordPointer)
        Write-MySqlOptionFile -Path $mysqlOptionPath -User $adminCredential.UserName -Password $adminPassword -HostName $dbHost -Port $dbPort -SslCa $sslCa

        $scannerUser = 'c_heartbeat_scan_task'
        $scannerHost = '127.0.0.1'
        $scannerRole = 'cp_c_heartbeat_scanner'
        Push-Location $repoRoot
        try {
            Invoke-MySql -OptionFile $mysqlOptionPath -ClientArguments @(
                '--batch',
                '--execute=source sql/C/13_security_roles.sql'
            ) | Out-Null
        }
        finally {
            Pop-Location
        }

        $accountCountOutput = Invoke-MySql -OptionFile $mysqlOptionPath -ClientArguments @(
            '--batch',
            '--skip-column-names',
            "--execute=SELECT COUNT(*) FROM mysql.user WHERE User='$scannerUser' AND Host='$scannerHost'"
        )
        $accountCount = 0
        $accountCountText = ($accountCountOutput -join '').Trim()
        if (-not [int]::TryParse($accountCountText, [ref]$accountCount) -or $accountCount -gt 1) {
            throw "Unexpected MySQL account lookup result: $accountCountText"
        }

        if ($accountCount -eq 1) {
            $existingGrants = Invoke-MySql -OptionFile $mysqlOptionPath -ClientArguments @(
                '--batch',
                '--skip-column-names',
                "--execute=SHOW GRANTS FOR '$scannerUser'@'$scannerHost'"
            )
            Assert-ScannerAccountGrants -GrantLines $existingGrants -User $scannerUser -HostName $scannerHost -Role $scannerRole
        }

        $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        if ($task) {
            Disable-ScheduledTask -TaskName $TaskName -ErrorAction Stop | Out-Null
        }

        if ($accountCount -eq 0) {
            $passwordCommand = "CREATE USER '$scannerUser'@'$scannerHost' IDENTIFIED BY RANDOM PASSWORD"
        }
        else {
            $passwordCommand = "ALTER USER '$scannerUser'@'$scannerHost' IDENTIFIED BY RANDOM PASSWORD"
        }

        $passwordOutput = Invoke-MySql -OptionFile $mysqlOptionPath -ClientArguments @(
            '--batch',
            '--skip-column-names',
            "--execute=$passwordCommand"
        )
        $passwordLine = $passwordOutput |
            Where-Object { $_ -match ("^'?" + [regex]::Escape($scannerUser) + "'?@'?" + [regex]::Escape($scannerHost) + "'?`t(.+)$") } |
            Select-Object -Last 1
        if (-not $passwordLine -or $passwordLine -notmatch "`t(.+)$") {
            throw 'MySQL did not return the generated scanner password; no scheduled task was registered.'
        }
        $scannerPassword = $Matches[1].Trim()
        if ([string]::IsNullOrWhiteSpace($scannerPassword)) {
            throw 'MySQL returned an empty scanner password; no scheduled task was registered.'
        }

        $grantSql = "GRANT '$scannerRole'@'%' TO '$scannerUser'@'$scannerHost'; SET DEFAULT ROLE '$scannerRole'@'%' TO '$scannerUser'@'$scannerHost'"
        Invoke-MySql -OptionFile $mysqlOptionPath -ClientArguments @(
            '--batch',
            "--execute=$grantSql"
        ) | Out-Null
        $scannerGrants = Invoke-MySql -OptionFile $mysqlOptionPath -ClientArguments @(
            '--batch',
            '--skip-column-names',
            "--execute=SHOW GRANTS FOR '$scannerUser'@'$scannerHost'"
        )
        Assert-ScannerAccountGrants -GrantLines $scannerGrants -User $scannerUser -HostName $scannerHost -Role $scannerRole -RequireScannerRole

        Write-MySqlOptionFile -Path $scannerOptionPath -User $scannerUser -Password $scannerPassword -HostName $dbHost -Port $dbPort -SslCa $sslCa
        $loginCheck = Invoke-MySql -OptionFile $scannerOptionPath -ClientArguments @(
            '--batch',
            '--skip-column-names',
            '--execute=SELECT CURRENT_USER(), CURRENT_ROLE()'
        )
        $loginText = $loginCheck -join "`n"
        if ($loginText -notmatch [regex]::Escape($scannerUser) -or
            $loginText -notmatch $scannerRole) {
            throw 'The generated scanner account failed its local login/default-role check.'
        }
    }

    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($UseProjectDatabaseAccount -and $task) {
        Disable-ScheduledTask -TaskName $TaskName -ErrorAction Stop | Out-Null
    }

    $scannerSecurePassword = ConvertTo-SecureString -String $scannerPassword -AsPlainText -Force
    $scannerCredential = New-Object System.Management.Automation.PSCredential($scannerUser, $scannerSecurePassword)
    $scannerCredential | Export-Clixml -LiteralPath $credentialPath -Force

    $escapedUser = [Security.SecurityElement]::Escape($taskUser)
    $escapedRepoRoot = [Security.SecurityElement]::Escape($repoRoot)
    $taskArguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "{0}" -RepoRoot "{1}" -PythonPath "{2}" -CredentialPath "{3}" -LogPath "{4}" -DbHost "{5}" -DbPort {6} -DbName "{7}" -ThresholdSeconds {8}' -f `
        $taskRunner, $repoRoot, $pythonPath, $credentialPath, $logPath, $dbHost, $dbPort, $dbName, $OfflineThresholdSeconds
    if ($sslCa) {
        $taskArguments += (' -SslCa "{0}"' -f $sslCa)
    }
    $escapedTaskArguments = [Security.SecurityElement]::Escape($taskArguments)
    $escapedPowershell = [Security.SecurityElement]::Escape((Join-Path $PSHOME 'powershell.exe'))
    $startBoundary = (Get-Date).AddMinutes(1).ToString('s')
    $interval = "PT${IntervalMinutes}M"
    $taskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Run the C charging-pile heartbeat timeout offline scan.</Description>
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
    Write-Host "Scanner credential: $credentialPath (DPAPI protected for $taskUser)"
    Write-Host "Task log: $logPath"
    Write-Host "The first scheduled scan is due after $startBoundary."
}
finally {
    if ($mysqlOptionPath -and (Test-Path -LiteralPath $mysqlOptionPath)) {
        Remove-Item -LiteralPath $mysqlOptionPath -Force
    }
    if ($scannerOptionPath -and (Test-Path -LiteralPath $scannerOptionPath)) {
        Remove-Item -LiteralPath $scannerOptionPath -Force
    }
    if ($adminPasswordPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($adminPasswordPointer)
    }
    $adminPassword = $null
    $scannerPassword = $null
    $configuredDbPassword = $null
}
