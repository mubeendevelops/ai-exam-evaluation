import { expect, test, type Page } from '@playwright/test'
import { FakeApi } from './fakeApi'
import { FakeBooklets } from './fakeBooklets'

async function signIn(page: Page) {
  await page.goto('/')
  await page.getByLabel('Institution / Org Domain ID').fill('SYNTH_COLLEGE')
  await page.getByLabel('Username / Evaluator Email').fill('admin@synthetic.test')
  await page.getByLabel('Security Access Password').fill('correct horse battery staple')
  await page.getByRole('button', { name: /Authenticate Cloud Access/ }).click()
}

async function signOut(page: Page) {
  await page.getByRole('button', { name: /Account menu for/ }).click()
  await page.getByRole('menuitem', { name: /Sign out/ }).click()
}

/** My Assignments → the unit's student list (P32), where Submit is. */
async function evaluate(page: Page) {
  await page.getByRole('link', { name: 'Evaluate U-0001' }).click()
  await expect(page).toHaveURL(/\/sme\/units\//)
}

test('the SME submits, the admin returns, the SME resubmits, the Governor freezes', async ({
  page,
}) => {
  const api = new FakeApi({ role: 'sme' })
  await api.install(page)
  const booklets = new FakeBooklets()
  booklets.processed()
  await booklets.install(page)

  // --- the SME submits the unit, giving a reason for the booklet not marked (P28) ---
  await signIn(page)
  await evaluate(page)
  await page.getByRole('button', { name: 'Submit unit' }).click()
  let dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('0 of 1 booklets are marked.')
  await dialog.getByLabel(/^Reason for /).selectOption('absent')
  await dialog.getByRole('button', { name: 'Submit unit' }).click()
  await expect(page.getByText('Submitted to your admin', { exact: true })).toBeVisible()
  expect(booklets.submits[0]).toMatchObject({
    expected_version: 1,
    unmarked: [{ reason: 'absent', note: '' }],
  })

  // --- the admin returns it with a note ---
  await signOut(page)
  api.role = 'admin'
  booklets.viewer = 'admin'
  await signIn(page)
  await page.goto('/admin/upload/units/88888888-8888-4888-8888-888888888888')
  const panel = page.getByRole('region', { name: /Submission/ })
  await expect(panel).toContainText('not marked: Absent')
  await panel.getByRole('button', { name: /Return to SME/ }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Note to the SME').fill('Mark this one: the student sat late')
  await dialog.getByRole('button', { name: 'Return unit' }).click()
  await expect(page.getByText(/returned; Prof. Asha Rao was emailed/)).toBeVisible()

  // --- the SME reads the note and submits again ---
  await signOut(page)
  api.role = 'sme'
  booklets.viewer = 'sme'
  await signIn(page)
  await evaluate(page)
  await expect(page.getByText(/Your admin returned this unit: Mark this one/)).toBeVisible()
  await page.getByRole('button', { name: 'Submit unit' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel(/^Reason for /).selectOption('unreadable')
  await dialog.getByRole('button', { name: 'Submit unit' }).click()
  await expect(page.getByText('Submitted to your admin', { exact: true })).toBeVisible()

  // --- the Governor freezes and signs it off from the review (P40) ---
  await signOut(page)
  api.role = 'governor'
  booklets.viewer = 'governor'
  await signIn(page)
  await freezeFromReview(page)
  expect(booklets.unitState).toBe('frozen')
})

/** Sign-off → the unit's review → "Freeze and sign off" with the summary in the dialog. */
async function freezeFromReview(page: Page) {
  await page
    .getByRole('navigation', { name: 'Governor sections' })
    .getByRole('link', { name: 'Sign-off' })
    .click()
  await page
    .getByRole('region', { name: 'Waiting for sign-off, oldest first' })
    .getByRole('link', { name: 'Review U-0001' })
    .click()
  await page.getByRole('button', { name: /Freeze and sign off/ }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('Unit figures')).toContainText('Booklets1')
  await dialog.getByRole('button', { name: 'Freeze and sign off' }).click()
  await expect(page.getByText('U-0001 frozen and signed off.')).toBeVisible()
  await expect(page.getByText(/These marks are final/)).toBeVisible()
}

test('the SME submits, the Governor reviews and sends back, the SME resubmits, the Governor freezes', async ({
  page,
}) => {
  const api = new FakeApi({ role: 'sme' })
  await api.install(page)
  const booklets = new FakeBooklets()
  booklets.processed()
  await booklets.install(page)

  // --- the SME submits with the booklet not marked ---
  await signIn(page)
  await evaluate(page)
  await page.getByRole('button', { name: 'Submit unit' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByLabel(/^Reason for /).selectOption('absent')
  await dialog.getByRole('button', { name: 'Submit unit' }).click()
  await expect(page.getByText('Submitted to your admin', { exact: true })).toBeVisible()

  // --- the Governor reviews the marks (a preview) and sends the unit back (D251, D252) ---
  await signOut(page)
  api.role = 'governor'
  booklets.viewer = 'governor'
  await signIn(page)
  await page
    .getByRole('navigation', { name: 'Governor sections' })
    .getByRole('link', { name: 'Sign-off' })
    .click()
  await page.getByRole('link', { name: 'Review U-0001' }).click()
  await expect(page.getByText(/nothing is saved until you freeze the unit/)).toBeVisible()
  const students = page.getByRole('table', { name: 'Students and totals' })
  await expect(students).toContainText('TST001')
  await expect(students).toContainText('Not marked: Absent')
  await page.getByRole('button', { name: 'Show marks of TST001' }).click()
  await expect(page.getByRole('table', { name: 'Marks of TST001' })).toContainText('Q-1')
  await page.getByRole('button', { name: /Send back to SME/ }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Note to the SME').fill('Please mark this booklet: the student sat late')
  await dialog.getByRole('button', { name: 'Send back' }).click()
  await expect(page.getByText(/U-0001 sent back; Prof. Asha Rao was notified/)).toBeVisible()
  await expect(page).toHaveURL(/\/governor\/units$/)
  expect(booklets.unitState).toBe('open')

  // --- the admin sees who sent it back ---
  await signOut(page)
  api.role = 'admin'
  booklets.viewer = 'admin'
  await signIn(page)
  await page.goto('/admin/upload/units/88888888-8888-4888-8888-888888888888')
  await expect(page.getByRole('region', { name: /Submission/ })).toContainText(
    'Sent back by the Governor (Dr. Governor)',
  )

  // --- the SME reads the note and submits again ---
  await signOut(page)
  api.role = 'sme'
  booklets.viewer = 'sme'
  await signIn(page)
  await evaluate(page)
  await expect(page.getByText(/The Governor returned this unit: Please mark/)).toBeVisible()
  await page.getByRole('button', { name: 'Submit unit' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel(/^Reason for /).selectOption('unreadable')
  await dialog.getByRole('button', { name: 'Submit unit' }).click()
  await expect(page.getByText('Submitted to your admin', { exact: true })).toBeVisible()

  // --- the Governor freezes it ---
  await signOut(page)
  api.role = 'governor'
  booklets.viewer = 'governor'
  await signIn(page)
  await freezeFromReview(page)
  expect(booklets.unitState).toBe('frozen')
})
