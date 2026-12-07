# CamGrid US

Browse public U.S. traffic-camera views by state, road, or intersection. **Missouri** and **Ohio** have one-click filters. The catalog includes all 50 states, Washington, D.C., and Puerto Rico. The coverage table gives the count and media check for each jurisdiction. [Coverage and sources](COVERAGE.md)

## Run locally

Extract the ZIP into a folder. Keep the `web`, `data`, and `licenses` directories alongside the Python files.

On Windows, double-click **run_camgrid.bat**. On macOS or Linux, run the following in the extracted folder using Python 3.8 or newer.

```sh
python3 NYC_CamGrid.py
```

CamGrid opens **http://127.0.0.1:8777** in your browser. Press **Ctrl+C** in the terminal to stop it. The Python server uses the standard library. The JavaScript map and video player are bundled. Internet access is required for current images, video, and street tiles. The bundled directory and state outlines load locally.

## Use the viewer

- Choose a state or search the nationwide directory. A numbered map marker contains several views. Click it to zoom in or list views at the same location.
- Select a camera to load its image or video. **Received** is your local frame retrieval time. Look for a timestamp in the image to check when the publisher captured it. Agencies can supply old images or maintenance notices.
- **Pin to wall** saves up to 12 camera IDs in your browser. Hide the wall to stop requesting its feeds. **Patrol** cycles through the current results every eight seconds. **Esc** stops patrol and closes the viewer.
- **Open publisher** opens the agency’s own map or player. Some publishers restrict third-party playback or periodically change stream addresses. WYDOT views without coordinates are available in the searchable list.
- The original NYC camera route and saved NYC pin IDs are supported. Choose **New York** to filter by borough.

## Refresh camera directories

The included catalog works on first launch. To fetch new directory listings, stop the app and run the following commands in the same folder.

```sh
python3 NYC_CamGrid.py --update
python3 NYC_CamGrid.py
```

On Windows use `py` in place of `python3`. Refresh checks the national traffic catalog and the listed agency directories in `providers.py`, including OHGO and both MoDOT catalogs. Each successful refresh replaces its own local file. If a source fails, the previous file stays available and the command reports the source. Regional supplements listed in the coverage notes ship with the release. Refreshing a directory does not download all its camera images.

## Update your GitHub fork

### Apply the accompanying patch

Save **CamGrid-US-update.patch** in the directory containing your fork’s checkout. The following commands assume you are inside a clean checkout of your fork’s default branch. Run `git remote -v` to confirm that `origin` points to your fork, then run each line in order.

```sh
git pull --ff-only
git switch -c us-camera-update
git apply --check ../CamGrid-US-update.patch
git apply --index ../CamGrid-US-update.patch
git diff --cached --stat
git commit -m "Add nationwide public traffic cameras and a security policy"
git push -u origin us-camera-update
```

If the check fails, stop before applying the patch. Compare the extracted ZIP with your fork’s versions of the named files and merge your local edits. On GitHub, open a pull request with **your fork** as the base repository, its default branch as the base branch, and **us-camera-update** as the compare branch. Review the changes and merge. The patch was prepared against the uploaded NYC-CamGrid archive.

### Use the GitHub website

Open your fork and create a branch named **us-camera-update** from its default branch. Select **Add file → Upload files**. Extract the ZIP locally, open the **US-CamGrid** folder, and drag its **contents**, including the directories, into the upload area. The files `NYC_CamGrid.py` and `SECURITY.md` should appear at the repository root. Review replacements if your fork has custom edits. Commit to the new branch, open a pull request against your fork’s default branch, and merge it.

## Credits and security

Original NYC CamGrid © Alex Popov, MIT license. Camera directory data includes the MIT-licensed StormScope and OpenTrafficCamMap catalogs and public agency listings. Map outlines use U.S. Census Bureau cartographic boundaries. NYC borough assignments use NYC Open Data. Live media belongs to its publishers. Map tiles are credited in the viewer. Dependency and catalog license notices are in `licenses/`. [Security policy](SECURITY.md)
