import type { KeyData, Output, Slot, SlotState } from "./types";

export const LAYER_NAMES: Record<number, string> = {
  0: "Base",
  1: "Umlauts",
  2: "Symbols",
  3: "Numbers",
  4: "Navigation",
  5: "Mouse",
  6: "F keys/Media",
  7: "Code & CLI",
  8: "Windows",
  9: "Brackets",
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
  basic: "Plain key",
  tapdance: "Tap dance",
  layertap: "Layer-Tap (LT)",
  modtap: "Mod-Tap (MT)",
  layer: "Layer key",
  macro: "Macro",
  transparent: "Transparent (KC_TRNS)",
  none: "No function (KC_NO)",
  other: "Special function",
};

const FINGER: Record<string, string> = {
  pinky: "pinky",
  ring: "ring finger",
  middle: "middle finger",
  index: "index finger",
  thumb: "thumb",
};
const ROW: Record<string, string> = {
  top: "top row",
  home: "home row",
  bottom: "bottom row",
  thumb: "thumb row",
};

export const fingerLabel = (f: string) => FINGER[f] ?? f;
export const rowLabel = (r: string) => ROW[r] ?? r;

// Easily distinguishable hues for the layers (hsl hue).
const LAYER_HUES = [215, 35, 350, 140, 195, 280, 20, 165, 55, 305, 0, 250, 90, 120, 180, 330];
export const layerHue = (n: number) => LAYER_HUES[n % LAYER_HUES.length];

export function slot(key: KeyData, state: SlotState): Slot | undefined {
  return key.slots.find((s) => s.state === state);
}

/** Display text of an output; makes a space visible. */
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

/** Compact key label: shortcuts with modifier symbols (⌃ ⇧ ⌥ ◆). */
export function keyLabel(o: Output | undefined): string {
  const s = show(o);
  if (o?.kind !== "shortcut") return s;
  return MOD_SYMBOL.reduce((acc, [re, sym]) => acc.replace(re, sym), s);
}

export function describeOutput(o: Output): string {
  switch (o.kind) {
    case "char":
      return `Character ${JSON.stringify(o.text)}`;
    case "dead":
      return `Dead key ${o.dead} – literal only with a following character (+Space = ${o.text})`;
    case "layer":
      return `Layer ${o.layer} (${o.layer_op})`;
    case "macro":
      return `Macro M${o.macro}: ${JSON.stringify(o.label)}${o.uncertain ? " (uncertain)" : ""}`;
    case "modifier":
      return `Modifier ${o.label}`;
    case "shortcut":
      return `Shortcut ${o.label}`;
    default:
      return o.detail ? `${o.label} (${o.detail})` : o.label;
  }
}
