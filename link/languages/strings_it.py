"""Stringhe UI in italiano."""

# Application
APP_TITLE = "TI-Nspire Python Link"

# Language selector
LANGUAGE = "Lingua"
LANG_ENGLISH = "English"
LANG_ITALIAN = "Italiano"

# Common
PATH = "Percorso:"
BACK = "← Indietro"
REFRESH = "Aggiorna"
CANCEL = "Annulla"
NAME = "Nome"
SIZE = "Dimensione"
ERROR = "Errore"
SUCCESS = "Operazione riuscita"
WARNING = "Attenzione"
INFO = "Info"
CONFIRM = "Conferma"
READY = "Pronto"

# Item types
ITEM_FOLDER = "cartella"
ITEM_FILE = "file"

# CalcFolderPickerDialog
SELECT_FOLDER = "Seleziona cartella"
DESTINATION = "Destinazione: {path}"
SELECT_THIS_FOLDER = "Seleziona questa cartella"
LOADING = "Caricamento…"
NO_SUBFOLDERS = "(Nessuna sottocartella)"
ERROR_PREFIX = "Errore: {msg}"

# FileBrowser – toolbar
UPLOAD_FILE = "Carica file"
UPLOAD_FOLDER = "Carica cartella"
NEW_FOLDER = "Nuova cartella"
COPY = "Copia"
MOVE = "Sposta"
DOWNLOAD = "Scarica"
RENAME = "Rinomina"
DELETE = "Elimina"

# Screenshot panel
SCREENSHOT = "Schermata"
TAKE_SCREENSHOT = "Cattura schermo"
CAPTURING_SCREENSHOT = "Cattura in corso…"
SAVE = "Salva"
SAVE_SCREENSHOT = "Salva schermata"
SCREENSHOT_FAILED = "Impossibile catturare lo schermo della calcolatrice: {msg}"
SCREENSHOT_SAVE_FAILED = "Impossibile salvare la schermata: {msg}"

# FileBrowser – context menu
CTX_PRESS_ESC = "Premi ESC per chiudere"

# FileBrowser – status / list
DEVICE_NOT_CONNECTED = "Dispositivo non connesso"
EMPTY = "(Vuoto)"
ERROR_DISCONNECTED = "Errore: dispositivo disconnesso o timeout"
CALCULATING = "Calcolo in corso…"
OPERATION_IN_PROGRESS = "Operazione in corso"

# FileBrowser – dialogs / messages
DEVICE_NOT_CONNECTED_MSG = "Dispositivo non connesso"
MOVED_INTO = "Spostato '{name}' in {dest_dir}"
FAILED_MOVE = "Impossibile spostare '{name}': {msg}"
COPY_TO = "Copia '{name}' in…"
MOVE_TO = "Sposta '{name}' in…"
SELECT_DOWNLOAD_FOLDER = "Seleziona cartella di download"
RENAME_PROMPT = "Nuovo nome per {item_type}:\n(Attuale: {old_name})"
NAME_NOT_CHANGED = "Il nome non è cambiato."
FOLDER_NOT_EXISTS = "La cartella {path} non esiste"
FAILED_LIST_FOLDER = "Impossibile elencare la cartella: {msg}"
INVALID_NAME = (
    "Nome non valido: '{name}'.\nI nomi non possono essere vuoti, '.' o '..' "
    "e non possono contenere '/' o '\\'."
)

# FileBrowser – upload
SELECT_FILE_UPLOAD = "Seleziona file da caricare"
FILETYPE_TNS = "File TI-Nspire"
FILETYPE_ALL = "Tutti i file"
UPLOADING_FILE = "Caricamento file"
UPLOADING = "Caricamento: {filename}"
FILE_UPLOADED = "File caricato con successo"
FAILED_UPLOAD_FILE = "Impossibile caricare il file: {msg}"
SELECT_FOLDER_UPLOAD = "Seleziona cartella da caricare"
UPLOADING_FOLDER = "Caricamento cartella"
UPLOADING_FOLDER_STATUS = "Caricamento cartella: {name}"
UPLOADING_ITEMS = "Caricamento di {count} elemento/i…"
FILE_PROGRESS = "File {num}/{total}: {filename}"
FOLDER_UPLOADED = "Cartella caricata con successo\n{count} file caricati"
FAILED_UPLOAD_FOLDER = "Impossibile caricare la cartella: {msg}"
ITEMS_UPLOADED = "{count} file caricati con successo"
FILES_SKIPPED = (
    "{count} file ignorati: la calcolatrice accetta solo file .tns.\n{names}"
)
UPLOAD_OVERWRITE_CONFIRM = (
    "Questi elementi esistono già sulla calcolatrice:\n{names}\n\n"
    "I file con lo stesso nome verranno sovrascritti. Continuare?"
)

