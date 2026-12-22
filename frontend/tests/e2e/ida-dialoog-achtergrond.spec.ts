import { test, expect } from '@playwright/test'

// Een dialoogvenster van de assistent verbergt de pagina en het gesprek erachter
// voor schermlezers met aria-hidden. De KOOP-stylesheet verborg alles met
// aria-hidden ook voor het oog, waardoor de hele pagina achter de dialoog
// Gespreksopslag verdween. Zie de regel in assets/styles/_koop_main.scss.

test('dialoog Gespreksopslag: pagina en gesprek blijven zichtbaar erachter', async ({
  page,
}) => {
  await page.goto('/nl')
  await page.locator('#chat-widget-trigger').click()
  await expect(page.locator('#chat-textarea')).toBeVisible({ timeout: 20_000 })

  const header = page.locator('header.header')
  const log = page.locator('#webchat [role="log"]')

  await page
    .locator('#webchat')
    .getByRole('button', { name: /Wijzigen/ })
    .click()
  const dialog = page.getByRole('dialog', { name: 'Gespreksopslag' })
  await expect(dialog).toBeVisible()

  // Voor een schermlezer verborgen, voor het oog niet.
  await expect(header).toHaveAttribute('aria-hidden', 'true')
  await expect(header).toBeVisible()
  await expect(log).toBeVisible()

  await dialog.getByRole('button', { name: 'Annuleren' }).click()
  await expect(dialog).toBeHidden()
  await expect(header).not.toHaveAttribute('aria-hidden', 'true')
})
