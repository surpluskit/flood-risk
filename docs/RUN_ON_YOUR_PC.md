# Running the flood model on your own PC

Everything lives in one folder, `C:\Automation\flood-risk`: the code, the finished areas, and (once
you download it) the source data for Pennsylvania, New York, New Jersey and Connecticut.

You need **Docker Desktop**, a free disk space of about **50 GB**, and an internet connection. Docker
supplies Python and everything else in a sealed box, so nothing else is installed. No database is
needed: the model reads its data from files. It works on ordinary PCs and on Windows-on-ARM PCs.

## Set it up (once)

1. Start **Docker Desktop** and wait until it says it is running.
2. Click Start, type `powershell`, press Enter, and paste:

   ```powershell
   winget install --id Git.Git -e
   ```

   Skip this if you already have Git. Close PowerShell afterwards and open it again.
3. Paste this. It copies the project into the folder:

   ```powershell
   git clone https://github.com/surpluskit/flood-risk.git C:\Automation\flood-risk
   ```

   Git needs `C:\Automation\flood-risk` to be missing or empty. If you already have something in
   it, move that somewhere else first.

## Use it

Open `C:\Automation\flood-risk` and double-click **START-HERE.bat**. (If Windows shows a blue
"protected your PC" box, choose *More info*, then *Run anyway*.) A window opens with two
sections. Choose one, then what to do. **Back** (or Esc) goes up a page, on every page.

**Operations**

| Choice | What it does | How long |
|---|---|---|
| Open an area's map and report | Opens the results | Seconds |
| Watch an area's storm in 3D | Opens the 3D storm viewer in your browser | Seconds |
| Run or finish an area | Runs every stage. Stopped halfway? The same choice carries on | 1 to 3 hours |
| Open my routes | Opens the routes worked out last time | Seconds |
| Work out my routes | Direct and bug-out routes between your places, with flood checks. Put the places in `routes\my_routes.toml` first (copy `routes\example.toml`); Git ignores that file and the results | About 5 minutes; 20 more the first time |

**Administration**

| Choice | What it does | How long |
|---|---|---|
| Add a new area | Asks for a town and state, and sets up a box about 28 by 24 km round it | A minute |
| Archive a town | Puts a town away, so it no longer shows in the lists | Seconds |
| Bring back an archived town | Puts it back as it was | Seconds |
| Download the source data | Fetches the four states' source data into `data\library` | Most of a day, once |
| Show how complete everything is | Percent of the source data downloaded for each state, and for each town the percent of its data on this PC and of its model run | Under a minute |
| Check the online data sources | Tests every source for all four states, and says what happens without any that is down | About a minute |

While a job runs, the window shows what it prints, and for an area which step it is on. **Leave the
window open: closing it, or pressing Stop, stops the job** (it asks first). What was finished is saved,
and the same choice carries on later. You can move between pages and open other areas' results
meanwhile (the strip at the bottom shows the job on every page); everything else waits.
You don't have to finish the download before running an area: whatever is not in the library yet is fetched
for that area alone.

**Prefer text?** The *Text menu* button opens the same choices as a plain text menu. To go straight
there, run `C:\Automation\flood-risk\START-HERE.bat text`. It also opens by itself if the window cannot.

Results go to `docs\locales\<area>` (map, report, figures) and `data\locales\<area>\processed`
(the numbers, as files Excel can open).

## Archiving a town

Archiving moves a town's settings, data and results into `archive\<area>`, in the same folder layout.
Nothing is deleted, and *Bring back an archived town* moves it all back.

- **It is refused** for a town that is running (however the run was started), for Lake Wallenpaupack (the
  pilot, which the rest of the project relies on), and if that town already has an archive.
- **If a file is open** in another program, the move may fail. Everything is then put back; close the
  program and try again.
- **Git sees moved files.** The menu never runs Git. For a town that is on GitHub (Ludlow, Meadowbrook
  Road), Git lists its files as deleted, and new ones in `archive`, until you commit that or bring the
  town back. Links to its results in the README do not work while it is archived.

## What is downloaded, and why not everything

