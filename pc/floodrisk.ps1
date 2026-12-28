# The menu behind START-HERE.bat. Everything runs in Docker; this file only asks and starts things.
# Kept to plain ASCII and Windows PowerShell 5.1, which every Windows PC has.
param([string]$Action = "")

$Root  = Split-Path -Parent $PSScriptRoot
$Image = "flood-risk"
# Docker's clock is UTC. This lets the logs show this PC's time instead.
$LogClock = "FLOODRISK_UTC_OFFSET=" + [int][TimeZoneInfo]::Local.GetUtcOffset([DateTime]::Now).TotalMinutes
Set-Location $Root

function Say([string]$Text, [string]$Color = "Gray") { Write-Host $Text -ForegroundColor $Color }

function Test-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Say "Docker is not installed, or Windows cannot find it. Install Docker Desktop, then try again." Red
        return $false
    }
    docker info 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Say "Docker is installed but not running. Open Docker Desktop, wait until it says it is running, then try again." Red
        return $false
    }
    return $true
}

function Build-Image {
    Say "Preparing the model's software (a few minutes the first time, seconds after that)..."
    docker build -q -t $Image "$Root" | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Say "That did not work. Check the internet connection and try again." Red
        return $false
    }
    return $true
}

# Runs one of the project's Python scripts in Docker, with this folder attached as /work.
# Sets $script:Code to its result (0 = fine). Each script keeps a log of what it printed in logs\.
function Invoke-Model([string[]]$Command) {
    docker run --rm -e $LogClock -v "${Root}:/work" $Image python @Command
    $script:Code = $LASTEXITCODE
}

function Get-Areas {
    $lines = docker run --rm -v "${Root}:/work" $Image python scripts/run_locale.py --list
    foreach ($l in $lines) {
        $p = $l -split "\|"
        if ($p.Count -eq 3) { [pscustomobject]@{ Name = $p[0]; Place = $p[1]; State = $p[2] } }
    }
}

function Show-Memory {
    $bytes = [double](docker info --format "{{.MemTotal}}")
    $gb = [math]::Round($bytes / 1GB, 1)
    if ($gb -lt 7.5) {
        Say "Note: Docker may use $gb GB of memory. The largest areas need about 8 GB." Yellow
        Say "If a run stops with 'exit 137' or -9, it ran out: see docs/RUN_ON_YOUR_PC.md, 'Memory'." Yellow
    }
}

# Keeps Windows awake while a long job runs (the screen may still switch off).
function Set-Awake([bool]$On) {
    try {
        if (-not ("FloodRisk.Power" -as [type])) {
            Add-Type -Namespace FloodRisk -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
        }
        $flags = if ($On) { [uint32]2147483649 } else { [uint32]2147483648 }
        [FloodRisk.Power]::SetThreadExecutionState($flags) | Out-Null
    } catch { }
}

function Start-Download {
    Say ""
    Say "This downloads the source data for PA, NY, NJ and CT into data\library: about 35 GB." White
    Say "It can take most of a day. You can close this window at any time; choosing this again carries on."
    $a = Read-Host "Start now? (y/n)"
    if ($a -ne "y") { return }
    Set-Awake $true
    Invoke-Model @("scripts/download_library.py")
    Set-Awake $false
    if ($script:Code -eq 0) { Say "The data library is complete." Green }
    else { Say "Not everything arrived. What did is saved. Choose this again to fetch the rest." Yellow }
}

function Start-Area([string]$Name, [bool]$Resume) {
    Show-Memory
    Say "Running all stages for '$Name'. Allow one to three hours. Leave this window open." White
    Set-Awake $true
    $cmd = @("scripts/run_locale.py", $Name)
    if ($Resume) { $cmd += "--resume" }
    Invoke-Model $cmd
    Set-Awake $false
    if ($script:Code -eq 0) {
        Say "Finished." Green
        Open-Results $Name
    } else {
        Say "The run stopped before the end. The message above says why, and names the log file." Red
        Say "Choose 'Run or finish an area' to carry on from where it stopped."
    }
}

