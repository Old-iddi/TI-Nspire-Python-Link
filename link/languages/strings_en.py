"""English UI strings."""

# Application
APP_TITLE = "TI-Nspire Python Link"

# Language selector
LANGUAGE = "Language"
LANG_ENGLISH = "English"
LANG_ITALIAN = "Italiano"

# File system view (single or dual pane)
FILE_VIEW = "File system view"
DUAL_MODE = "Dual mode"
SPLIT_LEFT_RIGHT = "Left / Right"
SPLIT_TOP_BOTTOM = "Top / Bottom"

# Common
PATH = "Path:"
BACK = "← Back"
REFRESH = "Refresh"
CANCEL = "Cancel"
NAME = "Name"
SIZE = "Size"
ERROR = "Error"
SUCCESS = "Success"
WARNING = "Warning"
INFO = "Info"
CONFIRM = "Confirm"
READY = "Ready"

# Item types
ITEM_FOLDER = "folder"
ITEM_FILE = "file"

# Folder loading
LOADING = "Loading…"
ERROR_PREFIX = "Error: {msg}"

# FileBrowser – toolbar
UPLOAD_FILE = "Upload File"
UPLOAD_FOLDER = "Upload Folder"
NEW_FOLDER = "New Folder"
COPY = "Copy"
MOVE = "Move"
PASTE = "Paste"
STATUS_COPIED = "{count} item(s) copied: open a folder and press Paste"
STATUS_CUT = "{count} item(s) ready to move: open a folder and press Paste"
MOVE_SAME_FOLDER = "You are trying to move {count} item(s) into the folder where they already are ({folder}). Nothing was moved; the items are selected."
CANNOT_PASTE_INTO_ITSELF = "Cannot copy or move the folder '{name}' into itself or one of its subfolders."
COPY_SAME_FOLDER = "The destination ({folder}) is the folder the items come from."
COPY_ANYWAY = "Copy anyway? Files whose name is already taken will be copied as \"<name> (1)\" (for example \"prog.tns\" becomes \"prog (1).tns\"; if that name exists, (2) and so on) and folders with the same name will be merged recursively."
CLIPBOARD_ITEMS_GONE = "The items to paste no longer exist on the calculator. Nothing was pasted."
COPY_CONFLICTS_TITLE = "Items with the same name"
COPY_CONFLICTS = "The destination ({folder}) already contains {count} file(s) with the same name as the ones you are pasting (files inside subfolders included).\n\nWhat do you want to do?\n• Cancel: nothing is copied.\n• Keep both: the copied files get a number, for example \"prog.tns\" becomes \"prog (1).tns\"; folders with the same name are merged.\n• Replace: the existing files are overwritten by the copied ones; folders with the same name are merged."
BTN_KEEP_BOTH = "Keep both"
BTN_REPLACE = "Replace"
DOWNLOAD = "Download"
RENAME = "Rename"
DELETE = "Delete"
ACCEL_DELETE = "Del"

# Screenshot panel
SCREENSHOT = "Screenshot"
TAKE_SCREENSHOT = "Take Screenshot"
CAPTURING_SCREENSHOT = "Capturing…"
SAVE = "Save"
SAVE_SCREENSHOT = "Save Screenshot"
SCREENSHOT_FAILED = "Couldn't capture the calculator screen: {msg}"
SCREENSHOT_SAVE_FAILED = "Couldn't save the screenshot: {msg}"

# FileBrowser – context menu
CTX_PRESS_ESC = "Press ESC to close"

# FileBrowser – status / list
DEVICE_NOT_CONNECTED = "Device not connected"
EMPTY = "(Empty)"
ERROR_DISCONNECTED = "Error: Device disconnected or timeout"
CALCULATING = "Calculating…"
OPERATION_IN_PROGRESS = "Operation in progress"

# FileBrowser – dialogs / messages
DEVICE_NOT_CONNECTED_MSG = "Device not connected"
MOVED_INTO = "Moved '{name}' into {dest_dir}"
FAILED_MOVE = "Failed to move '{name}': {msg}"
SELECT_DOWNLOAD_FOLDER = "Select download folder"
RENAME_PROMPT = "New name for {item_type}:\n(Current: {old_name})"
NAME_NOT_CHANGED = "The name has not changed."
FOLDER_NOT_EXISTS = "Folder {path} does not exist"
FAILED_LIST_FOLDER = "Failed to list folder: {msg}"
INVALID_NAME = (
    "Invalid name: '{name}'.\nNames cannot be empty, '.' or '..' "
    "and cannot contain '/' or '\\'."
)

