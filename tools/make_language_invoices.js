/**
 * Draws the sample invoices in krafikov_account_bill_agent/tests/invoices: one PDF and one image per
 * language, from the JSON file of that language.
 *
 * A browser draws them, because scripts such as Arabic, Tamil and Myanmar need text shaping. All
 * companies and numbers are invented.
 *
 * Usage: node tools/make_language_invoices.js FONTS_DIR
 * FONTS_DIR holds the npm packages @fontsource/noto-sans* (SIL Open Font License). Needs Playwright.
 */
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");

const TARGET = path.join(__dirname, "../krafikov_account_bill_agent/tests/invoices");
const FONTS = {
    "noto-sans": "Noto Sans",
    "noto-sans-arabic": "Noto Sans Arabic",
    "noto-sans-ethiopic": "Noto Sans Ethiopic",
    "noto-sans-sc": "Noto Sans SC",
    "noto-sans-myanmar": "Noto Sans Myanmar",
    "noto-sans-tamil": "Noto Sans Tamil",
};

const escape = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const block = (items) => items.map(escape).join("<br>");
const rows = (items, tag = "td") =>
    items
        .map((row) => `<tr>${row.map((cell) => `<${tag}>${escape(cell)}</${tag}>`).join("")}</tr>`)
        .join("");

function fontFaces(folder) {
    return Object.keys(FONTS)
        .map((name) => {
            const source = path.resolve(folder, name);
            const css = fs.readFileSync(path.join(source, "400.css"), "utf8");
            return css.replaceAll("url(./", `url(${pathToFileURL(source)}/`);
        })
        .join("\n");
}

function makePage(lang, printed, fonts) {
    const families = Object.values(FONTS).map((name) => `"${name}"`).join(", ");
    return `<!DOCTYPE html><html lang="${lang}" dir="${lang === "ar" ? "rtl" : "ltr"}">
<meta charset="utf-8"><title>${escape(printed.title)}</title>
<style>${fonts}
body { font: 13px ${families}, sans-serif; margin: 40px; }
h1 { font-size: 24px; font-weight: normal; }
.parties { display: flex; justify-content: space-between; margin-bottom: 24px; line-height: 1.8; }
.info { line-height: 1.8; }
table { width: 100%; border-collapse: collapse; margin: 24px 0; }
th, td { border-bottom: 1px solid #999; padding: 7px; text-align: start; font-weight: normal; }
.totals { width: 55%; margin-inline-start: auto; }</style>
<h1>${escape(printed.title)}</h1>
<div class="parties"><div>${block(printed.vendor)}</div><div>${block(printed.buyer)}</div></div>
<div class="info">${block(printed.info)}</div>
<table>${rows([printed.head], "th")}${rows(printed.lines)}</table>
<table class="totals">${rows(printed.totals)}</table>
<p>${escape(printed.footer)}</p></html>`;
}

async function main() {
    const fonts = fontFaces(process.argv[2]);
    const browser = await chromium.launch();
    const page = await browser.newPage({ viewport: { width: 800, height: 760 } });
    for (const file of fs.readdirSync(TARGET).filter((name) => name.endsWith(".json"))) {
        const lang = path.basename(file, ".json");
        const { printed } = JSON.parse(fs.readFileSync(path.join(TARGET, file), "utf8"));
        const source = path.join(TARGET, `${lang}.html`);
        fs.writeFileSync(source, makePage(lang, printed, fonts));
        await page.goto(pathToFileURL(source).href);
        await page.evaluate(() => document.fonts.ready.then(() => true));
        await page.screenshot({ path: path.join(TARGET, `${lang}.png`) });
        await page.pdf({ path: path.join(TARGET, `${lang}.pdf`), format: "A4" });
        fs.unlinkSync(source);
    }
    await browser.close();
}

main();
