// Copies the Latin woff2 files the UI uses into ../dist/assets/fonts (OFL-licensed, from @fontsource).
const fs = require("fs");
const path = require("path");

const out = path.join(__dirname, "..", "dist", "assets", "fonts");
fs.mkdirSync(out, { recursive: true });
const wanted = [
  ["inter", [300, 400, 500, 600, 700, 800]],
  ["jetbrains-mono", [400, 500, 600, 700]],
];
for (const [family, weights] of wanted) {
  for (const w of weights) {
    const name = `${family}-latin-${w}-normal.woff2`;
    fs.copyFileSync(path.join(__dirname, "node_modules", "@fontsource", family, "files", name), path.join(out, name));
  }
  const license = path.join(__dirname, "node_modules", "@fontsource", family, "LICENSE");
  if (fs.existsSync(license)) fs.copyFileSync(license, path.join(out, `${family}-LICENSE.txt`));
}
console.log("fonts copied to", out);
