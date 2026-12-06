"""Stringhe UI in italiano."""

# Application
APP_TITLE = "TI-Nspire Python Link"

# Language selector
LANGUAGE = "Lingua"
LANG_ENGLISH = "English"
LANG_ITALIAN = "Italiano"

# File system view (single or dual pane)
FILE_VIEW = "Vista file system"
DUAL_MODE = "Modalità doppia"
SPLIT_LEFT_RIGHT = "Sinistra / Destra"
SPLIT_TOP_BOTTOM = "Sopra / Sotto"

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

# Folder loading
LOADING = "Caricamento…"
ERROR_PREFIX = "Errore: {msg}"

# FileBrowser – toolbar
UPLOAD_FILE = "Carica file"
UPLOAD_FOLDER = "Carica cartella"
NEW_FOLDER = "Nuova cartella"
COPY = "Copia"
MOVE = "Sposta"
PASTE = "Incolla"
STATUS_COPIED = "{count} elemento/i copiato/i: apri una cartella e premi Incolla"
STATUS_CUT = "{count} elemento/i pronto/i per lo spostamento: apri una cartella e premi Incolla"
MOVE_SAME_FOLDER = "Stai cercando di spostare {count} elemento/i nella cartella in cui si trova già ({folder}). Non è stato spostato nulla; gli elementi sono selezionati."
CANNOT_PASTE_INTO_ITSELF = "Impossibile copiare o spostare la cartella '{name}' in se stessa o in una sua sottocartella."
COPY_SAME_FOLDER = "La destinazione ({folder}) è la cartella da cui provengono gli elementi."
COPY_ANYWAY = "Copiare comunque? I file il cui nome è già presente verranno copiati come \"<nome> (1)\" (ad esempio \"prog.tns\" diventa \"prog (1).tns\"; se esiste già, (2) e così via) e le cartelle con lo stesso nome verranno unite ricorsivamente."
CLIPBOARD_ITEMS_GONE = "Gli elementi da incollare non esistono più sulla calcolatrice. Non è stato incollato nulla."
COPY_CONFLICTS_TITLE = "Elementi con lo stesso nome"
COPY_CONFLICTS = "La destinazione ({folder}) contiene già {count} file con lo stesso nome di quelli che stai incollando (compresi quelli nelle sottocartelle).\n\nCosa vuoi fare?\n• Annulla: non viene copiato nulla.\n• Mantieni entrambi: i file copiati ricevono un numero, ad esempio \"prog.tns\" diventa \"prog (1).tns\"; le cartelle con lo stesso nome vengono unite.\n• Sostituisci: i file esistenti vengono sovrascritti da quelli copiati; le cartelle con lo stesso nome vengono unite."
BTN_KEEP_BOTH = "Mantieni entrambi"
BTN_REPLACE = "Sostituisci"
DOWNLOAD = "Scarica"
RENAME = "Rinomina"
DELETE = "Elimina"
ACCEL_DELETE = "Canc"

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
COPYING = "Copia in corso…"
PREPARING = "Preparazione…"
COPYING_ITEM = "Copia {item_type}: {name}"
ITEMS_COPIED = "{count} elemento/i copiati con successo"
FAILED_COPY_ITEMS = "Impossibile copiare gli elementi: {msg}"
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
DEVICE_ENTRY = "{name} (Bus {bus}, Ind {addr}){drivers}"

# Elenco file – colonna data di modifica
DATE = "Modificato"

