import { expect, test, type Page } from '@playwright/test'

/**
 * Full P0 path with real Sarvam calls, two separate browser sessions:
 * customer records a Kannada quote, reviews it, freezes it and shares a link;
 * the technician opens the link in their own session, listens and confirms; both see the stamp.
 */
const SHOTS = process.env.PAKKA_SHOTS ?? 'test-results'
const shot = (page: Page, name: string) => page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true })

test('two parties confirm the same frozen quote', async ({ browser }) => {
  test.skip(!process.env.PAKKA_FAKE_AUDIO, 'needs a running backend with Sarvam and a fake microphone WAV')
  const customerCtx = await browser.newContext({ locale: 'bn-IN' })
  const customer = await customerCtx.newPage()
  await customer.addInitScript(() => localStorage.setItem('pakka.lang', 'bn-IN'))
  // The first-visit tour has its own test; here it would cover the controls.
  await customer.addInitScript(() => ['start', 'capture', 'draft', 'proposal', 'bill'].forEach((id) => localStorage.setItem(`pakka.tour.${id}`, '1')))

  await customer.goto('/')
  await shot(customer, '01-landing-bn')
  await customer.getByRole('link', { name: 'কোটেশন শুরু করুন' }).first().click()
  await customer.getByText('আমি গ্রাহক').click()
  await customer.getByText('আমি বুঝেছি এবং রাজি').click()
  await shot(customer, '02-start')
  await customer.getByRole('button', { name: 'এগিয়ে যান' }).click()
  await expect(customer).toHaveURL(/\/t\//)

  // Record ~9 s of the fake microphone (the synthesized Kannada quote).
  await customer.getByRole('button', { name: 'কোটেশন রেকর্ড করুন' }).click()
  await customer.waitForTimeout(9000)
  await shot(customer, '03-recording')
  await customer.getByRole('button', { name: 'থামান' }).click()
  await customer.getByText('যাঁরা কথা বলছেন সবাই রেকর্ডিংয়ে রাজি').click()
  await customer.getByRole('button', { name: 'এই রেকর্ডিং ব্যবহার করুন' }).click()

  await expect(customer.getByRole('heading', { name: 'কোটেশন যাচাই করুন' })).toBeVisible({ timeout: 90_000 })
  await shot(customer, '04-draft-review')

  const ack = customer.getByText('আমি এগুলো দেখেছি, তবুও কোটেশন পাঠাতে চাই')
  if (await ack.isVisible()) await ack.click()
  await customer.getByRole('button', { name: 'কোটেশন পাকা করে পাঠান' }).click()
  await expect(customer.getByRole('heading', { name: 'পড়ে শুনুন' })).toBeVisible()

  await customer.getByRole('button', { name: 'লিঙ্ক তৈরি করুন' }).click()
  const link = await customer.getByRole('textbox', { name: 'লিঙ্ক কপি করুন' }).inputValue()
  expect(link).toContain('/join#')
  await shot(customer, '05-proposed-share')

  // Technician: a separate browser session that only has the link.
  const techCtx = await browser.newContext({ locale: 'kn-IN' })
  const tech = await techCtx.newPage()
  await tech.addInitScript(() => localStorage.setItem('pakka.lang', 'kn-IN'))
  await tech.addInitScript(() => ['start', 'capture', 'draft', 'proposal', 'bill'].forEach((id) => localStorage.setItem(`pakka.tour.${id}`, '1')))
  await tech.goto(link.replace(/^https?:\/\/[^/]+/, ''))
  await expect(tech).not.toHaveURL(/#/) // secret removed from the address bar
  await tech.getByText('ನಾನು ಅರ್ಥ ಮಾಡಿಕೊಂಡಿದ್ದೇನೆ ಮತ್ತು ಒಪ್ಪುತ್ತೇನೆ').click()
  await shot(tech, '06-join-kn')
  await tech.getByRole('button', { name: 'ಕೊಟೇಶನ್ ತೆರೆಯಿರಿ' }).click()
  await expect(tech.getByRole('heading', { name: 'ಓದಿ ಕೇಳಿ' })).toBeVisible()
  await tech.getByRole('button', { name: 'ಕೇಳಿ', exact: true }).click()
  await expect(tech.locator('audio')).toBeVisible()
  await shot(tech, '07-readback-kn')
  await tech.getByText('ನಾನು ಈ ಕೊಟೇಶನ್ ಓದಿದ್ದೇನೆ ಅಥವಾ ಕೇಳಿದ್ದೇನೆ').click()
  await tech.getByRole('button', { name: 'ದೃಢೀಕರಿಸಿ' }).click()
  await expect(tech.getByText('ನೀವು ಈ ಆವೃತ್ತಿ ದೃಢೀಕರಿಸಿದ್ದೀರಿ')).toBeVisible()

  // Pushed over the WebSocket, no reload: the customer sees the technician joined and confirmed.
  await expect(customer.getByText('টেকনিশিয়ান: যোগ দিয়েছেন')).toBeVisible({ timeout: 5000 })
  await expect(customer.getByText('অন্যজন নিশ্চিত করেছেন')).toBeVisible({ timeout: 5000 })
  // Teach-back: the customer says the agreed total back (typed here) before Confirm unlocks.
  await expect(customer.getByRole('button', { name: 'নিশ্চিত করুন' })).toBeDisabled()
  const total = (await customer.locator('article .amount.text-3xl').innerText()).replace(/[^\d]/g, '')
  await customer.getByLabel('অথবা টাকার অঙ্ক লিখুন').fill(total)
  await customer.getByRole('button', { name: 'উত্তর যাচাই করুন' }).click()
  await expect(customer.getByText('মিলে গেছে')).toBeVisible({ timeout: 30000 })
  await customer.getByText('আমি এই কোটেশন পড়েছি বা শুনেছি').click()
  await customer.getByRole('button', { name: 'নিশ্চিত করুন' }).click()
  await expect(customer.getByRole('heading', { name: 'দুজনেই নিশ্চিত করেছেন' })).toBeVisible()
  await customer.waitForTimeout(800)
  await shot(customer, '08-confirmed-bn')

  // The technician's screen updates live too.
  await expect(tech.getByRole('heading', { name: 'ಇಬ್ಬರೂ ದೃಢೀಕರಿಸಿದ್ದಾರೆ' })).toBeVisible({ timeout: 5000 })
  await shot(tech, '09-confirmed-kn')
})
