/**
 * Genera una card immagine 1080x1350 pronta per Instagram, WhatsApp e social
 * con cornice personalizzata, logo ASD Atletico Tuglie a sinistra,
 * logo Carminello Lab a destra e la scena 3D live al centro.
 */

function loadImage(src) {
  return new Promise((resolve) => {
    if (!src) return resolve(null);
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

export async function generateSocialShareCard({ captureCanvas, config, personaggio }) {
  const W = 1080;
  const H = 1350;
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d');

  const primary = config?.squadra?.colori?.primario || '#6b1fa6';
  const accent = config?.squadra?.colori?.accento || '#facc15';

  // 1. Sfondo stadio scuro con sfumatura viola-neon
  const bgGrad = ctx.createLinearGradient(0, 0, W, H);
  bgGrad.addColorStop(0, '#090d1f');
  bgGrad.addColorStop(0.5, '#130c29');
  bgGrad.addColorStop(1, '#1a0a1e');
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, W, H);

  // 2. Cornice esterna sfumata (viola Atletico Tuglie -> magenta/rosso Carminello Lab)
  const frameGrad = ctx.createLinearGradient(0, 0, W, H);
  frameGrad.addColorStop(0, '#7c3aed');
  frameGrad.addColorStop(0.5, accent);
  frameGrad.addColorStop(1, '#e11d48');

  drawRoundedRect(ctx, 26, 26, W - 52, H - 52, 42);
  ctx.lineWidth = 10;
  ctx.strokeStyle = frameGrad;
  ctx.stroke();

  // Cornice interna sottile
  drawRoundedRect(ctx, 42, 42, W - 84, H - 84, 32);
  ctx.lineWidth = 2;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.14)';
  ctx.stroke();

  // 3. Carica entrambi i loghi in parallelo
  const [teamLogo, brandLogo] = await Promise.all([
    loadImage(config?.squadra?.logo),
    loadImage(config?.brand?.logo)
  ]);

  // 4. Fascia superiore: Logo Squadra (sinistra) + Logo Carminello Lab (destra)
  const headerY = 66;
  const logoSize = 128;

  // Sinistra: Logo ASD Atletico Tuglie
  if (teamLogo) {
    ctx.save();
    ctx.shadowColor = 'rgba(124, 58, 237, 0.55)';
    ctx.shadowBlur = 18;
    ctx.drawImage(teamLogo, 68, headerY, logoSize, logoSize);
    ctx.restore();
  }
  ctx.fillStyle = '#ffffff';
  ctx.font = '900 30px system-ui, -apple-system, sans-serif';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  ctx.fillText((config?.squadra?.nome || 'ASD ATLETICO TUGLIE').toUpperCase(), 212, headerY + 48, 340);

  ctx.fillStyle = accent;
  ctx.font = '700 22px system-ui, -apple-system, sans-serif';
  ctx.fillText(config?.squadra?.stagione || 'Stagione 2026/27', 212, headerY + 86, 340);

  // Destra: Logo Carminello Lab
  if (brandLogo) {
    ctx.save();
    ctx.shadowColor = 'rgba(225, 29, 72, 0.55)';
    ctx.shadowBlur = 22;
    ctx.drawImage(brandLogo, W - 68 - logoSize, headerY, logoSize, logoSize);
    ctx.restore();
  }
  ctx.fillStyle = '#ffffff';
  ctx.font = '900 28px system-ui, -apple-system, sans-serif';
  ctx.textAlign = 'right';
  ctx.fillText((config?.brand?.nome || 'CARMINELLO LAB').toUpperCase(), W - 212, headerY + 48, 320);

  ctx.fillStyle = '#f472b6';
  ctx.font = '700 20px system-ui, -apple-system, sans-serif';
  ctx.fillText((config?.brand?.tagline || 'DREAM IT, CREATE IT!').toUpperCase(), W - 212, headerY + 86, 320);

  // 5. Area centrale: Scena 3D live del Bobblehead (cover-crop pulito dentro cornice arrotondata)
  const boxX = 68;
  const boxY = 222;
  const boxW = W - 136;
  const boxH = 880;

  ctx.save();
  drawRoundedRect(ctx, boxX, boxY, boxW, boxH, 30);
  ctx.clip();

  // Cattura il frame WebGL esattamente in questo istante (dopo gli await dei loghi)
  const webglCanvas = captureCanvas();
  const srcW = webglCanvas.width;
  const srcH = webglCanvas.height;
  const srcRatio = srcW / Math.max(srcH, 1);
  const dstRatio = boxW / boxH;

  let drawW, drawH, drawX, drawY;
  if (srcRatio > dstRatio) {
    drawH = boxH;
    drawW = boxH * srcRatio;
    drawX = boxX - (drawW - boxW) / 2;
    drawY = boxY;
  } else {
    drawW = boxW;
    drawH = boxW / srcRatio;
    drawX = boxX;
    drawY = boxY - (drawH - boxH) * 0.35;
  }

  ctx.drawImage(webglCanvas, drawX, drawY, drawW, drawH);
  ctx.restore();

  // Bordo luminoso attorno alla scena 3D
  drawRoundedRect(ctx, boxX, boxY, boxW, boxH, 30);
  ctx.lineWidth = 4;
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.25)';
  ctx.stroke();

  // 6. Fascia inferiore: Nome + Numero giocatore e firma Carminello Lab
  const footY = 1132;
  const hasNum = Boolean(personaggio?.numero);

  let textStartX = 76;
  if (hasNum) {
    drawRoundedRect(ctx, 72, footY, 108, 108, 24);
    ctx.fillStyle = primary;
    ctx.fill();
    ctx.lineWidth = 5;
    ctx.strokeStyle = accent;
    ctx.stroke();

    ctx.fillStyle = '#ffffff';
    ctx.font = '900 54px Impact, "Arial Black", system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(personaggio.numero), 126, footY + 56);
    textStartX = 202;
  }

  ctx.textAlign = 'left';
  ctx.fillStyle = '#ffffff';
  ctx.font = '900 46px system-ui, -apple-system, sans-serif';
  ctx.fillText((personaggio?.nome || '').toUpperCase(), textStartX, footY + 38, 620);

  ctx.fillStyle = 'rgba(255, 255, 255, 0.72)';
  ctx.font = '600 24px system-ui, -apple-system, sans-serif';
  const subText = personaggio?.ruolo
    ? `${personaggio.ruolo} • Bobblehead 3D Ufficiale`
    : 'Bobblehead 3D Ufficiale • Scansiona e gioca!';
  ctx.fillText(subText, textStartX, footY + 84, 620);

  // Pillola firma a destra in basso
  const pillW = 240;
  const pillH = 54;
  drawRoundedRect(ctx, W - 72 - pillW, footY + 27, pillW, pillH, 27);
  ctx.fillStyle = 'rgba(255, 255, 255, 0.1)';
  ctx.fill();
  ctx.lineWidth = 2;
  ctx.strokeStyle = frameGrad;
  ctx.stroke();

  ctx.fillStyle = '#ffffff';
  ctx.font = '800 22px system-ui, -apple-system, sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('BY CARMINELLO LAB', W - 72 - pillW / 2, footY + 55);

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png', 0.95));
  const dataUrl = canvas.toDataURL('image/png');
  return { blob, dataUrl };
}
