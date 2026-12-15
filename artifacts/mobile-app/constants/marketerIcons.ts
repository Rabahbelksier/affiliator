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

export function getMarketerIconSource(modirateurId: string): number {
  const key = `./${modirateurId}.png`;
  if (!availableIcons.has(key)) {
    throw new Error(
      `Missing marketer icon "${modirateurId}.png" in assets/images/marketer-icons.`,
    );
  }
  return iconContext(key);
}
