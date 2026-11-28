import './style.css';
import { SceneManager } from './scene/SceneManager.js';
import { generateSocialShareCard } from './utils/ShareCardGenerator.js';

let config = null;
let sceneManager = null;
let activeCategory = 'tutti';
let activeCharacterId = null;
let photoHiddenByUser = false;
let latestShareCard = null;

async function init() {
  const res = await fetch('./data/squadra.json');
  config = await res.json();

  applyTeamTheme(config);

  const canvas = document.getElementById('scene-canvas');
  sceneManager = new SceneManager(canvas, config);

  setupControls();
  renderRoster();

  // Controlla se l'URL (es. da QR Code) specifica un giocatore: ?p=rossi-10
  const params = new URLSearchParams(window.location.search);
  const requestedId = params.get('p');
  const initialCharacter =
    config.personaggi.find((p) => p.id === requestedId) || config.personaggi[0];

  if (initialCharacter) {
    await selectCharacter(initialCharacter.id, false);
  }
}

function applyTeamTheme(cfg) {
  const root = document.documentElement;
  if (cfg.squadra?.colori?.primario) {
    root.style.setProperty('--team-primary', cfg.squadra.colori.primario);
  }
  if (cfg.squadra?.colori?.secondario) {
    root.style.setProperty('--team-secondary', cfg.squadra.colori.secondario);
  }
  if (cfg.squadra?.colori?.accento) {
    root.style.setProperty('--team-accent', cfg.squadra.colori.accento);
  }

  document.title = `${cfg.squadra.nome} — Bobblehead 3D`;
  document.getElementById('team-name').textContent = cfg.squadra.nome;
  document.getElementById('team-season').textContent = cfg.squadra.stagione || '';

  const logoEl = document.getElementById('team-logo');
  if (cfg.squadra.logo) {
    logoEl.src = cfg.squadra.logo;
  }

  // Area pubblicitaria / CTA
  if (cfg.brand) {
    document.getElementById('brand-name').textContent = cfg.brand.nome;
    const brandLogoEl = document.getElementById('brand-logo');
    if (brandLogoEl && cfg.brand.logo) {
      brandLogoEl.src = cfg.brand.logo;
    }
    const brandLinkEl = document.getElementById('brand-link');
    if (brandLinkEl && cfg.brand.instagramUrl) {
      brandLinkEl.href = cfg.brand.instagramUrl;
    }
    const ctaEl = document.getElementById('brand-cta');
    ctaEl.textContent = cfg.brand.ctaTesto || 'Vuoi il tuo Bobblehead?';
  }
}

