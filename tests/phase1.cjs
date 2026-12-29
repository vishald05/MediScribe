const assert = require('node:assert/strict')
const { chromium } = require('playwright-core')

const tone = require('./tone.cjs')

async function check(browser) {
  const api = 'http://127.0.0.1:8000'
  const page = await browser.newPage()
  page.setDefaultTimeout(6000)
  const http = page.request
  assert.equal((await (await http.get(api + '/health')).json()).demo_mode, true)
  await page.goto('http://127.0.0.1:5173')
  await require('./login.cjs')(page)
  const click = name => page.getByRole('button', { name, exact: true }).click()
  const action = async (name, path) => {
    const response = page.waitForResponse(r => r.url().endsWith(path) && ['POST','PUT'].includes(r.request().method()))
    await click(name)
    const r = await response
    assert.equal(r.status(), 200)
    return r.json()
  }
  const fixture = await action('Open demo fixture', '/demo/consultation')
  const base = api + '/consultations/' + fixture.id
  const reopen = async (title, id) => {
    await click('Dashboard')
    await page.getByRole('button', { name: title }).filter({hasText: id.slice(0, 8)}).click()
    await page.locator('select').first().waitFor()
  }
  const fever = page.getByRole('row').filter({ hasText: /fever/i }).locator('select')
  const cards = page.getByText('Demo fixture', {exact:true})
  const result = await action('Process clips', '/process')
  assert.equal(result.transcripts.length, 2)
  assert(result.transcripts.every(t => t.is_demo))
  assert(result.disagreements.some(d => d.english_name === 'fever' && d.kind === 'contradictory_status'))
  await fever.selectOption('denied')
  await page.getByLabel('I reviewed this flag').check()
  assert.equal(await cards.count(), 2)
  await action('Save draft', '/notes/review')
  await reopen(fixture.title, fixture.id)
  assert.equal(await fever.inputValue(), 'denied')
  await action('Approve final note', '/notes/review')
  await reopen(fixture.title, fixture.id)
  assert.equal(await fever.inputValue(), 'denied')
  await page.getByText('Approved by reviewer').waitFor()
  await action('Process clips', '/process')
  await page.getByText('Approve final note').waitFor()
  assert.equal(await fever.inputValue(), 'denied')
  assert.equal(await cards.count(), 2)
  assert.equal((await (await http.get(base + '/transcripts')).json()).length, 2)
  assert.equal((await (await http.get(base + '/notes')).json()).approved, false)
  console.log('Fixture, save, approval and reprocessing passed')
  const cough = page.getByRole('row').filter({hasText: /cough/i})
  await cough.getByText('Reject', {exact:true}).click()
  await page.getByLabel('Source clip', {exact:true}).selectOption(result.transcripts[0].clip_id)
  await page.getByLabel('Missing symptom').selectOption('headache')
  await page.getByLabel('Original phrase').fill('डोकेदुखी')
  await click('Add reviewer finding')
  const added = page.getByRole('row').filter({hasText: /headache/i})
  await added.locator('select').selectOption('reported')
  await added.getByLabel('Duration').fill('1 day')
  await action('Save draft', '/notes/review')
  await reopen(fixture.title, fixture.id)
  await cough.getByText('Restore').waitFor()
  assert.equal(await added.getByLabel('Duration').inputValue(), '1 day')
  const reviewed = await (await http.get(base + '/notes')).json()
  assert.equal(reviewed.evidence.find(e => e.source_model === 'whisper' && e.english_name === 'fever').status, 'reported')
  assert.equal(reviewed.notes.find(e => e.english_name === 'headache').source_model, 'reviewer')
  await page.emulateMedia({media:'print'})
  const note = await page.locator('body').innerText()
  assert.match(note, /patient: headache \(reported, 1 day\)/)
  assert.doesNotMatch(note, /patient: cough/)
  await page.emulateMedia({media:'screen'})
  console.log('Reviewer addition, rejection, evidence and print filtering passed')

  await click('Dashboard')
  await click('New consultation')
  const title = 'Synthetic tones ' + Date.now()
  await page.getByPlaceholder(/respiratory/i).fill(title)
  const consultation = await action('Create workspace', '/consultations')
  const files = { doctor: tone(440), patient: tone(880) }
  for (const [role, buffer] of Object.entries(files)) {
    await click(new RegExp('^' + role + '$', 'i'))
    await page.locator('input[type=file]').setInputFiles({name: role === 'doctor' ? 'patient.wav' : 'doctor.wav', mimeType:'audio/wav', buffer})
  }
  const processed = await action('Process clips', '/process')
  assert.equal(processed.transcripts.length, 4)
  await reopen(title, consultation.id)
  assert.equal(await cards.count(), 4)
  const clips = await (await http.get(api + '/consultations/' + consultation.id + '/clips')).json()
  assert.equal(clips.length, 2)
  assert.deepEqual(clips.map(c => c.speaker_role).sort(), ['doctor', 'patient'])
  for (const clip of clips) {
    assert(!clip.original_filename.startsWith(clip.speaker_role))
    const url = api + '/clips/' + clip.id + '/audio'
    assert.deepEqual(await (await http.get(url)).body(), files[clip.speaker_role])
    const audio = page.locator('audio[src="' + url + '"]:not([controls])')
    assert.equal(await audio.count(), 2)
    for (const player of await audio.all()) {
      const card = player.locator('..')
      assert.match(await card.innerText(), new RegExp(clip.speaker_role + ' turn','i'))
      await card.getByText('Replay source clip').click()
      await page.waitForFunction(a => a.currentTime > 0, await player.elementHandle())
    }
  }
  console.log('Four cards, source bytes, speaker labels and playback passed')
  await page.emulateMedia({media:'print'})
  const print = await page.locator('body').innerText()
  assert.match(print, /patient: fever/)
  assert.doesNotMatch(print, /doctor:|doctor turn\b|Dual transcripts|Structured medical notes/i)
  assert.doesNotMatch(print, /Doctor turns are excluded|I reviewed this flag|Review every finding/)
  assert.match(print, /DEMO · FICTIONAL · DRAFT/)
  assert((await page.pdf()).length > 1000)
  console.log('Print layout and PDF passed')
  for (const clip of clips) {
    const url = api + '/clips/' + clip.id
    const current = await (await http.get(api + '/consultations/' + consultation.id + '/notes')).json()
    assert.equal((await http.delete(url, {headers:{'X-MediScribe':'1','X-Revision':String(current.revision)}})).status(), 204)
    assert.equal((await http.get(url + '/audio')).status(), 404)
  }
  console.log('Both deletes and subsequent 404s passed')
}

chromium.launch({channel:'msedge'}).then(async browser => {
  try { await check(browser) } finally { await browser.close() }
}).catch(error => { console.error(error); process.exitCode = 1 })
