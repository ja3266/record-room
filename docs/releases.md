# Releases

After the workflow is merged, open [Checks and releases](https://github.com/ja3266/record-room/actions/workflows/checks.yml) and choose **Run workflow**. Select **main** and enter a new version such as `v0.1.0`. Use a patch increment for fixes, a minor increment for features and a major increment for breaking changes.

The workflow tests Linux and macOS, checks shell and JavaScript syntax, and runs the tests again from an extracted ZIP. Only a manual run on main can create a draft. Pushes and pull requests never publish a release.

1. Open [Releases](https://github.com/ja3266/record-room/releases) and review the draft, version, target commit and generated notes.
2. Download both assets into one folder. Run `shasum -a 256 -c record-room-v0.1.0.zip.sha256` with the selected version. Extract the ZIP and try `python3 deploy.py --sample` from the extracted folder.
3. Verify Pi installation, sync, offline startup and recovery on the release candidate. List outstanding hardware checks in the notes and mark experimental builds as prereleases.
4. Choose **Publish release** when ready. Use a new version for subsequent changes.

To build locally, run `sh scripts/package.sh v0.1.0` from a Git checkout. It packages committed files at HEAD into `dist/`. Uncommitted edits are excluded.