| Data | Kept for all four states? |
|---|---|
| Terrain (by far the biggest), land cover, streams and lakes, state, county and township outlines | Yes |
| Daily rain and snow, every NOAA gauge with 10 or more years | Yes |
| Stream gauges: yearly floods and daily flows | Yes. USGS limits requests per hour, so this part may pause for some minutes and then carry on by itself |
| Buildings and roads (Overture Maps) | Yes |
| Bridges, with year built and inspection ratings | Yes |
| Pennsylvania's state-road culverts: size, condition, install date where known (about 1 in 4) | Yes |
| Soil map | Yes |
| NOAA design storms, soil properties, watershed units, El Niño index | No: each is a small question asked when an area is run, so running a **new** area still needs the internet |

The data is not put on GitHub: it is far too big, and GitHub is public.

## Good to know

- **Culverts outside Pennsylvania are estimates.** Only PennDOT's records are built in. In NY, NJ and
  CT the model places a culvert where a road crosses a small stream and assumes the size a designer
  would normally choose. The report says so. An area that crosses Pennsylvania's border is treated
  the same way.
- **One area is about 28 by 24 km**, not a county or state. Cover a county with several areas.
- **An area needs a named lake or reservoir** of 10 acres or more. If there is none, the run stops
  at the first step and says so; choose a centre nearer to one.
- **Culvert age and condition are saved but not used** by the model yet.
- **It is a screening tool**, not an engineering study.
- **The storm in 3D.** Open `docs\locales\<area>\animation\3d.html` (or the link on the flat storm animation) by
  double-clicking it: no internet needed. Drag to turn and tilt, right-drag to move, scroll to zoom; *Isometric*,
  *Top-down* and *Fly around* are at the bottom, and *Controls* on the right lists the keys. It draws the model's flow
  for each stretch of stream, half hour by half hour, on the terrain. It does not draw flooded areas, because the
  model does not work them out. Heights are drawn taller than life; the slider at the bottom left says by how much.
  It needs an up-to-date browser with WebGL 2, and is about 1 MB an area. An area run before 3D was added gets it when
  step 34 is run again; the area's downloads must still be on the PC.

## If something goes wrong

- **Find out what happened.** Every download, new area, run and source check saves what it showed on
  screen in the `logs` folder, as a text file named by date, time and job. Open the newest one in Notepad and look
  at the end. A log with no `Result:` line at the end is still running or was cut off (the PC or Docker
  stopped). The newest 30 are kept. They stay on your PC and are not put on GitHub.
- **"Docker is installed but not running."** Open Docker Desktop, wait, try again.
- **A government website is down.** It happens. *Check the online data sources* shows which one. Wait an hour or a day, then run the area again; it carries
  on from the step that failed.
- **Memory.** If a run stops with `exit 137` or `exit -9`, Docker ran out of memory. Open
  Notepad, paste the two lines below, and save as `C:\Users\<you>\.wslconfig` (choose *All files*,
  so it does not become `.wslconfig.txt`). If that file already exists, add to it instead. Then quit
  Docker Desktop, run `wsl --shutdown` in PowerShell, and start Docker again. Your other Docker
  databases stop while this happens. Leave Windows itself at least 4 GB.

  ```ini
  [wsl2]
  memory=10GB
  ```

- **Get the latest version of the model:**

  ```powershell
  git -C C:\Automation\flood-risk pull
  ```

## For the curious (or for Claude)

- `scripts/download_library.py` fills the library (`--states`, `--only`, `--refresh`, `--plan`);
  `floodrisk/library.py` is how the steps read it.
- `scripts/new_area.py` writes an area's settings; `scripts/run_locale.py` runs it (`--resume`, `--list`).
- `scripts/archive_town.py` archives a town and brings it back (`archive`, `restore`, `--list`).
- `pc/window.ps1` is the window and `pc/floodrisk.ps1` the text menu. Both are built from the list of
  choices in `pc/common.ps1`: an entry added there appears in both. Any script can be run by hand:

  ```powershell
  docker run --rm -v C:\Automation\flood-risk:/work flood-risk python scripts/run_locale.py --list
  ```
