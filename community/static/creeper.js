// Creeper za zdí: občas vykoukne z kraje stránky, po kliknutí zboří její kus a ten se zase poskládá.
// Přivolat ho jde přidáním ?creeper do adresy.
(() => {
  const CHANCE = 1 / 6; // na kolikáté stránce se průměrně objeví
  const SIZE = 72;
  const TILE = 48;
  const MAX_TILES = 90;
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const summoned = new URLSearchParams(location.search).has('creeper');
  if (!summoned && Math.random() > CHANCE) return;

  function drawFace() {
    const rows = ['gGggGggg', 'ggggggGg', 'gkkggkkg', 'gkkggkkg', 'gggkkggg', 'ggkkkkgG', 'ggkkkkgg', 'Ggkggkgg'];
    const colors = { g: '#5bb043', G: '#459132', k: '#10200c' };
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 8;
    const ctx = canvas.getContext('2d');
    rows.forEach((row, y) => [...row].forEach((key, x) => {
      ctx.fillStyle = colors[key];
      ctx.fillRect(x, y, 1, 1);
    }));
    return canvas;
  }

  function boomSound() {
    try {
      const audio = new AudioContext();
      const length = audio.sampleRate * .9;
      const buffer = audio.createBuffer(1, length, audio.sampleRate);
      const samples = buffer.getChannelData(0);
      for (let i = 0; i < length; i++) samples[i] = (Math.random() * 2 - 1) * (1 - i / length) ** 3;
      const source = new AudioBufferSourceNode(audio, { buffer });
      const filter = new BiquadFilterNode(audio, { type: 'lowpass', frequency: 420 });
      const volume = new GainNode(audio, { gain: .35 });
      source.connect(filter).connect(volume).connect(audio.destination);
      source.onended = () => audio.close();
      source.start();
    } catch { /* bez zvuku se obejdeme */ }
  }

  // Nejbližší viditelná karta; teprve když na stránce žádná není, větší kus obsahu
  function findTarget(x, y) {
    return nearest('main .server-card, main .server-panel .server-panel, main .card, main .hardware-card, main .mc-window, main .mc-holo, main .mc-story, main .mc-news', x, y)
      || nearest('main form, main section, main .welcome-banner', x, y);
  }

  function nearest(selector, x, y) {
    const candidates = document.querySelectorAll(selector);
    let best = null;
    for (const element of candidates) {
      const box = element.getBoundingClientRect();
      const visible = box.bottom > 80 && box.top < innerHeight - 40 && box.width > 120 && box.height > 60;
      if (!visible || box.width * box.height > MAX_TILES * 4 * TILE * TILE) continue;
      const dx = Math.max(box.left - x, 0, x - box.right);
      const dy = Math.max(box.top - y, 0, y - box.bottom);
      const distance = Math.hypot(dx, dy);
      if (!best || distance < best.distance) best = { element, box, distance };
    }
    return best;
  }

  function explode(x, y) {
    const target = findTarget(x, y);
    boomSound();
    if (!target) return;
    const { element, box } = target;
    const tile = Math.max(TILE, Math.sqrt(box.width * box.height / MAX_TILES));
    const centerX = Math.max(box.left, Math.min(box.right, x)) - box.left;
    const centerY = Math.max(box.top, Math.min(box.bottom, y)) - box.top;
    const radius = Math.max(170, Math.min(box.width, box.height) * .75);

    // Podobu prvku drží jeho kopie; každý střep je kopie oříznutá na jedno políčko
    const layer = document.createElement('div');
    layer.setAttribute('aria-hidden', 'true');
    layer.inert = true;
    layer.style.cssText = `position:absolute;left:${box.left + scrollX}px;top:${box.top + scrollY}px;width:${box.width}px;height:${box.height}px;pointer-events:none`;
    const template = element.cloneNode(true);
    template.querySelectorAll('script, audio, iframe, canvas').forEach(node => node.remove());
    [template, ...template.querySelectorAll('[id]')].forEach(node => node.removeAttribute('id'));
    template.style.cssText = `position:absolute;inset:0;margin:0;box-sizing:border-box;width:${box.width}px;height:${box.height}px;max-width:none;animation:none;transition:none`;

    const parts = [];
    for (let top = 0; top < box.height; top += tile) {
      for (let left = 0; left < box.width; left += tile) {
        const piece = template.cloneNode(true);
        const right = Math.max(box.width - left - tile, 0);
        const bottom = Math.max(box.height - top - tile, 0);
        piece.style.clipPath = `inset(${top}px ${right}px ${bottom}px ${left}px)`;
        piece.style.transformOrigin = `${left + tile / 2}px ${top + tile / 2}px`;
        layer.append(piece);
        parts.push({ piece, dx: left + tile / 2 - centerX, dy: top + tile / 2 - centerY });
      }
    }
    if (element.closest('.mc')) { // styly hráčských stránek platí jen uvnitř .mc
      layer.className = 'mc';
      Object.assign(layer.style, { minHeight: '0', padding: '0', overflow: 'visible' });
    }
    // Rám přes celou stránku ořízne střepy, aby nevznikl vodorovný posuvník
    const frame = document.createElement('div');
    const page = document.documentElement;
    frame.style.cssText = `position:absolute;left:0;top:0;width:${page.clientWidth}px;height:${page.scrollHeight}px;overflow:hidden;pointer-events:none;z-index:900`;
    frame.append(layer);
    document.body.append(frame);
    // Karty mají vlastní animace a přechody, které by skrytí zpozdily
    element.style.setProperty('transition', 'none', 'important');
    element.style.setProperty('opacity', '0', 'important');

    const duration = 3000;
    parts.forEach(({ piece, dx, dy }) => {
      const distance = Math.hypot(dx, dy);
      if (distance > radius) return;
      const push = 1 + (1 - distance / radius) * 2.2;
      const spin = (Math.random() - .5) * 420;
      piece.animate(calm
        ? [{ opacity: 1 }, { opacity: 0, offset: .1 }, { opacity: 0, offset: .8 }, { opacity: 1 }]
        : [
          { transform: 'none', opacity: 1 },
          { transform: `translate(${dx * push}px, ${dy * push - 90}px) rotate(${spin / 2}deg)`, opacity: 1, offset: .16, easing: 'ease-in' },
          { transform: `translate(${dx * push * 1.4}px, ${innerHeight * .7}px) rotate(${spin}deg)`, opacity: 0, offset: .4 },
          { transform: 'scale(0)', opacity: 0, offset: Math.min(.62 + distance / radius * .2, .85) },
          { transform: 'none', opacity: 1 },
        ], { duration });
    });
    setTimeout(() => {
      element.style.removeProperty('opacity');
      frame.remove();
      setTimeout(() => element.style.removeProperty('transition'), 50);
    }, duration);
  }

  function hide() {
    const fromLeft = Math.random() < .5;
    const top = 25 + Math.random() * 40; // procenta výšky okna, mimo hlavičku a jukebox
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('aria-label', 'Creeper');
    button.style.cssText = `position:fixed;${fromLeft ? 'left' : 'right'}:0;top:${top}%;width:${SIZE}px;height:${SIZE}px;padding:0;border:0;background:none;cursor:pointer;z-index:950;transition:transform .5s`;
    const face = drawFace();
    face.style.cssText = 'width:100%;height:100%;display:block;image-rendering:pixelated';
    button.append(face);
    const side = fromLeft ? -1 : 1;
    const peek = share => { button.style.transform = `translateX(${side * share * 100}%)`; };
    peek(1);
    document.body.append(button);
    requestAnimationFrame(() => requestAnimationFrame(() => peek(.45)));
    button.addEventListener('pointerenter', () => peek(.15));
    button.addEventListener('pointerleave', () => peek(.45));

    button.addEventListener('click', () => {
      button.disabled = true;
      peek(0);
      const fuse = face.animate(
        [{ filter: 'none', transform: 'scale(1)' }, { filter: calm ? 'none' : 'brightness(2.6)', transform: 'scale(1.12)' }],
        { duration: 150, iterations: 8, direction: 'alternate' });
      fuse.onfinish = () => {
        const box = button.getBoundingClientRect();
        button.remove();
        explode(box.left + box.width / 2, box.top + box.height / 2);
      };
    }, { once: true });
  }

  setTimeout(hide, summoned ? 600 : 4000 + Math.random() * 12000);
})();
