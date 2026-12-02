// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 El Rey Puercoespín (github.com/rey-puercoespin)
// Bündiges Raster ("justified layout") wie bei Google Fotos.
// Eingabe: Seitenverhältnisse, Containerbreite, Ziel-Zeilenhöhe, Abstand.
// Ausgabe: Zeilen mit Höhe und ganzzahligen Breiten, die exakt die Breite füllen.

export function justify(aspects, width, target, gap) {
  const rows = [];
  let row = [];
  let sum = 0;
  const maxH = target * 1.6;

  const close = (height, fill) => {
    const h = Math.max(1, Math.round(height));
    let widths = row.map((a) => a * height);
    if (fill) {
      // Rundungsreste auf die Kacheln verteilen, damit die Zeile exakt passt
      const avail = width - gap * (row.length - 1);
      widths = widths.map(Math.floor);
      let rest = avail - widths.reduce((s, w) => s + w, 0);
      for (let i = 0; rest > 0; i = (i + 1) % widths.length, rest--) widths[i]++;
    } else {
      widths = widths.map(Math.round);
    }
    rows.push({ height: h, widths });
    row = [];
    sum = 0;
  };

  for (const a of aspects) {
    row.push(a);
    sum += a;
    const rowWidth = sum * target + gap * (row.length - 1);
    if (rowWidth >= width) {
      const h = (width - gap * (row.length - 1)) / sum;
      close(h, true);
    }
  }
  if (row.length) {
    // letzte Zeile: Zielhöhe, nicht strecken (außer wenn sie fast voll ist)
    const hFull = (width - gap * (row.length - 1)) / sum;
    if (hFull <= target * 1.15) close(hFull, true);
    else close(Math.min(target, maxH), false);
  }
  return rows;
}
