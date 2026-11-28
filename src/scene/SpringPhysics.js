/**
 * Fisica elastica smorzata (spring-damper) per simulare
 * l'oscillazione realistica della testa di un Bobblehead su molla.
 */
export class SpringPhysics {
  constructor({ stiffness = 135, damping = 4.2, maxAngle = 0.55 } = {}) {
    this.stiffness = stiffness;
    this.damping = damping;
    this.maxAngle = maxAngle;

    // Angoli (rad): X = avanti/indietro, Z = sinistra/destra, Y = torsione leggera
    this.rotX = 0;
    this.rotZ = 0;
    this.rotY = 0;

    // Velocità angolari
    this.velX = 0;
    this.velZ = 0;
    this.velY = 0;

    // Rimbalzo verticale leggero della molla
    this.bounceY = 0;
    this.velBounceY = 0;
  }

  /**
   * Applica un "colpetto" alla testa (es. tap, cambio giocatore o scossa).
   */
  impulse(ix = 0, iz = 0, iy = 0, bounce = 0) {
    this.velX += ix;
    this.velZ += iz;
    this.velY += iy;
    this.velBounceY += bounce;
  }

  /**
   * Colpetto casuale naturale (es. bottone "Dai un colpetto" o ingresso).
   */
  nudgeRandom(strength = 4.5) {
    const angle = Math.random() * Math.PI * 2;
    this.impulse(
      Math.cos(angle) * strength,
      Math.sin(angle) * strength,
      (Math.random() - 0.5) * strength * 0.45,
      -0.35
    );
  }

  /**
   * Aggiorna la simulazione fisica (sub-stepping per stabilità su ogni refresh rate).
   */
  update(dt) {
    const clampedDt = Math.min(dt, 0.05);
    const steps = 2;
    const h = clampedDt / steps;

    for (let i = 0; i < steps; i++) {
      // Asse X (beccheggio)
      const accX = -this.stiffness * this.rotX - this.damping * this.velX;
      this.velX += accX * h;
      this.rotX += this.velX * h;

      // Asse Z (rollio)
      const accZ = -this.stiffness * this.rotZ - this.damping * this.velZ;
      this.velZ += accZ * h;
      this.rotZ += this.velZ * h;

      // Asse Y (leggera torsione)
      const accY = -(this.stiffness * 0.7) * this.rotY - (this.damping * 1.1) * this.velY;
      this.velY += accY * h;
      this.rotY += this.velY * h;

      // Rimbalzo verticale molla
      const accB = -(this.stiffness * 1.6) * this.bounceY - (this.damping * 1.8) * this.velBounceY;
      this.velBounceY += accB * h;
      this.bounceY += this.velBounceY * h;
    }

    // Limita gli angoli massimi per evitare compenetrazioni col corpo
    this.rotX = Math.max(-this.maxAngle, Math.min(this.maxAngle, this.rotX));
    this.rotZ = Math.max(-this.maxAngle, Math.min(this.maxAngle, this.rotZ));
    this.rotY = Math.max(-0.45, Math.min(0.45, this.rotY));
    this.bounceY = Math.max(-0.04, Math.min(0.05, this.bounceY));
  }
}
