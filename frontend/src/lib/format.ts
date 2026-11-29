import type { KeyData, Output, Slot, SlotState } from "./types";

export const LAYER_NAMES: Record<number, string> = {
  0: "Basis",
  1: "Umlaute",
  2: "Symbole",
  3: "Zahlen",
  4: "Navigation",
  5: "Maus",
  6: "F-Tasten/Media",
  7: "Code & CLI",
  8: "Fenster",
  9: "Klammern",
  10: "Edit",
  11: "System",
};

export const STATE_LABEL: Record<SlotState, string> = {
  tap: "Tap",
  hold: "Hold",
  double_tap: "Double-Tap",
  tap_hold: "Tap-Hold",
};

export const KIND_LABEL: Record<string, string> = {
  basic: "Normale Taste",
  tapdance: "Tap-Dance",
  layertap: "Layer-Tap (LT)",
  modtap: "Mod-Tap (MT)",
  layer: "Layer-Taste",
  macro: "Macro",
  transparent: "Transparent (KC_TRNS)",
  none: "Keine Funktion (KC_NO)",
  other: "Sonderfunktion",
};

const FINGER: Record<string, string> = {
  pinky: "kleiner Finger",
  ring: "Ringfinger",
  middle: "Mittelfinger",
  index: "Zeigefinger",
  thumb: "Daumen",
};
const ROW: Record<string, string> = {
  top: "obere Reihe",
  home: "Home-Row",
  bottom: "untere Reihe",
  thumb: "Daumenreihe",
};

export const fingerLabel = (f: string) => FINGER[f] ?? f;
export const rowLabel = (r: string) => ROW[r] ?? r;

// Gut unterscheidbare Farbtöne für die Layer (hsl-Hue).
const LAYER_HUES = [215, 35, 350, 140, 195, 280, 20, 165, 55, 305, 0, 250, 90, 120, 180, 330];
export const layerHue = (n: number) => LAYER_HUES[n % LAYER_HUES.length];

export function slot(key: KeyData, state: SlotState): Slot | undefined {
  return key.slots.find((s) => s.state === state);
}

/** Anzeigetext einer Ausgabe; Leerzeichen sichtbar machen. */
export function show(o: Output | undefined): string {
  if (!o) return "";
  if (o.kind === "char" && o.text === " ") return "Space";
  return o.label;
}

const MOD_SYMBOL: [RegExp, string][] = [
  [/Ctl\+/g, "⌃"],
  [/Sft\+/g, "⇧"],
  [/AltGr\+/g, "AltGr "],
  [/Alt\+/g, "⌥"],
  [/Gui\+/g, "◆"],
];

/** Kompakte Tastenbeschriftung: Shortcuts mit Modifier-Symbolen (⌃ ⇧ ⌥ ◆). */
export function keyLabel(o: Output | undefined): string {
  const s = show(o);
  if (o?.kind !== "shortcut") return s;
  return MOD_SYMBOL.reduce((acc, [re, sym]) => acc.replace(re, sym), s);
}

export function describeOutput(o: Output): string {
  switch (o.kind) {
    case "char":
      return `Zeichen ${JSON.stringify(o.text)}`;
    case "dead":
      return `Tottaste ${o.dead} – Literal erst mit Folgezeichen (+Space = ${o.text})`;
    case "layer":
      return `Layer ${o.layer} (${o.layer_op})`;
    case "macro":
      return `Macro M${o.macro}: ${JSON.stringify(o.label)}${o.uncertain ? " (unsicher)" : ""}`;
    case "modifier":
      return `Modifier ${o.label}`;
    case "shortcut":
      return `Tastenkombination ${o.label}`;
    default:
      return o.detail ? `${o.label} (${o.detail})` : o.label;
  }
}
