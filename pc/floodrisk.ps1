# The text menu. The window (window.ps1) offers the same choices; both are built from common.ps1.
# Kept to plain ASCII and Windows PowerShell 5.1, which every Windows PC has.
param([string]$Action = "")
. "$PSScriptRoot\common.ps1"

function Say([string]$Text, [string]$Color = "Gray") { Write-Host $Text -ForegroundColor $Color }

function Test-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Say $NoDocker Red; return $false }
    $out = docker @InfoArgs 2>$null
    if ($LASTEXITCODE -ne 0 -or -not (Read-Memory "$out")) { Say $DockerStopped Red; return $false }
    return $true
}

function Build-Image {
    Say $Preparing
    docker @BuildArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { Say $BuildFailed Red; return $false }
    return $true
}

# Sets $script:Code to the script's result (0 = fine).
function Invoke-Model([string[]]$Command) {
    $a = Get-ModelArgs $Command
    docker @a
    $script:Code = $LASTEXITCODE
}

function Update-Running {
    $script:Running = $null
    $ids = @(docker @PsArgs 2>$null)
    if ($LASTEXITCODE -ne 0) { return }
    if ($ids.Count -eq 0) { $script:Running = @(); return }
    $a = Get-InspectArgs $ids
    $lines = docker @a 2>$null
    if ($LASTEXITCODE -eq 0) { Read-Running $lines }
}

function Select-Area([bool]$Archived) {
    Update-Running
    $a = Get-ModelArgs $ListCommand
    $areas = @(Read-Areas (docker @a) | Where-Object { $_.Archived -eq $Archived })
    if ($areas.Count -eq 0) { Say $(if ($Archived) { "No town is archived." } else { "No areas found." }) Yellow; return $null }
    Say ""
    for ($i = 0; $i -lt $areas.Count; $i++) {
        Say ("  {0}. {1}  -  {2}" -f ($i + 1), $areas[$i].Place, $areas[$i].State)
    }
    $n = 0
    $pick = Read-Host "Which one? (number)"
    if ([int]::TryParse($pick, [ref]$n) -and $n -ge 1 -and $n -le $areas.Count) { return $areas[$n - 1] }
    Say "No area chosen."
    return $null
}

function New-Area {
    if (-not (Test-Names)) {
        Say $NamesIntro
        Invoke-Model $NamesCommand
        if ($script:Code -ne 0) { return }
    }
    $place = (Read-Host "Town, village or township").Trim()
    if (-not $place) { return }
    $state = (Read-Host "State (PA, NY, NJ or CT)").Trim().ToUpper()
    if ($States -notcontains $state) { Say "Please give PA, NY, NJ or CT." Yellow; return }
    $county = ""
    while ($true) {
        $a = Get-ModelArgs (Get-NewAreaCommand $place $state $county)
        $out = @(docker @a 2>&1 | ForEach-Object { "$_" })
        $code = $LASTEXITCODE
        $new = Read-NewArea $out
        $new.Text | ForEach-Object { Say $_ }
        if ($code -ne 3 -or $county) { break }           # 3: several places of that name
        $county = (Read-Host "Which county").Trim()
        if (-not $county) { return }
    }
    if ($code -ne 0) { return }
    if ((Read-Host "$RunNow (y/n)") -eq "y") {
        Start-Choice ($Menu | Where-Object { $_.Id -eq "run" }) ([pscustomobject]@{ Name = $new.Name; Place = $place; State = "" })
    }
}

function Start-Choice($Item, $Town) {
    $script:Code = 0
    if ($Item.Needs -eq "place") { New-Area; return }
    if (-not $Town -and $Item.Needs) {
        $Town = Select-Area ($Item.Needs -eq "archived")
        if (-not $Town) { return }
    }
    if ($Item.Show) { Say (& $Item.Show $Town); return }
    if ($Item.Check) { Update-Running }
    $why = Get-Blocker $Item $Town
    if ($why) { Say $why Yellow; $script:Code = 1; return }
    $ask = if ($Item.Ask) { & $Item.Ask $Town } else { "" }
    if ($ask) {
        Say ""
        if ((Read-Host "$ask (y/n)") -ne "y") { return }
    }
    $job = & $Item.Job $Town
    if ($job.Intro) { Say $job.Intro White }
    if ($job.Awake) { Set-Awake $true }
    Invoke-Model $job.Command
    if ($job.Awake) { Set-Awake $false }
    if ($script:Code -ne 0) { Say $job.Bad Yellow; return }
    Say $job.Good Green
    if ($Item.After) { Say (& $Item.After $Town) }
}

if (-not (Test-Docker)) { exit 1 }
if (-not (Build-Image)) { exit 1 }
if ($Action -eq "download") { Start-Choice $Menu[0]; exit $script:Code }

$quit = $Menu.Count + 1
while ($true) {
    Say ""
    Say "FLOOD RISK" White
    for ($i = 0; $i -lt $Menu.Count; $i++) {
        $note = if ($Menu[$i].Note) { " ($($Menu[$i].Note))" } else { "" }
        Say "  $($i + 1). $($Menu[$i].Title)$note"
    }
    Say "  $quit. Quit"
    $c = "$(Read-Host "Choose 1-$quit")".Trim()
    $n = 0
    if ($c -eq "" -or $c -eq "$quit") { exit 0 }
    if ([int]::TryParse($c, [ref]$n) -and $n -ge 1 -and $n -le $Menu.Count) { Start-Choice $Menu[$n - 1] }
}
