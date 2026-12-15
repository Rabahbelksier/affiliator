import { Platform } from "react-native";

const WEB_BROWSER_TOP_PADDING = 12;
const WEB_STANDALONE_TOP_INSET = 67;
const NATIVE_MINIMUM_TOP_INSET = 14;

export function getTopContentPadding(safeAreaTop: number): number {
  if (Platform.OS !== "web") {
    return Math.max(safeAreaTop, NATIVE_MINIMUM_TOP_INSET);
  }

  const isStandaloneWebApp =
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(display-mode: standalone)").matches;

  return isStandaloneWebApp
    ? Math.max(safeAreaTop, WEB_STANDALONE_TOP_INSET)
    : WEB_BROWSER_TOP_PADDING;
}
