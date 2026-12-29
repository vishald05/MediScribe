// Isolated demo server lifecycle is managed by browser_phase6.py.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const { chromium } = require('playwright-core')
const api = 'http://127.0.0.1:8000'
const ui = 'http://127.0.0.1:5173'
const path = process.env.PHASE6_SNAPSHOT
const button = (p, name) => p.getByRole('button', {name, exact:true})
const fever = p => p.getByRole('row').filter({hasText:'fever'}).locator('select')
const open = async (p, id) => {
  await p.goto(ui)
  await p.getByRole('button').filter({hasText:id.slice(0,8)}).click()
  await fever(p).waitFor()
}
async function submit(p, label, suffix, status=200) {
  const response = p.waitForResponse(r => r.url().endsWith(suffix) && ['PUT','POST','DELETE'].includes(r.request().method()))
  await button(p,label).click()
  const r = await response
  assert.equal(r.status(),status)
  return status === 204 ? null : r.json()
}
async function run(browser) {
  const context = await browser.newContext()
  context.setDefaultTimeout(10000)
  const a = await context.newPage()
  const http = a.request
  assert.equal((await (await http.get(api+'/health')).json()).demo_mode, true)
  await a.goto(ui)
  await require('./login.cjs')(a)
  if (process.argv[2] === 'save') {
    await a.goto(ui)
    const {id} = await submit(a,'Open demo fixture','/demo/consultation')
    const data = await submit(a,'Process clips','/process')
    const b = await context.newPage()
    await open(b,id)
    await fever(b).selectOption('unclear')
    await fever(a).selectOption('denied')
    assert(await button(a,'Approve final note').isDisabled())
    await a.getByLabel('I reviewed this flag').check()
    const saved = await submit(a,'Save draft','/notes/review')
    await b.getByText(/another tab changed/i).waitFor()
    assert.equal(await fever(b).inputValue(),'unclear')
    assert(await button(b,'Save draft').isDisabled())
    const old = {notes:saved.notes,approved:false,revision:data.revision,run_id:data.run_id,resolved:saved.resolved}
    const repeated = await http.put(api+'/consultations/'+id+'/notes/review',{data:old, headers:{'X-MediScribe':'1'}})
    assert.equal(repeated.status(),409)
    assert.match((await repeated.json()).detail,/reload/i)
    await button(b,'Discard edits and reload').click()
    await b.getByText(/another tab changed/i).waitFor({state:'hidden'})
    assert.equal(await fever(b).inputValue(),'denied')
    await a.reload()
    await open(a,id)
    assert.equal(await fever(a).inputValue(),'denied')
    assert(await a.getByLabel('I reviewed this flag').isChecked())
    const result = await submit(a,'Approve final note','/notes/review')
    assert(result.approved)
    assert.match(result.approved_text,/fever \(denied\)/)
    fs.writeFileSync(path,JSON.stringify(result),{flag:'wx'})
    console.log('Two tabs, stale save, repeated request, reload and approval passed')
  } else {
    const saved = JSON.parse(fs.readFileSync(path,'utf8'))
    const base = api+'/consultations/'+saved.consultation_id
    await open(a,saved.consultation_id)
    assert.deepEqual(await (await http.get(base+'/notes')).json(), saved)
    await submit(a,'Process clips','/process',503)
    await a.getByText(/Model unavailable/).waitFor()
    assert.deepEqual(await (await http.get(base+'/notes')).json(), saved)
    await a.getByText(/Version history/).click()
    await a.getByText(/Run at revision.*Scripted fixtures/).click()
    await a.getByText(/Approved at save/).waitFor()
    await a.emulateMedia({media:'print'})
    const body = await a.locator('body').innerText()
    assert.equal(await a.getByTestId('note-text').innerText(),saved.approved_text)
    assert(body.includes('Scripted fixtures'))
    assert(body.includes('DEMO · FICTIONAL · APPROVED') && body.includes(saved.review_id))
    assert.doesNotMatch(body,/Dashboard|Save draft|Review every|disagreement|Simulated|flag|Delete clip|Version history|Approved at save/i)
    assert((await a.pdf()).length > 1000)
    await a.emulateMedia({media:'screen'})
    a.once('dialog',d=>d.accept())
    await submit(a,'Delete clip','/clips/'+saved.clips[0].id,204)
    await a.getByText('No patient findings recorded.').waitFor()
    const after = await (await http.get(base+'/notes')).json()
    assert(!after.approved && !after.transcripts.length && !after.notes.length)
    const history = await (await http.get(base+'/history')).json()
    assert.equal(history[0].reviews.at(-1).output,null)
    assert(!JSON.stringify(history).includes(saved.clips[0].id))
    console.log('Restart, simulated failure, approved print, PDF, deletion and history passed')
  }
}
chromium.launch({channel:'msedge'}).then(async browser => {
  try { await run(browser) } finally { await browser.close() }
}).catch(e=>{console.error(e);process.exitCode=1})
