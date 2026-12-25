const FAVICON_SERVICE = 'https://www.google.com/s2/favicons?domain=';
const FAVICON_SIZE_PX = 128;
const GENERIC_FAVICON_MAX_WIDTH_PX = 16;
function rkMatchRegistry(registry, text) {
  const lower = String(text || '').toLowerCase();
  if (!lower) return null;
  const row = registry.find((entry) => entry.pattern.test(lower));
  return row ? row.domain : null;
}
function rkResolveMerchant(text) {
  return rkMatchRegistry(RK_MERCHANTS, text);
}
function rkResolveBrand(text) {
  return rkMatchRegistry(RK_BRANDS, text);
}
function rkExtractDomain(item) {
  const sender = item.expediteur;
  const ownDomain = item.domaine;
  const headline = (item.titre || '') + ' ' + (item.meta || '');
  return rkResolveBrand(sender) || ownDomain || rkResolveBrand(headline) || null;
}
function rkImg(domain) {
  const image = el('img');
  image.alt = '';
  image.decoding = 'async';
  image.referrerPolicy = 'no-referrer';
  image.src = rkRenderBrandIcon(domain);
  image.addEventListener('load', () => {
    if (
      domain !== 'whatsapp.com' &&
      image.naturalWidth &&
      image.naturalWidth <= GENERIC_FAVICON_MAX_WIDTH_PX &&
      image.onerror
    )
      image.onerror();
  });
  return image;
}
function rkRowPicture(domain, icon) {
  if (!domain) return { picture: icon, logo: false };
  const image = rkImg(domain);
  image.onerror = () => {
    const box = image.closest('.rk-a-logo');
    if (box) box.classList.remove('rk-a-logo');
    image.replaceWith(createIcon(icon));
  };
  return { picture: image, logo: true };
}
function rkLogo(domain, name, className, fallbackIcon) {
  const mark = el('span', 'rk-marque' + (className ? ' ' + className : ''));
  const image = rkImg(domain);
  image.onerror = () => {
    image.remove();
    mark.classList.add('sans');
    if (typeof createIcon === 'function' && fallbackIcon) {
      mark.appendChild(createIcon(fallbackIcon));
    } else {
      mark.textContent = String(name || domain)
        .trim()
        .charAt(0)
        .toUpperCase();
    }
  };
  mark.appendChild(image);
  mark.title = name || domain;
  return mark;
}