# FileBrowser – upload
SELECT_FILE_UPLOAD = "Select file to upload"
FILETYPE_TNS = "TI-Nspire files"
FILETYPE_ALL = "All files"
UPLOADING_FILE = "Uploading File"
UPLOADING = "Uploading: {filename}"
FILE_UPLOADED = "File uploaded successfully"
FAILED_UPLOAD_FILE = "Failed to upload file: {msg}"
SELECT_FOLDER_UPLOAD = "Select folder to upload"
UPLOADING_FOLDER = "Uploading Folder"
UPLOADING_FOLDER_STATUS = "Uploading folder: {name}"
UPLOADING_ITEMS = "Uploading {count} item(s)…"
FILE_PROGRESS = "File {num}/{total}: {filename}"
FOLDER_UPLOADED = "Folder uploaded successfully\n{count} file(s) uploaded"
FAILED_UPLOAD_FOLDER = "Failed to upload folder: {msg}"
ITEMS_UPLOADED = "{count} file(s) uploaded successfully"
FILES_SKIPPED = (
    "{count} file(s) skipped: the calculator only accepts .tns files.\n{names}"
)
UPLOAD_OVERWRITE_CONFIRM = (
    "These items already exist on the calculator:\n{names}\n\n"
    "Files with the same name will be overwritten. Continue?"
)

# FileBrowser – download
NO_ITEMS_SELECTED = "No items selected"
NOTHING_TO_DOWNLOAD = "Nothing to download"
DOWNLOADING = "Downloading"
DOWNLOADING_ITEMS = "Downloading {count} item(s)…"
DOWNLOADED = "Downloaded: {size}"
DOWNLOAD_ITEM = "Item {num}/{total}: {name}"
DOWNLOAD_SUBFILE = "  └─ {name}"
ITEMS_DOWNLOADED = "{count} item(s) downloaded successfully"
FAILED_DOWNLOAD = "Failed to download: {msg}"

# FileBrowser – delete
NO_FILES_SELECTED = "No files selected"
DELETE_ITEMS_CONFIRM = "Delete {count} item(s)?"
DELETING_ITEMS = "Deleting Items"
DELETING_N_ITEMS = "Deleting {count} item(s)…"
DELETING_ITEM = "Deleting {item_type}: {name}"
ITEMS_DELETED = "{count} item(s) deleted successfully"
FAILED_DELETE_FILES = "Failed to delete files: {msg}"
DELETE_ITEM_CONFIRM = "Delete {item_type} '{name}'?"
ITEM_DELETED = "'{name}' deleted successfully"
FAILED_DELETE_ITEM = "Failed to delete '{name}': {msg}"

# FileBrowser – create directory
NEW_FOLDER_PROMPT = "Folder name:"
FOLDER_CREATED = "Folder created successfully"
FAILED_CREATE_FOLDER = "Failed to create folder: {msg}"

# FileBrowser – copy / move
NO_ITEMS_SELECTED_DOT = "No items selected."
COPYING = "Copying…"
PREPARING = "Preparing…"
COPYING_ITEM = "Copying {item_type}: {name}"
ITEMS_COPIED = "{count} item(s) copied successfully"
FAILED_COPY_ITEMS = "Failed to copy items: {msg}"
MOVING = "Moving…"
MOVING_ITEM = "Moving {item_type}: {name}"
ITEMS_MOVED = "{count} item(s) moved successfully"
FAILED_MOVE_ITEMS = "Failed to move items: {msg}"

# FileBrowser – rename
SELECT_ONE_TO_RENAME = "Please select only one item to rename."
RENAMING = "Renaming…"
RENAMING_ITEM = "Renaming {item_type}: {old_name} → {new_name}"
FOLDER_RENAMED = "Folder renamed successfully"
FILE_RENAMED = "File renamed successfully"
FAILED_RENAME = "Failed to rename {item_type}: {msg}"

# CalculatorInfo
CALCULATOR_INFO = "Calculator Info"
NAME_LABEL = "Name: -"
OS_VERSION_LABEL = "OS Version: -"
STORAGE_LABEL = "Storage: -"
RAM_LABEL = "RAM: -"
NAME_NOT_CONNECTED = "Name: Not connected"
NAME_VALUE = "Name: {name}"
OS_VERSION_VALUE = "OS Version: {version}"
STORAGE_VALUE = "Storage: {used} / {total} used"
RAM_VALUE = "RAM: {used} / {total} used"
FAILED_GET_INFO = "Failed to get info: {msg}"

