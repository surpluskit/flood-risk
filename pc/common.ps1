# What the window (window.ps1) and the text menu (floodrisk.ps1) share: the menu itself, and what each choice
# asks, runs and says. Everything runs in Docker; nothing here talks to the user directly.
# Kept to plain ASCII and Windows PowerShell 5.1, which every Windows PC has.

$Root    = Split-Path -Parent $PSScriptRoot
$Image   = "flood-risk"
$States  = @("PA", "NY", "NJ", "CT")
$Running = @()                    # what each running container was started with; $null = could not find out
$DockerMemory = 0.0               # bytes Docker may use
# Docker's clock is UTC. This lets the logs show this PC's time instead.
$LogClock = "FLOODRISK_UTC_OFFSET=" + [int][TimeZoneInfo]::Local.GetUtcOffset([DateTime]::Now).TotalMinutes
Set-Location $Root

$NoDocker      = "Docker is not installed, or Windows cannot find it. Install Docker Desktop, then try again."
$DockerStopped = "Docker is installed but not running. Open Docker Desktop, wait until it says it is running, then try again."
$Preparing     = "Preparing the model's software (a few minutes the first time, seconds after that)..."
$BuildFailed   = "That did not work. Check the internet connection and try again."
$CannotCheck   = "Could not find out what is running in Docker, so nothing was started or changed. Try again."

# ---------------------------------------------------------------- what to ask Docker
$InfoArgs  = @("info", "--format", "{{.MemTotal}}")
$BuildArgs = @("build", "-q", "-t", $Image, $Root)
$PsArgs    = @("ps", "-q")

# The command of each running container, and the town set in its environment (nothing else is read from that).
function Get-InspectArgs([string[]]$Ids) {
    $f = '{{.Path}} {{join .Args ` `}}{{range .Config.Env}}{{$p := split . `=`}}{{if eq (index $p 0) `FLOODRISK_LOCALE`}} {{.}}{{end}}{{end}}'
    return @("inspect", "--format", $f) + $Ids
}

# Runs one of the project's Python scripts in Docker, with this folder attached as /work.
# Each script keeps a log of what it printed in logs\.
function Get-ModelArgs([string[]]$Command, [string]$ContainerName) {
    $a = @("run", "--rm")
    if ($ContainerName) { $a += @("--name", $ContainerName) }
    return $a + @("-e", $LogClock, "-v", "${Root}:/work", $Image, "python") + $Command
}

function Read-Memory([string]$Text) {                   # False if Docker did not answer
    $n = 0.0
    if (-not [double]::TryParse($Text.Trim(), [ref]$n) -or $n -le 0) { return $false }
    $script:DockerMemory = $n
    return $true
}

function Read-Running([string[]]$Lines) {
    $script:Running = @($Lines | ForEach-Object { ("$_" -replace "[^A-Za-z0-9_./-]+", " ").Trim() } | Where-Object { $_ })
}

function Test-Running([string]$What) {
    return @($Running | Where-Object { $_ -match "(?<![a-z0-9_])$([regex]::Escape($What))(?![a-z0-9_])" }).Count -gt 0
}

$ListCommand = @("scripts/archive_town.py", "--list")
function Read-Areas([string[]]$Lines) {
    foreach ($l in $Lines) {
        $p = "$l".Trim() -split "\|"
        if ($p.Count -eq 3) {
            $state = if (Test-Running $p[0]) { "running now" } else { $p[2] }
            [pscustomobject]@{ Name = $p[0]; Place = $p[1]; State = $state; Archived = ($p[2] -eq "archived"); Label = "$($p[1]), $state" }
        }
    }
}

