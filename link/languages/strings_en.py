"""English UI strings."""

# Application
APP_TITLE = "TI-Nspire Python Link"

# Language selector
LANGUAGE = "Language"
LANG_ENGLISH = "English"
LANG_ITALIAN = "Italiano"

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

# CalcFolderPickerDialog
SELECT_FOLDER = "Select Folder"
DESTINATION = "Destination: {path}"
SELECT_THIS_FOLDER = "Select This Folder"
LOADING = "Loading…"
NO_SUBFOLDERS = "(No subfolders)"
ERROR_PREFIX = "Error: {msg}"

# FileBrowser – toolbar
UPLOAD_FILE = "Upload File"
UPLOAD_FOLDER = "Upload Folder"
NEW_FOLDER = "New Folder"
COPY = "Copy"
MOVE = "Move"
DOWNLOAD = "Download"
RENAME = "Rename"
DELETE = "Delete"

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
COPY_TO = "Copy '{name}' to…"
MOVE_TO = "Move '{name}' to…"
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
COPY_N_TO = "Copy {count} item(s) to…"
COPYING = "Copying…"
PREPARING = "Preparing…"
COPYING_ITEM = "Copying {item_type}: {name}"
ITEMS_COPIED = "{count} item(s) copied successfully"
FAILED_COPY_ITEMS = "Failed to copy items: {msg}"
MOVE_N_TO = "Move {count} item(s) to…"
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
CX2_NOT_SUPPORTED = "CX II models are not supported yet: communication will probably fail"
DEVICE_ENTRY = "{name} (Bus {bus}, Addr {addr}){drivers}"
