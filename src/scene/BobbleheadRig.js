import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js';
import { SpringPhysics } from './SpringPhysics.js';

/**
 * Gestisce il Bobblehead modulare:
 * - Corpo condiviso (es. "giocatore", "portiere", "mister", "staff", "presidente") tenuto in cache.
 * - Testa individuale caricata su richiesta e agganciata al pivot con fisica a molla.
 * - Fallback procedurale automatico se i file .glb non sono ancora stati inseriti.
 */
export class BobbleheadRig {
  constructor(corpiConfig) {
    this.corpiConfig = corpiConfig || {};
    this.root = new THREE.Group();
    // Posizionato sopra la basetta (altezza basetta = 0.19)
    this.root.position.y = 0.19;

    this.bodyContainer = new THREE.Group();
    this.headPivot = new THREE.Group();
    this.headContainer = new THREE.Group();

    this.headPivot.add(this.headContainer);
    this.root.add(this.bodyContainer);
    this.root.add(this.headPivot);

    // Numero dinamico curvo sul retro della maglia (sopra il logo GAMA)
    this.jerseyNumberMesh = null;
    this.jerseyNumberTexture = null;
    this._createJerseyNumberPatch();

    this.spring = new SpringPhysics({ stiffness: 140, damping: 4.0, maxAngle: 0.52 });
    this.baseHeadY = 1.38;

    this.currentBodyKey = null;
    this.currentHeadId = null;

    // Cache in memoria per evitare ricaricamenti dei corpi condivisi e delle teste già viste
    this.bodyCache = new Map();
    this.headCache = new Map();

    // Loader GLTF + compressione Draco
    this.loader = new GLTFLoader();
    const dracoLoader = new DRACOLoader();
    dracoLoader.setDecoderPath('https://www.gstatic.com/draco/versioned/decoders/1.5.7/');
    this.loader.setDRACOLoader(dracoLoader);

    this._addNeckSpringVisual();
  }

  _createJerseyNumberPatch() {
    // Patch cilindrica leggermente curva che aderisce alla schiena della maglia sopra il logo GAMA
    const radiusTop = 0.44;
    const radiusBottom = 0.475;
    const height = 0.23;
    const arc = 0.62;
    const geo = new THREE.CylinderGeometry(
      radiusTop,
      radiusBottom,
      height,
      20,
      1,
      true,
      Math.PI - arc / 2,
      arc
    );
    const mat = new THREE.MeshStandardMaterial({
      transparent: true,
      roughness: 0.45,
      metalness: 0.05,
      depthWrite: false,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -2
    });

    this.jerseyNumberMesh = new THREE.Mesh(geo, mat);
    // Il centro del cilindro è avanzato lungo +Z così l'arco posteriore (a -R) cade a Z ≈ -0.236 (pelo maglia)
    this.jerseyNumberMesh.position.set(0, 1.135, 0.222);
    this.jerseyNumberMesh.visible = false;
    this.root.add(this.jerseyNumberMesh);
  }

  _updateJerseyNumber(personaggio, bodyKey) {
    if (!this.jerseyNumberMesh) return;

    const numStr = (personaggio.numero || '').trim();
    const isPlayerBody = bodyKey === 'giocatore' || bodyKey === 'portiere';
    const isNumeric = /^\d+$/.test(numStr);

    if (!isPlayerBody || !isNumeric) {
      this.jerseyNumberMesh.visible = false;
      return;
    }

    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 384;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Font sportivo bold per numero maglia sul retro
    const fontSize = numStr.length > 1 ? 260 : 280;
    ctx.font = `900 ${fontSize}px Impact, "Arial Black", system-ui, sans-serif`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';

    // Sottile bordo scuro per leggibilità nitida anche sotto luci forti
    ctx.strokeStyle = 'rgba(20, 10, 45, 0.55)';
    ctx.lineWidth = 18;
    ctx.strokeText(numStr, canvas.width / 2, canvas.height / 2 + 12);

    // Numero bianco nitido (coordinato a FALCO CHIANURA e GAMA)
    ctx.fillStyle = '#ffffff';
    ctx.fillText(numStr, canvas.width / 2, canvas.height / 2 + 12);

    if (this.jerseyNumberTexture) {
      this.jerseyNumberTexture.dispose();
    }
    this.jerseyNumberTexture = new THREE.CanvasTexture(canvas);
    this.jerseyNumberTexture.colorSpace = THREE.SRGBColorSpace;
    this.jerseyNumberTexture.anisotropy = 8;

    this.jerseyNumberMesh.material.map = this.jerseyNumberTexture;
    this.jerseyNumberMesh.material.needsUpdate = true;
    this.jerseyNumberMesh.visible = true;
  }