function Get-MemoryNote {
    $gb = [math]::Round($DockerMemory / 1GB, 1)
    if ($gb -ge 7.5) { return "" }
    return "Note: Docker may use $gb GB of memory. The largest areas need about 8 GB. " +
           "If a run stops with 'exit 137' or -9, it ran out: see docs/RUN_ON_YOUR_PC.md, 'Memory'."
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

# Opens an area's results. Gives back what to tell the user.
function Open-Results($Town) {
    $folder = if ($Town.Name -eq "wallenpaupack") { Join-Path $Root "docs" } else { Join-Path $Root "docs\locales\$($Town.Name)" }
    $map = Join-Path $folder "map\index.html"
    if (-not (Test-Path $map)) { return "There are no results for $($Town.Place) yet." }
    Start-Process $map
    Start-Process $folder
    return "Opened the map, and the folder with the report and figures: $folder"
}

# Opens an area's storm in 3D. Gives back what to tell the user.
function Open-Storm3D($Town) {
    $folder = if ($Town.Name -eq "wallenpaupack") { Join-Path $Root "docs" } else { Join-Path $Root "docs\locales\$($Town.Name)" }
    $page = Join-Path $folder "animation\3d.html"
    if (-not (Test-Path $page)) { return "There is no 3D view for $($Town.Place) yet. Running the area makes one." }
    Start-Process $page
    return "Opened the storm in 3D: $page"
}

function Open-Routes {
    $page = Join-Path $Root "routes\results\index.html"
    if (-not (Test-Path $page)) { return "No routes have been worked out yet. Choose 'Work out my routes' first." }
    Start-Process $page
    return "Opened the routes. The GPS files are in $(Join-Path $Root 'routes\results\gpx')"
}

# ---------------------------------------------------------------- adding an area
function Test-Names { return Test-Path (Join-Path $Root "data\library\names") }
$NamesIntro   = "Getting the place names first (a few MB)..."
$NamesCommand = @("scripts/download_library.py", "--only", "names", "boundaries")
$RunNow       = "Run all stages for it now? It takes one to three hours."

function Get-NewAreaCommand([string]$Place, [string]$State, [string]$County) {
    $c = @("scripts/new_area.py", $Place.Replace('"', '').Trim(), $State)
    $County = $County.Replace('"', '').Trim() -replace "(?i)\s+county$", ""
    if ($County) { $c += @("--county", $County) }
    return $c
}

# Splits what new_area.py printed into the text to show and the new area's short name.
function Read-NewArea([string[]]$Lines) {
    $name = "$($Lines | Where-Object { "$_" -match '^AREA ' } | Select-Object -First 1)" -replace "^AREA ", ""
    return [pscustomobject]@{ Name = $name.Trim(); Text = @($Lines | Where-Object { "$_" -notmatch "^AREA " }) }
}

# ---------------------------------------------------------------- the menu
# Both menus are the same pages: Home, a section, a choice. Every page but Home goes back to the one above it.
# Two levels only, and one page at a time: a new page replaces the last one, so nothing old is left to act on.
$Sections = @(
    @{ Id = "operations"; Icon = 0xE707; Title = "Operations"; Detail = "See results, run models and plan routes" }
    @{ Id = "admin"; Icon = 0xE713; Title = "Administration"; Detail = "Add and archive towns, and look after the source data" }
)
function Get-SectionItems([string]$Id) { return @($Menu | Where-Object { $_.Section -eq $Id }) }
function Get-Choice([string]$Id) { return $Menu | Where-Object { $_.Id -eq $Id } | Select-Object -First 1 }

# One entry per choice, in the order shown. To add a choice, add an entry.
#   Section  the page it is on. Icon: its picture (a character of Windows' own symbol font)
#   Title, Note, Detail   the name, a few words beside it, and the explanation the window shows
#   Needs    "" nothing | "town" one from the list | "archived" one from the archive | "place" a new town's name
#   Button   the window's button
#   Check    $true: look first at what is running in Docker
#   Guard    a town's name or a script's: refuse if a running container was started with it (needs Check)
#   Ask      a yes/no question to ask first; empty text = do not ask
#   Job      what to run: Command (a script and its arguments), Intro, Good, Bad (what to say), and
#            Awake (keep the PC awake), Quick (seconds long, so it is not to be stopped halfway)
#   Show     instead of Job: something that needs no Docker, giving back what to say
#   After    runs when the job went well, and gives back what to say
# Ask, Job, Guard, Show and After are given the chosen town (Name, Place, State).
$Menu = @(
    @{  Id = "open"; Section = "operations"; Icon = 0xE707; Needs = "town"; Button = "Open the map and report"
        Title = "Open an area's map and report"; Note = "in your browser"
        Detail = "Opens the map in your browser, and the folder with the report and figures."
        Show = { param($t) Open-Results $t } }

    @{  Id = "storm3d"; Section = "operations"; Icon = 0xE768; Needs = "town"; Button = "Open it in 3D"
        Title = "Watch an area's storm in 3D"; Note = "in your browser"
        Detail = "Opens the 100- and 500-year storms on the area's terrain in your browser: play, scrub through time, turn and fly around."
        Show = { param($t) Open-Storm3D $t } }

    @{  Id = "run"; Section = "operations"; Icon = 0xE9D2; Needs = "town"; Button = "Run or finish it"; Check = $true
        Title = "Run or finish an area"; Note = "one to three hours"
        Detail = "Runs every stage for one area: one to three hours. If it stopped halfway, this carries on from there."
        Guard = { param($t) $t.Name }
        Ask = { param($t) if ($t.State -eq "finished") { "$($t.Place) is finished. Run it all again, replacing its results?" } else { "" } }
        Job = { param($t)
                $c = @("scripts/run_locale.py", $t.Name)
                if ($t.State -ne "finished") { $c += "--resume" }
                @{ Command = $c; Awake = $true; Good = "Finished."
                   Intro = ("$(Get-MemoryNote) Running all stages for $($t.Place). Allow one to three hours. Leave this window open.").Trim()
                   Bad = "The run stopped before the end. The message above says why, and names the log file. " +
                         "Choose 'Run or finish an area' to carry on from where it stopped." } }
        After = { param($t) Open-Results $t } }

    @{  Id = "openroutes"; Section = "operations"; Icon = 0xE8F0; Needs = ""; Button = "Open the routes"
        Title = "Open my routes"; Note = "map, turns and flood checks"
        Detail = "Opens the routes worked out last time in your browser: map, turns, and places to check for floods."
        Show = { Open-Routes } }

    @{  Id = "routes"; Section = "operations"; Icon = 0xE895; Needs = ""; Button = "Work them out"; Check = $true
        Title = "Work out my routes"; Note = "direct and bug-out; about 5 minutes"
        Detail = "Works out every route in routes\my_routes.toml, both ways: the quickest, and one that keeps off interstates and away from " +
                 "cities. Flags flood risks along each. About 5 minutes; the first time, about 20 more to fetch the roads. Your places stay on this PC."
        Guard = { "routes" }
        Job = { @{ Command = @("scripts/routes.py"); Awake = $true; Good = "The routes are done."
                   Bad = "The routes were not worked out. The message above says why." } }
        After = { Open-Routes } }

    @{  Id = "add"; Section = "admin"; Icon = 0xE710; Needs = "place"; Button = "Add this area"
        Title = "Add a new area"; Note = "about a minute"
        Detail = "Sets up a box about 28 by 24 km round a town, village or township in PA, NY, NJ or CT. Takes about a minute." }

    @{  Id = "archive"; Section = "admin"; Icon = 0xE7B8; Needs = "town"; Button = "Archive it..."; Check = $true
        Title = "Archive a town"; Note = "puts it away; nothing is deleted"
        Detail = "Moves a town's settings, data and results into the archive folder, so it no longer shows in the lists. " +
                 "Nothing is deleted, and you can bring it back. The pilot and a town that is running cannot be archived."
        Ask = { param($t) "Archive $($t.Place) ($($t.Name))?`n`nIts settings, data and results move to archive\$($t.Name), and it no longer " +
                "shows in the lists. Nothing is deleted, and you can bring it back." }
        Job = { param($t)
                @{ Command = @("scripts/archive_town.py", "archive", $t.Name) + @($Running | ForEach-Object { "--running=$_" })
                   Quick = $true; Good = "Archived."; Bad = "It was not archived. The message above says why." } } }

    @{  Id = "restore"; Section = "admin"; Icon = 0xE7A7; Needs = "archived"; Button = "Bring it back"
        Title = "Bring back an archived town"; Note = "puts it back as it was"
        Detail = "Moves an archived town's settings, data and results back to where they were."
        Ask = { param($t) "Bring back $($t.Place) ($($t.Name))?" }
        Job = { param($t) @{ Command = @("scripts/archive_town.py", "restore", $t.Name); Quick = $true
                             Good = "Brought back."; Bad = "It was not brought back. The message above says why." } } }

    @{  Id = "download"; Section = "admin"; Icon = 0xE896; Needs = ""; Button = "Start the download"; Check = $true
        Title = "Download the source data"; Note = "PA, NY, NJ and CT; 35 GB, once"
        Detail = "Fetches the source data for all four states into data\library: about 35 GB. It can take most of a day. " +
                 "You can stop at any time; choosing this again carries on."
        Guard = { "download_library" }
        Ask = { "This downloads the source data for PA, NY, NJ and CT into data\library: about 35 GB. It can take most of a day. " +
                "You can close this window at any time; choosing this again carries on.`n`nStart now?" }
        Job = { @{ Command = @("scripts/download_library.py"); Awake = $true; Good = "The data library is complete."
                   Bad = "Not everything arrived. What did is saved. Choose this again to fetch the rest." } } }

    @{  Id = "complete"; Section = "admin"; Icon = 0xE9D5; Needs = ""; Button = "Show it"
        Title = "Show how complete everything is"; Note = "each state's data and each town's model"
        Detail = "Reads only what is on this PC. Under a minute."
        Job = { @{ Command = @("scripts/completeness.py"); Good = "Done."; Bad = "That did not work. See above." } } }

    @{  Id = "feeds"; Section = "admin"; Icon = 0xE774; Needs = ""; Button = "Check the sources"
        Title = "Check the online data sources"; Note = "are they working? about a minute"
        Detail = "Tests every source for all four states, and says what happens without any that is down. About a minute."
        Job = { @{ Command = @("scripts/check_feeds.py"); Good = "The check is done."; Bad = "The check found a problem. See above." } } }
)

# Why this choice cannot start now, or "".
function Get-Blocker($Item, $Town) {
    if (-not $Item.Check) { return "" }
    if ($null -eq $Running) { return $CannotCheck }
    if ($Item.Guard -and (Test-Running (& $Item.Guard $Town))) {
        $what = if ($Town) { $Town.Place } else { "This" }
        return "$what is already running, in another window or container. Wait for it to finish, or stop it there."
    }
    return ""
}
