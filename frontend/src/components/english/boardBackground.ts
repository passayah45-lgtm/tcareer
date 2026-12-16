export const boardBackgrounds = {
  white: { label: "White", color: "#ffffff" },
  blue: { label: "Pale blue", color: "#eaf4ff" },
  cream: { label: "Pale cream", color: "#fff6dc" },
} as const;
export type BoardBackground = keyof typeof boardBackgrounds;
export function boardColor(background?: BoardBackground) {
  return boardBackgrounds[background ?? "white"]?.color ?? boardBackgrounds.white.color;
}