  _addNeckSpringVisual() {
    // Piccola molla metallica visibile alla base del collo
    const springGroup = new THREE.Group();
    const mat = new THREE.MeshStandardMaterial({
      color: 0xcbd5e1,
      metalness: 0.85,
      roughness: 0.25
    });
    for (let i = 0; i < 4; i++) {
      const coil = new THREE.Mesh(new THREE.TorusGeometry(0.065, 0.012, 8, 24), mat);
      coil.rotation.x = Math.PI / 2;
      coil.position.y = -0.04 + i * 0.025;
      springGroup.add(coil);
    }
    this.headPivot.add(springGroup);
  }

  /**
   * Carica e mostra il personaggio richiesto.
   * Se il corpo è già quello attivo (es. altro calciatore), sostituisce SOLO la testa!
   */
  async loadCharacter(personaggio) {
    const bodyKey = personaggio.corpo || 'giocatore';
    const bodyDef = this.corpiConfig[bodyKey] || this.corpiConfig.giocatore || {};

    // 1. Carica o riusa il corpo condiviso
    if (this.currentBodyKey !== bodyKey) {
      const bodyObj = await this._getOrLoadBody(bodyKey, bodyDef);
      this._clearGroup(this.bodyContainer);
      this.bodyContainer.add(bodyObj);
      this.currentBodyKey = bodyKey;
    }

    // Applica eventuali varianti colore dinamiche sul corpo (es. divisa nera portiere, colore braccia)
    this._applyBodyMaterialOverrides(this.bodyContainer, bodyKey, bodyDef, personaggio);

    // Aggiorna punto di aggancio molla specifico per questo corpo
    const anchor = bodyDef.headAnchor || [0, 1.38, 0];
    this.baseHeadY = anchor[1];
    this.headPivot.position.set(anchor[0], anchor[1], anchor[2]);

    // 2. Carica o riusa la testa specifica del personaggio
    if (this.currentHeadId !== personaggio.id) {
      const headObj = await this._getOrLoadHead(personaggio);
      this._clearGroup(this.headContainer);
      const offset = personaggio.headOffset || [0, 0, 0];
      headObj.position.set(offset[0], offset[1], offset[2]);
      const headScale = personaggio.headScale ?? 1.0;
      headObj.scale.setScalar(headScale);
      this.headContainer.add(headObj);
      this.currentHeadId = personaggio.id;
    }

    // 3. Aggiorna il numero dinamico sul retro della maglia
    this._updateJerseyNumber(personaggio, bodyKey);

    // Piccolo rimbalzo d'ingresso divertente
    this.spring.nudgeRandom(4.8);
  }

  _applyBodyMaterialOverrides(bodyContainer, bodyKey, bodyDef, personaggio) {
    // Gli override dinamici di divisa/braccia si applicano solo al corpo calciatore/portiere
    const isPlayerBody = bodyKey === 'giocatore' || bodyKey === 'portiere';
    const kitColor = personaggio.kitColor || bodyDef.kitColor || (isPlayerBody ? '#8000ff' : null);
    const armColor = personaggio.armColor || bodyDef.armColor || (isPlayerBody ? '#d6a27b' : null);
    if (!kitColor && !armColor) return;

    bodyContainer.traverse((child) => {
      if (!child.isMesh || !child.material) return;
      const mats = Array.isArray(child.material) ? child.material : [child.material];
      for (const mat of mats) {
        const name = (mat.name || '').toLowerCase();
        // Estrusore 1 = colore principale divisa (viola per giocatori, nero per portieri)
        if (kitColor && name.startsWith('extruder_1')) {
          mat.color.set(kitColor);
          mat.needsUpdate = true;
        }
        // Estrusore 2 = colore pelle braccia/mani/collo
        if (armColor && name.startsWith('extruder_2')) {
          mat.color.set(armColor);
          mat.needsUpdate = true;
        }
      }
    });
  }

  async _getOrLoadBody(bodyKey, bodyDef) {
    if (this.bodyCache.has(bodyKey)) {
      return this.bodyCache.get(bodyKey);
    }

    let model = null;
    if (bodyDef.modello) {
      model = await this._tryLoadGLB(bodyDef.modello);
    }

    if (model) {
      const scale = bodyDef.scale ?? 1.0;
      model.scale.setScalar(scale);
      this._enableShadows(model);
    } else {
      model = this._createProceduralBody(bodyDef.fallbackStyle || {});
    }

    this.bodyCache.set(bodyKey, model);
    return model;
  }

