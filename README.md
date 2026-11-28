# Bobblehead 3D Web — Soluzione Interattiva per Squadre di Calcio

Web App 3D interattiva mobile-first (Vite + Three.js), pronta per **GitHub + Vercel**.
Utilizza un'architettura modulare **Corpo Condiviso + Testa Individuale** con fisica a molla reale.

## Struttura del progetto

```text
public/
  assets/
    logo.svg                 # Sostituisci con il logo della squadra (.png o .svg)
  data/
    squadra.json             # Dati squadra, corpi condivisi, rosa personaggi e tua CTA promo
  models/
    corpi/                   # Inserisci qui i corpi .glb condivisi
      giocatore.glb
      portiere.glb
      mister.glb
      staff.glb
      presidente.glb
    teste/                   # Inserisci qui le singole teste .glb
      rossi-10.glb
      mister-ferrari.glb
      ...
src/
  scene/
    SpringPhysics.js         # Fisica elastica smorzata della testa
    FootballPitch.js         # Campo da calcio 3D, porte, logo centrale e basetta dinamica
    BobbleheadRig.js         # Caricamento modulare (Corpo + Testa in cache) con fallback 3D
    SceneManager.js          # Motore Three.js, luci stadio, OrbitControls e tap-to-wobble
  main.js                    # UI, filtri categoria, condivisione e supporto QR (?p=id)
  style.css                  # Stile mobile-first
```

## Come aggiungere i tuoi modelli 3D (.glb)

1. Esporta da Blender in formato **glTF Binary (`.glb`)** con compressione **Draco** attiva.
2. **Corpi:** posiziona i piedi a `Y = 0` e salva in `public/models/corpi/` (`giocatore.glb`, `mister.glb`, `staff.glb`, `presidente.glb`).
3. **Teste:** imposta l'origine (pivot) della testa esattamente alla **base del collo / punto molla** e salva in `public/models/teste/`.
4. Regola `headAnchor` (altezza del collo per ciascun corpo) e i dati dei personaggi in `public/data/squadra.json`.

## Link diretti per QR Code / NFC

Ogni personaggio ha un link diretto basato sul suo `id` in `squadra.json`:
- `https://tuo-progetto.vercel.app/?p=rossi-10`
- `https://tuo-progetto.vercel.app/?p=mister-ferrari`
- `https://tuo-progetto.vercel.app/?p=presidente-neri`

## Avvio in locale & Deploy su Vercel

```bash
npm install
npm run dev
```

Per pubblicare online:
1. Carica la cartella su una repository **GitHub**.
2. Importa la repository su **Vercel** (rileva automaticamente **Vite** grazie a `vercel.json`).
