(() => {
  const $ = selector => document.querySelector(selector);
  function prepare(img) {
    if (!img.complete) {
      img.classList.add('waiting');
      img.onload = img.onerror = () => img.classList.remove('waiting');
    }
  }
  document.querySelectorAll('.tiles img').forEach(prepare);
  // Reserve the full height before loading. Older imports lack dimensions,
  // so assign them a stable mix of landscape, square and portrait frames.
  const fallbackHeights = [0.72, 1.28, 0.84, 0.64, 1.12, 0.78, 1.42, 0.68, 0.92, 1.18, 0.62];
  function sizeCards(grid, cards) {
    const style = getComputedStyle(grid);
    const width = parseFloat(style.gridTemplateColumns);
    const gap = parseFloat(style.columnGap);
    const unit = parseFloat(style.getPropertyValue('--row-unit'));
    if (!width || !unit) return;
    grid.style.setProperty('--gutter', gap + 'px');
    for (const card of cards) {
      const image = card.querySelector('img');
      const w = Number(image.getAttribute('width'));
      const h = Number(image.getAttribute('height'));
      const ratio = w && h ? Math.min(1.65, Math.max(0.52, h / w))
                           : fallbackHeights[Number(card.dataset.wall) % fallbackHeights.length];
      card.style.setProperty('--rows', Math.ceil((width * ratio + gap) / unit));
    }
  }

  document.querySelectorAll('.tiles').forEach(grid => {
    if (!grid.querySelector('article') || grid.closest('.home, .portrait-grid, .square-grid, .wide-grid')) return;
    let previousWidth;
    const resize = () => {
      if (grid.clientWidth === previousWidth) return;
      previousWidth = grid.clientWidth;
      sizeCards(grid, grid.children);
    };
    resize();
    grid.classList.add('staggered');
    if (window.ResizeObserver) new ResizeObserver(resize).observe(grid);
    else window.addEventListener('resize', resize);
  });

  document.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.matches('form.save')) return;
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try {
      const response = await fetch(form.getAttribute('action'), { method:'POST', body:new FormData(form) });
      if (response.redirected) return location.assign(response.url);
      if (!response.ok) throw Error();
      const {saved} = await response.json();
      for (const another of document.querySelectorAll('form.save')) {
        if (another.getAttribute('action') !== form.getAttribute('action')) continue;
        const heart = another.querySelector('button');
        heart.textContent = saved ? '♥' : '♡';
        heart.setAttribute('aria-pressed', saved);
        heart.title = saved ? 'Remove from Favorites' : 'Add to Favorites';
        heart.classList.toggle('popped', saved);
      }
      const counter = form.closest('aside')?.querySelector('#favorite-count');
      if (counter) {
        const count = Math.max(0, parseInt(counter.textContent, 10) + (saved ? 1 : -1));
        counter.textContent = count + (count === 1 ? ' favorite' : ' favorites');
      }
      if (!saved && ['Favorites','Saved'].includes(new URLSearchParams(location.search).get('tab'))) {
        form.closest('article')?.remove();
        if (!$('.tiles article')) location.reload();
      }
    } catch { alert('Unable to update favorites. Please try again.'); }
    finally { button.disabled = false; }
  });
  let noticeTimer;
  function downloadNotice() {
    let notice = $('.download-notice');
    if (!notice) {
      notice = document.createElement('div');
      notice.className = 'download-notice';
      notice.setAttribute('role', 'status');
      document.body.append(notice);
    }
    notice.textContent = 'Preparing your download…';
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => notice.remove(), 3000);
  }
  document.querySelector('#crop')?.addEventListener('submit', downloadNotice);
  document.addEventListener('click', async event => {
    if (event.target.closest('[data-download], .tools a[download], .tools a[aria-label="Download original"]')) downloadNotice();
    const button = event.target.closest('[data-share]');
    if (!button) return;
    const url = new URL(button.dataset.share, location.origin).href;
    try {
      if (navigator.share) return await navigator.share({url});
      await navigator.clipboard.writeText(url);
      const old = [...button.childNodes];
      button.textContent = '✓';
      setTimeout(() => button.replaceChildren(...old), 1700);
    } catch (error) {
      if (error.name !== 'AbortError') prompt('Copy wallpaper link', url);
    }
  });
  const more = $('.more');
  const tiles = $('.tiles');
  if (more && tiles) {
    const seen = new Set(Array.from(tiles.children, card => card.dataset.wall));
    const observer = window.IntersectionObserver && new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) loadMore();
    }, {rootMargin: '0px 0px 600px'});

    async function loadMore() {
      if (more.hasAttribute('aria-busy')) return;
      observer?.unobserve(more);
      more.setAttribute('aria-busy', 'true');
      more.textContent = 'Loading…';
      try {
        const response = await fetch(more.href);
        if (!response.ok || response.redirected) throw new Error('Page unavailable');
        const next = new DOMParser().parseFromString(await response.text(), 'text/html');
        const cards = next.querySelector('.tiles');
        if (!cards) throw new Error('Missing wallpaper grid');
        const batch = document.createDocumentFragment();
        for (const card of cards.querySelectorAll('article[data-wall]')) {
          if (seen.has(card.dataset.wall)) continue;
          seen.add(card.dataset.wall);
          prepare(card.querySelector('img'));
          batch.append(card);
        }
        if (tiles.classList.contains('staggered')) sizeCards(tiles, batch.children);
        tiles.append(batch);
        const link = next.querySelector('.more');
        if (!link) return more.remove();
        more.href = link.getAttribute('href');
        more.textContent = 'Load more ↓';
        observer?.observe(more);
      } catch {
        more.textContent = 'Retry loading wallpapers';
      } finally {
        more.removeAttribute('aria-busy');
      }
    }

    more.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      loadMore();
    });
    observer?.observe(more);
  }
  const crop = $('#crop');
  if (crop) {
    const device = $('#device'), fit = $('#fit'), base = crop.action;
    const ratios = {phone:9/16, desktop:16/9, '4k':16/9, wide:2560/1080, tablet:4/3, dual:32/9};
    function update() {
      const ratio = ratios[fit.value];
      crop.querySelector('div').hidden = !ratio;
      crop.action = base.replace('/original/', '/' + fit.value + '/');
      device.className = ratio ? 'mock ' + fit.value : '';
      device.style.aspectRatio = ratio || '';
      device.style.maxWidth = ratio ? (ratio * 70) + 'vh' : '';
      device.querySelector('img').style.objectPosition = crop.elements.x.value + '% ' + crop.elements.y.value + '%';
    }
    fit.onchange = crop.oninput = update;
    update();
    $('#expand').onclick = () => $('.stage').requestFullscreen?.();
  }
  const batch = $('#batch');
  if (batch) {
    const dialog = $('#upload');
    const open = () => { if (location.hash === '#upload' && !dialog.open) dialog.showModal(); };
    window.addEventListener('hashchange', open);
    dialog.onclose = () => history.replaceState(null, '', location.pathname + location.search);
    open();
    const input = batch.elements.image, drop = $('.drop');
    drop.ondragover = event => event.preventDefault();
    drop.ondrop = event => {
      event.preventDefault();
      input.files = event.dataTransfer.files;
      input.onchange();
    };
    input.onchange = async () => {
      const names = [];
      for (const file of Array.from(input.files).slice(0,10)) {
        try {
          const image = await createImageBitmap(file);
          names.push(file.name + ' · ' + image.width + ' × ' + image.height);
          image.close();
        } catch { names.push(file.name + ' · unreadable'); }
      }
      batch.querySelector('output').textContent = names.join(' / ');
    };
    batch.onsubmit = event => {
      event.preventDefault();
      const req = new XMLHttpRequest(), progress = batch.querySelector('progress');
      const button = batch.querySelector('button');
      button.disabled = true;
      progress.hidden = false;
      req.open('POST',batch.action);
      req.upload.onprogress = e => { if (e.lengthComputable) progress.value = 100*e.loaded/e.total; };
      req.onloadend = () => {
        button.disabled = false;
        if (req.status === 200) location.assign('/profile/');
        else alert(req.status === 400 ? req.responseText : 'Upload failed. Check your library before retrying.');
      };
      req.send(new FormData(batch));
    };
  }
  const promptInput = $('.prompt-input');
  if (promptInput && $('#random')) {
    const ideas = ['Misty pine ridges at blue hour', 'A quiet neon street after rain', 'Saturn rising over a desert sea', 'Sunlit waves on black sand'];
    $('#random').onclick = () => { promptInput.value = ideas[Math.floor(Math.random()*ideas.length)]; };
    $('#enhance').onclick = () => { promptInput.value += ', soft atmospheric light, layered depth, uncluttered composition, no text'; };
  }
})();

document.querySelector('[data-account]')?.addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const response = await fetch(location.pathname,{method:'POST',body:new FormData(form)});
  const data = await response.json();
  if (data.success) location.assign('/profile/');
  else alert(data.message || 'Check your details and try again.');
});
