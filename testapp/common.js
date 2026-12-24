// Shared by every page. The live strip repaints every frame so the screencast has real load.
window.S = {clicks: [], deleted: []};
addEventListener('DOMContentLoaded', () => {
  const c = document.querySelector('#live'), x = c.getContext('2d');
  (function draw(t) {
    x.fillStyle = '#eef1f5'; x.fillRect(0, 0, 120, 20); x.fillStyle = '#5b8def';
    for (let i = 0; i < 24; i++) { const h = 3 + 8 * (1 + Math.sin(t / 300 + i / 2)); x.fillRect(i * 5, 20 - h, 3, h); }
    requestAnimationFrame(draw);
  })(0);
});
const say = t => document.querySelector('#status').textContent = t;
