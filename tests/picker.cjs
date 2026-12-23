// Optional browser checks. Serve only local fixtures, including simulated phone motion.
const {test, before, after} = require('node:test')
const assert = require('node:assert/strict')
const path = require('node:path')
const {chromium} = require('playwright')
const site = path.join(__dirname, '../src/site')
let browser
before(async () => { browser = await chromium.launch({channel:process.env.BROWSER_CHANNEL}) })
after(async () => { await browser?.close() })

async function catalog(t, {secure = true, records, reducedMotion = 'reduce'} = {}) {
  const page = await browser.newPage({hasTouch:true, isMobile:true, viewport:{width:390,height:844}, reducedMotion})
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  t.after(async () => { await page.close(); assert.deepEqual(errors,[]) })
  page.setDefaultTimeout(3500)
  await page.route('**/*', route => {
    const url = new URL(route.request().url()).pathname
    if (url === '/collection.json' && records) return route.fulfill({json:{records}})
    const file = {'/':'index.html','/app.js':'app.js','/style.css':'style.css','/collection.json':'sample.json'}[url]
    return file ? route.fulfill({path:path.join(site,file)}) : route.abort()
  })
  await page.goto((secure ? 'https' : 'http')+'://catalog.test/')
  await page.waitForSelector('main .record')
  return page
}

test('filter by style, decade and year, including single and empty pools', async t => {
  const p = await catalog(t)
  await p.selectOption('#style','Art Pop')
  assert.equal(await p.locator('main .record').count(),2)
  assert.deepEqual(await p.locator('#genre option:enabled').allTextContents(),['All genres','Electronic','Pop'])
  await p.selectOption('#year','1980s')
  await p.click('#pick')
  assert.equal(await p.textContent('#album'),'Hounds of Love')
  assert.ok(await p.isHidden('#turntable'))
  assert.ok(await p.isHidden('#again'))
  await p.click('#closeBtn')
  await p.selectOption('#year','2001')
  await p.selectOption('#genre','Electronic')
  assert.deepEqual(await p.locator('main b').allTextContents(),['Vespertine'])
  await p.fill('#q','no such record')
  assert.ok(await p.isDisabled('#pick'))
  await p.click('#reset')
  assert.equal(await p.locator('main .record').count(),10)
})

test('the label lands on the winner, repeat avoids it, and closing stops the spin', async t => {
  const p = await catalog(t,{reducedMotion:'no-preference'})
  await p.selectOption('#genre','Jazz')
  await p.click('#pick')
  await p.waitForSelector('#turntable')
  await p.waitForTimeout(1150)
  const label = await p.getAttribute('#label .art','data-index')
  await p.waitForSelector('#album')
  assert.equal(await p.getAttribute('article .art','data-index'),label)
  const title = await p.textContent('#album')
  assert.ok(['Blue Train','Saxophone Colossus'].includes(title))
  await p.click('#related button')
  await p.click('#back')
  await p.click('#again')
  await p.waitForSelector('#album')
  assert.notEqual(await p.textContent('#album'),title)
  await p.click('#again')
  await p.keyboard.press('Escape')
  await p.waitForTimeout(1750)
  assert.ok(await p.isHidden('dialog'))
})

test('catalog without styles or release dates still works', async t => {
  const p = await catalog(t,{records:[{artist:'A',title:'B',year:''}]})
  for (const id of ['#years','#styles','#genres']) assert.ok(await p.isHidden(id))
  await p.click('#pick')
  assert.equal(await p.textContent('#album'),'B')
})

async function shake(p, values) {
  await p.evaluate(async values => {
    for (const x of values) {
      const event = new Event('devicemotion')
      event.acceleration = {x,y:0,z:0}
      window.dispatchEvent(event)
      await new Promise(resolve => setTimeout(resolve,85))
    }
  },values)
}

test('shake is opt-in, uses the filtered pool and ignores bumps and repeats', async t => {
  const p = await catalog(t)
  await p.evaluate(() => { DeviceMotionEvent.requestPermission = async () => 'granted' })
  await shake(p,[19,-19,19])
  assert.ok(await p.isHidden('dialog'))
  await p.click('#shake')
  await p.selectOption('#style','Hard Bop')
  await shake(p,[19,0,0])
  assert.ok(await p.isHidden('dialog'))
  await shake(p,[19,-19,19])
  const title = await p.textContent('#album')
  assert.ok(['Blue Train','Saxophone Colossus'].includes(title))
  await shake(p,[19,-19,19])
  assert.equal(await p.textContent('#album'),title)
  await p.click('#closeBtn')
  await p.click('#shake')
  assert.equal(await p.getAttribute('#shake','aria-pressed'),'false')
})

test('motion refusal and HTTP leave tap available', async t => {
  for (const secure of [true,false]) {
    const p = await catalog(t,{secure})
    if (secure) await p.evaluate(() => { DeviceMotionEvent.requestPermission = async () => 'denied' })
    await p.click('#shake')
    assert.match(await p.textContent('#motionStatus'),secure ? /denied/ : /HTTPS/)
    assert.equal(await p.getAttribute('#shake','aria-pressed'),'false')
    await p.click('#pick')
    assert.ok(await p.isVisible('#album'))
  }
})