function Open-Results([string]$Name) {
    $folder = if ($Name -eq "wallenpaupack") { Join-Path $Root "docs" } else { Join-Path $Root "docs\locales\$Name" }
    $map = Join-Path $folder "map\index.html"
    if (Test-Path $map) {
        Say "Opening the map, and the folder with the report and figures: $folder"
        Start-Process $map
        Start-Process $folder
    } else { Say "There are no results for '$Name' yet." Yellow }
}

function Select-Area([string]$Question) {
    $areas = @(Get-Areas)
    if ($areas.Count -eq 0) { Say "No areas found." Yellow; return $null }
    Say ""
    for ($i = 0; $i -lt $areas.Count; $i++) {
        Say ("  {0}. {1}  -  {2}" -f ($i + 1), $areas[$i].Place, $areas[$i].State)
    }
    $n = 0
    $pick = Read-Host $Question
    if ([int]::TryParse($pick, [ref]$n) -and $n -ge 1 -and $n -le $areas.Count) { return $areas[$n - 1] }
    Say "No area chosen."
    return $null
}

function New-Area {
    if (-not (Test-Path (Join-Path $Root "data\library\names"))) {
        Say "Getting the place names first (a few MB)..."
        Invoke-Model @("scripts/download_library.py", "--only", "names", "boundaries")
        if ($script:Code -ne 0) { return }
    }
    $place = (Read-Host "Town, village or township").Trim()
    if (-not $place) { return }
    $state = (Read-Host "State (PA, NY, NJ or CT)").Trim().ToUpper()
    if (@("PA", "NY", "NJ", "CT") -notcontains $state) { Say "Please give PA, NY, NJ or CT." Yellow; return }
    $cmd = @("scripts/new_area.py", $place, $state)
    $out = docker run --rm -e $LogClock -v "${Root}:/work" $Image python @cmd 2>&1
    $code = $LASTEXITCODE
    $out | ForEach-Object { if ("$_" -notmatch "^AREA ") { Say "$_" } }
    if ($code -eq 3) {
        $county = (Read-Host "Which county").Trim() -replace "(?i)\s+county$", ""
        $cmd += @("--county", $county)
        $out = docker run --rm -e $LogClock -v "${Root}:/work" $Image python @cmd 2>&1
        $code = $LASTEXITCODE
        $out | ForEach-Object { if ("$_" -notmatch "^AREA ") { Say "$_" } }
    }
    if ($code -ne 0) { return }
    $name = ("$($out | Where-Object { "$_" -match '^AREA ' } | Select-Object -First 1)" -replace "^AREA ", "").Trim()
    $a = Read-Host "Run all stages for it now? (y/n)"
    if ($a -eq "y") { Start-Area $name $true }
}

if (-not (Test-Docker)) { exit 1 }
if (-not (Build-Image)) { exit 1 }
if ($Action -eq "download") { Start-Download; exit $script:Code }

while ($true) {
    Say ""
    Say "FLOOD RISK" White
    Say "  1. Download the data for PA, NY, NJ and CT (once; can be stopped and carried on)"
    Say "  2. Add a new area"
    Say "  3. Run or finish an area"
    Say "  4. Open an area's map and report"
    Say "  5. Check that the online data sources are working"
    Say "  6. Show how complete each state's data and each town's model are"
    Say "  7. Quit"
    $c = Read-Host "Choose 1-7"
    switch ($c) {
        "1" { Start-Download }
        "2" { New-Area }
        "3" {
            $a = Select-Area "Which one? (number)"
            if ($a) {
                if ($a.State -eq "finished") {
                    $again = Read-Host "'$($a.Place)' is finished. Run it all again, replacing its results? (y/n)"
                    if ($again -eq "y") { Start-Area $a.Name $false }
                } else { Start-Area $a.Name $true }
            }
        }
        "4" { $a = Select-Area "Which one? (number)"; if ($a) { Open-Results $a.Name } }
        "5" { Invoke-Model @("scripts/check_feeds.py") }
        "6" { Invoke-Model @("scripts/completeness.py") }
        "7" { exit 0 }
        "" { exit 0 }
    }
}
