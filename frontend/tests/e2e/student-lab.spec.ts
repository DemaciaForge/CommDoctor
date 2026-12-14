import { expect, test } from '@playwright/test'

const password = 'CommDoctor-E2E-Password-2026'
const longText = 'The statement is grounded in this frame’s measured I/Q evidence, its paired BER, and the post-compensation checks. It discusses the chosen method, its effect, residual error, and the limits of one noisy finite sample. '
const hiddenAssignmentKeys = new Set(['clean_reference', 'clean_reference_metrics', 'paired_clean', 'paired_clean_metrics', 'paired_clean_iq', 'ber_theoretical', 'theoretical_ber', 'clean_ber', 'answer_key', 'seed', 'scenario', 'dc_offset', 'epsilon', 'bits', 'symbols', 'received_iq', 'private_corrected'])
function hiddenKeys(value: unknown, assignment = false): string[] { if (Array.isArray(value)) return value.flatMap(child => hiddenKeys(child, assignment)); if (!value || typeof value !== 'object') return []; const record = value as Record<string, unknown>; const inAssignment = assignment || record.mode === 'assignment'; return Object.entries(record).flatMap(([key, child]) => [...(inAssignment && hiddenAssignmentKeys.has(key) ? [key] : []), ...hiddenKeys(child, inAssignment)]) }

