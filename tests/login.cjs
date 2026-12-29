module.exports = async function login(page, alias='fictional') {
  if (!process.env.MR_TEST_PASSPHRASE) throw new Error('Use an isolated fictional browser test account.')
  await page.getByLabel('Account alias').fill(alias)
  await page.getByLabel('Passphrase').fill(process.env.MR_TEST_PASSPHRASE)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await page.getByRole('button',{name:'Sign out',exact:true}).waitFor()
}
