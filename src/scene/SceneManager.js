import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { FootballPitch } from './FootballPitch.js';
import { BobbleheadRig } from './BobbleheadRig.js';

/**
 * Gestisce l'intera scena 3D Three.js: luci stadio, camera, controlli touch/mouse,
 * campo da calcio, bobblehead interattivo e raycasting del tocco sulla testa.
 */
export class SceneManager {
  constructor(canvas, config) {
    this.canvas = canvas;
    this.config = config;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b132b);
    this.scene.fog = new THREE.FogExp2(0x0b132b, 0.055);

    // Camera (framing reattivo per schermi verticali/mobile)
    const initAspect = canvas.clientWidth / Math.max(canvas.clientHeight, 1);
    this.camera = new THREE.PerspectiveCamera(40, initAspect, 0.1, 100);

    // Renderer
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      preserveDrawingBuffer: true,
      powerPreference: 'high-performance'
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;

    // Controlli Orbit (ottimizzati per mobile)
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.07;
    this.controls.enablePan = false;
    this.controls.minDistance = 2.4;
    this.controls.maxDistance = 10.5;
    this.controls.minPolarAngle = Math.PI * 0.16;
    this.controls.maxPolarAngle = Math.PI * 0.48;

    this._applyResponsiveCamera(true);

    // Luci stadio
    this._setupLights();

    // Campo da calcio + basetta
    this.pitch = new FootballPitch(config.squadra);
    this.scene.add(this.pitch.group);

    // Bobblehead modulare
    this.rig = new BobbleheadRig(config.corpi);
    this.scene.add(this.rig.root);

    // Interazione tap/click per "colpetto" sulla testa
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this._pointerDownPos = { x: 0, y: 0 };
    this._lastAzimuth = 0;

    this._bindEvents();

    // Loop animazione
    this.clock = new THREE.Clock();
    this._rafId = null;
    this._animate();
  }

  _setupLights() {
    // Luce ambientale cielo/prato
    const hemiLight = new THREE.HemisphereLight(0xdbeafe, 0x1e3a2f, 0.9);
    this.scene.add(hemiLight);

    // Riflettore stadio principale (con ombre morbide)
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.75);
    keyLight.position.set(4.5, 8.5, 5.5);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(1024, 1024);
    keyLight.shadow.camera.near = 1;
    keyLight.shadow.camera.far = 22;
    keyLight.shadow.camera.left = -4;
    keyLight.shadow.camera.right = 4;
    keyLight.shadow.camera.top = 4;
    keyLight.shadow.camera.bottom = -4;
    keyLight.shadow.bias = -0.0005;
    this.scene.add(keyLight);

    // Controluce fredda da stadio per staccare la silhouette
    const rimLight = new THREE.DirectionalLight(0x60a5fa, 0.85);
    rimLight.position.set(-4.5, 5.0, -5.0);
    this.scene.add(rimLight);
  }

  _getDefaultCameraPose() {
    const width = this.canvas.clientWidth || window.innerWidth;
    const height = Math.max(this.canvas.clientHeight || window.innerHeight, 1);
    const aspect = width / height;

    // Su schermi verticali (smartphone) allontaniamo la camera e abbassiamo il target
    // così l'intera statuina + foto restano ben visibili sopra la barra inferiore.
    if (aspect < 0.85) {
      const zoomOut = Math.min(1.55, Math.max(1.12, 0.72 / Math.max(aspect, 0.42)));
      return {
        fov: 44,
        pos: [0, 2.35, 4.95 * zoomOut],
        target: [0, 1.05, 0],
        maxDistance: 10.5
      };
    }

    return {
      fov: 40,
      pos: [0, 2.25, 4.95],
      target: [0, 1.38, 0],
      maxDistance: 7.5
    };
  }

  _applyResponsiveCamera(resetPosition = false) {
    const width = this.canvas.clientWidth || window.innerWidth;
    const height = Math.max(this.canvas.clientHeight || window.innerHeight, 1);
    const pose = this._getDefaultCameraPose();

    this.camera.fov = pose.fov;
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.controls.maxDistance = pose.maxDistance;

    if (resetPosition) {
      this.camera.position.set(...pose.pos);
      this.controls.target.set(...pose.target);
      this.controls.update();
    }
  }

  _bindEvents() {
    this._lastIsPortrait = (this.canvas.clientWidth || window.innerWidth) < (this.canvas.clientHeight || window.innerHeight);

    this._onResize = () => {
      const width = this.canvas.clientWidth;
      const height = Math.max(this.canvas.clientHeight, 1);
      const isPortrait = width < height;
      const orientationChanged = isPortrait !== this._lastIsPortrait;
      this._lastIsPortrait = isPortrait;

      this._applyResponsiveCamera(orientationChanged);
      this.renderer.setSize(width, height, false);
    };
    window.addEventListener('resize', this._onResize);

    // Rileva tap pulito (senza drag) per dare il colpetto alla testa
    this.canvas.addEventListener('pointerdown', (e) => {
      this._pointerDownPos.x = e.clientX;
      this._pointerDownPos.y = e.clientY;
    });

    this.canvas.addEventListener('pointerup', (e) => {
      const dx = e.clientX - this._pointerDownPos.x;
      const dy = e.clientY - this._pointerDownPos.y;
      if (Math.hypot(dx, dy) > 10) return; // Era una rotazione della camera

      const rect = this.canvas.getBoundingClientRect();
      this.pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      this.raycaster.setFromCamera(this.pointer, this.camera);
      const hits = this.raycaster.intersectObject(this.rig.root, true);
      if (hits.length > 0) {
        // Calcola spinta naturale in base al lato colpito
        const hitPoint = hits[0].point;
        const dirZ = -Math.sign(hitPoint.x || (Math.random() - 0.5)) * 5.2;
        const dirX = (hitPoint.z >= 0 ? -1 : 1) * 4.5;
        this.rig.poke(dirX, dirZ);
      }
    });
  }

  async selectCharacter(personaggio, showPhoto = true) {
    this.pitch.updateNameplate(personaggio);
    this.pitch.updatePhotoBackdrop(personaggio.foto || null, showPhoto, personaggio.categoria || 'squadra');
    await this.rig.loadCharacter(personaggio);
  }

  setPhotoVisible(visible) {
    this.pitch.setPhotoBackdropVisible(visible);
  }

  /**
   * Renderizza un frame fresco e restituisce il canvas WebGL pronto per lo screenshot social.
   */
  captureCanvas() {
    this.renderer.render(this.scene, this.camera);
    return this.canvas;
  }

  nudgeHead() {
    this.rig.spring.nudgeRandom(6.2);
  }

  resetCamera() {
    this._applyResponsiveCamera(true);
    this.rig.spring.nudgeRandom(3.2);
  }

  _animate() {
    this._rafId = requestAnimationFrame(() => this._animate());
    const dt = this.clock.getDelta();

    this.controls.update();

    // Leggera inerzia sulla testa quando si ruota velocemente la visuale
    const azimuth = this.controls.getAzimuthalAngle();
    const deltaAz = azimuth - this._lastAzimuth;
    if (Math.abs(deltaAz) > 0.002 && Math.abs(deltaAz) < 0.5) {
      this.rig.spring.impulse(0, deltaAz * 6.5, deltaAz * 3.0, 0);
    }
    this._lastAzimuth = azimuth;

    this.rig.update(dt);
    this.renderer.render(this.scene, this.camera);
  }
}