test('a student completes the five-stage assignment using live signal measurements', async ({ page }) => {
  const studentId = `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
  const responseAudits: Promise<void>[] = []
  const leakedKeys: string[] = []
  const leakedResponses: string[] = []
  page.on('response', response => { if (!response.url().includes('/api/')) return; responseAudits.push((async () => { try { const payload = await response.json(); const keys = hiddenKeys(payload); if (keys.length) leakedResponses.push(`${response.request().method()} ${new URL(response.url()).pathname}: ${keys.join(',')}`); leakedKeys.push(...keys) } catch { /* non-JSON endpoints are outside this API JSON assertion */ } })()) })
  await page.goto('/#/student')
  await page.getByRole('button', { name: '创建档案' }).click()
  await page.getByLabel('学生账号').fill(studentId)
  await page.getByLabel('显示名称').fill('Browser acceptance')
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '创建档案并登录' }).click()
  await expect(page).toHaveURL(/#\/student$/)

  await page.getByRole('button', { name: '选择作业' }).click()
  await page.getByRole('button', { name: '进入实验工作台' }).click()
  await expect(page).toHaveURL(/#\/stage05$/)
  await expect(page.getByRole('heading', { name: 'I/Q 接收波形' })).toBeVisible()
  await expect(page.getByRole('row', { name: /符号索引/ })).toBeVisible()

  await page.getByLabel('I 路统计量').check()
  await page.getByLabel('I/Q 平衡').check()
  await page.getByLabel('相位 / 频谱').check()
  await page.getByRole('button', { name: '运行所选测量' }).click()
  await expect(page.getByRole('heading', { name: '本帧的实测证据' })).toBeVisible()

  await page.getByRole('button', { name: 'I 路偏置疑点' }).click()
  for (const region of await page.locator('.sp-region-row').all()) await region.click()
  await page.getByRole('button', { name: '相位旋转疑点' }).click()
  for (const region of await page.locator('.sp-region-row').all()) await region.click()
  await page.getByLabel('诊断记录').fill('The I-channel mean and the phase slope remain systematically displaced across the observed regions, suggesting a DC bias and a carrier frequency offset in the same receive frame.')
  await page.getByRole('button', { name: /记录判断/ }).click()
  await expect(page.getByRole('heading', { name: '把证据变成处理计划。' })).toBeVisible()

  await page.locator('.sp-choice-card').nth(1).locator('input').check()
  await page.locator('.sp-choice-card').nth(2).locator('input').check()
  await page.locator('.sp-select-field select').nth(0).selectOption('mean')
  await page.locator('.sp-select-field select').nth(1).selectOption('fft')
  await page.locator('.sp-action-choice input').nth(0).check()
  await page.locator('.sp-action-choice input').nth(1).check()
  await page.locator('.sp-tag-group').nth(0).locator('input').nth(0).check()
  await page.locator('.sp-tag-group').nth(0).locator('input').nth(2).check()
  await page.locator('.sp-tag-group').nth(0).locator('input').nth(3).check()
  await page.locator('.sp-tag-group').nth(1).locator('input').nth(0).check()
  await page.locator('.sp-tag-group').nth(1).locator('input').nth(1).check()
  await page.locator('.sp-expected-metrics input').nth(0).check()
  await page.locator('.sp-expected-metrics input').nth(1).check()
  await page.getByLabel(/决策理由/).fill('The region measurements support both a receiver DC bias and a persistent carrier rotation. I choose the full-frame mean and squared-signal FFT, remove DC before derotation, and acknowledge finite-sample estimator error.')
  await page.getByRole('button', { name: /提交方案/ }).click()
  await expect(page.getByRole('heading', { name: '配置补偿，然后看它真正改变了什么。' })).toBeVisible()

  await page.getByRole('button', { name: '预演当前方案' }).click()
  await expect(page.getByRole('heading', { name: '信号处理质量报告' })).toBeVisible()
  const executionResponse = page.waitForResponse(response => response.url().includes('/execute') && response.request().method() === 'POST')
  await page.getByRole('button', { name: /执行补偿并记录结果/ }).click()
  const execution = await (await executionResponse).json() as { execution: { before: { ber: number }; after: { ber: number }; residual_dc_i: number; residual_frequency_fft: number; before_constellation_evm_rms: number; constellation_evm_rms: number } }
  await expect(page.getByRole('heading', { name: '选定检验，验证你的结果。' })).toBeVisible()

  const validationChecks = page.locator('.sp-validation-row input')
  for (const index of [0, 1, 2, 4]) await validationChecks.nth(index).check()
  const validationResponse = page.waitForResponse(response => response.url().includes('/validate') && response.request().method() === 'POST')
  await page.getByRole('button', { name: '运行选中的校验' }).click()
  const validation = await (await validationResponse).json() as { validation: { passed_count: number; total_count: number } }
  expect(validation.validation.passed_count).toBe(validation.validation.total_count)
  await expect(page.getByRole('heading', { name: '写出能够复核的工程判断。' })).toBeVisible()

  const outcome = execution.execution.after.ber < execution.execution.before.ber
    ? 'improved'
    : execution.execution.after.ber > execution.execution.before.ber ? 'worsened' : 'unchanged'
  await page.locator('.sp-analysis-quality select').nth(0).selectOption(outcome)
  const evmOutcome = execution.execution.constellation_evm_rms < execution.execution.before_constellation_evm_rms ? 'improved' : execution.execution.constellation_evm_rms > execution.execution.before_constellation_evm_rms ? 'worsened' : 'unchanged'
  await page.getByLabel('EVM变化判断').selectOption(evmOutcome)
  for (const textarea of await page.locator('.sp-analysis-field textarea').all()) await textarea.fill(longText)
  for (const index of [0, 1, 2]) await page.locator('.sp-tag-group').nth(0).locator('input').nth(index).check()
  await page.locator('.sp-tag-group').nth(1).locator('input').nth(0).check()
  await page.locator('.sp-tag-group').nth(1).locator('input').nth(1).check()
  await page.getByTestId('claim-before_ber').fill(String(execution.execution.before.ber))
  await page.getByTestId('claim-after_ber').fill(String(execution.execution.after.ber))
  await page.getByTestId('claim-residual_dc').fill(String(Math.abs(execution.execution.residual_dc_i)))
  const residualJudgement = Math.abs(execution.execution.residual_dc_i) > 0.12 && Math.abs(execution.execution.residual_frequency_fft) > 0.004 ? 'both_remain' : Math.abs(execution.execution.residual_dc_i) > 0.12 ? 'dc_remains' : Math.abs(execution.execution.residual_frequency_fft) > 0.004 ? 'frequency_remains' : 'both_resolved'
  await page.getByLabel('残留故障判断').selectOption(residualJudgement)

  const submitResponse = page.waitForResponse(response => response.url().includes('/submit') && response.request().method() === 'POST')
  await page.getByRole('button', { name: /提交实验与综合分析/ }).click()
  const receipt = await (await submitResponse).json() as {
    total_score: number
    machine_verifiable_total: number
    grade_status: string
    final_confirmed_score: number | null
    dimension_scores: { problem_diagnosis: number; solution_decision: number; operation_order: number; result_quality: number; analysis_conclusion: number; total: number }
    submissions_remaining: number
  }
  expect(receipt.total_score).toBeGreaterThanOrEqual(0)
  expect(receipt.total_score).toBeLessThanOrEqual(100)
  expect(receipt.machine_verifiable_total).toBe(receipt.total_score)
  expect(receipt.grade_status).toBe('provisional_teacher_review')
  expect(receipt.final_confirmed_score).toBeNull()
  expect(receipt.dimension_scores.total).toBe(receipt.total_score)
  expect(receipt.submissions_remaining).toBe(1)
  await expect(page.getByRole('heading', { name: '服务端机器可验证分' })).toBeVisible()
  await expect(page.getByText('需要教师复核文字语义')).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: '写出能够复核的工程判断。' })).toBeVisible()
  await expect(page.getByLabel('EVM变化判断')).toHaveValue(evmOutcome)

  await page.getByRole('link', { name: '我的成绩' }).click()
  await expect(page.getByRole('table').getByText(studentId)).toHaveCount(0)
  await expect(page.getByText('复基带通信链路：多故障诊断与联合补偿').first()).toBeVisible()
  await expect(page.getByRole('columnheader', { name: '机器分（待复核）' })).toBeVisible()
  await page.getByRole('button', { name: '查看报告' }).first().click()
  await expect(page.getByText('当前状态：待教师复核。机器分不等同于最终确认成绩。')).toBeVisible()
  await expect(page.getByText(/作业模式的原始参考帧用于服务端复核/)).toBeVisible()
  await expect(page.locator('.sp-capture-details')).toHaveCount(0)
  await page.getByRole('button', { name: '退出' }).click()
  await expect(page.getByRole('button', { name: '创建档案' })).toBeVisible()
  await page.getByLabel('学生账号').fill(studentId)
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '登录实验平台' }).click()
  await page.getByRole('link', { name: '查看成绩记录' }).click()
  await expect(page.getByText('复基带通信链路：多故障诊断与联合补偿').first()).toBeVisible()
  await expect(page.getByRole('button', { name: '查看报告' })).toHaveCount(1)
  await Promise.all(responseAudits)
  expect(leakedResponses, JSON.stringify(leakedResponses)).toEqual([])
  expect(leakedKeys).toEqual([])
  const rendered = await page.locator('body').innerText()
  expect(rendered).not.toContain('clean_reference')
  expect(rendered).not.toContain('paired_clean')
})