function setupControls() {
  // Filtri categoria
  const tabs = document.getElementById('category-tabs');
  tabs.addEventListener('click', (e) => {
    const btn = e.target.closest('.cat-btn');
    if (!btn) return;
    activeCategory = btn.dataset.cat;
    tabs.querySelectorAll('.cat-btn').forEach((b) => b.classList.toggle('active', b === btn));
    renderRoster();
  });

  // Bottoni rapidi 3D
  document.getElementById('btn-wobble').addEventListener('click', () => {
    sceneManager?.nudgeHead();
  });

  document.getElementById('btn-reset').addEventListener('click', () => {
    sceneManager?.resetCamera();
  });

  // Toggle foto reale dietro alla statuina
  const btnToggleBackdrop = document.getElementById('btn-toggle-backdrop');
  btnToggleBackdrop.addEventListener('click', () => {
    photoHiddenByUser = !photoHiddenByUser;
    btnToggleBackdrop.textContent = photoHiddenByUser ? '📷 Foto: OFF' : '📷 Foto: ON';
    sceneManager?.setPhotoVisible(!photoHiddenByUser);
  });

  // Condivisione Social con Cornice (Logo Squadra + Logo Carminello Lab)
  const shareModal = document.getElementById('share-modal');
  const sharePreviewImg = document.getElementById('share-preview-img');

  document.getElementById('btn-share').addEventListener('click', async () => {
    const current = config.personaggi.find((p) => p.id === activeCharacterId);
    if (!current || !sceneManager) return;

    showToast('Preparo la card social...');
    try {
      latestShareCard = await generateSocialShareCard({
        captureCanvas: () => sceneManager.captureCanvas(),
        config,
        personaggio: current
      });
      sharePreviewImg.src = latestShareCard.dataUrl;
      shareModal.classList.remove('hidden');
    } catch (err) {
      console.error('Errore generazione card social:', err);
      showToast('Impossibile creare la card social');
    }
  });

  document.getElementById('btn-close-share').addEventListener('click', () => {
    shareModal.classList.add('hidden');
  });

  shareModal.addEventListener('click', (e) => {
    if (e.target === shareModal) shareModal.classList.add('hidden');
  });

  document.getElementById('btn-share-download').addEventListener('click', () => {
    if (!latestShareCard) return;
    const a = document.createElement('a');
    a.href = latestShareCard.dataUrl;
    a.download = `bobblehead-${activeCharacterId || 'atletico-tuglie'}.png`;
    a.click();
    showToast('Immagine scaricata! Condividila sui social');
  });

  document.getElementById('btn-share-native').addEventListener('click', async () => {
    const current = config.personaggi.find((p) => p.id === activeCharacterId);
    const shareUrl = window.location.href;
    const shareTitle = current
      ? `${current.nome} — Bobblehead 3D ${config.squadra.nome}`
      : `Bobblehead 3D ${config.squadra.nome}`;
    const shareText = `Guarda il Bobblehead 3D di ${current?.nome || 'squadra'} realizzato da ${config.brand?.nome || 'Carminello Lab'}!`;

    if (latestShareCard?.blob && navigator.share) {
      const file = new File([latestShareCard.blob], `bobblehead-${activeCharacterId}.png`, {
        type: 'image/png'
      });
      try {
        if (navigator.canShare && navigator.canShare({ files: [file] })) {
          await navigator.share({ files: [file], title: shareTitle, text: shareText, url: shareUrl });
          return;
        }
        await navigator.share({ title: shareTitle, text: shareText, url: shareUrl });
        return;
      } catch {
        // Utente ha annullato o browser desktop non supporta file share
      }
    }

    try {
      await navigator.clipboard.writeText(shareUrl);
      showToast('Link copiato! Puoi anche scaricare l’immagine con cornice');
    } catch {
      showToast('Usa "Scarica Immagine" per pubblicarla sui social');
    }
  });

  // Modal Richiesta Bobblehead Personalizzato via WhatsApp + Caricamento Foto
  const orderModal = document.getElementById('order-modal');
  const orderForm = document.getElementById('order-form');
  const orderNameInput = document.getElementById('order-name');
  const orderStyleInput = document.getElementById('order-style');
  const orderPhotoInput = document.getElementById('order-photo-input');
  const orderPhotoPreview = document.getElementById('order-photo-preview');
  const orderPhotoPlaceholder = document.getElementById('order-photo-placeholder');
  const btnOrderSharePhoto = document.getElementById('btn-order-share-photo');
  let selectedOrderPhotoFile = null;

  document.getElementById('brand-cta').addEventListener('click', () => {
    orderModal.classList.remove('hidden');
  });

  document.getElementById('btn-close-order').addEventListener('click', () => {
    orderModal.classList.add('hidden');
  });

  orderModal.addEventListener('click', (e) => {
    if (e.target === orderModal) orderModal.classList.add('hidden');
  });

  orderPhotoInput.addEventListener('change', (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    selectedOrderPhotoFile = file;
    const reader = new FileReader();
    reader.onload = () => {
      orderPhotoPreview.src = reader.result;
      orderPhotoPreview.classList.remove('hidden');
      orderPhotoPlaceholder.classList.add('hidden');
    };
    reader.readAsDataURL(file);

    // Su smartphone abilita anche la condivisione nativa Foto + Testo verso WhatsApp
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      btnOrderSharePhoto.classList.remove('hidden');
    }
  });

  const buildOrderMessage = () => {
    const nome = orderNameInput.value.trim() || 'Un cliente';
    const stile = orderStyleInput.value.trim();
    const parts = [
      `Ciao ${config.brand?.nome || 'Carminello Lab'}! 👋`,
      `Ho visto i Bobblehead 3D dell'${config.squadra?.nome || 'ASD Atletico Tuglie'} e vorrei realizzare il mio!`,
      `Nome: ${nome}`
    ];
    if (stile) parts.push(`Stile/Divisa: ${stile}`);
    if (selectedOrderPhotoFile) parts.push('Ti allego qui la mia foto!');
    return parts.join('\n');
  };

  orderForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const waNum = (config.brand?.whatsappNumber || '390000000000').replace(/\D/g, '');
    const msg = encodeURIComponent(buildOrderMessage());
    const waUrl = `https://wa.me/${waNum}?text=${msg}`;
    window.open(waUrl, '_blank', 'noopener,noreferrer');
    showToast('Apertura chat WhatsApp con messaggio pronto!');
  });

  btnOrderSharePhoto.addEventListener('click', async () => {
    if (!selectedOrderPhotoFile || !navigator.share) return;
    try {
      await navigator.share({
        files: [selectedOrderPhotoFile],
        title: `Richiesta Bobblehead 3D — ${config.brand?.nome || 'Carminello Lab'}`,
        text: buildOrderMessage()
      });
    } catch {
      // Utente ha annullato
    }
  });
}

