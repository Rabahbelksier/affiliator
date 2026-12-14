import type { TextStyle } from "react-native";

type TextDirection = "rtl" | "ltr";

const RTL_TEXT_PATTERN = /[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFF]/;
const LTR_TEXT_PATTERN =
  /[A-Za-z\u00C0-\u02AF\u0370-\u058F\u0900-\u1FFF\u2C00-\uD7FF\uF900-\uFAFF]/;

export function getTextDirection(text: string | null | undefined): TextDirection {
  if (!text) return "ltr";

  const firstRtlIndex = text.search(RTL_TEXT_PATTERN);
  const firstLtrIndex = text.search(LTR_TEXT_PATTERN);

  return firstRtlIndex >= 0 && (firstLtrIndex < 0 || firstRtlIndex < firstLtrIndex)
    ? "rtl"
    : "ltr";
}

export function getContentTextStyle(
  text: string | null | undefined,
): Pick<TextStyle, "textAlign" | "writingDirection"> {
  const direction = getTextDirection(text);
  return {
    textAlign: direction === "rtl" ? "right" : "left",
    writingDirection: direction,
  };
}