# CalculatorInfo – upload OS (unused but kept)
SELECT_OS_FILE = "Select OS file"
FILETYPE_OS = "OS files"
UPLOAD_OS_CONFIRM = (
    "Uploading OS will overwrite the calculator's operating system. Continue?"
)
OS_UPLOADED = "OS uploaded successfully"
FAILED_UPLOAD_OS = "Failed to upload OS: {msg}"

# MainWindow – devices
DEVICES = "Devices"
ENUMERATING_DEVICES = "Enumerating devices…"
FOUND_DEVICES = "Found {count} device(s)"
NO_DEVICES_FOUND = "No devices found"
DEVICE_NOT_FOUND = "Device not found"
DRIVERS_NEEDED = " [Drivers needed]"
DEVICE_REQUIRES_DRIVERS = (
    "Cannot access the device: on Linux check the udev rules (see README), "
    "on Windows install the WinUSB driver."
)
CONNECTED_TO = "Connected to {name}"
FAILED_OPEN_DEVICE = "Failed to open device"
DEVICE_ENTRY = "{name} (Bus {bus}, Addr {addr}){drivers}"

# File list – modification date column
DATE = "Modified"

# CalculatorInfo – battery, backup and restore
BATTERY_LABEL = "Battery: —"
BATTERY_VALUE = "Battery: {status}"
BATTERY_OK = "OK"
BATTERY_LOW = "low"
BATTERY_POWERED = "external power"
BATTERY_UNKNOWN = "not reported"
BATTERY_CHARGING = "{status} (charging)"
BACKUP = "Backup…"
RESTORE = "Restore…"
BACKUP_TITLE = "Calculator backup"
SAVE_BACKUP_AS = "Save the calculator backup as"
FILETYPE_ZIP = "ZIP archive"
BACKING_UP = "Saving a backup of the calculator"
BACKUP_DONE = (
    "Backup completed!\n\n"
    "{files} file(s) and {folders} folder(s) were saved in:\n{path}"
)
BACKUP_SKIPPED = (
    "\n\n{count} system file(s) were not included, because the calculator "
    "does not allow restoring them:\n{files}"
)
PROTECTED_FILE = (
    "“{names}” is a calculator system file and cannot be downloaded or "
    "copied: reading it makes the calculator stop responding until it is "
    "restarted."
)
PROTECTED_SKIPPED = (
    "\n\n“{names}” was not downloaded: it is a system file that cannot be "
    "read without freezing the calculator."
)
BACKUP_FAILED = "The backup could not be completed: {msg}\n\nNo backup file was created."
RESTORE_TITLE = "Restore a backup"
SELECT_BACKUP = "Choose the backup to restore"
INVALID_BACKUP = "This file doesn't look like a valid backup:\n{msg}"
RESTORE_EMPTY = "This backup is empty: there is nothing to restore."
RESTORE_CONFIRM = (
    "Restore this backup on the calculator?\n\n{path}\n"
    "{files} file(s), {folders} folder(s), {size}\n\n"
    "Files with the same name on the calculator will be replaced; "
    "everything else stays as it is."
)
RESTORING = "Restoring the backup"
RESTORE_DONE = "Backup restored!\n\n{count} file(s) copied to the calculator."
RESTORE_FAILED = "The backup could not be restored: {msg}"
STOP_OPERATION = "Stop"
STOPPING_OPERATION = "Stopping after the file in transfer…"
BACKUP_CANCELLED = "Backup stopped.\n\nNo backup file was saved on the computer."
RESTORE_CANCELLED = (
    "Restore stopped.\n\n{count} file(s) had already been copied to the calculator "
    "and were left there."
)