function renderRoster() {
  const strip = document.getElementById('roster-strip');
  strip.innerHTML = '';

  const filtered =
    activeCategory === 'tutti'
      ? config.personaggi
      : config.personaggi.filter((p) => p.categoria === activeCategory);

  for (const person of filtered) {
    const card = document.createElement('button');
    card.className = 'player-card' + (person.id === activeCharacterId ? ' active' : '');
    card.dataset.id = person.id;
    const roleHtml = person.ruolo ? `<span class="card-role">${person.ruolo}</span>` : '';
    card.innerHTML = `
      <span class="card-num">${person.numero || '•'}</span>
      <span class="card-text">
        <span class="card-name">${person.nome}</span>
        ${roleHtml}
      </span>
    `;
    card.addEventListener('click', () => selectCharacter(person.id, true));
    strip.appendChild(card);
  }
}

async function selectCharacter(id, updateUrl = true) {
  const person = config.personaggi.find((p) => p.id === id);
  if (!person) return;

  activeCharacterId = id;

  // Aggiorna scheda attiva
  document.getElementById('active-number').textContent = person.numero || '•';
  document.getElementById('active-name').textContent = person.nome;
  const roleEl = document.getElementById('active-role');
  roleEl.textContent = person.ruolo || '';
  roleEl.style.display = person.ruolo ? '' : 'none';

  // Aggiorna visibilità pulsante foto dietro alla statuina
  const btnToggleBackdrop = document.getElementById('btn-toggle-backdrop');
  btnToggleBackdrop.classList.toggle('hidden', !person.foto);

  // Aggiorna evidenziazione nella barra
  document.querySelectorAll('.player-card').forEach((card) => {
    card.classList.toggle('active', card.dataset.id === id);
  });

  // Aggiorna URL senza ricaricare (utile per condivisione e QR code)
  if (updateUrl) {
    const url = new URL(window.location.href);
    url.searchParams.set('p', id);
    window.history.replaceState({}, '', url.toString());
  }

  await sceneManager.selectCharacter(person, !photoHiddenByUser);
}

let toastTimer = null;
function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}

init().catch((err) => {
  console.error('Errore avvio app 3D:', err);
});
