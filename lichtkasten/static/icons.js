// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Eigene, einfache Symbole (24×24, aus Linien und Grundformen gezeichnet).
const S = (d) => `<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${d}</g>`;

export const ICON = {
  menu: S('<path d="M4 6h16M4 12h16M4 18h16"/>'),
  home: S('<path d="M4 11l8-7 8 7M6 9.5V20h12V9.5M10 20v-5h4v5"/>'),
  grid: S('<rect x="4" y="4" width="6" height="6" rx="1"/><rect x="14" y="4" width="6" height="6" rx="1"/><rect x="4" y="14" width="6" height="6" rx="1"/><rect x="14" y="14" width="6" height="6" rx="1"/>'),
  sort: S('<path d="M4 7h16M4 12h11M4 17h6"/>'),
  search: S('<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>'),
  timeline: S('<path d="M3 12h18"/>') + '<circle cx="7" cy="12" r="2.2" fill="currentColor"/><circle cx="13" cy="12" r="2.2" fill="currentColor"/><circle cx="18" cy="12" r="2.2" fill="currentColor"/>',
  map: S('<path d="M3 6.5l6-2.5 6 2.5 6-2.5v13.5l-6 2.5-6-2.5-6 2.5z"/><path d="M9 4v13.5M15 6.5V20"/>'),
  settings: S('<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="2.4" fill="var(--bg, #fff)"/><circle cx="15" cy="17" r="2.4" fill="var(--bg, #fff)"/>'),
  folder: S('<path d="M3 7.5A1.5 1.5 0 0 1 4.5 6H9l2 2h8.5A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/>'),
  chevron: S('<path d="M9 6l6 6-6 6"/>'),
  motion: '<circle cx="12" cy="12" r="3.2" fill="currentColor"/>' + S('<circle cx="12" cy="12" r="8" stroke-dasharray="3.2 2.6"/>'),
  sphere: S('<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="9" ry="3.6"/><ellipse cx="12" cy="12" rx="3.6" ry="9"/>'),
  series: S('<rect x="7" y="3" width="14" height="11" rx="1.5"/><path d="M4 7v10.5A1.5 1.5 0 0 0 5.5 19H17"/>'),
  pano: S('<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M5 15.5l4-4 3 3 3-3.5 4 4.5"/>'),
  play: '<polygon points="8,5 19,12 8,19" fill="currentColor"/>',
  close: S('<path d="M6 6l12 12M18 6L6 18"/>'),
  prev: S('<path d="M15 6l-6 6 6 6"/>'),
  next: S('<path d="M9 6l6 6-6 6"/>'),
  info: S('<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/>') + '<circle cx="12" cy="7.6" r="1.3" fill="currentColor"/>',
  download: S('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>'),
  fullscreen: S('<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'),
  autorotate: S('<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4v4.5H15"/>'),
  best: S('<path d="M12 3.5l2.5 5.3 5.8.6-4.3 4 1.2 5.8L12 16.3l-5.2 2.9L8 13.4l-4.3-4 5.8-.6z"/>'),
  save: S('<path d="M12 15V4M8 8l4-4 4 4M5 13v6.5h14V13"/>'),
  up: S('<path d="M19 12H5M11 6l-6 6 6 6"/>'),
  rotL: S('<path d="M6 8.2A7.5 7.5 0 1 1 4.5 13"/><path d="M5 3.5v5h5"/>'),
  rotR: S('<path d="M18 8.2A7.5 7.5 0 1 0 19.5 13"/><path d="M19 3.5v5h-5"/>'),
  plus: S('<path d="M12 5v14M5 12h14"/>'),
  minus: S('<path d="M5 12h14"/>'),
};

export function icon(name) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("aria-hidden", "true");
  s.innerHTML = ICON[name] || "";
  return s;
}

// <svg data-icon="name"> im HTML füllen
export function fillIcons(root = document) {
  for (const s of root.querySelectorAll("svg[data-icon]")) {
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("aria-hidden", "true");
    s.innerHTML = ICON[s.dataset.icon] || "";
  }
}
