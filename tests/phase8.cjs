// No human speech or physical microphone. Each scenario uses a separate browser process.
const assert = require('node:assert/strict')
const {chromium} = require('playwright-core')
const tone = require('./tone.cjs')
const origin = 'http://127.0.0.1:5173'
const api = 'http://127.0.0.1:8000'
const scenario = process.argv[2]

async function run(browser) {
  const context = await browser.newContext()
  await context.grantPermissions([], {origin})
  const page = await context.newPage()
  page.setDefaultTimeout(10000)
  const button = name => page.getByRole('button',{name,exact:true})
  const requests = []
  page.on('request', r => {if (['POST','PUT'].includes(r.method())) requests.push(r.url())})
  await page.goto(origin)
  if (scenario === 'downtime') {
    await page.getByLabel('Account alias').fill('fictional')
    await page.getByLabel('Passphrase').fill('unused fictional value')
    const failed = page.waitForEvent('requestfailed', r => r.url() === api+'/auth/login')
    await button('Sign in').click()
    await failed
    await page.getByText(/Local API unavailable/).waitFor()
    assert(await button('Sign in').isEnabled())
    assert.equal(await button('New consultation').count(),0)
    console.log('API stopped: unavailable message, retry enabled, no fallback passed')
    return
  }
  const mode = scenario === 'load-error' ? /Real inference mode/ : /Scripted fixtures/
  const checkMode = () => page.getByTestId('mode-label').filter({hasText:mode}).waitFor()
  await checkMode()
  await require('./login.cjs')(page)
  await checkMode()
  const real = scenario === 'load-error'
  const health = await (await page.request.get(api+'/health')).json()
  assert.equal(health.demo_mode,!real)
  if (real) assert.equal(await button('Open demo fixture').count(),0)
  const double = async (label,path,status=200) => {
    const reply = page.waitForResponse(r=>r.url()===api+path && ['POST','PUT'].includes(r.request().method()))
    const before = requests.filter(u=>u===api+path).length
    await button(label).dblclick({delay:20})
    const response=await reply
    assert.equal(response.status(),status)
    assert.equal(requests.filter(u=>u===api+path).length-before,1)
    return response.json()
  }
  await button('New consultation').click()
  await page.getByPlaceholder(/respiratory/i).fill('Fictional rapid clicks')
  const entry=await double('Create workspace','/consultations')
  const base='/consultations/'+entry.id
  await checkMode()
  await button('Record patient turn').waitFor()
  if (!real) {
    assert.equal(await page.evaluate(async()=> (await navigator.permissions.query({name:'microphone'})).state),'denied')
    await button('Record patient turn').click()
    await page.getByText(/Microphone access denied/).waitFor()
    assert(await button('Process clips').isDisabled())
    assert.deepEqual(await (await page.request.get(api+base+'/clips')).json(),[])
  }
  await page.locator('input[type=file]').setInputFiles({name:'doctor.wav',mimeType:'audio/wav',buffer:tone(880)})
  const data=await double('Process clips',base+'/process',real?503:200)
  const clips=await (await page.request.get(api+base+'/clips')).json()
  assert.equal(clips.length,1)
  assert.equal(clips[0].speaker_role,'patient')
  if (real) {
    await page.getByText(/Model unavailable/).waitFor()
    assert.equal(await page.getByText('Demo fixture',{exact:true}).count(),0)
    assert.deepEqual(await (await page.request.get(api+base+'/transcripts')).json(),[])
    assert.deepEqual(await (await page.request.get(api+base+'/history')).json(),[])
    assert(await button('Process clips').isEnabled())
    console.log('Real mode with injected load failure: 503, retry available, no demo output passed')
    return
  }
  assert.equal(data.transcripts.length,2)
  assert(data.transcripts.every(t=>t.is_demo && t.clip_id===clips[0].id && t.speaker_role==='patient'))
  await page.getByLabel('I reviewed this flag').check()
  await double('Save draft',base+'/notes/review')
  await page.getByText('Review saved to the backend.').waitFor()
  assert(await button('Save draft').isDisabled())
  await double('Approve final note',base+'/notes/review')
  await button('Approved by reviewer').waitFor()
  const history=await (await page.request.get(api+base+'/history')).json()
  assert.equal(history.length,1)
  assert.deepEqual(history[0].reviews.map(r=>r.approved),[false,true])
  console.log('Denied microphone, upload recovery and rapid create/process/save/approve passed')
}

chromium.launch({channel:'msedge',args:['--use-fake-device-for-media-stream']}).then(async browser=>{
  console.log('Edge', browser.version(), scenario)
  try { await run(browser) } finally { await browser.close() }
}).catch(error=>{ console.error(error); process.exitCode=1 })
