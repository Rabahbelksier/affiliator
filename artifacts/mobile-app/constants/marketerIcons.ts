type MarketerIconContext = {
  (key: string): number;
  keys(): string[];
};

const iconContext = (require as unknown as {
  context: (
    directory: string,
    recursive: boolean,
    filter: RegExp,
  ) => MarketerIconContext;
}).context("../assets/images/marketer-icons", false, /\.png$/);

const availableIcons = new Set(iconContext.keys());

export function getMarketerIconSource(
  modirateurId: string,
  fallbackModirateurId: string,
): number {
  const key = `./${modirateurId}.png`;
  if (availableIcons.has(key)) return iconContext(key);

  const fallbackKey = `./${fallbackModirateurId}.png`;
  if (availableIcons.has(fallbackKey)) {
    if (__DEV__) {
      console.warn(
        `Missing marketer icon "${modirateurId}.png"; using "${fallbackModirateurId}.png".`,
      );
    }
    return iconContext(fallbackKey);
  }

  throw new Error(
    `Missing marketer icons "${modirateurId}.png" and "${fallbackModirateurId}.png" in assets/images/marketer-icons.`,
  );
}
