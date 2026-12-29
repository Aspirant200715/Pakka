import { expect, test } from '@playwright/test'

// The first-visit tour on the Start screen needs no backend, so it runs in CI against the preview build.
test('first visit shows the tour once, and the help button replays it', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('pakka.lang', 'en-IN'))
  await page.goto('/new')
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByRole('heading', { name: 'Who are you?' })).toBeVisible()
  await expect(dialog).toContainText('1 of 3')

  await dialog.getByRole('button', { name: 'Next' }).click()
  await expect(dialog.getByRole('heading', { name: 'Your language' })).toBeVisible()
  await page.keyboard.press('ArrowRight')
  await expect(dialog.getByRole('heading', { name: 'One tick to begin' })).toBeVisible()
  await dialog.getByRole('button', { name: 'Got it' }).click()
  await expect(dialog).toBeHidden()

  // Seen once: a reload does not show it again, and the page is usable.
  await page.reload()
  await page.waitForTimeout(1000)
  await expect(page.getByRole('dialog')).toBeHidden()
  await page.getByText('I am the customer').click()

  // The header button brings it back; Escape closes it.
  await page.getByRole('button', { name: 'Show me around' }).click()
  await expect(page.getByRole('dialog').getByRole('heading', { name: 'Who are you?' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()
})

test('leaving the page mid-tour does not show it again', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('pakka.lang', 'en-IN'))
  await page.goto('/new')
  await expect(page.getByRole('dialog')).toBeVisible()
  // Reload without closing the tour, as if the person navigated away.
  await page.reload()
  await page.waitForTimeout(1200)
  await expect(page.getByRole('dialog')).toBeHidden()
})
