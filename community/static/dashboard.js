// Živé karty serverů: pixely svítí podle toho, kolik lidí hraje, a při najetí zaplní celou kartu
(() => {
  const COLORS = ['#5fd3cf', '#73c257', '#f2c53d', '#86b6ff'];
  const GAP = 13;
  const REFRESH = 30000;
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cards = new Map(); // id serveru -> karta

  class LiveCard {
    constructor(element, label) {
      this.label = label;
      this.players = 0;
      this.hover = false;
      this.fill = 0; // 0 = jen hráči, 1 = celá karta
      this.canvas = document.createElement('canvas');
      this.canvas.className = 'mc-pixels';
      this.ctx = this.canvas.getContext('2d');
      element.classList.add('mc-live');
      element.prepend(this.canvas);
      element.addEventListener('pointerenter', () => this.setHover(true));
      element.addEventListener('pointerleave', () => this.setHover(false));
      element.addEventListener('focusin', () => this.setHover(true));
      element.addEventListener('focusout', () => this.setHover(false));
      new ResizeObserver(() => this.resize()).observe(element);
    }

    resize() {
      const width = this.canvas.width = this.canvas.clientWidth;
      const height = this.canvas.height = this.canvas.clientHeight;
      this.pixels = [];
      for (let x = GAP / 2; x < width; x += GAP) {
        for (let y = GAP / 2; y < height; y += GAP) {
          this.pixels.push({
            x, y,
            distance: Math.hypot(x - width / 2, y - height / 2) / Math.hypot(width / 2, height / 2),
            luck: Math.random(),
            phase: Math.random() * 6.28,
            color: COLORS[Math.floor(Math.random() * COLORS.length)],
          });
        }
      }
      this.draw(performance.now());
    }

    setPlayers(count, names) {
      this.players = count;
      this.label.hidden = !count;
      const verb = count === 1 ? 'Hraje 1 člověk' : count < 5 ? `Hrají ${count} lidi` : `Hraje ${count} lidí`;
      this.label.textContent = names.length ? `${verb}: ${names.join(', ')}${count > names.length ? ' a další' : ''}` : verb;
      this.wake();
    }

    setHover(value) {
      this.hover = value;
      if (calm) this.fill = value ? 1 : 0;
      this.wake();
    }

    wake() {
      if (calm) return this.draw(0);
      if (!this.frame) this.frame = requestAnimationFrame(now => this.tick(now));
    }

    tick(now) {
      this.frame = 0;
      this.fill = Math.max(0, Math.min(1, this.fill + (this.hover ? .035 : -.05)));
      this.draw(now);
      if (this.hover || this.fill > 0 || this.players) this.wake();
    }

    draw(now) {
      const { ctx, canvas } = this;
      const lit = Math.min(this.players * .07, .5);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.globalAlpha = .3;
      for (const pixel of this.pixels || []) {
        const reached = Math.max(0, Math.min(1, this.fill * 2 - pixel.distance));
        const strength = Math.max(reached, pixel.luck < lit ? .8 : 0);
        if (!strength) continue;
        const size = strength * (4 + 2.5 * Math.sin(now / 380 + pixel.phase));
        ctx.fillStyle = pixel.color;
        ctx.fillRect(pixel.x - size / 2, pixel.y - size / 2, size, size);
      }
    }
  }

  async function refresh() {
    if (document.hidden) return;
    try {
      const response = await fetch('/api/community/online');
      if (!response.ok) return;
      const servers = await response.json();
      for (const [id, card] of cards) {
        const info = servers[id];
        if (info) card.setPlayers(info.count, info.names);
      }
    } catch (error) {
      console.warn('Seznam hráčů se nepodařilo načíst:', error);
    }
  }

  document.querySelectorAll('.mc-online').forEach(label => {
    cards.set(label.dataset.onlineId, new LiveCard(label.closest('.server-card'), label));
  });
  if (cards.size) {
    refresh();
    setInterval(refresh, REFRESH);
  }
})();
