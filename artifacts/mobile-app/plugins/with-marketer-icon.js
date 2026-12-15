const fs = require("node:fs");
const path = require("node:path");

const appRoot = path.resolve(__dirname, "..");
const marketerConfigPath = path.join(appRoot, "constants", "marketerConfig.ts");

function getMarketerIconPath() {
  const source = fs.readFileSync(marketerConfigPath, "utf8");
  const match = source.match(/MODIRATEUR_ID\s*:\s*["']([^"']+)["']/);
  if (!match) {
    throw new Error(
      `Could not read MODIRATEUR_ID from ${path.relative(appRoot, marketerConfigPath)}.`,
    );
  }

  const modirateurId = match[1];
  if (!/^[A-Za-z0-9_-]+$/.test(modirateurId)) {
    throw new Error(`Invalid MODIRATEUR_ID "${modirateurId}" for marketer icon selection.`);
  }

  const iconPath = `./assets/images/marketer-icons/${modirateurId}.png`;
  if (!fs.existsSync(path.join(appRoot, iconPath))) {
    throw new Error(
      `Missing marketer icon for MODIRATEUR_ID "${modirateurId}". Expected ${iconPath}.`,
    );
  }

  return iconPath;
}

module.exports = (config) => {
  const iconPath = getMarketerIconPath();
  return {
    ...config,
    icon: iconPath,
    web: {
      ...config.web,
      favicon: iconPath,
    },
  };
};
