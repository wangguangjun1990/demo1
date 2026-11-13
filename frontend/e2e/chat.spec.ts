import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

async function mockConversation(page: Page, conversationId: string, profileId: string) {
  await page.route('**/api/conversations', (route) => {
    if (route.request().method() === 'GET') {
      return route.fulfill({ status: 200, contentType: 'application/json', body: '[]' })
    }
    return route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify({ conversation_id: conversationId, profile_id: profileId }),
    })
  })
}

test('requires confirmation before a tool call', async ({ page }, testInfo) => {
  let approval: unknown = null
  await mockConversation(
    page,
    'approval-demo',
    '00000000-0000-4000-8000-000000000010',
  )
  await page.route('**/api/conversations/approval-demo/messages/stream', (route) => {
    const base = {
      version: '1',
      conversation_id: 'approval-demo',
      message_id: 'approval-answer',
      created_at: new Date().toISOString(),
    }
    const frames = [
      { ...base, event_id: '1', event_type: 'message_start', sequence: 0, payload: {} },
      {
        ...base,
        event_id: '2',
        event_type: 'tool_approval',
        sequence: 1,
        payload: {
          activity_id: 'approval-1',
          iteration: 1,
          source: 'local',
          tool: 'query_weather',
          display_name: '查询天气',
          arguments: { location: '杭州', forecast_date: '2026-11-12' },
        },
      },
    ]
    return route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: frames.map((item) => `data: ${JSON.stringify(item)}\n\n`).join(''),
    })
  })
  await page.route(
    '**/api/conversations/approval-demo/tool-approvals/approval-1',
    async (route) => {
      approval = route.request().postDataJSON()
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ approved: true }),
      })
    },
  )

  await page.goto('/')
  await page.getByRole('button', { name: '杭州明天天气怎么样？' }).click()
  await expect(page.getByText('确认后才会执行此工具')).toBeVisible()
  await page.getByText('查看调用参数').click()
  await expect(page.getByText(/forecast_date/)).toBeVisible()
  await page.getByRole('button', { name: '批准' }).click()
  await expect.poll(() => approval).toEqual({ approved: true })
  await page.screenshot({ path: testInfo.outputPath('tool-approval.png'), fullPage: true })

  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() =>
    document.documentElement.scrollWidth <= document.documentElement.clientWidth,
  )).toBe(true)
})

test('streams a weather-aware itinerary', async ({ page }, testInfo) => {
  await mockConversation(page, 'demo', '00000000-0000-4000-8000-000000000001')
  await page.route('**/api/conversations/demo/messages/stream', (route) => {
    const base = { version: '1', conversation_id: 'demo', message_id: 'answer', created_at: new Date().toISOString() }
    const frames = [
      { ...base, event_id: '1', event_type: 'message_start', sequence: 0, payload: {} },
      { ...base, event_id: '2', event_type: 'reasoning_summary', sequence: 1, payload: { iteration: 1, stage: 'analysis', summary: '正在分析天气与行程需求。' } },
      { ...base, event_id: '3', event_type: 'model_start', sequence: 2, payload: { exchange_id: 'exchange-1', iteration: 1, model: 'gpt-5.6-sol', reasoning_effort: 'high', input_items: [{ role: 'user', content: '根据明天天气规划杭州一日游' }], available_tools: ['query_weather'] } },
      { ...base, event_id: '4', event_type: 'model_result', sequence: 3, payload: { exchange_id: 'exchange-1', status: 'tool_calls', duration_ms: 18, output_text: '', tool_calls: [{ tool: 'query_weather', arguments: { location: '杭州' } }] } },
      { ...base, event_id: '5', event_type: 'tool_start', sequence: 4, payload: { activity_id: 'tool-1', source: 'local', tool: 'query_weather', display_name: '查询天气' } },
      { ...base, event_id: '6', event_type: 'tool_result', sequence: 5, payload: { activity_id: 'tool-1', source: 'local', tool: 'query_weather', success: true, summary: '调用成功' } },
      { ...base, event_id: '7', event_type: 'text_delta', sequence: 6, payload: { content: ['## 行程建议', '', '**西湖**适合上午游览。', '', '| 时间 | 地点 |', '| --- | --- |', '| 09:00 | 西湖 |', '', '- 携带雨具'].join('\n') } },
      { ...base, event_id: '8', event_type: 'itinerary', sequence: 7, payload: { title: '杭州一日游', date: '2026-11-11', items: [{ time: '09:00', place: '西湖', transport_mode: '公交', estimated_duration: '30分钟', weather_note: '多云' }] } },
      { ...base, event_id: '9', event_type: 'message_end', sequence: 8, payload: { finish_reason: 'stop' } },
    ]
    route.fulfill({ status: 200, contentType: 'text/event-stream', body: frames.map((item) => `data: ${JSON.stringify(item)}\n\n`).join('') })
  })
  await page.goto('/')
  await page.getByRole('button', { name: '根据明天天气规划杭州一日游' }).click()
  const answer = page.locator('.markdown-body')
  await expect(answer.getByRole('heading', { name: '行程建议', level: 2 })).toBeVisible()
  await expect(answer.locator('strong')).toHaveText('西湖')
  await expect(answer.getByRole('table')).toBeVisible()
  await expect(answer.locator('li')).toHaveText('携带雨具')
  await expect(page.getByText('杭州一日游', { exact: true })).toBeVisible()
  await page.getByText(/^思考了 /).click()
  await expect(page.getByText('第 1 轮 · gpt-5.6-sol')).toBeVisible()
  await expect(page.getByText('查询天气')).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('travel-agent.png'), fullPage: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() =>
    document.documentElement.scrollWidth <= document.documentElement.clientWidth,
  )).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('travel-agent-mobile.png'), fullPage: true })
})

