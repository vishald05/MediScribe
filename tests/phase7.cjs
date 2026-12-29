// Two isolated cookie jars, two fictional accounts, one temporary database.
const assert = require('node:assert/strict')
const {chromium} = require('playwright-core')
const login = require('./login.cjs')

async function check(browser) {
  const owner = await browser.newPage()
  const reader = await browser.newPage()
  for (const page of [owner, reader]) {
    page.setDefaultTimeout(8000)
    await page.goto('http://127.0.0.1:5173')
    await login(page, page === reader ? 'reader' : 'fictional')
  }
  const button = (page, name) => page.getByRole('button', {name, exact:true})
  const response = owner.waitForResponse(r => r.url().endsWith('/demo/consultation') && r.request().method()==='POST')
  await button(owner, 'Open demo fixture').click()
  const {id} = await (await response).json()
  const url = 'http://127.0.0.1:8000/consultations/' + id
  assert.equal((await reader.request.get(url+'/notes')).status(),404)
  await button(owner, 'Process clips').click()
  await owner.getByLabel('I reviewed this flag').waitFor()
  await owner.getByText('Reviewer access and deletion').click()
  await owner.getByLabel('Reviewer alias').fill('reader')
  await button(owner, 'Grant access').click()
  await button(owner, 'Revoke access').waitFor()
  await reader.reload()
  await reader.getByRole('button').filter({hasText:id.slice(0,8)}).click()
  await reader.getByText('Authorized reviewer').waitFor()
  assert.equal(await button(reader,'Delete clip').count(),0)
  await reader.getByLabel('I reviewed this flag').check()
  await button(reader,'Save draft').click()
  await reader.getByText('Review saved to the backend.').waitFor()
  // Separate browser profiles do not share localStorage notifications.
  await owner.reload()
  await owner.getByRole('button').filter({hasText:id.slice(0,8)}).click()
  await owner.getByText('Reviewer access and deletion').click()
  await owner.getByLabel('I reviewed this flag').waitFor()
  assert(await owner.getByLabel('I reviewed this flag').isChecked())
  await button(owner,'Revoke access').click()
  await button(owner,'Revoke access').waitFor({state:'hidden'})
  assert.equal((await reader.request.get(url+'/history')).status(),404)
  await reader.evaluate(() => window.dispatchEvent(new Event('focus')))
  await button(reader,'New consultation').waitFor()
  await button(reader,'Sign out').click()
  await button(reader,'Sign in').waitFor()
  assert.equal((await reader.request.get(url+'/notes')).status(),401)
  console.log('Independent local sessions, grant, reviewer edit, revocation and sign-out passed')
}

chromium.launch({channel:'msedge'}).then(async browser => {
  try { await check(browser) } finally { await browser.close() }
}).catch(e=>{console.error(e);process.exitCode=1})
