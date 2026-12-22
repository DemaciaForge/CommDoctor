import { expect, test } from '@playwright/test'

test('teacher review workflow persists and is separate from student access', async ({ page }) => {
  const studentId = `r3-student-${Date.now()}`
  const password = 'CommDoctor-R3-Student-Password'
  const teacherId = `r3-teacher-${Date.now()}`
  const teacherPassword = 'CommDoctor-R3-Teacher-Password'
  const api = page.request
  const base = 'http://127.0.0.1:8000'
  let response = await api.post(base + '/api/student/register', { data: { student_id: studentId, display_name: 'R3 Student', password } })
  expect(response.ok()).toBeTruthy()
  const lab = await (await api.post(base + '/api/stage05/labs/start', { data: { mode: 'practice' } })).json() as { lab_id: string }
  const path = base + `/api/stage05/labs/${lab.lab_id}`
  await api.post(path + '/measure', { data: { tools: ['i_mean', 'phase_spectrum'] } })
  const marks = Array.from({ length: 8 }, (_, region_id) => [{ region_id, fault_type: 'dc_offset' }, { region_id, fault_type: 'frequency_offset' }]).flat()
  await api.post(path + '/observe', { data: { marks, note: 'Measured both anomalies across all signal regions for teacher review.' } })
  await api.post(path + '/plan', { data: { diagnosed_faults: ['dc_offset', 'frequency_offset'], dc_estimator: 'mean', frequency_estimator: 'fft', actions: ['remove_dc', 'derotate'], evidence_refs: ['i_mean', 'phase_spectrum'], risk_acknowledgements: ['finite_sample'], rationale: 'The measured I mean and phase spectrum support both corrections in the recorded order.' } })
  await api.post(path + '/execute', { data: { actions: ['remove_dc', 'derotate'], dc_gain: 1, frequency_gain: 1 } })
  await api.post(path + '/validate', { data: { checks: ['paired_ber', 'residual_dc', 'residual_frequency', 'constellation_evm', 'replay_consistency'] } })
  const text = 'The conclusion is grounded in measured BER, residual DC, residual frequency, constellation EVM, and the finite-sample limitation of this frame. '
  await api.post(path + '/analysis', { data: { finding_summary: text, quality_change: 'improved', quality_analysis: text, resolution_analysis: text, tradeoff_analysis: text, residual_analysis: text, conclusion: text, metric_refs: ['before_ber', 'after_ber', 'residual_dc'], limitation_tags: ['finite_sample', 'awgn'] } })
  const receipt = await (await api.post(path + '/submit', { data: {} })).json() as { submission_id: string }
  const bootstrap = await api.post(base + '/api/teacher/bootstrap', { data: { teacher_id: teacherId, display_name: 'R3 Teacher', password: teacherPassword, bootstrap_token: 'r3-browser-bootstrap-token' } })
  expect(bootstrap.ok()).toBeTruthy()
  await page.goto('/#/teacher')
  await expect(page.getByRole('heading', { name: '把评分证据，落到可追溯的审核决定。' })).toBeVisible()
  await expect(page.getByText(studentId)).toBeVisible()
  await page.getByRole('row', { name: new RegExp(studentId) }).getByRole('button', { name: '查看证据' }).click()
  await expect(page.getByRole('heading', { name: '提交证据与学生分析' })).toBeVisible()
  await page.getByLabel('审核意见').fill('Evidence and analysis are complete and traceable for this Practice submission.')
  await page.getByRole('button', { name: '通过审核' }).click()
  await expect(page.getByText('APPROVED').first()).toBeVisible()
  await page.reload()
  await expect(page.getByText('APPROVED').first()).toBeVisible()
  const duplicate = await api.post(base + `/api/teacher/reviews/${receipt.submission_id}`, { data: { status: 'APPROVED', comment: 'Evidence and analysis are complete and traceable for this Practice submission.', expected_revision: 1, idempotency_key: 'browser-idempotent-r3' } })
  expect(duplicate.status()).toBe(409)
})