# FileBrowser – download
NO_ITEMS_SELECTED = "Nessun elemento selezionato"
NOTHING_TO_DOWNLOAD = "Niente da scaricare"
DOWNLOADING = "Download in corso"
DOWNLOADING_ITEMS = "Download di {count} elemento/i…"
DOWNLOADED = "Scaricato: {size}"
DOWNLOAD_ITEM = "Elemento {num}/{total}: {name}"
DOWNLOAD_SUBFILE = "  └─ {name}"
ITEMS_DOWNLOADED = "{count} elemento/i scaricati con successo"
FAILED_DOWNLOAD = "Impossibile scaricare: {msg}"

# FileBrowser – delete
NO_FILES_SELECTED = "Nessun file selezionato"
DELETE_ITEMS_CONFIRM = "Eliminare {count} elemento/i?"
DELETING_ITEMS = "Eliminazione elementi"
DELETING_N_ITEMS = "Eliminazione di {count} elemento/i…"
DELETING_ITEM = "Eliminazione {item_type}: {name}"
ITEMS_DELETED = "{count} elemento/i eliminati con successo"
FAILED_DELETE_FILES = "Impossibile eliminare i file: {msg}"
DELETE_ITEM_CONFIRM = "Eliminare {item_type} '{name}'?"
ITEM_DELETED = "'{name}' eliminato con successo"
FAILED_DELETE_ITEM = "Impossibile eliminare '{name}': {msg}"

# FileBrowser – create directory
NEW_FOLDER_PROMPT = "Nome cartella:"
FOLDER_CREATED = "Cartella creata con successo"
FAILED_CREATE_FOLDER = "Impossibile creare la cartella: {msg}"

# FileBrowser – copy / move
NO_ITEMS_SELECTED_DOT = "Nessun elemento selezionato."
COPY_N_TO = "Copia {count} elemento/i in…"
COPYING = "Copia in corso…"
PREPARING = "Preparazione…"
COPYING_ITEM = "Copia {item_type}: {name}"
ITEMS_COPIED = "{count} elemento/i copiati con successo"
FAILED_COPY_ITEMS = "Impossibile copiare gli elementi: {msg}"
MOVE_N_TO = "Sposta {count} elemento/i in…"
MOVING = "Spostamento in corso…"
MOVING_ITEM = "Spostamento {item_type}: {name}"
ITEMS_MOVED = "{count} elemento/i spostati con successo"
FAILED_MOVE_ITEMS = "Impossibile spostare gli elementi: {msg}"

# FileBrowser – rename
SELECT_ONE_TO_RENAME = "Seleziona un solo elemento da rinominare."
RENAMING = "Rinomina in corso…"
RENAMING_ITEM = "Rinomina {item_type}: {old_name} → {new_name}"
FOLDER_RENAMED = "Cartella rinominata con successo"
FILE_RENAMED = "File rinominato con successo"
FAILED_RENAME = "Impossibile rinominare {item_type}: {msg}"

# CalculatorInfo
CALCULATOR_INFO = "Info calcolatrice"
NAME_LABEL = "Nome: -"
OS_VERSION_LABEL = "Versione OS: -"
STORAGE_LABEL = "Memoria: -"
RAM_LABEL = "RAM: -"
NAME_NOT_CONNECTED = "Nome: non connesso"
NAME_VALUE = "Nome: {name}"
OS_VERSION_VALUE = "Versione OS: {version}"
STORAGE_VALUE = "Memoria: {used} / {total} utilizzati"
RAM_VALUE = "RAM: {used} / {total} utilizzati"
FAILED_GET_INFO = "Impossibile ottenere le info: {msg}"

# CalculatorInfo – upload OS (unused but kept)
SELECT_OS_FILE = "Seleziona file OS"
FILETYPE_OS = "File OS"
UPLOAD_OS_CONFIRM = (
    "Il caricamento dell'OS sovrascriverà il sistema operativo della calcolatrice. Continuare?"
)
OS_UPLOADED = "OS caricato con successo"
FAILED_UPLOAD_OS = "Impossibile caricare l'OS: {msg}"

# MainWindow – devices
DEVICES = "Dispositivi"
ENUMERATING_DEVICES = "Ricerca dispositivi…"
FOUND_DEVICES = "Trovati {count} dispositivo/i"
NO_DEVICES_FOUND = "Nessun dispositivo trovato"
DEVICE_NOT_FOUND = "Dispositivo non trovato"
DRIVERS_NEEDED = " [Driver necessari]"
DEVICE_REQUIRES_DRIVERS = (
    "Impossibile accedere al dispositivo: su Linux controlla le regole udev "
    "(vedi README), su Windows installa il driver WinUSB."
)
CONNECTED_TO = "Connesso a {name}"
FAILED_OPEN_DEVICE = "Impossibile aprire il dispositivo"
CX2_NOT_SUPPORTED = "I modelli CX II non sono ancora supportati: la comunicazione probabilmente non funzionerà"
DEVICE_ENTRY = "{name} (Bus {bus}, Ind {addr}){drivers}"
