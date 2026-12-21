import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'
import { preview } from 'vite'

const server = await preview({preview: {host:'127.0.0.1', port:4189, strictPort:true}})
let browser
try {
  browser = await chromium.launch({channel:'chrome'})
  for (const width of [390,1440]) {
    const page = await browser.newPage({viewport:{width,height:900}, reducedMotion:'reduce'})
    page.setDefaultTimeout(8000)
    const errors = []
    page.on('pageerror', e => errors.push(e.message))
    const base = 'http://127.0.0.1:4189/deep_guard/'
    await page.goto(base)
    await page.getByLabel('Next image').click()
    await page.getByText('See sample report').click()
    await page.locator('dialog[open]').waitFor()
    await page.keyboard.press('Escape')
    await page.getByText('Analyze an image').click()
    await page.locator('#email').waitFor()
    await page.route('**/api/v1/auth/me', route => route.fulfill({json:{data:{name:'Test'}}}))
    await page.route('**/api/v1/health/', route => route.fulfill({json:{
      models:{efficientnet_b0:'loaded',convnext_tiny:'missing',srm_noise_cnn:'loaded'}
    }}))
    await page.evaluate(() => localStorage.setItem('dg_token','mock'))
    await page.reload()
    await page.goto(base+'#/dashboard/analyze')
    await page.getByText(/2 of 3 visual detectors ready/).waitFor()
    await page.setInputFiles('input[type=file]', 'public/samples/0.webp')
    await page.getByRole('checkbox').check()
    await page.selectOption('#analysis-mode', 'metadata')
    assert.equal(await page.getByRole('checkbox').count(), 0)
    assert.equal(await page.evaluate(()=>document.body.scrollWidth), width)
    assert.deepEqual(errors, [])
    console.log('Passed homepage, auth redirect and upload controls at', width)
    await page.close()
  }
} finally {
  await browser?.close()
  await server.close()
}
