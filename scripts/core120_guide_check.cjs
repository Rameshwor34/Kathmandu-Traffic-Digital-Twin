// Headless integration check for the Pages city guide. Usage in docs/Core120Guide.md.
const {chromium} = require('playwright-core')
const assert = require('node:assert/strict')
const path = require('node:path')
const target = new URL(process.argv[2])
const preview = process.argv.includes('--preview')
const out = path.resolve(__dirname, '../.ktdt_cache/core120/web/previews/Route.jpg')
async function ready(page) {
  await page.waitForFunction(()=>document.querySelector('#links')?.textContent==='279',null,{timeout:60000})
  assert.equal(await page.locator('#length').innerText(),'7.69 km')
  assert.equal(await page.locator('#to').inputValue(),'Boudhanath')
}
async function run() {
  const browser = await chromium.launch({channel:'chrome',headless:true})
  try {
    if (preview) {
      const map = await browser.newPage({viewport:{width:1250,height:850},deviceScaleFactor:1280/900})
      await map.goto(new URL('map/',target).href)
      await ready(map)
      await map.evaluate(()=>document.fonts.ready)
      await map.locator('#map').screenshot({path:out,quality:91})
      await map.close()
      if (process.argv.includes('--preview-only')) return
    }
    for (const width of [1440,390,320]) {
      const page = await browser.newPage({viewport:{width,height:width<500?820:900},isMobile:width<500,hasTouch:width<500})
      const errors=[]
      page.on('pageerror',e=>errors.push(String(e)))
      page.on('response',r=>{if(r.status()>=400)errors.push(r.url()+' '+r.status())})
      await page.goto(target.href)
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
      await page.waitForFunction(()=>document.querySelector('video')?.readyState>=1)
      assert.deepEqual(await page.locator('video').evaluate(v=>[v.videoWidth,v.videoHeight,v.duration]),[1280,720,25])
      const images = await page.locator('img').evaluateAll(imgs=>Promise.all(imgs.map(async img=>{
        img.loading='eager'
        await img.decode()
        return img.naturalWidth
      })))
      assert.deepEqual(images,[1280,...Array(8).fill(1600)])
      const chapters=page.locator('#chapter button')
      assert.equal(await chapters.count(),5)
      for (let i=0;i<5;i++) {
        await chapters.nth(i).click()
        await page.waitForFunction(i=>{
          const v=document.querySelector('video')
          return !v.paused&&!v.seeking&&v.currentTime>i*5+.05&&v.currentTime<i*5+4.95&&
            document.querySelectorAll('#chapter button')[i].classList.contains('active')
        },i,{timeout:30000})
        await page.locator('video').evaluate(v=>v.pause())
      }
      assert.equal(await page.locator('a[href="../unity/"]').count(),1)
      await page.locator('.hero a[href="map/"]').click()
      await ready(page)
      await page.locator('#swap').click()
      assert.equal(await page.locator('#from').inputValue(),'Boudhanath')
      const reverse=await page.locator('#length').innerText()
      await page.locator('#from').fill('ठमेल')
      await page.locator('#results li').first().click()
      assert.equal(await page.locator('#from').inputValue(),'Thamel')
      await page.locator('#play').click()
      await page.waitForFunction(()=>Number(document.querySelector('#progress').value)>0)
      assert.deepEqual(errors,[])
      console.log(width,'passed. Boudhanath to Patan',reverse)
      await page.close()
    }
  } finally {await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
