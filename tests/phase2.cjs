// Live-only acceptance check. Supply alternating doctor and patient WAVs.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright-core')

async function check(browser, paths) {
  const api = 'http://127.0.0.1:8001'
  const page = await browser.newPage()
  const http = page.request
  const health = await (await http.get(api + '/health')).json()
  assert.equal(health.demo_mode, false)
  assert.notEqual(health.models.whisper.model_id, health.models.indic_conformer.model_id)
  await page.goto(api)
  await require('./login.cjs')(page)
  await page.getByText('API connected', {exact:true}).waitFor()
  assert.equal(await page.getByText('Open demo fixture').count(), 0)
  if (process.argv[2] === '--check-mode') {
    console.log('Real-mode UI connected. No inference requested.')
    return
  }
  assert.equal(paths.length, 2, 'Supply a doctor WAV and a patient WAV')
  const files = {doctor: fs.readFileSync(paths[0]), patient: fs.readFileSync(paths[1])}
  assert(!files.doctor.equals(files.patient))
  const click = name => page.getByRole('button', { name, exact:true }).click()
  const prefix = 'Fictional Marathi ' + path.basename(paths[0], '.wav') + ' '
  const resume = process.env.PHASE2_RETRY_SINCE
  const previous = resume && (await (await http.get(api + '/consultations')).json())
    .find(c => c.title.startsWith(prefix) && Number(c.title.slice(prefix.length)) >= Number(resume))
  const title = previous ? previous.title : prefix + Date.now()
  if (previous) {
    assert.equal(previous.status, 'pending')
    const clips = await (await http.get(api + '/consultations/' + previous.id + '/clips')).json()
    assert.equal(clips.length, 2)
    for (const c of clips) {
      assert((await (await http.get(api + '/clips/' + c.id + '/audio')).body()).equals(files[c.speaker_role]))
    }
    await page.getByRole('button', {name:title}).click()
  } else {
    await click('New consultation')
    await page.getByPlaceholder(/respiratory/i).fill(title)
    await click('Create workspace')
    for (const [role, buffer] of Object.entries(files)) {
      await click(new RegExp('^' + role + '$', 'i'))
      await page.locator('input[type=file]').setInputFiles({name:path.basename(paths[role === 'doctor' ? 0 : 1]), mimeType:'audio/wav', buffer})
    }
  }
  const response = page.waitForResponse(r => r.url().endsWith('/process') &&
    r.request().method() === 'POST', {timeout:300000})
  const start = Date.now()
  await click('Process clips')
  const result = await response
  const body = await result.json()
  const elapsed = Date.now() - start
  assert.equal(result.status(), 200, body.detail)
  const base = api + '/consultations/' + body.consultation_id
  await click('Dashboard')
  await page.getByRole('button', {name:title}).click()
  await page.getByText('Replay source clip').first().waitFor()
  const rows = await (await http.get(base + '/transcripts')).json()
  assert.equal(rows.length, 4)
  assert.deepEqual(rows, body.transcripts)
  for (const model of ['whisper', 'indic_conformer']) {
    const pair = rows.filter(t => t.model === model)
    assert.equal(pair.length, 2)
    assert.notEqual(pair[0].transcript.trim(), pair[1].transcript.trim(), model + ' returned identical output')
  }
  for (const role of Object.keys(files)) {
    const pair = rows.filter(t => t.speaker_role === role)
    assert.equal(pair.length, 2)
    assert.equal(pair[0].clip_id, pair[1].clip_id)
    const url = api + '/clips/' + pair[0].clip_id + '/audio'
    assert((await (await http.get(url)).body()).equals(files[role]))
    const players = page.locator('audio[src="' + url + '"]:not([controls])')
    assert.equal(await players.count(), 2)
    for (const row of pair) {
      assert.equal(row.is_demo, false)
      assert(row.transcript.trim())
      assert.match(row.transcript, /[\u0900-\u097f]/, row.model + ' returned no Marathi script')
      const label = row.model === 'whisper' ? 'Whisper Small' : 'IndicConformer'
      const card = players.locator('..').filter({hasText:label})
      assert.match(await card.innerText(), new RegExp(role + ' turn', 'i'))
      await card.getByText(row.transcript, {exact:true}).waitFor()
      await card.getByText('Replay source clip').click()
      await page.waitForFunction(a => a.currentTime > 0, await card.locator('audio').elementHandle())
      await card.getByText('Replay source clip').click()
    }
  }
  console.log(title, 'Four live transcripts and matching playback passed.', elapsed, 'ms')
  if (process.env.PHASE2_REPORT) {
    fs.appendFileSync(process.env.PHASE2_REPORT, JSON.stringify({
      files: paths.map(p => path.basename(p)), models: health.models, device: health.device,
      elapsed_ms: elapsed, ...body
    }) + '\n')
  }
  await page.close()
}

chromium.launch({channel:'msedge'}).then(async browser => {
  try {
    const paths = process.argv.slice(2)
    if (paths[0] === '--check-mode') return await check(browser, [])
    assert(paths.length && paths.length % 2 === 0, 'Supply doctor and patient WAV pairs')
    for (let i = 0; i < paths.length; i += 2) {
      try { await check(browser, paths.slice(i, i + 2)) }
      catch (error) {
        console.error(path.basename(paths[i]), error.message)
        process.exitCode = 1
      }
    }
  } finally { await browser.close() }
}).catch(error => { console.error(error); process.exitCode = 1 })