# CalculatorInfo – batteria, backup e ripristino
BATTERY_LABEL = "Batteria: —"
BATTERY_VALUE = "Batteria: {status}"
BATTERY_OK = "OK"
BATTERY_LOW = "scarica"
BATTERY_POWERED = "alimentazione esterna"
BATTERY_UNKNOWN = "non disponibile"
BATTERY_CHARGING = "{status} (in carica)"
BACKUP = "Backup…"
RESTORE = "Ripristina…"
BACKUP_TITLE = "Backup della calcolatrice"
SAVE_BACKUP_AS = "Salva il backup della calcolatrice come"
FILETYPE_ZIP = "Archivio ZIP"
BACKING_UP = "Backup della calcolatrice in corso"
BACKUP_DONE = (
    "Backup completato!\n\n"
    "{files} file e {folders} cartelle sono stati salvati in:\n{path}"
)
BACKUP_SKIPPED = (
    "\n\nNon sono stati inclusi {count} file di sistema, che la calcolatrice "
    "non permette di ripristinare:\n{files}"
)
PROTECTED_FILE = (
    "«{names}» è un file di sistema della calcolatrice e non può essere "
    "scaricato né copiato: leggerlo fa smettere di rispondere la calcolatrice, "
    "che andrebbe poi riavviata."
)
PROTECTED_SKIPPED = (
    "\n\n«{names}» non è stato scaricato: è un file di sistema che non si può "
    "leggere senza bloccare la calcolatrice."
)
BACKUP_FAILED = "Non è stato possibile completare il backup: {msg}\n\nNessun file di backup è stato creato."
RESTORE_TITLE = "Ripristina un backup"
SELECT_BACKUP = "Scegli il backup da ripristinare"
INVALID_BACKUP = "Questo file non sembra un backup valido:\n{msg}"
RESTORE_EMPTY = "Questo backup è vuoto: non c'è nulla da ripristinare."
RESTORE_CONFIRM = (
    "Vuoi ripristinare questo backup sulla calcolatrice?\n\n{path}\n"
    "{files} file, {folders} cartelle, {size}\n\n"
    "I file con lo stesso nome sulla calcolatrice verranno sostituiti; "
    "tutto il resto rimarrà com'è."
)
RESTORING = "Ripristino del backup in corso"
RESTORE_DONE = "Backup ripristinato!\n\n{count} file copiati sulla calcolatrice."
RESTORE_FAILED = "Non è stato possibile ripristinare il backup: {msg}"
STOP_OPERATION = "Interrompi"
STOPPING_OPERATION = "Interruzione dopo il file in trasferimento…"
BACKUP_CANCELLED = "Backup interrotto.\n\nNessun file di backup è stato salvato sul computer."
RESTORE_CANCELLED = (
    "Ripristino interrotto.\n\n{count} file erano già stati copiati sulla calcolatrice "
    "e sono stati lasciati."
)

# Pannello schermata – diretta, registrazione, salvataggio rapido, appunti
SCREEN_OPTIONS = "⚙ Opzioni"
LIVE_START = "▶ Diretta"
LIVE_STOP = "■ Ferma diretta"
RECORD_START = "● Registra"
RECORD_STOP = "■ Ferma registrazione"
LIVE_STATUS = "In diretta · {fps:.1f} fotogrammi/s"
RECORDING_STATUS = "● REC {time} · {fps:.1f} fotogrammi/s"
LIVE_STOPPED = "La diretta si è interrotta: {msg}"
SCREENSHOT_SAVED_AS = "Salvata come {name}"
COPIED_TO_CLIPBOARD = "Copiata negli appunti"
SAVED_AND_COPIED = "Salvata come {name} e copiata negli appunti"
SCREENSHOT_NOT_SAVED = "Schermata non salvata"
CLIPBOARD_TOOL_MISSING = (
    "Per copiare le schermate negli appunti serve la libreria «{tool}», "
    "che però non è ancora installata.\n\nPuoi installarla con:\n"
    "{command}"
)
CLIPBOARD_FAILED = "Non è stato possibile copiare la schermata negli appunti: {msg}"
QS_FOLDER_MISSING_TITLE = "Cartella non trovata"
QS_FOLDER_MISSING = (
    "La cartella per le tue schermate non esiste ancora:\n{folder}\n\n"
    "Vuoi crearla adesso?"
)
QS_FOLDER_CREATE_FAILED = "Non è stato possibile creare la cartella:\n{folder}\n\n{msg}"
QS_NOT_A_FOLDER = (
    "Questo percorso indica un file, non una cartella:\n{folder}\n\n"
    "Scegli una cartella nelle opzioni delle schermate."
)
QS_NO_FOLDER = "Scegli la cartella in cui salvare le tue schermate."
QS_EMPTY_NAME = "Scrivi un nome per i file delle schermate."
QS_INVALID_NAME = (
    "«{name}» non può essere usato come nome di file.\n"
    "Evita questi caratteri: {chars}"
)
FILE_EXISTS_TITLE = "File già presente"
FILE_EXISTS = (
    "In questa cartella c'è già un file chiamato «{name}».\n\n"
    "Cosa vuoi fare?"
)
REPLACE_FILE = "Sostituiscilo"
KEEP_BOTH = "Salva come «{name}»"

