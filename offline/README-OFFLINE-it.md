# Guida alla manutenzione delle librerie offline

Questa guida spiega come **scaricare e tenere aggiornati** i pacchetti Python salvati in `offline/libraries/`.

Quei file sono usati da `launch-offline-libraries.sh` per installare le dipendenze senza PyPI. Quando il maintainer del progetto aggiorna `requirements.txt`, aggiorna anche la copia locale delle librerie come descritto di seguito.

## Struttura delle cartelle

```
offline/
├── README-OFFLINE.md
├── README-OFFLINE-it.md
└── libraries/          ← metti qui le librerie scaricate (file .whl)
    ├── copykitten-2.1.0-cp38-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl
    ├── pillow-13.0.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
    ├── pyusb-1.3.1-py3-none-any.whl
    └── tkinterdnd2-0.5.0-py3-none-any.whl
```

I file devono stare **direttamente** in `offline/libraries/`, non in sottocartelle aggiuntive.

## Prerequisiti

- Accesso a internet (solo sulla macchina dove esegui `pip download`)
- Python e `pip` installati
- Usa la **stessa versione di Python** dell'ambiente in cui eseguirai l'app (es. 3.11)

Esegui tutti i comandi seguenti dalla **root del progetto**.

## Download iniziale

Scarica ogni dipendenza elencata in `requirements.txt`, incluse quelle transitive:

```bash
pip download -r requirements.txt -d offline/libraries
```

Controlla il risultato:

```bash
ls -1 offline/libraries/
```

Dovresti vedere almeno un file per ogni dipendenza diretta in `requirements.txt`.

## Quando cambiano i requisiti

`requirements.txt` è gestito dal **maintainer del progetto** (ad esempio dopo aver scaricato una nuova versione da GitHub). Non devi modificare quel file tu.

Se le dipendenze sono cambiate, rimuovi le librerie vecchie e scarica quelle nuove:

```bash
rm -f offline/libraries/*
pip download -r requirements.txt -d offline/libraries
```

Poi ricrea l'ambiente virtuale e avvia l'applicazione:

```bash
rm -rf .venv
./launch-offline-libraries.sh
```

Se l'applicazione parte senza errori, le librerie offline corrispondono ai requisiti attuali del progetto.

## Risoluzione problemi nel download

| Problema | Causa probabile | Cosa fare |
|----------|-----------------|-----------|
| `offline/libraries/` vuota dopo il download | Directory di lavoro errata o comando fallito | Esegui i comandi dalla root del progetto; controlla gli errori di `pip` |
| Librerie in eccesso dopo un aggiornamento | Librerie vecchie non rimosse | Elimina `offline/libraries/*` ed esegui di nuovo `pip download` |
| L'app funziona online (`launch.sh`) ma non offline | `offline/libraries/` non allineata al repo | Scarica l'ultima versione del progetto, poi aggiorna le librerie (vedi sopra) |

## File correlati

| File | Ruolo |
|------|-------|
| `requirements.txt` | Elenco dipendenze definito dal maintainer del progetto |
| `offline/libraries/` | Cache locale installata dallo script di avvio |
| `launch-offline-libraries.sh` | Installa da `offline/libraries/` e avvia l'app |
| `launch.sh` | Installazione online da PyPI (non aggiorna `offline/libraries/`) |
