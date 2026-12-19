import * as THREE from 'three';

/**
 * Genera il campo da calcio 3D stilizzato, le porte, il logo al centro
 * e la basetta con targhetta dinamica del giocatore.
 */
export class FootballPitch {
  constructor(teamConfig) {
    this.group = new THREE.Group();
    this.teamConfig = teamConfig;
    this.nameplateMesh = null;
    this.nameplateTexture = null;
    this.photoBackdropGroup = null;
    this.rectBorderGroup = null;
    this.photoMesh = null;
    this.photoTexture = null;
    this._photoLoadToken = 0;
    this.textureLoader = new THREE.TextureLoader();

    this._buildPitch();
    this._buildGoals();
    this._buildPedestal();
    this._buildPhotoBackdrop();
    this._loadCenterLogo(teamConfig?.logo);
  }

  _buildPitch() {
    // Texture procedurale del campo da calcio con strisce d'erba e linee bianche
    const canvas = document.createElement('canvas');
    canvas.width = 1024;
    canvas.height = 1024;
    const ctx = canvas.getContext('2d');

    // Strisce d'erba alternate
    const stripeCount = 12;
    const stripeH = canvas.height / stripeCount;
    for (let i = 0; i < stripeCount; i++) {
      ctx.fillStyle = i % 2 === 0 ? '#1f7a3e' : '#258c48';
      ctx.fillRect(0, i * stripeH, canvas.width, stripeH + 1);
    }

    // Leggera grana erba
    ctx.fillStyle = 'rgba(255,255,255,0.025)';
    for (let i = 0; i < 4000; i++) {
      ctx.fillRect(Math.random() * 1024, Math.random() * 1024, 2, 2);
    }

    // Linee del campo bianche
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.88)';
    ctx.lineWidth = 8;

    // Bordo esterno
    ctx.strokeRect(48, 48, 928, 928);

    // Linea di centrocampo
    ctx.beginPath();
    ctx.moveTo(48, 512);
    ctx.lineTo(976, 512);
    ctx.stroke();

    // Cerchio di centrocampo
    ctx.beginPath();
    ctx.arc(512, 512, 130, 0, Math.PI * 2);
    ctx.stroke();

    // Dischetto centrale
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(512, 512, 10, 0, Math.PI * 2);
    ctx.fill();

    // Aree di rigore
    ctx.strokeRect(262, 48, 500, 175);
    ctx.strokeRect(372, 48, 280, 75);
    ctx.strokeRect(262, 801, 500, 175);
    ctx.strokeRect(372, 901, 280, 75);

    const pitchTex = new THREE.CanvasTexture(canvas);
    pitchTex.colorSpace = THREE.SRGBColorSpace;
    pitchTex.anisotropy = 8;

    const pitchGeo = new THREE.PlaneGeometry(18, 18);
    const pitchMat = new THREE.MeshStandardMaterial({
      map: pitchTex,
      roughness: 0.88,
      metalness: 0.02
    });

    const pitchMesh = new THREE.Mesh(pitchGeo, pitchMat);
    pitchMesh.rotation.x = -Math.PI / 2;
    pitchMesh.receiveShadow = true;
    this.group.add(pitchMesh);