test('shows ambiguity clarification without inventing a route', async ({ page }) => {
  await mockConversation(page, 'ambiguous', '00000000-0000-4000-8000-000000000002')
  await page.route('**/api/conversations/ambiguous/messages/stream', (route) => {
    const base = { version: '1', conversation_id: 'ambiguous', message_id: 'answer', created_at: new Date().toISOString() }
    const frames = [
      { ...base, event_id: '1', event_type: 'message_start', sequence: 0, payload: {} },
      { ...base, event_id: '2', event_type: 'text_delta', sequence: 1, payload: { content: '找到多个同名地点，请确认具体城市和地址。' } },
      { ...base, event_id: '3', event_type: 'message_end', sequence: 2, payload: { finish_reason: 'stop' } },
    ]
    route.fulfill({ status: 200, contentType: 'text/event-stream', body: frames.map((item) => `data: ${JSON.stringify(item)}\n\n`).join('') })
  })
  await page.goto('/')
  await page.getByLabel('输入消息').fill('从火车站去万达')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByText('找到多个同名地点，请确认具体城市和地址。')).toBeVisible()
  await expect(page.getByText('完成路线规划后生成')).toBeVisible()
})

test('shows an upstream failure and retries the turn', async ({ page }) => {
  let attempts = 0
  await mockConversation(page, 'retry', '00000000-0000-4000-8000-000000000003')
  await page.route('**/api/conversations/retry/messages/stream', (route) => {
    attempts += 1
    const base = { version: '1', conversation_id: 'retry', message_id: `answer-${attempts}`, created_at: new Date().toISOString() }
    const frames = attempts === 1
      ? [
          { ...base, event_id: '1', event_type: 'message_start', sequence: 0, payload: {} },
          { ...base, event_id: '2', event_type: 'error', sequence: 1, payload: { message: '地图服务暂时不可用' } },
        ]
      : [
          { ...base, event_id: '3', event_type: 'message_start', sequence: 0, payload: {} },
          { ...base, event_id: '4', event_type: 'text_delta', sequence: 1, payload: { content: '重试成功' } },
          { ...base, event_id: '5', event_type: 'message_end', sequence: 2, payload: {} },
        ]
    route.fulfill({ status: 200, contentType: 'text/event-stream', body: frames.map((item) => `data: ${JSON.stringify(item)}\n\n`).join('') })
  })
  await page.goto('/')
  await page.getByLabel('输入消息').fill('规划路线')
  await page.getByRole('button', { name: '发送' }).click()
  await expect(page.getByText('地图服务暂时不可用')).toBeVisible()
  await page.getByTitle('重试').click()
  await expect(page.getByText('重试成功')).toBeVisible()
})

test('cancels an active streaming response', async ({ page }) => {
  await mockConversation(page, 'cancel', '00000000-0000-4000-8000-000000000004')
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window)
    window.fetch = (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      if (!url.includes('/messages/stream')) return originalFetch(input, init)
      const encoder = new TextEncoder()
      const event = {
        version: '1', event_id: 'start', event_type: 'message_start', sequence: 0,
        conversation_id: 'cancel', message_id: 'answer', created_at: new Date().toISOString(), payload: {},
      }
      const body = new ReadableStream({
        start(controller) {
          controller.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`))
          init?.signal?.addEventListener('abort', () => controller.error(new DOMException('Aborted', 'AbortError')))
        },
      })
      return Promise.resolve(new Response(body, { headers: { 'Content-Type': 'text/event-stream' } }))
    }
  })
  await page.goto('/')
  await page.getByLabel('输入消息').fill('慢速规划')
  await page.getByRole('button', { name: '发送' }).click()
  await page.getByRole('button', { name: '停止生成' }).click()
  await expect(page.getByText('已停止')).toBeVisible()
})

