// Uses the frontend's dev dependency and a local Chrome installation.
const fs = require("node:fs")
const path = require("node:path")
const { chromium } = require(require.resolve("playwright-core", {paths:[path.join(__dirname, "../../frontend")]}))
const dir = path.join(__dirname, "../data/benchmark")

async function capture() {
  const browser = await chromium.launch({channel: "chrome"})
  try {
    const page = await browser.newPage({viewport:{width:1024, height:768}})
    for (const item of require("./manifest.json")) {
      if (item.split !== "test") continue
      const file = path.join(dir, item.file)
      const mime = item.ai ? "png" : "jpeg"
      const uri = "data:image/" + mime + ";base64," + fs.readFileSync(file).toString("base64")
      await page.setContent('<body style="margin:0;background:#222"><img style="width:100%;height:100%;object-fit:contain" src="'+uri+'"></body>')
      await page.evaluate(() => document.images[0].decode())
      await page.screenshot({path:file+".png"})
    }
  } finally {
    await browser.close()
  }
}
capture().catch(err => { console.error(err); process.exitCode = 1 })