    // Bordo esterno scuro dello stadio
    const surroundGeo = new THREE.RingGeometry(12.2, 26, 48);
    const surroundMat = new THREE.MeshStandardMaterial({
      color: 0x0f172a,
      roughness: 0.95
    });
    const surround = new THREE.Mesh(surroundGeo, surroundMat);
    surround.rotation.x = -Math.PI / 2;
    surround.position.y = -0.02;
    this.group.add(surround);
  }

  _loadCenterLogo(logoUrl) {
    if (!logoUrl) return;
    const loader = new THREE.TextureLoader();
    loader.load(
      logoUrl,
      (tex) => {
        tex.colorSpace = THREE.SRGBColorSpace;
        const logoGeo = new THREE.PlaneGeometry(3.2, 3.2);
        const logoMat = new THREE.MeshBasicMaterial({
          map: tex,
          transparent: true,
          opacity: 0.42,
          depthWrite: false
        });
        const logoMesh = new THREE.Mesh(logoGeo, logoMat);
        logoMesh.rotation.x = -Math.PI / 2;
        logoMesh.position.set(0, 0.012, -2.6);
        this.group.add(logoMesh);
      },
      undefined,
      () => {
        // Logo opzionale: ignora se non presente
      }
    );
  }

  _buildGoals() {
    const postMat = new THREE.MeshStandardMaterial({
      color: 0xf8fafc,
      roughness: 0.35,
      metalness: 0.25
    });
    const netMat = new THREE.MeshStandardMaterial({
      color: 0xe2e8f0,
      wireframe: true,
      transparent: true,
      opacity: 0.35
    });

    const createGoal = (zPos, rotY) => {
      const goal = new THREE.Group();
      const width = 4.2;
      const height = 1.65;
      const depth = 1.05;
      const radius = 0.06;

      // Pali verticali
      const postGeo = new THREE.CylinderGeometry(radius, radius, height, 12);
      const leftPost = new THREE.Mesh(postGeo, postMat);
      leftPost.position.set(-width / 2, height / 2, 0);
      leftPost.castShadow = true;

      const rightPost = new THREE.Mesh(postGeo, postMat);
      rightPost.position.set(width / 2, height / 2, 0);
      rightPost.castShadow = true;

      // Traversa
      const barGeo = new THREE.CylinderGeometry(radius, radius, width + radius * 2, 12);
      const crossbar = new THREE.Mesh(barGeo, postMat);
      crossbar.rotation.z = Math.PI / 2;
      crossbar.position.set(0, height, 0);
      crossbar.castShadow = true;

      // Rete stilizzata
      const netGeo = new THREE.BoxGeometry(width, height, depth, 10, 5, 3);
      const net = new THREE.Mesh(netGeo, netMat);
      net.position.set(0, height / 2, -depth / 2);

      goal.add(leftPost, rightPost, crossbar, net);
      goal.position.set(0, 0, zPos);
      goal.rotation.y = rotY;
      return goal;
    };

    this.group.add(createGoal(-8.1, 0));
    this.group.add(createGoal(8.1, Math.PI));
  }

  _buildPedestal() {
    const primaryColor = this.teamConfig?.colori?.primario || '#1d4ed8';
    const accentColor = this.teamConfig?.colori?.accento || '#facc15';

    // Basetta cilindrica del bobblehead
    const baseGeo = new THREE.CylinderGeometry(0.68, 0.78, 0.18, 48);
    const baseMat = new THREE.MeshStandardMaterial({
      color: 0x111827,
      roughness: 0.35,
      metalness: 0.4
    });
    const base = new THREE.Mesh(baseGeo, baseMat);
    base.position.y = 0.09;
    base.castShadow = true;
    base.receiveShadow = true;
    this.group.add(base);

    // Anello decorativo con colore sociale
    const ringGeo = new THREE.TorusGeometry(0.69, 0.025, 16, 48);
    const ringMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(accentColor),
      roughness: 0.3,
      metalness: 0.65
    });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = 0.17;
    this.group.add(ring);

    // Disco superiore effetto erba/colore squadra
    const topGeo = new THREE.CylinderGeometry(0.66, 0.66, 0.015, 48);
    const topMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(primaryColor),
      roughness: 0.6
    });
    const topDisk = new THREE.Mesh(topGeo, topMat);
    topDisk.position.y = 0.182;
    topDisk.receiveShadow = true;
    this.group.add(topDisk);

    // Targhetta frontale dinamica sulla basetta
    const plateGeo = new THREE.PlaneGeometry(0.76, 0.16);
    const plateMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.35,
      metalness: 0.15
    });
    this.nameplateMesh = new THREE.Mesh(plateGeo, plateMat);
    this.nameplateMesh.position.set(0, 0.1, 0.745);
    this.nameplateMesh.rotation.x = -0.22;
    this.group.add(this.nameplateMesh);
  }

  _buildPhotoBackdrop() {
    const accentColor = this.teamConfig?.colori?.accento || '#facc15';
    this.photoBackdropGroup = new THREE.Group();
    // Posizionato sul campo dietro-sinistra della statuina (così il volto reale è sempre 100% visibile accanto alla testa 3D)
    this.photoBackdropGroup.position.set(-1.35, 1.82, -2.35);
    this.photoBackdropGroup.rotation.y = 0.22;

    const width = 2.25;
    const height = 3.0;

    // Piano foto principale (FrontSide: visibile dal davanti, trasparente dal retro per non ostacolare la vista del numero!)
    const photoGeo = new THREE.PlaneGeometry(width, height);
    const photoMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      opacity: 0.94,
      side: THREE.FrontSide
    });
    this.photoMesh = new THREE.Mesh(photoGeo, photoMat);
    this.photoBackdropGroup.add(this.photoMesh);

    // Sottile cornice luminosa stile maxischermo da stadio (solo FrontSide)
    const borderThick = 0.05;
    const borderMat = new THREE.MeshBasicMaterial({
      color: new THREE.Color(accentColor),
      transparent: true,
      opacity: 0.78,
      side: THREE.FrontSide
    });
    const topBar = new THREE.Mesh(new THREE.PlaneGeometry(width + borderThick * 2, borderThick), borderMat);
    topBar.position.set(0, height / 2 + borderThick / 2, 0.005);
    const botBar = new THREE.Mesh(new THREE.PlaneGeometry(width + borderThick * 2, borderThick), borderMat);
    botBar.position.set(0, -height / 2 - borderThick / 2, 0.005);
    const leftBar = new THREE.Mesh(new THREE.PlaneGeometry(borderThick, height), borderMat);
    leftBar.position.set(-width / 2 - borderThick / 2, 0, 0.005);
    const rightBar = new THREE.Mesh(new THREE.PlaneGeometry(borderThick, height), borderMat);
    rightBar.position.set(width / 2 + borderThick / 2, 0, 0.005);

    this.rectBorderGroup = new THREE.Group();
    this.rectBorderGroup.add(topBar, botBar, leftBar, rightBar);
    this.photoBackdropGroup.add(this.rectBorderGroup);
    this.photoBackdropGroup.visible = false;
    this.group.add(this.photoBackdropGroup);
  }

  _traceShieldPath(ctx, w, h) {
    const padX = w * 0.075;
    const topY = h * 0.085;
    const archY = h * 0.042;
    const midY = h * 0.56;
    const botY = h * 0.945;
    const cx = w * 0.5;

    ctx.beginPath();
    ctx.moveTo(padX, topY);
    ctx.quadraticCurveTo(cx, archY, w - padX, topY);
    ctx.lineTo(w - padX, midY);
    ctx.bezierCurveTo(w - padX, h * 0.77, cx + w * 0.14, h * 0.88, cx, botY);
    ctx.bezierCurveTo(cx - w * 0.14, h * 0.88, padX, h * 0.77, padX, midY);
    ctx.closePath();
  }

  _traceOvalPath(ctx, w, h) {
    ctx.beginPath();
    ctx.ellipse(w * 0.5, h * 0.5, w * 0.425, h * 0.445, 0, 0, Math.PI * 2);
    ctx.closePath();
  }

  _buildShapedPhotoTexture(img, shape) {
    const w = 768;
    const h = 1024;
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    const accent = this.teamConfig?.colori?.accento || '#facc15';

    ctx.clearRect(0, 0, w, h);

    // 1. Ritaglia la foto nella forma richiesta (scudetto o ovale) con leggero zoom sul volto
    ctx.save();
    if (shape === 'shield') {
      this._traceShieldPath(ctx, w, h);
    } else {
      this._traceOvalPath(ctx, w, h);
    }
    ctx.clip();

    const zoom = 1.08;
    const scale = Math.max(w / img.naturalWidth, h / img.naturalHeight) * zoom;
    const drawW = img.naturalWidth * scale;
    const drawH = img.naturalHeight * scale;
    const drawX = (w - drawW) * 0.5;
    const drawY = (h - drawH) * 0.44;
    ctx.drawImage(img, drawX, drawY, drawW, drawH);
    ctx.restore();

    // 2. Cornice oro/accento luminosa lungo il profilo esatto
    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, '#fef08a');
    grad.addColorStop(0.35, accent);
    grad.addColorStop(0.7, '#ca8a04');
    grad.addColorStop(1, '#fde047');

    ctx.save();
    ctx.shadowColor = accent;
    ctx.shadowBlur = 22;
    ctx.strokeStyle = grad;
    ctx.lineWidth = 22;
    ctx.lineJoin = 'round';
    if (shape === 'shield') {
      this._traceShieldPath(ctx, w, h);
    } else {
      this._traceOvalPath(ctx, w, h);
    }
    ctx.stroke();

    // Filetto interno bianco per brillantezza
    ctx.shadowBlur = 0;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.72)';
    ctx.lineWidth = 4;
    ctx.stroke();
    ctx.restore();

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    return tex;
  }

  /**
   * Aggiorna la foto reale gigante proiettata dietro alla statuina 3D.
   * - categoria 'presidente': cornice a scudetto
   * - categoria 'sponsor': cornice ovale
   * - altre categorie: cornice rettangolare stile maxischermo
   */
  updatePhotoBackdrop(photoUrl, visible = true, categoria = 'squadra') {
    if (!this.photoBackdropGroup || !this.photoMesh) return;

    const token = ++this._photoLoadToken;

    if (!photoUrl) {
      this.photoBackdropGroup.visible = false;
      return;
    }

    const shape =
      categoria === 'presidente' ? 'shield' : categoria === 'sponsor' ? 'oval' : 'rect';

    this.photoBackdropGroup.visible = visible;
    if (this.rectBorderGroup) {
      this.rectBorderGroup.visible = shape === 'rect';
    }

    if (shape === 'rect') {
      this.textureLoader.load(
        photoUrl,
        (tex) => {
          if (token !== this._photoLoadToken) {
            tex.dispose();
            return;
          }
          tex.colorSpace = THREE.SRGBColorSpace;
          if (this.photoTexture) {
            this.photoTexture.dispose();
          }
          this.photoTexture = tex;
          this.photoMesh.material.map = tex;
          this.photoMesh.material.needsUpdate = true;
        },
        undefined,
        () => {
          if (token === this._photoLoadToken) {
            this.photoBackdropGroup.visible = false;
          }
        }
      );
      return;
    }

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      if (token !== this._photoLoadToken) return;
      const tex = this._buildShapedPhotoTexture(img, shape);
      if (this.photoTexture) {
        this.photoTexture.dispose();
      }
      this.photoTexture = tex;
      this.photoMesh.material.map = tex;
      this.photoMesh.material.needsUpdate = true;
    };
    img.onerror = () => {
      if (token === this._photoLoadToken) {
        this.photoBackdropGroup.visible = false;
      }
    };
    img.src = photoUrl;
  }

  setPhotoBackdropVisible(visible) {
    if (this.photoBackdropGroup) {
      this.photoBackdropGroup.visible = visible;
    }
  }

  /**
   * Aggiorna la targhetta sulla basetta con nome e numero del personaggio selezionato.
   */
  updateNameplate(personaggio) {
    if (!this.nameplateMesh) return;

    const canvas = document.createElement('canvas');
    canvas.width = 512;
    canvas.height = 112;
    const ctx = canvas.getContext('2d');

    const primary = this.teamConfig?.colori?.primario || '#1d4ed8';
    const accent = this.teamConfig?.colori?.accento || '#facc15';

    // Sfondo targhetta
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    // Bordo oro/accento
    ctx.strokeStyle = accent;
    ctx.lineWidth = 8;
    ctx.strokeRect(4, 4, canvas.width - 8, canvas.height - 8);

    // Badge numero/sigla a sinistra
    if (personaggio.numero) {
      ctx.fillStyle = primary;
      ctx.fillRect(14, 14, 92, 84);
      ctx.fillStyle = '#ffffff';
      ctx.font = '900 44px system-ui, -apple-system, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(personaggio.numero), 60, 58);
    }

    // Nome giocatore (centrato verticalmente se non c'è il ruolo)
    const hasRole = Boolean(personaggio.ruolo);
    ctx.fillStyle = '#ffffff';
    ctx.font = '800 36px system-ui, -apple-system, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    const displayName = (personaggio.nome || '').toUpperCase();
    ctx.fillText(displayName, 122, hasRole ? 46 : 58, 370);

    // Ruolo (solo se presente)
    if (hasRole) {
      ctx.fillStyle = accent;
      ctx.font = '600 22px system-ui, -apple-system, sans-serif';
      ctx.fillText(personaggio.ruolo.toUpperCase(), 122, 82, 370);
    }

    if (this.nameplateTexture) {
      this.nameplateTexture.dispose();
    }
    this.nameplateTexture = new THREE.CanvasTexture(canvas);
    this.nameplateTexture.colorSpace = THREE.SRGBColorSpace;
    this.nameplateMesh.material.map = this.nameplateTexture;
    this.nameplateMesh.material.needsUpdate = true;
  }
}
