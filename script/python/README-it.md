# TI-Nspire Python Link (versione Python)

**TI-Nspire Python Link** è un'applicazione desktop gratuita per gestire i file delle calcolatrici grafiche **TI-Nspire** via USB: permette di esplorare la memoria della calcolatrice, trasferire file e cartelle da e verso il computer, fare screenshot e consultare le informazioni del dispositivo.

Questa cartella contiene il programma da avviare dal codice sorgente con Python e un ambiente virtuale. Le app già pronte (senza bisogno di Python) sono nella [pagina delle Release](https://github.com/depaolaluigi123/TI-Nspire-Python-Link/releases); la documentazione completa è su https://github.com/depaolaluigi123/TI-Nspire-Python-Link .

Versione inglese: [README.md](README.md)

## Contenuto della cartella

- `main.py`, `link/`: il programma
- `requirements.txt`: librerie Python necessarie
- `launch.sh`: crea l'ambiente virtuale, installa le librerie da PyPI e avvia il programma
- `launch-offline-libraries.sh`: lo stesso, ma installando da `offline/libraries/` senza PyPI
- `offline/libraries/`: cartella vuota per le librerie offline
- `offline/README-OFFLINE.md`, `offline/README-OFFLINE-it.md`: come scaricare e tenere aggiornate le librerie offline
- `69-ti-nspire-python-link.rules`: regola udev per Linux
- `LICENSE`

## Requisiti

- **Python** 3.7 o successivo
- **tkinter** (interfaccia grafica)
- **libusb** (libreria di sistema per l'accesso USB)
- Facoltativi: **ffmpeg** (solo per registrare la diretta); **wl-clipboard** o **xclip** (solo per gli appunti su Linux, ad esempio Wayland senza supporto X11)

**Linux (Debian / Ubuntu / Mint)**
```bash
sudo apt-get update
sudo apt-get install python3-venv python3-pip python3-tk libusb-1.0-0-dev
# facoltativo: registrazione
sudo apt-get install ffmpeg
```

**macOS**
- Un Python 3 con Tk: l'installer di python.org lo include; con il Python di Homebrew esegui anche `brew install python-tk`.
- libusb: `brew install libusb`
- Facoltativo, registrazione: `brew install ffmpeg`

## Far riconoscere la calcolatrice

**Linux.** Serve una regola udev per accedere alla calcolatrice senza privilegi di root. Il file `69-ti-nspire-python-link.rules` è in questa cartella:

```bash
sudo cp 69-ti-nspire-python-link.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Poi scollega e ricollega la calcolatrice. Il file contiene queste righe:

```
# TI-Nspire
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e012", ENV{ID_PDA}="1"
# TI-Nspire CX II
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e022", ENV{ID_PDA}="1"
```

Il nome del file deve restare numerato sotto `70`, così viene eseguito prima di `70-uaccess.rules` di systemd, che concede l'accesso USB all'utente collegato per i dispositivi con tag PDA.

**macOS.** Non servono permessi né regole udev: basta che libusb sia installata (vedi sopra).

## Creare l'ambiente virtuale (manualmente)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Gli script di avvio qui sotto fanno tutto questo in automatico, nella cartella `.venv`.

## Avviare il programma

**`./launch.sh`** crea `.venv` se manca, installa o aggiorna le librerie da PyPI (serve internet) e avvia il programma.

**`./launch-offline-libraries.sh`** installa solo da `offline/libraries/`, senza PyPI. In questo archivio la cartella è vuota: scarica le librerie una volta, da questa cartella, con

```bash
pip download -r requirements.txt -d offline/libraries
```

Serve internet una sola volta. Usa lo stesso sistema operativo e la stessa versione di Python con cui eseguirai il programma, perché alcuni pacchetti dipendono dalla piattaforma. Se la cartella è vuota ma le librerie sono già in `.venv`, il programma parte comunque; altrimenti lo script si ferma con un errore.

Se dopo l'estrazione gli script non sono eseguibili (`Permission denied`), esegui `chmod +x launch.sh launch-offline-libraries.sh`, oppure avviali con `bash launch.sh`.

## Risoluzione problemi

| Problema | Soluzione suggerita |
|---|---|
| `No module named 'usb'` | Attiva l'ambiente virtuale ed esegui `pip install -r requirements.txt` |
| Permission denied / nessun dispositivo trovato (Linux) | Installa la regola udev (vedi sopra), ricarica udev, ricollega la calcolatrice; se non basta, esci e rientra nella sessione |
| `No module named '_tkinter'` / tkinter mancante | Installa `python3-tk` (Linux) oppure `python-tk` con Homebrew (macOS) |
| macOS Apple Silicon: `No backend available` | Se libusb è stata installata da Homebrew in `/opt/homebrew/lib` e non viene trovata, prova `export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` prima di avviare |
| Registrazione non disponibile | Installa `ffmpeg` |
| Copia negli appunti non disponibile su Wayland | Installa `wl-clipboard` |

## Licenza

GPL-3.0, vedi `LICENSE`.
