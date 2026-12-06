# TI-Nspire Python Link

**TI-Nspire Python Link** è un'applicazione desktop gratuita per gestire i file delle calcolatrici grafiche **TI-Nspire** tramite USB. Offre un file manager grafico che consente di esplorare il file system della calcolatrice, trasferire file e cartelle da e verso il computer e consultare le informazioni del dispositivo - il tutto senza software proprietario.

Questo progetto è nato perché avevo bisogno di un file manager per TI-Nspire che funzionasse su **Linux**.

Un ulteriore vantaggio dello sviluppo dell'applicazione in **Python** è la possibilità di eseguirla praticamente su qualsiasi sistema operativo (Windows, macOS, Linux e altri) purché siano disponibili Python 3 e le dipendenze richieste.

---

## Modi per usare l'applicazione

Puoi usare TI-Nspire Python Link in quattro modi. Le app già pronte (1, 2 e 3) non richiedono Python né altro da installare: Python, le librerie e ffmpeg (per registrare) sono già dentro. Scaricale dalla [pagina delle Release](https://github.com/depaolaluigi123/TI-Nspire-Python-Link/releases).

### 1. Linux: AppImage o archivio

Vengono pubblicate tre build: quella **standard** (`TI-Nspire-Python-Link-linux-x86_64.tar.gz` / `.AppImage`) richiede glibc 2.30 o successiva; quella **old_distros** (`...-old_distros.tar.gz` / `.AppImage`) funziona sulle distribuzioni più vecchie con glibc 2.28 o successiva; quella **manylinux2014** (`...-manylinux2014.tar.gz` / `.AppImage`) arriva fino a glibc 2.17; le release più vecchie supportate sono CentOS/RHEL 7, Debian 8 e Ubuntu 13.04, e qualsiasi distribuzione con glibc 2.17 o successiva funziona. Usa la standard, a meno che il programma non si avvii: in quel caso prova la old_distros e infine la manylinux2014.

- **AppImage** (`TI-Nspire-Python-Link-linux-x86_64.AppImage`, oppure `...-old_distros.AppImage`, oppure `...-manylinux2014.AppImage`): un unico file. Rendilo eseguibile e avvialo:
  ```bash
  chmod +x TI-Nspire-Python-Link-linux-x86_64.AppImage
  ./TI-Nspire-Python-Link-linux-x86_64.AppImage
  ```
  Richiede FUSE, che le distribuzioni desktop di solito hanno (pacchetto `fuse3`, oppure `libfuse2` sui sistemi più vecchi). Senza FUSE avvialo con `APPIMAGE_EXTRACT_AND_RUN=1 ./TI-Nspire-Python-Link-linux-x86_64.AppImage`.
- **Archivio** (`TI-Nspire-Python-Link-linux-x86_64.tar.gz`): una cartella con la stessa applicazione. Estraila e avvia il programma al suo interno:
  ```bash
  tar xzf TI-Nspire-Python-Link-linux-x86_64.tar.gz
  ./TI-Nspire-Python-Link/TI-Nspire-Python-Link
  ```
  Tieni la cartella intera: il programma ha bisogno della cartella `_internal` accanto a sé. La cartella contiene anche il file della regola udev (vedi [Permessi USB su Linux](#permessi-usb-su-linux)).

Requisiti: un Linux desktop a 64 bit (x86_64), con glibc 2.30 o successiva per la build standard (per esempio Ubuntu 20.04 o Debian 11 e versioni più recenti), glibc 2.28 o successiva per la build old_distros (per esempio Debian 10 o RHEL/Rocky 8) oppure glibc 2.17 o successiva per la build manylinux2014 (le più vecchie: CentOS/RHEL 7, Debian 8, Ubuntu 13.04). L'unica cosa da configurare è la **regola udev** che permette all'utente di raggiungere la calcolatrice senza root: si fa una volta sola, come descritto in [Permessi USB su Linux](#permessi-usb-su-linux).

### 2. macOS: app

Scarica `TI-Nspire-Python-Link-macos.zip`, decomprimilo e sposta **TI-Nspire Python Link.app** in Applicazioni. Funziona sui Mac Intel (macOS 10.14 o successivo) e su Apple Silicon (macOS 11 o successivo) e include tutto, anche ffmpeg. Non serve configurare nessun permesso USB.

L'app non è firmata con un certificato Apple Developer (ha solo una firma locale e non è notarizzata), quindi la prima volta macOS la blocca. Per aprirla comunque, fai una di queste cose:
- clicca sull'app tenendo premuto Ctrl, scegli **Apri** e conferma;
- su macOS 15 o successivo: prova ad aprirla, poi vai in **Impostazioni di Sistema → Privacy e sicurezza** e scegli **Apri comunque**;
- oppure esegui nel Terminale `xattr -dr com.apple.quarantine "/Applications/TI-Nspire Python Link.app"`.

Se registri con il microfono, la prima volta macOS chiede il permesso.

### 3. Windows: app

Scarica `TI-Nspire-Python-Link-windows-x86_64.zip`, estrailo e avvia `TI-Nspire-Python-Link.exe` nella cartella `TI-Nspire-Python-Link`. Tieni la cartella intera: il programma ha bisogno della cartella `_internal` accanto a sé. Funziona su Windows 10 e 11 a 64 bit e include tutto, anche ffmpeg.

L'app non è firmata, quindi la prima volta Windows SmartScreen può mostrare un avviso: scegli **Ulteriori informazioni** e poi **Esegui comunque**.

L'unica cosa da configurare, una volta per computer, è il **driver WinUSB** per la calcolatrice, che serve a libusb:
1. collega la calcolatrice e accendila;
2. scarica [Zadig](https://zadig.akeo.ie) e avvialo;
3. scegli **Options → List All Devices** e seleziona la calcolatrice ("TI-Nspire" o simile);
4. scegli **WinUSB** come driver di destinazione e premi **Install Driver** (oppure **Replace Driver**).

Il software TI-Nspire di Texas Instruments usa un suo driver: dopo la modifica non vede più la calcolatrice. Per tornare indietro apri Gestione dispositivi, fai clic destro sulla calcolatrice, scegli **Disinstalla dispositivo**, spunta **Elimina il software del driver per questo dispositivo** e ricollega la calcolatrice.

L'app per Windows è la più recente delle tre: se qualcosa non funziona, apri una issue.

### 4. Qualsiasi sistema con Python (Windows, macOS, Linux)

Avvia il programma dal codice sorgente con Python, seguendo la guida qui sotto (**Requisiti**, **Installazione**, **Avvio dell'applicazione**). Il modo più semplice per ottenere il programma è `TI-Nspire-Python-Link-python.zip` nella pagina delle Release: contiene solo i sorgenti, gli script di avvio, la regola udev e un README semplificato.

---

## Funzionalità

### Gestione file
- **Esplorazione** del filesystem della calcolatrice con barra del percorso, navigazione indietro e aggiornamento
- **Caricamento** di singoli file o intere cartelle dal computer
- **Download** degli elementi o delle cartelle selezionate sul computer
- **Copia**, **spostamento**, **rinomina** ed **eliminazione** di file e directory (copia, spostamento e rinomina non sovrascrivono mai un elemento esistente; il caricamento chiede conferma prima di sostituire dei file). **Copia** e **Sposta** (anche nel menu del tasto destro) mettono gli elementi selezionati negli appunti; apri la cartella di destinazione e premi **Incolla** per copiarli o spostarli lì. Le scorciatoie da tastiera **Ctrl+C**, **Ctrl+X** (sposta) e **Ctrl+V** funzionano sull'elenco file che ha il focus (**Cmd** su macOS); **Canc** o **Backspace** elimina gli elementi selezionati (con la solita conferma); nella casella del percorso tutti questi tasti mantengono il loro significato normale di testo. Incollare una copia in una cartella che contiene già file con lo stesso nome chiede cosa fare: **Annulla**, **Mantieni entrambi** (i nuovi file ricevono un numero, le cartelle vengono unite) oppure **Sostituisci** (i file esistenti vengono sovrascritti in modo sicuro; un file e una cartella con lo stesso nome non vengono mai sovrascritti, la copia viene numerata). Gli elementi eliminati o rinominati dopo Copia/Sposta escono da soli dagli appunti. Una selezione copiata si può incollare più volte, in cartelle diverse; una spostata una volta sola. Incollare uno spostamento nella cartella da cui provengono gli elementi non fa nulla, ma li seleziona. Incollare una copia nella stessa cartella chiede prima conferma: i file vengono copiati come `nome (1).est` (poi `(2)` e così via) e le cartelle vengono unite a se stesse ricorsivamente. Una cartella non si può incollare in se stessa o nelle sue sottocartelle
- **Creazione di nuove cartelle** sulla calcolatrice
- **Operazioni con selezione multipla** per lavori in batch
- **Calcolo automatico della dimensione delle directory** nell'elenco file
- **Ordinamento**: clicca l'intestazione **Nome**, **Dimensione** o **Modificato** per ordinare per quella colonna; cliccala di nuovo per invertire l'ordine. Una freccia (▲ crescente, ▼ decrescente) indica la colonna ordinata. Le cartelle restano sempre sopra i file, in entrambe le direzioni; i nomi vengono confrontati senza distinguere maiuscole e minuscole, e le cartelle si riordinano man mano che ne viene calcolata la dimensione
- **Modalità doppia** (vista file system divisa): nel riquadro **Vista file system** sopra l'elenco file, spunta **Modalità doppia** per mostrare due pannelli file, ognuno con la propria cartella, barra del percorso e pulsanti, e scegli **Sinistra / Destra** oppure **Sopra / Sotto**. Trascina file o cartelle da un pannello all'altro (o su una cartella dell'altro pannello), oppure copia o sposta in un pannello e incolla nell'altro (gli appunti sono condivisi tra i due pannelli). Dopo ogni modifica entrambi i pannelli vengono aggiornati. Cartelle, ordinamento, orientamento e modalità doppia vengono ricordati (gli ultimi due anche tra una sessione e l'altra)
- Colonna con la **data di modifica** (vedi la nota più sotto)
- **Backup** dell'intera calcolatrice in un archivio `.zip` e **ripristino** da esso (pulsanti nel pannello della calcolatrice). Il ripristino chiede conferma, controlla prima lo spazio libero e sostituisce solo i file con lo stesso nome, lasciando intatto tutto il resto. Entrambi si possono interrompere con il pulsante Interrompi della finestra di avanzamento: un backup interrotto non lascia nessun file sul computer, un ripristino interrotto lascia sulla calcolatrice i file già copiati (il file in trasferimento viene sempre completato). Vengono salvati solo i file `.tns`, gli unici che la calcolatrice accetta indietro. I file di sistema come `NspireLogs.zip` vengono esclusi ed elencati alla fine

### Trascinamento (drag and drop)
Quando [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) è installato (incluso in `requirements.txt`):
- Trascina file o cartelle dal desktop alla finestra del programma per caricarli
- Trascina elementi all'interno della gui per spostarli in un'altra cartella
- Trascina elementi fuori dalla finestra dell'applicazione per scaricarli sul computer

### Supporto dispositivi
- Rilevamento automatico del dispositivo USB con monitoraggio hot-plug
- Compatibile con i modelli TI-Nspire classici (Clickpad, Touchpad, CX, CX CAS)
- Supporto alle **CX II / CX II CAS** tramite il livello di trasporto USB aggiuntivo NNSE (come in `cx2.cpp` di libnspire)
- Visualizzazione del nome della calcolatrice, versione del sistema operativo, utilizzo dello storage e della RAM e stato della batteria. La calcolatrice comunica solo uno stato (OK, scarica, alimentazione esterna), non una percentuale; alcuni modelli, come la CX, non comunicano nulla

Le calcolatrici senza orologio (CX, CX CAS) contano le date dall'accensione: per loro le date non hanno significato e vengono mostrate come "—".

### Screenshot, diretta e registrazione
- **Screenshot** dello schermo della calcolatrice, con anteprima, salvati in **JPG** (predefinito, qualità 80%) o **PNG**. Qualità e compressione si impostano in **⚙ Opzioni**
- **Copia negli appunti** dopo ogni cattura (facoltativa). Vedi la nota più sotto
- **Salvataggio rapido** (facoltativo): ogni cattura viene salvata senza domande in una cartella e con un nome scelti nelle opzioni. La cartella si può scrivere o scegliere con **Sfoglia…**, ed entrambi vengono ricordati per le sessioni successive. Se la cartella non esiste, il programma propone di crearla. Se il file esiste già, puoi sostituirlo, tenerli entrambi (`nome (2).jpg`) o annullare
- **Diretta** dello schermo della calcolatrice (circa 2–3 fotogrammi al secondo via USB sulla CX). Le operazioni sui file continuano a funzionare durante la diretta
- **Registrazione** della diretta in **MP4** o **MKV**, di default solo video. Si può registrare anche il microfono: sceglilo nelle opzioni e, se serve, abbassane il volume (da 0 dB fino a −40 dB)
- **Telecomando** (pulsante 🎮): una finestra mostra lo schermo ingrandito accanto alla tastiera del modello collegato (TI-Nspire CX / CX CAS, CX II / CX II CAS, Touchpad o Clickpad, scelta in automatico e modificabile). La tastiera ha gli stessi tasti, le stesse scritte e gli stessi colori della calcolatrice, disegnati con forme semplici (non è una sua immagine); le piccole scritte sopra i tasti (sui tasti, nella Clickpad) sono le funzioni con ctrl. I tasti che clicchi, o che scrivi con la tastiera del computer, vengono premuti sulla calcolatrice; ctrl + shift attiva le maiuscole (CAPS). Dalla tastiera funzionano lettere, numeri, operatori, frecce, Invio, Esc, Tab e Backspace; Ctrl+Invio dà il risultato approssimato. Il clic sinistro su un punto dell'immagine dello schermo sposta lì il puntatore del touchpad della calcolatrice e fa clic (tasto OK), ad esempio per selezionare un file nell'esplora documenti. Lo schermo si aggiorna 2–3 volte al secondo, quindi l'effetto di ogni tasto si vede dopo un attimo. Sotto lo schermo ci sono gli stessi pulsanti Cattura schermo, Salva, Registra e Opzioni della finestra principale

> **Nota sul telecomando.** La pressione dei tasti usa un servizio USB della calcolatrice che Texas Instruments non documenta. Il suo formato viene da [libticalcs](https://github.com/debrouxl/tilibs) (progetto TiLP). È stato provato su una TI-Nspire CX CAS con OS 4.5.3, l'unica tastiera che si è potuta provare: lì funzionano tutti i tasti, compresi trig ed e^x, i cui codici sono stati trovati provando i numeri di tasto liberi. Non esiste un codice per il tasto scratchpad, per l'aiuto (ctrl + trig) e per capture (ctrl + .): la tastiera lo segnala quando vengono cliccati. Lo spegnimento (ctrl + on) non viene mai inviato. Le tastiere CX II, Touchpad e Clickpad usano gli stessi codici ma non sono state provate su quelle calcolatrici.

> **Nota sugli appunti.** Le immagini vengono copiate con la libreria Python [copykitten](https://pypi.org/project/copykitten/), installata insieme alle altre dipendenze: così non serve nessun programma del sistema operativo, su Windows, macOS e Linux (X11). Su Linux il contenuto degli appunti normalmente appartiene al programma che l'ha copiato e sparisce quando quel programma viene chiuso. Per evitarlo, la copia lascia un piccolo processo in background che mantiene l'immagine disponibile anche dopo la chiusura di TI-Nspire Python Link. Il processo termina da solo appena si copia qualcos'altro. Solo se la libreria non si può usare (per esempio in una sessione Wayland senza supporto X11) vengono usati `wl-copy` o `xclip`, se installati.

Le opzioni vengono salvate in `~/.config/ti-nspire-python-link/settings.json` (`%APPDATA%\ti-nspire-python-link` su Windows).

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

> Questa sezione e le successive fino a **Avvio dell'applicazione** descrivono il modo 4 (esecuzione dal sorgente con Python). Le app già pronte per Linux, macOS e Windows non ne hanno bisogno.

- **Python** 3.7 o versione successiva
- **libusb** (libreria di sistema per l'accesso USB)
- Pacchetti Python elencati in `requirements.txt`:
  - `pyusb` - comunicazione USB
  - `tkinterdnd2` - supporto drag-and-drop nell'interfaccia grafica
  - `Pillow` - screenshot in JPG (il PNG funziona anche senza)
  - `copykitten` - copia degli screenshot negli appunti
- **tkinter** - installare il pacchetto di sistema `python3-tk` se non è già disponibile
- Facoltativi:
  - **ffmpeg** - serve solo per registrare la diretta
  - **wl-clipboard** o **xclip** - solo per gli appunti su Linux, quando copykitten non si può usare (es. Wayland senza supporto X11)

### Pacchetti di sistema

**Debian / Ubuntu / Mint**
```bash
sudo apt-get update
sudo apt-get install python3-venv python3-pip python3-tk libusb-1.0-0-dev
# facoltativo: registrazione
sudo apt-get install ffmpeg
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

Su Linux sono necessarie regole udev per accedere alla calcolatrice senza privilegi di root. Vale per ogni modo di usare l'applicazione (l'archivio per Linux contiene già il file delle regole, `69-ti-nspire-python-link.rules`: copialo in `/etc/udev/rules.d/` e segui i punti 3 e 4 qui sotto). Il nome del file **deve** iniziare con un numero minore di `70` (ad es. `69-ti-nspire-python-link.rules`) in modo che venga eseguito prima di `70-uaccess.rules` di systemd, che concede l'accesso USB all'utente connesso per i dispositivi contrassegnati come PDA.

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

## Creare le app standalone

Le app già pronte si creano con un solo script, che capisce da solo se è eseguito su macOS, Linux o Windows (ogni app si può creare solo sul proprio sistema). Lo script crea solo le app, non le avvia:

```bash
./script/build.sh
```

Tutto ciò che lo script scarica viene controllato con un hash SHA-256 scritto negli script, e i pacchetti Python vengono installati con `--require-hashes`: un file diverso da quello atteso viene rifiutato. I risultati finiscono in `dist/`; i file intermedi vanno in `build/` e vengono riutilizzati dalle build successive. Nessuna delle due cartelle è nel repository Git. L'accesso a internet serve solo alla prima build.

Su tutti i sistemi lo script crea sempre anche `dist/TI-Nspire-Python-Link-python.zip`: solo il programma (sorgenti, script di avvio, regola udev, un README semplificato e la guida alle librerie offline, in inglese e italiano), da usare con Python e un ambiente virtuale. Non è legato a un sistema operativo; le librerie offline non sono incluse, perché dipendono dal sistema operativo e dalla versione di Python.

### macOS

Va creata su un Mac, da un clone del repository (il numero di versione viene preso dai tag di Git, vedi [Build e release automatiche](#build-e-release-automatiche-github-actions)). Installa prima:
1. gli **Xcode Command Line Tools**: `xcode-select --install`
2. **Homebrew** ([brew.sh](https://brew.sh)) e poi `brew install tcl-tk@8`. Gli header di Tcl/Tk 8.6 servono per compilare il drag and drop per Apple Silicon; se sono installati altrove, imposta la variabile `TK86_INCLUDE` con la loro cartella.

Tutto il resto lo scarica lo script: l'installer di Python 3.11 da python.org, i sorgenti di FFmpeg, libusb e tkdnd e i pacchetti Python. Li compila per Intel e Apple Silicon e li unisce in un'unica app. Ottieni:
- `dist/TI-Nspire Python Link.app`: l'applicazione
- `dist/TI-Nspire Python Link.zip`: la stessa app compressa, il file da caricare sulla pagina delle Release

### Linux

La build gira in container **Docker**. Vengono prodotte tre varianti:
- `standard`: basata su Debian 11, per glibc 2.30 o successiva.
- `old_distros`: basata su Debian 10, per glibc 2.28 o successiva. Serve per le distribuzioni più vecchie su cui la standard non parte, come Debian 10 e RHEL/Rocky/AlmaLinux 8; non arriva fino a Debian 9, Ubuntu 18.04 o CentOS 7 (la loro glibc è precedente alla 2.28).
- `manylinux2014`: basata su CentOS 7, per glibc 2.17 o successiva. È la build di massima compatibilità: le release più vecchie supportate sono CentOS/RHEL 7, Debian 8 e Ubuntu 13.04, e qualsiasi distribuzione con glibc 2.17 o successiva funziona. È la build più costosa: il container non ha un Python condiviso, quindi la build compila CPython 3.11 dai sorgenti.

Docker è l'unica cosa da installare:
```bash
sudo apt-get install docker.io
sudo usermod -aG docker $USER      # poi esci e rientra nella sessione
```
La prima build scarica le immagini dei container (circa 1 GB ciascuna) e compila un FFmpeg ridotto con solo ciò che serve al registratore; le build successive lo riutilizzano (`build/linux-standard/ffmpeg/`, `build/linux-old_distros/ffmpeg/` e `build/linux-manylinux2014/ffmpeg/`). La build manylinux2014 compila una volta anche un CPython condiviso, conservato in `build/linux-manylinux2014/python/`. In `dist/` ottieni una cartella per variante, contenente solo l'archivio e l'AppImage (l'applicazione già estratta resta in `build/`):
- `linux-standard/TI-Nspire-Python-Link-linux-x86_64.tar.gz`
- `linux-standard/TI-Nspire-Python-Link-linux-x86_64.AppImage`
- `linux-old_distros/TI-Nspire-Python-Link-linux-x86_64-old_distros.tar.gz`
- `linux-old_distros/TI-Nspire-Python-Link-linux-x86_64-old_distros.AppImage`
- `linux-manylinux2014/TI-Nspire-Python-Link-linux-x86_64-manylinux2014.tar.gz`
- `linux-manylinux2014/TI-Nspire-Python-Link-linux-x86_64-manylinux2014.AppImage`

**In cosa consiste `old_distros`.** È la stessa applicazione, ma PyInstaller gira dentro Debian 10 invece che Debian 11. Poiché PyInstaller include nel bundle le librerie non di sistema trovate sul sistema di build, il pacchetto richiede glibc 2.28 invece di 2.30 e si porta dietro librerie più vecchie: PulseAudio 12.2, systemd 241, Tcl/Tk 8.6.9 e un FFmpeg compilato contro Debian 10. È proprio questo che gli permette di partire sulle distribuzioni più vecchie. Funziona anche su quelle moderne (la glibc è retrocompatibile), ma lì è preferibile la standard, che contiene librerie più recenti e meno vulnerabilità note. La base Debian 10 è a fine vita e non riceve aggiornamenti di sicurezza: considera quindi `old_distros` una build di compatibilità, non quella predefinita. Lo script dell'AppImage si adatta al `mksquashfs` più vecchio (zstd se disponibile, altrimenti gzip, che anche il runtime AppImage sa leggere; niente `-quiet` se non supportato). FUSE e la regola udev funzionano allo stesso modo.

**In cosa consiste `manylinux2014`.** Gira nell'immagine ufficiale PyPA `manylinux2014` (CentOS 7), quindi tutto ciò che include è compilato contro glibc 2.17: Tcl/Tk 8.6, OpenSSL 3.5, PulseAudio 10, systemd 219 e un FFmpeg compilato su CentOS 7. È questo che le permette di partire sulle release più vecchie con glibc 2.17 (CentOS/RHEL 7, Debian 8, Ubuntu 13.04) e su tutte quelle più recenti. Il prezzo è una build più pesante: l'immagine contiene un CPython statico, mentre PyInstaller richiede una `libpython` condivisa, perciò la build compila CPython 3.11.18 con `--enable-shared` dentro il container (in cache in `build/linux-manylinux2014/python/`). Essendo basata su una distribuzione a fine vita, porta con sé librerie più vecchie e più vulnerabilità note rispetto alle altre due build; usala solo quando standard e old_distros non partono.

La build è fatta per l'architettura del computer che la esegue; è stata provata solo x86_64. Il confezionamento lo fa PyInstaller; l'AppImage è il runtime ufficiale AppImage (un download con hash fissato) seguito da un'immagine SquashFS dell'applicazione.

### Windows

La build gira in una shell **MSYS2**, che fornisce il compilatore per libusb e FFmpeg; l'applicazione vera e propria viene confezionata da PyInstaller con il normale Python per Windows. Installa prima:
1. **Python 3.11** per Windows da [python.org](https://www.python.org/downloads/windows/) (con il launcher `py`);
2. **MSYS2** ([msys2.org](https://www.msys2.org)); poi, nella shell **MSYS2 UCRT64**:
   ```bash
   pacman -S --needed make diffutils tar xz bzip2 curl git mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-pkgconf
   ```

Poi, dalla cartella principale del progetto e nella stessa shell, esegui `./script/build.sh` (oppure solo la parte per Windows con `bash script/windows/build.sh`). Imposta la variabile `PYTHON` se Python 3.11 non si raggiunge come `py -3.11`, per esempio `PYTHON=/c/Python311/python.exe`. La prima build scarica e compila libusb e un piccolo FFmpeg con solo ciò che serve al registratore (microfono tramite DirectShow); le build successive li riutilizzano (`build/windows/libusb/` e `build/windows/ffmpeg/`). Entrambi sono collegati in modo da richiedere solo le librerie di Windows. Ottieni `dist/windows/TI-Nspire-Python-Link-windows-x86_64.zip`, che contiene la cartella `TI-Nspire-Python-Link` con l'applicazione (l'applicazione estratta resta in `build/windows/dist/`).

---

## Struttura del progetto

```
ti-nspire-python-link/
├── main.py                       Punto di ingresso
├── launch-offline-libraries.sh   Setup venv offline e avvio
├── launch.sh                     Setup venv online e avvio
├── assets/
│   ├── icon.png                  Icona dell'applicazione, per tutti i sistemi
│   └── make_icon.py              Script che disegna l'icona
├── script/
│   ├── build.sh                  Crea le app standalone (macOS, Linux o Windows)
│   ├── macos/                    Build per macOS (app universale)
│   ├── macos.spec                File PyInstaller alternativo per macOS, non usato da build.sh
│   ├── linux/                    Build per Linux (Docker, FFmpeg, AppImage, regola udev)
│   ├── linux.spec                File PyInstaller della build per Linux
│   ├── windows/                  Build per Windows (MSYS2: libusb, FFmpeg)
│   ├── windows.spec              File PyInstaller della build per Windows
│   └── python/                   Pacchetto Python (zip) per l'esecuzione dai sorgenti, con i suoi README
├── .github/workflows/build.yml   Crea tutte le app in GitHub Actions, le pubblica con i tag
├── offline/
│   ├── README-OFFLINE.md         Guida in inglese
│   ├── README-OFFLINE-it.md      Come scaricare e mantenere le librerie locali
│   └── libraries/                Cache locale delle librerie (non in Git)
├── link/
│   ├── gui.py                    GUI Tkinter
│   ├── usb_device.py             Gestione dispositivo e API file di alto livello
│   ├── protocol.py               Implementazione del protocollo USB
│   ├── screenshot.py             Decodifica della schermata, codifica PNG/JPG
│   ├── live_view.py              Cattura continua dello schermo
│   ├── recorder.py               Registrazione della diretta con ffmpeg
│   ├── keys.py                   Codici dei tasti e corrispondenza con la tastiera del computer
│   ├── keypads.py                Tastiere di ogni modello (disposizione, scritte, colori)
│   ├── remote.py                 Invio ordinato della pressione dei tasti
│   ├── clipboard.py              Copia delle immagini negli appunti
│   ├── settings.py               Opzioni salvate
│   ├── languages/                Stringhe dell'interfaccia (inglese, italiano)
│   └── debug_config.py           Configurazione del logging di debug (imposta DEBUG=1)
└── requirements.txt
```

---

## Sviluppo

Le suite di test in `test/` sono semplici script `unittest` (non serve nessun framework di test aggiuntivo).

### Prerequisiti
- L'ambiente virtuale con le dipendenze installate (vedi [Installazione](#installazione)); esegui i comandi seguenti dalla cartella principale del progetto con quell'ambiente attivo (oppure usa `.venv/bin/python` al posto di `python`)
- **Solo suite di dispositivo e GUI:** una calcolatrice collegata via USB, **accesa, sbloccata e nella schermata iniziale** (non dentro un documento o un menu), che nessun altro programma stia usando (chiudi l'applicazione, il software TI-Nspire e altri strumenti)
- **Linux:** la regola udev descritta in [Permessi USB su Linux](#permessi-usb-su-linux), così non servono i privilegi di root (`script/linux/69-ti-nspire-python-link.rules`)
- **Solo suite GUI:** una sessione grafica (uno schermo); apre la finestra vera. Anche le suite offline usano uno schermo per alcuni test sui widget, che vengono saltati se non c'è
- Facoltativo: `ffmpeg` (e `ffprobe`) per i test di registrazione, saltati se manca. I test che registrano il microfono vengono saltati se il computer non ha un microfono

### Le suite

| Suite | Calcolatrice | Cosa verifica |
|---|---|---|
| `test/test_protocol_offline.py` | no | livello dei pacchetti USB e lettura delle risposte della calcolatrice (i byte delle informazioni sul dispositivo vengono da una vera acquisizione, con l'ID della calcolatrice sostituito da uno finto) |
| `test/test_features_offline.py` | no | screenshot e formati immagine, impostazioni, nomi del salvataggio rapido, registrazione, archivi di backup, diretta, appunti, tasti e tastiere del telecomando, ordinamento dell'elenco file, appunti di copia/sposta e pulsante Incolla, nomi numerati delle copie, evidenziazione e a capo dei pulsanti, opzioni salvate della vista file |
| `test/test_device_ops.py` | sì | ogni operazione di `NspireDevice` / `DeviceManager` (file, cartelle, copia, spostamento, duplicazione sul posto, rinomina, backup e ripristino, screenshot, diretta, registrazione) |
| `test/test_gui_ops.py` | sì | la finestra vera usata come farebbe una persona (con finestre di dialogo sostituite da finte): esplora file, ordinamento, modalità doppia, appunti copia/sposta/incolla, trasferimenti, backup e ripristino, pannello screenshot, opzioni, telecomando, cambio lingua. Il ciclo principale di Tk gira nel thread principale e i test in un thread separato |

```bash
python test/test_protocol_offline.py
python test/test_features_offline.py
python test/test_device_ops.py
python test/test_gui_ops.py            # apre la GUI
```

Le suite offline e di dispositivo sono normali script `unittest`: una singola classe o un singolo test si lancia con la sintassi standard, per esempio `python test/test_device_ops.py TestListDir.test_list_root` (aggiungi `-v` per vedere il nome di ogni test).

La suite GUI accetta uno o più testi da cercare e lancia solo i test il cui nome (classe o metodo) ne contiene uno:
```bash
python test/test_gui_ops.py Sorting DualMode      # solo i test di ordinamento e modalità doppia
python test/test_gui_ops.py TestMoveSelected
```

### Senza calcolatrice: il simulatore

Le suite di dispositivo e GUI possono girare anche con una calcolatrice simulata, `test/simulator.py`, così funzionano senza calcolatrice (è così che le esegue GitHub Actions). Imposta `TI_NSPIRE_SIMULATOR` con il modello da simulare, `cx` (TI-Nspire CX CAS) o `cx2` (CX II CAS):
```bash
TI_NSPIRE_SIMULATOR=cx python test/test_device_ops.py
TI_NSPIRE_SIMULATOR=cx2 python test/test_gui_ops.py
```
Su un computer Linux senza sessione grafica, lancia la suite GUI preceduta da `xvfb-run -a -s "-screen 0 1920x1080x24"`.

Il simulatore prende il posto di libusb, sotto pyusb: il codice dell'applicazione gira senza modifiche, fino ai pacchetti USB. Simula il collegamento USB (pacchetti NavNet con le loro conferme sulla CX, frame NNSE sulla CX II), le informazioni sul dispositivo, gli screenshot, i tasti premuti e gli eventi del puntatore, e un file system che si comporta come quello di una calcolatrice vera (nomi che non distinguono maiuscole e minuscole, solo file `.tns`, al massimo 10 cartelle annidate, copia nativa limitata a 32 KiB, `NspireLogs.zip` che non risponde mai). Lo schermo è un semplice menu la cui riga selezionata segue i tasti freccia.

Il simulatore risponde come il codice si aspetta, quindi trova le regressioni ma non può dimostrare che una calcolatrice vera sia d'accordo: prima di una release esegui le suite anche con una calcolatrice vera. I tre test che fanno clic nell'esplora documenti della calcolatrice vengono saltati con il simulatore; un test che gira solo con il simulatore verifica che tasti ed eventi del puntatore arrivino alla calcolatrice come sono stati inviati. Il livello di collegamento della CX II segue libnspire e non è mai stato confrontato con una CX II vera.

### Cosa toccano i test
- Sulla calcolatrice, le suite di dispositivo e GUI creano e usano solo le cartelle `/_devtest`, `/_devtest2`, `/_guitest` e `/_guitest2`, e le eliminano alla fine (anche dopo un errore). A parte questo i test si limitano a leggere dalla calcolatrice (i test del backup completo leggono tutti i suoi file e scrivono l'archivio sul computer, in una cartella temporanea) e a premere tasti di navigazione (Home e frecce): per questo deve essere nella schermata iniziale. Nessun documento né file fuori da quelle cartelle viene modificato
- Sul computer i test scrivono solo in cartelle temporanee, che poi rimuovono. Le impostazioni sono isolate: le suite GUI e offline impostano `TI_NSPIRE_LINK_CONFIG_DIR` su una cartella temporanea, quindi le tue impostazioni vere non vengono mai lette né modificate, e la cartella del salvataggio rapido è temporanea, mai la tua cartella Immagini
- Il test di invio del sistema operativo alla calcolatrice viene sempre saltato: riscriverebbe il sistema operativo di una calcolatrice vera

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
| "Il formato JPG richiede la libreria Pillow" | `pip install -r requirements.txt`, oppure scegli PNG in ⚙ Opzioni |
| Registrazione non disponibile | Installa `ffmpeg` |
| Copia negli appunti non disponibile | `pip install -r requirements.txt`; su Wayland senza supporto X11 installa `wl-clipboard` |
| L'AppImage per Linux non si avvia ("Cannot mount AppImage") | Installa FUSE (`fuse3`, oppure `libfuse2` sui sistemi più vecchi), oppure avviala con `APPIMAGE_EXTRACT_AND_RUN=1 ./TI-Nspire-Python-Link-linux-x86_64.AppImage` |
| macOS dice che l'app non può essere aperta o è danneggiata | L'app non è firmata con un certificato sviluppatore: vedi i passaggi del primo avvio in [macOS: app](#2-macos-app) |
| Nessun dispositivo trovato su Windows | Installa il driver WinUSB per la calcolatrice con Zadig: vedi [Windows: app](#3-windows-app) |
| Windows ha protetto il PC (SmartScreen) | L'app non è firmata: scegli **Ulteriori informazioni**, poi **Esegui comunque** |


---

## Licenza

Copyright (C) 2026 Luigi De Paola

TI-Nspire Python Link è software libero: puoi redistribuirlo e/o modificarlo secondo i
termini della GNU General Public License v3.0 (GPL-3.0).

---

## Contributori

- [Old-iddi](https://github.com/Old-iddi): supporto alle CX II / CX II CAS e funzione di screenshot
- [lolgab](https://github.com/lolgab): app per Windows e build e release automatiche con GitHub Actions

Codice e dati da altri progetti liberi, usati secondo le loro licenze (compatibili con la GPL-3.0):

- [libticalcs](https://github.com/debrouxl/tilibs) (progetto TiLP, GPL v2 o successiva): i codici dei tasti del telecomando vengono da `keysnsp.h` (© 2016 Lionel Debroux) e il formato dei pacchetti di pressione dei tasti da `nsp_cmd.cc` (`nsp_cmd_s_key`, © 1999-2005 Romain Liévin).
- [libnspire](https://github.com/Vogtinator/libnspire) (GPL v3 o successiva): il trasporto NNSE di CX II / CX II CAS (`cx2.cpp`) e i codici di batteria, tipo di hardware e livello di esecuzione delle informazioni sulla calcolatrice.