# Finestra opzioni schermate e registrazione
SCREEN_OPTIONS_TITLE = "Opzioni schermate e registrazione"
IMAGE_SECTION = "Schermate"
IMAGE_FORMAT = "Formato:"
JPEG_QUALITY = "Qualità:"
PNG_COMPRESSION = "Compressione:"
PERCENT_VALUE = "{value}%"
PNG_COMPRESSION_VALUE = "{value} (0 = più veloce, 9 = file più piccolo)"
JPEG_NEEDS_PILLOW = "Il formato JPG richiede la libreria Pillow (pip install Pillow)."
AFTER_CAPTURE = "Dopo ogni cattura"
COPY_TO_CLIPBOARD = "Copia negli appunti"
QUICK_SAVE = "Salva automaticamente (salvataggio rapido)"
QS_FOLDER = "Cartella:"
BROWSE = "Sfoglia…"
QS_NAME = "Nome file:"
QS_NAME_HINT = "Se esiste già un file con questo nome, ti verrà chiesto cosa fare."
CHOOSE_FOLDER = "Scegli la cartella per le tue schermate"
RECORDING_SECTION = "Registrazione della diretta"
VIDEO_FORMAT = "Formato video:"
RECORD_MICROPHONE = "Registra anche il microfono"
MICROPHONE = "Microfono:"
MIC_DEFAULT = "Predefinito di sistema"
MIC_VOLUME = "Volume:"
VOLUME_VALUE = "{value} dB"
OK = "OK"
SETTINGS_SAVE_FAILED = "Non è stato possibile salvare le opzioni: {msg}"

# Registrazione
SAVE_RECORDING_AS = "Salva la registrazione come"
FILETYPE_MP4 = "Video MP4"
FILETYPE_MKV = "Video MKV"
FFMPEG_MISSING = (
    "Per registrare serve ffmpeg, che non è ancora installato.\n\n"
    "Su Linux puoi installarlo con:\nsudo apt install ffmpeg\n\n"
    "Su Windows e macOS scaricalo da ffmpeg.org e assicurati che sia "
    "nel PATH."
)
RECORDING_FAILED = "Non è stato possibile avviare la registrazione: {msg}"
RECORDING_ERROR = (
    "Qualcosa è andato storto durante la registrazione: {msg}\n\n"
    "Il video potrebbe essere incompleto:\n{path}"
)
RECORDING_SAVED = "Registrazione salvata:\n{path}"

# Telecomando
REMOTE_CONTROL = "🎮 Telecomando"
REMOTE_TITLE = "Telecomando della calcolatrice"
REMOTE_HINT = (
    "Clicca sui tasti della tastiera qui a destra o scrivi con la tastiera del computer: "
    "i tasti vengono premuti sulla calcolatrice. Le scritte sopra i tasti sono le funzioni "
    "con ctrl: premi ctrl e poi il tasto. ctrl e shift valgono per il tasto successivo; "
    "ctrl + shift attiva le maiuscole (CAPS). Il centro del touchpad equivale a enter. "
    "Lo schermo si aggiorna 2–3 volte al secondo. Con il clic sinistro su un punto "
    "dell'immagine dello schermo il puntatore del touchpad si sposta lì e fa clic."
)
REMOTE_WAITING = "In attesa dell'immagine dello schermo…"
REMOTE_PRESSED = "Premuto: {name}"
REMOTE_TAPPED = "Clic in ({x}, {y})"
REMOTE_KEY_FAILED = "Il tasto non è arrivato alla calcolatrice: {msg}"
REMOTE_NOT_CONNECTED = "La calcolatrice non è collegata."
REMOTE_NO_SUCH_KEY = "«{name}» non si può scrivere con i tasti della calcolatrice."
REMOTE_KEYPAD = "Tastiera:"
REMOTE_MODIFIERS = "Attivi per il prossimo tasto: {mods}"
REMOTE_NO_CODE = "«{name}» non si può premere via USB: la calcolatrice non ha un codice per questo tasto."
REMOTE_OFF_BLOCKED = "Lo spegnimento non viene inviato: spegnerebbe anche il collegamento USB."