  async _getOrLoadHead(personaggio) {
    if (this.headCache.has(personaggio.id)) {
      return this.headCache.get(personaggio.id);
    }

    let model = null;
    if (personaggio.testa) {
      model = await this._tryLoadGLB(personaggio.testa);
    }

    if (model) {
      this._enableShadows(model);
    } else {
      model = this._createProceduralHead(personaggio.fallbackHead || {});
    }

    this.headCache.set(personaggio.id, model);
    return model;
  }

  _tryLoadGLB(url) {
    return new Promise((resolve) => {
      this.loader.load(
        url,
        (gltf) => resolve(gltf.scene),
        undefined,
        () => resolve(null) // Fallback silenzioso se il file .glb non è ancora presente
      );
    });
  }

  _enableShadows(object3D) {
    object3D.traverse((child) => {
      if (child.isMesh) {
        child.castShadow = true;
        child.receiveShadow = true;
      }
    });
  }

  _clearGroup(group) {
    while (group.children.length > 0) {
      group.remove(group.children[0]);
    }
  }

  /**
   * Corpo 3D procedurale segnaposto (calciatore, tuta mister/staff, abito presidente).
   * Viene sostituito automaticamente appena inserisci i tuoi file .glb in public/models/corpi/.
   */
  _createProceduralBody(style) {
    const group = new THREE.Group();
    const tipo = style.tipo || 'calcio';
    const magliaCol = new THREE.Color(style.maglia || '#1d4ed8');
    const pantsCol = new THREE.Color(style.pantaloncini || '#ffffff');
    const socksCol = new THREE.Color(style.calzettoni || '#1d4ed8');
    const detailCol = new THREE.Color(style.dettaglio || '#facc15');

    const shirtMat = new THREE.MeshStandardMaterial({ color: magliaCol, roughness: 0.6 });
    const pantsMat = new THREE.MeshStandardMaterial({ color: pantsCol, roughness: 0.65 });
    const socksMat = new THREE.MeshStandardMaterial({ color: socksCol, roughness: 0.7 });
    const detailMat = new THREE.MeshStandardMaterial({ color: detailCol, roughness: 0.45 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xf1c29b, roughness: 0.55 });
    const shoeMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.35 });

    // Scarpe
    const shoeGeo = new THREE.BoxGeometry(0.16, 0.1, 0.28);
    const leftShoe = new THREE.Mesh(shoeGeo, shoeMat);
    leftShoe.position.set(-0.14, 0.05, 0.04);
    const rightShoe = new THREE.Mesh(shoeGeo, shoeMat);
    rightShoe.position.set(0.14, 0.05, 0.04);
    group.add(leftShoe, rightShoe);

    // Gambe
    const legGeo = new THREE.CylinderGeometry(0.068, 0.058, 0.46, 16);
    const leftLeg = new THREE.Mesh(legGeo, tipo === 'calcio' ? socksMat : pantsMat);
    leftLeg.position.set(-0.14, 0.31, 0);
    const rightLeg = new THREE.Mesh(legGeo, tipo === 'calcio' ? socksMat : pantsMat);
    rightLeg.position.set(0.14, 0.31, 0);
    group.add(leftLeg, rightLeg);

    // Pantaloncini / Bacino
    const hipGeo = new THREE.CylinderGeometry(0.22, 0.24, 0.26, 20);
    const hips = new THREE.Mesh(hipGeo, pantsMat);
    hips.position.set(0, 0.62, 0);
    group.add(hips);

    // Torso
    const torsoGeo = new THREE.CylinderGeometry(0.25, 0.21, 0.56, 22);
    const torso = new THREE.Mesh(torsoGeo, shirtMat);
    torso.position.set(0, 1.0, 0);
    group.add(torso);

    // Dettaglio sul petto (fascia, zip o cravatta presidente)
    if (tipo === 'abito') {
      // Camicia bianca + cravatta
      const shirtFront = new THREE.Mesh(
        new THREE.BoxGeometry(0.12, 0.38, 0.04),
        new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.5 })
      );
      shirtFront.position.set(0, 1.05, 0.21);
      const tie = new THREE.Mesh(new THREE.BoxGeometry(0.045, 0.32, 0.05), detailMat);
      tie.position.set(0, 1.03, 0.225);
      group.add(shirtFront, tie);
    } else {
      // Banda / dettaglio sportivo
      const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.08, 0.44), detailMat);
      stripe.position.set(0, 1.05, 0.01);
      group.add(stripe);
    }

    // Braccia
    const armGeo = new THREE.CylinderGeometry(0.062, 0.052, 0.44, 14);
    const leftArm = new THREE.Mesh(armGeo, tipo === 'calcio' ? skinMat : shirtMat);
    leftArm.position.set(-0.31, 0.96, 0);
    leftArm.rotation.z = 0.22;
    const rightArm = new THREE.Mesh(armGeo, tipo === 'calcio' ? skinMat : shirtMat);
    rightArm.position.set(0.31, 0.96, 0);
    rightArm.rotation.z = -0.22;
    group.add(leftArm, rightArm);

    // Spalle / Maniche
    const sleeveGeo = new THREE.SphereGeometry(0.09, 14, 14);
    const leftSleeve = new THREE.Mesh(sleeveGeo, shirtMat);
    leftSleeve.position.set(-0.27, 1.18, 0);
    const rightSleeve = new THREE.Mesh(sleeveGeo, shirtMat);
    rightSleeve.position.set(0.27, 1.18, 0);
    group.add(leftSleeve, rightSleeve);

    // Pallone ai piedi solo per il calciatore
    if (tipo === 'calcio') {
      const ball = new THREE.Mesh(
        new THREE.IcosahedronGeometry(0.13, 1),
        new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.4 })
      );
      ball.position.set(0.34, 0.13, 0.22);
      group.add(ball);
    }

    this._enableShadows(group);
    return group;
  }

  /**
   * Testa Bobblehead 3D stilizzata segnaposto (proporzioni chibi).
   * Viene sostituita automaticamente appena inserisci i file .glb in public/models/teste/.
   */
  _createProceduralHead(style) {
    const group = new THREE.Group();
    const skinMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(style.skin || '#f1c29b'),
      roughness: 0.55
    });
    const hairMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(style.hair || '#2c1e16'),
      roughness: 0.75
    });
    const eyeMat = new THREE.MeshStandardMaterial({ color: 0x111827, roughness: 0.2 });

    // Cranio grande stile bobblehead (pivot alla base del collo)
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.36, 28, 24), skinMat);
    head.scale.set(0.96, 1.05, 0.98);
    head.position.y = 0.36;
    group.add(head);

    // Orecchie
    const earGeo = new THREE.SphereGeometry(0.075, 14, 14);
    const leftEar = new THREE.Mesh(earGeo, skinMat);
    leftEar.position.set(-0.34, 0.35, 0);
    const rightEar = new THREE.Mesh(earGeo, skinMat);
    rightEar.position.set(0.34, 0.35, 0);
    group.add(leftEar, rightEar);

    // Capelli
    const hair = new THREE.Mesh(
      new THREE.SphereGeometry(0.375, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.52),
      hairMat
    );
    hair.position.set(0, 0.39, -0.01);
    hair.rotation.x = -0.15;
    group.add(hair);

    // Occhi
    const eyeGeo = new THREE.SphereGeometry(0.036, 12, 12);
    const leftEye = new THREE.Mesh(eyeGeo, eyeMat);
    leftEye.position.set(-0.12, 0.38, 0.32);
    const rightEye = new THREE.Mesh(eyeGeo, eyeMat);
    rightEye.position.set(0.12, 0.38, 0.32);
    group.add(leftEye, rightEye);

    // Naso
    const nose = new THREE.Mesh(new THREE.SphereGeometry(0.042, 12, 12), skinMat);
    nose.position.set(0, 0.32, 0.35);
    group.add(nose);

    // Barba opzionale
    if (style.beard) {
      const beard = new THREE.Mesh(
        new THREE.SphereGeometry(0.355, 20, 14, 0, Math.PI * 2, Math.PI * 0.58, Math.PI * 0.35),
        hairMat
      );
      beard.position.set(0, 0.35, 0.03);
      group.add(beard);
    }

    this._enableShadows(group);
    return group;
  }

  /**
   * Applica un colpo direzionale sulla testa (es. da click/tap).
   */
  poke(dirX = 0, dirZ = 0) {
    this.spring.impulse(dirX, dirZ, (Math.random() - 0.5) * 1.8, -0.25);
  }

  /**
   * Aggiorna la trasformazione della testa a ogni frame.
   */
  update(dt) {
    this.spring.update(dt);
    this.headPivot.rotation.set(this.spring.rotX, this.spring.rotY, this.spring.rotZ);
    this.headPivot.position.y = this.baseHeadY + this.spring.bounceY;
  }
}
