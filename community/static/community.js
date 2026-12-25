// Hráčské stránky: textury, přehrávač wrapu, lesklá karta a 3D postava
(() => {
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const byId = id => document.getElementById(id);
  const random = n => Math.floor(Math.random() * n);

  // ---- Textury pozadí ----
  function texture(width, height, scale, colorAt) {
    const canvas = document.createElement('canvas');
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext('2d');
    for (let x = 0; x < width; x++) {
      const pick = colorAt(x);
      for (let y = 0; y < height; y++) {
        ctx.fillStyle = pick(y);
        ctx.fillRect(x * scale, y * scale, scale, scale);
      }
    }
    return `url(${canvas.toDataURL()})`;
  }
  const noise = colors => () => () => colors[random(colors.length)];
  const paint = (selector, image) => document.querySelectorAll(selector).forEach(el => { el.style.backgroundImage = image; });
  const dirt = ['#6d4a33', '#6d4a33', '#684630', '#714d36', '#644330'];
  paint('.mc-dirt', texture(32, 32, 5, noise(dirt)));
  paint('.mc-stone', texture(32, 32, 5, noise(['#55565a', '#55565a', '#515256', '#595a5e'])));
  paint('.mc-grass', texture(64, 8, 1, () => {
    const edge = 3 + random(4);
    return y => y < edge ? ['#5f9f3c', '#6bb045', '#558f35'][random(3)] : dirt[random(5)];
  }));

  // Na mobilu se menu posouvá do strany, tak ať je aktuální stránka vidět
  const here = document.querySelector('.mc-nav [aria-current]');
  if (here) here.parentElement.scrollLeft = here.offsetLeft - 60;

  // ---- Skiny ----
  const loadImage = src => new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = reject;
    image.src = src;
  });

  // Staré skiny mají místo čepice plnou barvu; hra ji nekreslí, tak ani my
  function hasHat(skin) {
    const unit = skin.width / 64;
    const canvas = document.createElement('canvas');
    canvas.width = 32 * unit;
    canvas.height = 16 * unit;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(skin, -32 * unit, 0);
    return ctx.getImageData(0, 0, canvas.width, canvas.height).data.some((value, i) => i % 4 === 3 && value < 128);
  }

  const headsBySkin = new Map();
  document.querySelectorAll('.mc-head').forEach(head => {
    const src = head.style.getPropertyValue('--skin').slice(4, -1);
    headsBySkin.set(src, [...headsBySkin.get(src) || [], head]);
  });
  headsBySkin.forEach((heads, src) => loadImage(src)
    .then(skin => hasHat(skin) && heads.forEach(head => head.classList.add('hat')))
    .catch(() => console.warn('Skin se nenačetl:', src)));

  // ---- Wrap ----
  const story = byId('story');
  if (story) {
    const slides = [...story.querySelectorAll('article')];
    const cover = story.querySelector('canvas');
    const ctx = cover.getContext('2d');
    const cells = cover.width * cover.height;
    const ticks = document.createElement('div');
    ticks.className = 'mc-ticks';
    ticks.innerHTML = '<i></i>'.repeat(slides.length);
    story.append(ticks);
    story.classList.add('ready');
    let current = 0;
    let finish = null; // dokončí rozběhnutý přechod

    const show = index => {
      current = index;
      slides.forEach((slide, i) => {
        slide.classList.toggle('on', i === index);
        ticks.children[i].classList.toggle('on', i <= index);
      });
      byId('story-prev').disabled = index === 0;
      byId('story-next').textContent = index === slides.length - 1 ? 'Od začátku' : 'Další';
    };

    // Přechod: bloky v barvě další obrazovky nejdřív vše zakryjí a pak zase zmizí
    const go = step => {
      finish?.(); // rychlé klikání nečeká na konec přechodu
      if (current + step < 0) return;
      const next = (current + step) % slides.length;
      if (calm) return show(next);
      const order = [...Array(cells).keys()].sort(() => Math.random() - .5);
      const at = cell => [cell % cover.width, Math.floor(cell / cover.width), 1, 1];
      ctx.fillStyle = slides[next].style.getPropertyValue('--bg');
      let begin = 0;
      let swapped = false;
      let request = 0;
      finish = () => {
        cancelAnimationFrame(request);
        ctx.clearRect(0, 0, cover.width, cover.height);
        if (!swapped) show(next);
        finish = null;
      };
      const frame = now => {
        begin = begin || now;
        const phase = (now - begin) / 240;
        if (phase < 1) {
          order.slice(0, phase * cells).forEach(cell => ctx.fillRect(...at(cell)));
        } else {
          if (!swapped) {
            swapped = true;
            ctx.fillRect(0, 0, cover.width, cover.height);
            show(next);
          }
          order.slice(0, Math.min(phase - 1, 1) * cells).forEach(cell => ctx.clearRect(...at(cell)));
        }
        if (phase < 2) request = requestAnimationFrame(frame);
        else finish();
      };
      request = requestAnimationFrame(frame);
    };

    show(0);
    byId('story-next').addEventListener('click', () => go(1));
    byId('story-prev').addEventListener('click', () => go(-1));
    let startX = 0;
    story.addEventListener('pointerdown', event => { startX = event.clientX; });
    story.addEventListener('pointerup', event => {
      if (event.target.closest('button') || event.button) return;
      const moved = event.clientX - startX;
      const box = story.getBoundingClientRect();
      if (Math.abs(moved) > 30) go(moved < 0 ? 1 : -1);
      else go(event.clientX - box.left < box.width * .3 ? -1 : 1);
    });
    story.addEventListener('keydown', event => {
      if (event.key === 'ArrowRight') go(1);
      if (event.key === 'ArrowLeft') go(-1);
    });
  }

  // ---- Sdílení wrapu ----
  const shareData = byId('share-data');
  if (shareData) {
    const share = JSON.parse(shareData.textContent);
    const flash = (button, text) => {
      const original = button.dataset.label || (button.dataset.label = button.textContent);
      button.textContent = text;
      setTimeout(() => { button.textContent = original; }, 2000);
    };

    const copy = async text => {
      if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
      const area = document.createElement('textarea'); // web bez https schránku jinak nepustí
      area.value = text;
      document.body.append(area);
      area.select();
      const done = document.execCommand('copy');
      area.remove();
      if (!done) throw new Error('copy');
    };
    byId('share-copy').addEventListener('click', async event => {
      const button = event.currentTarget;
      const lines = share.facts.map(([value, label]) => `${label}: ${value}`);
      try {
        await copy([`**${share.title}** (${share.server})`, ...lines].join('\n'));
        flash(button, 'Zkopírováno');
      } catch {
        flash(button, 'Nejde to');
      }
    });

    const fitText = (ctx, text, size, width) => {
      do ctx.font = `${size}px "Jersey 15", sans-serif`; while (ctx.measureText(text).width > width && (size -= 4) > 20);
    };
    byId('share-image').addEventListener('click', async event => {
      const button = event.currentTarget;
      try {
        await document.fonts.load('80px "Jersey 15"');
        const skins = await Promise.all(share.skins.map(loadImage));
        const canvas = document.createElement('canvas');
        canvas.width = 1080;
        canvas.height = 1350;
        const ctx = canvas.getContext('2d');
        ctx.imageSmoothingEnabled = false;
        ctx.fillStyle = '#86b6ff';
        ctx.fillRect(0, 0, 1080, 1350);
        for (let x = 0; x < 1080; x += 30) {
          const edge = 60 + random(3) * 30;
          for (let y = 0; y < 180; y += 30) {
            ctx.fillStyle = y < edge ? ['#5f9f3c', '#6bb045', '#558f35'][random(3)] : dirt[random(5)];
            ctx.fillRect(x, 1170 + y, 30, 30);
          }
        }
        ctx.fillStyle = '#0c1c3a';
        ctx.textBaseline = 'top';
        fitText(ctx, share.title, 130, 940);
        ctx.fillText(share.title, 70, 60);
        ctx.font = '40px Poppins, sans-serif';
        ctx.fillText(share.server, 70, 205);

        const size = skins.length > 1 ? 200 : 360;
        const gap = 40;
        let x = (1080 - skins.length * size - (skins.length - 1) * gap) / 2;
        for (const skin of skins) {
          const unit = skin.width / 64;
          ctx.fillStyle = '#000';
          ctx.fillRect(x - 8, 292 + (360 - size) / 2, size + 16, size + 16);
          for (const offset of hasHat(skin) ? [8, 40] : [8]) {
            ctx.drawImage(skin, offset * unit, 8 * unit, 8 * unit, 8 * unit, x, 300 + (360 - size) / 2, size, size);
          }
          x += size + gap;
        }
        ctx.fillStyle = '#0c1c3a';
        share.facts.slice(0, 6).forEach(([value, label], i) => {
          const left = 70 + (i % 2) * 490;
          const top = 705 + Math.floor(i / 2) * 150;
          fitText(ctx, String(value), 84, 450);
          ctx.fillText(value, left, top);
          ctx.font = '32px Poppins, sans-serif';
          ctx.fillText(label, left, top + 84);
        });
        const blob = await new Promise(resolve => canvas.toBlob(resolve));
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = `${share.title}.png`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 10000);
        flash(button, 'Staženo');
      } catch {
        flash(button, 'Nejde to');
      }
    });
  }

  // ---- Lesklá karta ----
  const holo = byId('holo');
  if (holo) {
    const area = holo.parentElement;
    const clamp = value => Math.max(-.5, Math.min(.5, value));
    area.addEventListener('pointermove', event => {
      const box = area.getBoundingClientRect();
      holo.style.setProperty('--x', clamp((event.clientX - box.left - box.width / 2) / holo.offsetWidth));
      holo.style.setProperty('--y', clamp((event.clientY - box.top - box.height / 2) / holo.offsetHeight));
    });
    area.addEventListener('pointerleave', () => {
      holo.style.removeProperty('--x');
      holo.style.removeProperty('--y');
    });
  }

  // ---- 3D postava ----
  const figure = byId('figure');
  if (figure) {
    const waveButton = byId('figure-wave');
    try {
      const width = figure.clientWidth;
      const height = figure.clientHeight;
      const viewer = new skinview3d.SkinViewer({ canvas: figure, width, height, skin: figure.dataset.skin });
      viewer.zoom = .85;
      viewer.controls.enableZoom = false; // jinak by postava chytala rolování stránky
      viewer.playerObject.rotation.y = -.35;
      const idle = () => { viewer.animation = calm ? null : new skinview3d.IdleAnimation(); };
      idle();
      let back = 0;
      waveButton.addEventListener('click', () => {
        clearTimeout(back);
        viewer.animation = new skinview3d.WaveAnimation();
        back = setTimeout(idle, 3000);
      });
      new ResizeObserver(() => { viewer.width = figure.clientWidth; }).observe(figure);
    } catch (error) {
      console.error('3D postavu nejde zobrazit:', error);
      byId('figure-note').textContent = 'Tenhle prohlížeč 3D postavu nezobrazí.';
      figure.hidden = waveButton.hidden = true;
    }
  }
})();
