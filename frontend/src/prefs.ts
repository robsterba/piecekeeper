/** Per-device UI preferences (localStorage, like the collection view choice):
 * the Quick Add page shows the panels the puzzler actually uses. */

export type QuickAddMode = "both" | "url" | "scan";

const QUICK_ADD_KEY = "piecekeeper-quick-add";

export function getQuickAddMode(): QuickAddMode {
  const saved = window.localStorage.getItem(QUICK_ADD_KEY);
  return saved === "url" || saved === "scan" ? saved : "both";
}

export function setQuickAddMode(mode: QuickAddMode): void {
  window.localStorage.setItem(QUICK_ADD_KEY, mode);
}
