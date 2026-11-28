# TI-Nspire Python Link

**TI-Nspire Python Link** è un'applicazione desktop gratuita per gestire i file delle calcolatrici grafiche **TI-Nspire** tramite USB. Offre un file manager grafico che consente di esplorare il file system della calcolatrice, trasferire file e cartelle da e verso il computer e consultare le informazioni del dispositivo - il tutto senza software proprietario.

Questo progetto è nato perché avevo bisogno di un file manager per TI-Nspire che funzionasse su **Linux**.

Un ulteriore vantaggio dello sviluppo dell'applicazione in **Python** è la possibilità di eseguirla praticamente su qualsiasi sistema operativo (Windows, macOS, Linux e altri) purché siano disponibili Python 3 e le dipendenze richieste.

---

## Funzionalità

### Gestione file
- **Esplorazione** del filesystem della calcolatrice con barra del percorso, navigazione indietro e aggiornamento
- **Caricamento** di singoli file o intere cartelle dal computer
- **Download** degli elementi o delle cartelle selezionate sul computer
- **Copia**, **spostamento**, **rinomina** ed **eliminazione** di file e directory (copia, spostamento e rinomina non sovrascrivono mai un elemento esistente; il caricamento chiede conferma prima di sostituire dei file)
- **Creazione di nuove cartelle** sulla calcolatrice
- **Operazioni con selezione multipla** per lavori in batch
- **Calcolo automatico della dimensione delle directory** nell'elenco file

### Trascinamento (drag and drop)
Quando [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) è installato (incluso in `requirements.txt`):
- Trascina file o cartelle dal desktop alla finestra del programma per caricarli
- Trascina elementi all'interno della gui per spostarli in un'altra cartella
- Trascina elementi fuori dalla finestra dell'applicazione per scaricarli sul computer

### Supporto dispositivi
- Rilevamento automatico del dispositivo USB con monitoraggio hot-plug
- Compatibile con i modelli TI-Nspire classici (Clickpad, Touchpad, CX, CX CAS)
- Supporto alle **CX II / CX II CAS** tramite il livello di trasporto USB aggiuntivo NNSE (come in `cx2.cpp` di libnspire)
- **Screenshot** dello schermo della calcolatrice, con anteprima ed esportazione in PNG
- Visualizzazione del nome della calcolatrice, versione del sistema operativo, utilizzo dello storage e della RAM

### Operazioni sui file affidabili
Il protocollo USB della TI-Nspire ha limiti pratici sull'hardware reale (ad esempio, i comandi di copia nativi falliscono oltre 32 KiB e le directory vuote devono essere eliminate prima di rimuovere una cartella). TI-Nspire Python Link rileva questi casi e applica fallback trasparenti: lettura/scrittura per file di grandi dimensioni, eliminazione e copia ricorsive costruite a partire da comandi più semplici.

La calcolatrice memorizza solo file `.tns`: gli altri file vengono rifiutati dalla calcolatrice stessa (caricando una cartella vengono saltati ed elencati al termine). Il suo file system non distingue maiuscole e minuscole: è comunque possibile rinominare un file cambiando solo maiuscole/minuscole. Le cartelle possono essere annidate al massimo su 10 livelli.

### Lingue
- L'interfaccia è disponibile in **inglese** (lingua predefinita) e **italiano**
- Cambia lingua dal selettore **Lingua** nel pannello sinistro della finestra principale

---

## Calcolatrici supportate

| Famiglia di modelli | USB Product ID |
|---|---|
| TI-Nspire (Clickpad, Touchpad, CX, CX CAS) | `0xE012` |
| TI-Nspire CX II / CX II CAS | `0xE022` |

Tutti i modelli utilizzano il vendor ID Texas Instruments `0x0451`.

---

## Requisiti

