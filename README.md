# Date Changer Utility

A small Windows desktop utility for inspecting and updating a file's or folder's Created, Modified, and Accessed timestamps. It uses Python's built-in Tkinter interface and Windows `SetFileTime` API; there are no runtime Python package dependencies.

## Use

1. Run `python main.py` from this folder.
2. Choose one file or folder to inspect.
3. Edit the local-time values in `YYYY-MM-DD HH:MM:SS` format and select only the timestamp fields to change.
4. Review the before/after table, then choose **Apply Selected Changes**.

Only the selected item's timestamps are changed; selecting a folder does not recurse into its contents. Unchecked timestamps are preserved. Windows permissions, open file handles, filesystem support, or read-only attributes can prevent an update; the utility reports those errors and does not silently skip them. Changing timestamps can affect file sorting and audit history, so check the preview before applying.

The window size and timestamp format are stored in `config.json` (or next to the executable after building). Created-time updates use the Windows file handle API and may require permissions for the selected item.

## Build a Windows executable

From this directory, install the optional build dependency and build:

```powershell
python -m pip install -r requirements.txt
pyinstaller --noconfirm --clean --onefile --windowed --name DateChangerUtility --add-data "config.json;." main.py
```

The executable is written to `dist\DateChangerUtility.exe`. Upload that binary as a GitHub Release asset; it is intentionally excluded from Git by `.gitignore`.
