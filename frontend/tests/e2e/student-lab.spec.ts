import { expect, test } from '@playwright/test'

const password = 'CommDoctor-E2E-Password-2026'
const longText = 'The statement is grounded in this frame’s measured I/Q evidence, its paired BER, and the post-compensation checks. It discusses the chosen method, its effect, residual error, and the limits of one noisy finite sample. '

test('a student completes the five-stage assignment using live signal measurements', async ({ page }) => {
  const studentId = `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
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
  await page.getByLabel(/决策理由/).fill('The region measurements support both a receiver DC bias and a persistent carrier rotation. I choose the full-frame mean and squared-signal FFT, remove DC before derotation, and acknowledge finite-sample estimator error.')
  await page.getByRole('button', { name: /提交方案/ }).click()
  await expect(page.getByRole('heading', { name: '配置补偿，然后看它真正改变了什么。' })).toBeVisible()

  await page.getByRole('button', { name: '预演当前方案' }).click()
  await expect(page.getByRole('heading', { name: '信号处理质量报告' })).toBeVisible()
  const executionResponse = page.waitForResponse(response => response.url().includes('/execute') && response.request().method() === 'POST')
  await page.getByRole('button', { name: /执行补偿并记录结果/ }).click()
  const execution = await (await executionResponse).json() as { execution: { before: { ber: number }; after: { ber: number } } }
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
  await page.locator('.sp-analysis-quality select').selectOption(outcome)
  for (const textarea of await page.locator('.sp-analysis-field textarea').all()) await textarea.fill(longText)
  for (const index of [0, 1, 2]) await page.locator('.sp-tag-group').nth(0).locator('input').nth(index).check()
  await page.locator('.sp-tag-group').nth(1).locator('input').nth(0).check()
  await page.locator('.sp-tag-group').nth(1).locator('input').nth(1).check()

  const submitResponse = page.waitForResponse(response => response.url().includes('/submit') && response.request().method() === 'POST')
  await page.getByRole('button', { name: /提交作业并检查评分状态/ }).click()
  const pendingResponse = await submitResponse
  expect(pendingResponse.status()).toBe(409)
  const pending = await pendingResponse.json() as { detail: { code: string } }
  expect(pending.detail.code).toBe('POLICY_APPROVAL_PENDING')
  await expect(page.getByRole('alert').filter({ hasText: 'POLICY_APPROVAL_PENDING' })).toBeVisible()

  await page.getByRole('link', { name: '我的成绩' }).click()
  await expect(page.getByRole('table').getByText(studentId)).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '这里还没有提交记录' })).toBeVisible()
})

test('grade history renders legacy and pending rows with missing scores and detail fields', async ({ page }) => {
  const studentId = `legacy-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`
  await page.goto('/#/student')
  await page.getByRole('button', { name: '创建档案' }).click()
  await page.getByLabel('学生账号').fill(studentId)
  await page.getByLabel('显示名称').fill('Legacy history')
  await page.getByLabel('密码').fill(password)
  await page.getByRole('button', { name: '创建档案并登录' }).click()
  await page.route('**/api/student/grades', route => route.fulfill({ json: { records: [
    { submission_id: 'legacy-missing-fields', mode: 'assignment', status: 'POLICY_APPROVAL_PENDING', attempt_number: 1, attempt_count: 1 },
  ] } }))
  await page.route('**/api/student/grades/legacy-missing-fields', route => route.fulfill({ json: {
    submission_id: 'legacy-missing-fields', mode: 'assignment', status: 'POLICY_APPROVAL_PENDING',
    snapshot: { mode: 'assignment' },
  } }))
  await page.getByRole('link', { name: '我的成绩' }).click()
  await expect(page.getByRole('cell', { name: '待批' }).first()).toBeVisible()
  await page.getByRole('button', { name: '查看报告' }).click()
  await expect(page.getByText('正式评分政策尚未批准。本条记录不展示正式成绩或最高分。')).toBeVisible()
  await expect(page.locator('.sp-grade-detail')).toBeVisible()
})



