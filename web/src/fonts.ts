// The bundled fonts (woff2 copies of the desktop's OFL fonts, public/assets/fonts/,
// written by scripts/export_web_assets.py), registered from their manifest.
import assets from "../public/assets/assets.json";

export function assetURL(file: string): string {
  return new URL(`assets/${file}`, document.baseURI).href;
}

/** Registers every font and waits for them (the canvas needs them before drawing text). */
export async function loadFonts(): Promise<void> {
  const loading = assets.fonts.map(async (font) => {
    const face = new FontFace(font.family, `url("${assetURL(font.file)}") format("woff2")`, {
      weight: String(font.weight),
      style: font.style,
      display: "swap",
    });
    document.fonts.add(face);
    try {
      await face.load();
    } catch {
      // The interface still works in the browser's own font.
    }
  });
  await Promise.all(loading);
}
