// What the film adds over the page: a pointer that can be followed, and the caption.
(() => {
  const start = () => {
    const host = document.documentElement.appendChild(document.createElement('div'));
    host.style.cssText = 'position:fixed;inset:0;z-index:2147483647;pointer-events:none';
    const root = host.attachShadow({ mode: 'open' });
    root.innerHTML = `<svg width="26" height="26" viewBox="0 0 26 26"><path d="M4 2l17 10-7.5 1.6L10 21z"/></svg><p></p>`;
    const [pointer, caption] = root.children;
    pointer.style.cssText =
      'position:absolute;left:0;top:0;fill:#111827;stroke:#fff;stroke-width:1.6;opacity:0;' +
      'filter:drop-shadow(0 2px 4px #0005);transition:transform .55s cubic-bezier(.3,.1,.2,1),opacity .2s';
    caption.style.cssText =
      'position:absolute;left:50%;bottom:34px;margin:0;padding:14px 28px;border-radius:18px;opacity:0;' +
      'background:#0f172aeb;color:#fff;font:600 23px/1.35 Geist,system-ui,sans-serif;white-space:nowrap;' +
      'transform:translate(-50%,8px);transition:opacity .3s,transform .3s;box-shadow:0 12px 40px #0004';
    window.film = {
      point(x, y) {
        pointer.style.opacity = 1;
        pointer.style.transform = `translate(${x}px,${y}px)`;
      },
      touch: () => pointer.animate([{ scale: 1 }, { scale: 0.75 }, { scale: 1 }], 220),
      say(text) {
        caption.textContent = text;
        caption.style.opacity = text ? 1 : 0;
        caption.style.transform = `translate(-50%,${text ? 0 : 8}px)`;
      },
    };
  };
  if (document.documentElement) start();
  else addEventListener('DOMContentLoaded', start);
})();