# Screenshot panel – live view, recording, quick save, clipboard
SCREEN_OPTIONS = "⚙ Options"
LIVE_START = "▶ Live view"
LIVE_STOP = "■ Stop live"
RECORD_START = "● Record"
RECORD_STOP = "■ Stop recording"
LIVE_STATUS = "Live · {fps:.1f} frames/s"
RECORDING_STATUS = "● REC {time} · {fps:.1f} frames/s"
LIVE_STOPPED = "The live view stopped: {msg}"
SCREENSHOT_SAVED_AS = "Saved as {name}"
COPIED_TO_CLIPBOARD = "Copied to the clipboard"
SAVED_AND_COPIED = "Saved as {name} and copied to the clipboard"
SCREENSHOT_NOT_SAVED = "Screenshot not saved"
CLIPBOARD_TOOL_MISSING = (
    "To copy screenshots to the clipboard, the “{tool}” library is needed, "
    "but it isn't installed yet.\n\nYou can install it with:\n"
    "{command}"
)
CLIPBOARD_FAILED = "Couldn't copy the screenshot to the clipboard: {msg}"
QS_FOLDER_MISSING_TITLE = "Folder not found"
QS_FOLDER_MISSING = (
    "The folder for your screenshots doesn't exist yet:\n{folder}\n\n"
    "Would you like to create it?"
)
QS_FOLDER_CREATE_FAILED = "Couldn't create the folder:\n{folder}\n\n{msg}"
QS_NOT_A_FOLDER = (
    "This path points to a file, not to a folder:\n{folder}\n\n"
    "Please choose a folder in the screenshot options."
)
QS_NO_FOLDER = "Please choose the folder where your screenshots will be saved."
QS_EMPTY_NAME = "Please type a name for your screenshot files."
QS_INVALID_NAME = (
    "“{name}” can't be used as a file name.\n"
    "Please avoid these characters: {chars}"
)
FILE_EXISTS_TITLE = "File already exists"
FILE_EXISTS = (
    "There is already a file named “{name}” in this folder.\n\n"
    "What would you like to do?"
)
REPLACE_FILE = "Replace it"
KEEP_BOTH = "Save as “{name}”"

# Screenshot and recording options dialog
SCREEN_OPTIONS_TITLE = "Screenshot and recording options"
IMAGE_SECTION = "Screenshots"
IMAGE_FORMAT = "Format:"
JPEG_QUALITY = "Quality:"
PNG_COMPRESSION = "Compression:"
PERCENT_VALUE = "{value}%"
PNG_COMPRESSION_VALUE = "{value} (0 = fastest, 9 = smallest)"
JPEG_NEEDS_PILLOW = "JPG needs the Pillow library (pip install Pillow)."
AFTER_CAPTURE = "After each capture"
COPY_TO_CLIPBOARD = "Copy to the clipboard"
QUICK_SAVE = "Save automatically (quick save)"
QS_FOLDER = "Folder:"
BROWSE = "Browse…"
QS_NAME = "File name:"
QS_NAME_HINT = "If a file with this name already exists, you'll be asked what to do."
CHOOSE_FOLDER = "Choose the folder for your screenshots"
RECORDING_SECTION = "Live view recording"
VIDEO_FORMAT = "Video format:"
RECORD_MICROPHONE = "Also record the microphone"
MICROPHONE = "Microphone:"
MIC_DEFAULT = "System default"
MIC_VOLUME = "Volume:"
VOLUME_VALUE = "{value} dB"
OK = "OK"
SETTINGS_SAVE_FAILED = "Couldn't save the options: {msg}"

# Recording
SAVE_RECORDING_AS = "Save the recording as"
FILETYPE_MP4 = "MP4 video"
FILETYPE_MKV = "MKV video"
FFMPEG_MISSING = (
    "Recording needs ffmpeg, which isn't installed yet.\n\n"
    "On Linux you can install it with:\nsudo apt install ffmpeg\n\n"
    "On Windows and macOS download it from ffmpeg.org and make sure it "
    "is in the PATH."
)
RECORDING_FAILED = "The recording couldn't start: {msg}"
RECORDING_ERROR = (
    "Something went wrong while recording: {msg}\n\n"
    "The video may be incomplete:\n{path}"
)
RECORDING_SAVED = "Recording saved:\n{path}"

# Remote control
REMOTE_CONTROL = "🎮 Remote control"
REMOTE_TITLE = "Calculator remote control"
REMOTE_HINT = (
    "Click the keys of the keypad on the right or type on your computer keyboard: the "
    "keys are pressed on the calculator. The labels above the keys are the ctrl "
    "functions: press ctrl, then the key. ctrl and shift apply to the next key; ctrl + "
    "shift turns capitals on (CAPS). The centre of the touchpad works as enter. The "
    "screen is refreshed 2–3 times per second. Left-click a point of the screen "
    "image to move the touchpad pointer there and click it."
)
REMOTE_WAITING = "Waiting for the screen image…"
REMOTE_PRESSED = "Pressed: {name}"
REMOTE_TAPPED = "Tapped at ({x}, {y})"
REMOTE_KEY_FAILED = "The key did not reach the calculator: {msg}"
REMOTE_NOT_CONNECTED = "The calculator is not connected."
REMOTE_NO_SUCH_KEY = "“{name}” cannot be typed with the calculator keys."
REMOTE_KEYPAD = "Keypad:"
REMOTE_MODIFIERS = "On for the next key: {mods}"
REMOTE_NO_CODE = "“{name}” cannot be pressed over USB: the calculator has no code for this key."
REMOTE_OFF_BLOCKED = "Switching off is not sent: it would also cut the USB link."