- **Python** 3.7 o versione successiva
- **libusb** (libreria di sistema per l'accesso USB)
- Pacchetti Python elencati in `requirements.txt`:
  - `pyusb` - comunicazione USB
  - `tkinterdnd2` - supporto drag-and-drop nell'interfaccia grafica
- **tkinter** - installare il pacchetto di sistema `python3-tk` se non è già disponibile

### Pacchetti di sistema

**Debian / Ubuntu / Mint**
```bash
sudo apt-get update
sudo apt-get install python3-venv python3-pip python3-tk libusb-1.0-0-dev
```

---

## Installazione

1. **Clona il repository:**
```bash
git clone https://github.com/depaolaluigi123/TI-Nspire-Python-Link.git
```

2. **Crea un ambiente virtuale (consigliato):**
```bash
python3 -m venv .venv
```

3. **Attiva l'ambiente virtuale:**
```bash
source .venv/bin/activate
```

4. **Installa le dipendenze Python:**
```bash
pip install -r requirements.txt
```

## Dipendenze offline (opzionale)

È possibile scaricare i pacchetti Python una volta sola e conservarli in `offline/libraries/` come librerie locali. In questo modo puoi ricreare l'ambiente virtuale quando serve e installare **sempre quelle versioni salvate**, senza contattare PyPI.

È utile perché `pip install -r requirements.txt` può installare **versioni più recenti** nel tempo. L'applicazione è testata con versioni specifiche delle librerie; un aggiornamento imprevisto può rompere la compatibilità. Tenere una copia offline delle versioni che funzionano garantisce di poter eseguire il programma anche in futuro, anche se i pacchetti upstream sono cambiati.

**Scarica le librerie** (serve internet, una volta):

```bash
pip download -r requirements.txt -d offline/libraries
```

Consulta [`offline/README-OFFLINE-it.md`](offline/README-OFFLINE-it.md) per le istruzioni complete di manutenzione.

**Avvio con installazione offline** (crea `.venv` se manca, installa da `offline/libraries/`, poi avvia l'app):

```bash
./launch-offline-libraries.sh
```

Le librerie in `offline/libraries/` non sono nel repository Git (viene tracciata solo la struttura della cartella). Dopo il clone, scaricale in locale o copiale da un backup.

## Permessi USB su Linux

Su Linux sono necessarie regole udev per accedere alla calcolatrice senza privilegi di root. Il nome del file **deve** iniziare con un numero minore di `70` (ad es. `69-ti-nspire-python-link.rules`) in modo che venga eseguito prima di `70-uaccess.rules` di systemd, che concede l'accesso USB all'utente connesso per i dispositivi contrassegnati come PDA.

1. **Crea il file delle regole udev:**
```bash
sudo nano /etc/udev/rules.d/69-ti-nspire-python-link.rules
```

2. **Aggiungi le seguenti righe:**
```
# TI-Nspire
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e012", ENV{ID_PDA}="1"
# TI-Nspire CX II
SUBSYSTEM=="usb", ATTR{idVendor}=="0451", ATTR{idProduct}=="e022", ENV{ID_PDA}="1"
```

3. **Ricarica le regole udev:**
```bash
sudo udevadm control --reload-rules
sudo udevadm trigger
```

4. **Scollega e ricollega la calcolatrice**

## Avvio dell'applicazione

Avvia l'applicazione con:
```bash
python main.py
```

---

## Struttura del progetto

```
ti-nspire-python-link/
├── main.py                       Punto di ingresso
├── launch-offline-libraries.sh   Setup venv offline e avvio
├── launch.sh                     Setup venv online e avvio
├── offline/
│   ├── README-OFFLINE.md         Guida in inglese
│   ├── README-OFFLINE-it.md      Come scaricare e mantenere le librerie locali
│   └── libraries/                Cache locale delle librerie (non in Git)
├── link/
│   ├── gui.py                    GUI Tkinter
│   ├── usb_device.py             Gestione dispositivo e API file di alto livello
│   ├── protocol.py               Implementazione del protocollo USB
│   ├── screenshot.py             Decodifica della schermata in PNG
│   ├── languages/                Stringhe dell'interfaccia (inglese, italiano)
│   └── debug_config.py           Configurazione del logging di debug (imposta DEBUG=1)
└── requirements.txt
```

---

## Sviluppo

Le suite di test in `test/` sono semplici script `unittest`. Quelle di dispositivo e GUI richiedono la calcolatrice collegata via USB e usano solo le cartelle `/_devtest`, `/_devtest2`, `/_guitest` e `/_guitest2`:
```bash
python test/test_protocol_offline.py   # non serve la calcolatrice
python test/test_device_ops.py
python test/test_gui_ops.py            # apre la GUI
```

---

## Debug

### Abilitare il logging

Per vedere cosa succede durante la comunicazione USB, avvia l'applicazione con:

```bash
DEBUG=1 python main.py
```

Verranno mostrati:
- Gli endpoint USB rilevati
- I pacchetti inviati e ricevuti
- Errori dettagliati

### Cosa controllare

1. **Endpoint USB**: verifica che gli endpoint rilevati siano corretti
2. **Pacchetti inviati**: controlla il formato dei dati trasmessi
3. **Risposte**: verifica se la calcolatrice risponde e in quale formato
4. **Errori**: annota gli errori specifici (timeout, dispositivo disconnesso, ecc.)

---

## Risoluzione problemi

| Problema | Soluzione suggerita |
|---|---|
| `No module named 'usb'` | Attiva l'ambiente virtuale ed esegui `pip install pyusb` |
| Permission denied | Verifica che esista `/etc/udev/rules.d/69-ti-nspire-python-link.rules` e che sia numerato al di sotto di `70`; ricarica udev e ricollega la calcolatrice |
| No devices found | Controlla il cavo USB e le regole udev; prova a scollegare e ricollegare la calcolatrice |
| Device detected but cannot open | Verifica i permessi udev; esci e accedi di nuovo dopo aver creato il file delle regole |
| Drag-and-drop not working | Reinstalla le dipendenze: `pip install -r requirements.txt` |


---

## Licenza

Copyright (C) 2026 Luigi De Paola

TI-Nspire Python Link è software libero: puoi redistribuirlo e/o modificarlo secondo i
termini della GNU General Public License v3.0 (GPL-3.0).

---

## Contributori

- [Old-iddi](https://github.com/Old-iddi): supporto alle CX II / CX II CAS e funzione di screenshot
