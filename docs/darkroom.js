// Studio film samples are pre-rendered locally. No analytics or image uploads.
(() => {
  const viewer = document.getElementById('lab');
  const slider = viewer.querySelector('input');
  const photo = viewer.querySelector('.print');
  const title = viewer.querySelector('output');
  const buttons = [...viewer.querySelectorAll('button')];
  const split = () => {
    slider.parentElement.style.setProperty('--split', `${slider.value}%`);
    slider.setAttribute('aria-valuetext', `${title.textContent} ${slider.value}%`);
  };
  slider.addEventListener('input', split);
  split();
  // Change the active look synchronously. The browser keeps displaying the
  // previous frame until the latest source is ready and supersedes stale loads.
  for (const button of buttons) {
    button.addEventListener('click', () => {
      photo.src = button.dataset.print;
      photo.alt = title.textContent = button.textContent;
      for (const option of buttons) option.setAttribute('aria-pressed', String(option === button));
      split();
    });
  }
  // Keep bookmarks into the previous documentation working even when collapsed.
  function restoreAnchor() {
    const id = location.hash.slice(1);
    const target = document.getElementById(id === 'alpha10' ? 'download' : id);
    if (!target) return;
    const block = target.closest('details.blk');
    if (block) block.open = true;
    if (block || id === 'alpha10') target.scrollIntoView();
  }
  window.addEventListener('hashchange', restoreAnchor);
  restoreAnchor();
})();
