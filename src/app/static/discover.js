(() => {
  document.querySelector('#show-privacy').onclick = () => document.querySelector('#privacy-info').showModal();
  const hero = document.querySelector('.vista');
  const nav = document.querySelector('.glass-nav');
  const search = nav.querySelector('.nav-finder');
  const top = document.querySelector('.to-top');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const scenes = [...hero.querySelectorAll('.scene')];
  const actions = hero.querySelectorAll('.scene-tools');
  const indicators = hero.querySelectorAll('.steps button');
  const play = hero.querySelector('#play');
  let inView = true;
  let paused = reduced.matches;
  let current = 0;
  let timer, transition = 0;

  function schedule() {
    clearTimeout(timer);
    if (scenes.length < 2 || paused || !inView || document.hidden || document.querySelector('.modal.show')) return;
    timer = setTimeout(() => show(current + 1), 9000);
  }

  async function show(index) {
    clearTimeout(timer);
    const id = ++transition;
    index = (index + scenes.length) % scenes.length;
    const next = scenes[index];
    if (!next.src) next.src = next.dataset.src;
    try { await next.decode(); }
    catch {
      if (id === transition && scenes.length > 2 && (index + 1) % scenes.length !== current) {
        return show(index + 1);
      }
      if (id === transition) schedule();
      return;
    }
    if (id !== transition) return;
    if (index === current) return schedule();
    scenes[current].classList.remove('current');
    actions[current].hidden = true;
    indicators[current].setAttribute('aria-pressed', 'false');
    current = index;
    next.classList.add('current');
    actions[current].hidden = false;
    indicators[current].setAttribute('aria-pressed', 'true');
    schedule();
  }

  function setPause(value) {
    paused = value;
    play.setAttribute('aria-label', paused ? 'Play slideshow' : 'Pause slideshow');
    play.firstElementChild.className = paused ? 'fa-solid fa-play' : 'fa-solid fa-pause';
    hero.style.setProperty('--motion', paused ? 'paused' : 'running');
    schedule();
  }
  if (play) {
    setPause(paused);
    play.onclick = () => setPause(!paused);
    hero.querySelectorAll('[data-step]').forEach(button => {
      button.onclick = () => show(current + Number(button.dataset.step));
    });
    indicators.forEach((button, index) => button.onclick = () => show(index));
    document.addEventListener('visibilitychange', schedule);
    document.addEventListener('shown.bs.modal', schedule);
    document.addEventListener('hidden.bs.modal', schedule);
    hero.addEventListener('focusin', e => {
      if (e.target.closest('.scene-tools')) setPause(true);
    });
    reduced.addEventListener('change', () => setPause(reduced.matches));
  }

  const strip = document.querySelector('.category-strip');
  if (strip) {
    const arrows = document.querySelectorAll('[data-scroll]');
    function updateArrows() {
      arrows[0].disabled = strip.scrollLeft < 2;
      arrows[1].disabled = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 2;
    }
    arrows.forEach(button => button.onclick = () => strip.scrollBy({
      left: strip.clientWidth * .8 * Number(button.dataset.scroll),
      behavior: reduced.matches ? 'instant' : 'smooth'
    }));
    strip.addEventListener('scroll', updateArrows, {passive:true});
    window.addEventListener('resize', updateArrows);
    updateArrows();

    const topics = [...strip.querySelectorAll('a')];
    const input = hero.querySelector('input[type=search]');
    input.addEventListener('input', () => {
      const query = input.value.trim().toLowerCase();
      const results = topics.filter(a => a.textContent.toLowerCase().includes(query));
      const choices = (results.length ? results : topics).slice(0,6);
      hero.querySelector('.rowx').replaceChildren(...choices.map(a => {
        const link = document.createElement('a');
        link.href = a.href;
        link.textContent = a.textContent;
        return link;
      }));
    });
  }

  function updateNavigation() {
    const visible = hero.getBoundingClientRect().bottom > 64;
    if (inView !== visible) {
      inView = visible;
      schedule();
    }
    nav.classList.toggle('past', !visible);
    search.hidden = visible;
    top.hidden = visible;
  }
  updateNavigation();
  window.addEventListener('scroll', updateNavigation, {passive:true});
  window.addEventListener('resize', updateNavigation);
  top.onclick = e => {
    e.preventDefault();
    window.scrollTo({top:0, behavior:reduced.matches ? 'instant' : 'smooth'});
    hero.querySelector('input').focus({preventScroll:true});
  };
})();
