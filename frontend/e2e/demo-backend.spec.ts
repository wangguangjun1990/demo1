import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

async function startFreshConversation(page: Page) {
  await page.goto('/')
  await page.getByRole('button', { name: '新建会话' }).click()
  await expect(
    page.getByRole('button', { name: '杭州明天天气怎么样？', exact: true }),
  ).toBeVisible()
}

async function approveNextTool(page: Page) {
  await page.getByRole('button', { name: '批准' }).click()
}

test('runs weather-only flow through the FastAPI demo backend', async ({ page }) => {
  await startFreshConversation(page)
  await page.getByRole('button', { name: '杭州明天天气怎么样？', exact: true }).click()
  await approveNextTool(page)
  await expect(page.getByText(/杭州.*预计多云/)).toBeVisible()
  await page.getByText(/^思考了 /).click()
  await expect(page.getByText('查询天气')).toBeVisible()
  await expect(page.getByText('本地 Tool')).toBeVisible()
  await expect(page.locator('.activity-list').getByText(/高德 MCP/)).toHaveCount(0)
})

test('runs route-only flow through the FastAPI demo backend', async ({ page }) => {
  await startFreshConversation(page)
  await page.getByRole('button', { name: '从上海虹桥站到外滩怎么走？', exact: true }).click()
  await approveNextTool(page)
  await page.getByText(/^思考了 /).click()
  await expect(page.getByText('规划公共交通路线')).toBeVisible()
  await expect(page.locator('.activity-list').getByText(/高德 MCP/)).toBeVisible()
  await expect(page.getByText('调用方法')).toBeVisible()
  await expect(page.getByText('maps_direction_transit_integrated')).toBeVisible()
  await expect(page.getByText('调用参数')).toBeVisible()
  await expect(page.locator('.mcp-arguments')).toContainText('origin')
  await expect(page.locator('.mcp-arguments')).toContainText('destination')
  await expect(page.getByText('上海示例行程')).toBeVisible()
})

test('runs combined weather and route flow through the FastAPI demo backend', async ({ page }) => {
  await startFreshConversation(page)
  await page.getByRole('button', { name: '根据明天天气规划杭州一日游', exact: true }).click()
  await approveNextTool(page)
  await approveNextTool(page)
  await page.getByText(/^思考了 /).click()
  await expect(page.getByText('查询天气')).toBeVisible()
  await expect(page.getByText('规划公共交通路线')).toBeVisible()
  await expect(page.getByText('杭州示例行程')).toBeVisible()
})

test('persists confirmed memory, shows citations, and clears the profile', async ({ page }) => {
  await startFreshConversation(page)
  const composer = page.getByRole('textbox', { name: '输入消息' })
  await composer.fill('我喜欢轻松节奏')
  await composer.press('Enter')
  await approveNextTool(page)
  await expect(page.getByText('你明确提到了旅行节奏。')).toBeVisible()
  await page.getByRole('button', { name: '保存' }).click()
  await expect(page.getByRole('button', { name: '删除旅行节奏' })).toBeVisible()

  await page.reload()
  await expect(page.getByRole('button', { name: '删除旅行节奏' })).toBeVisible()
  await page.getByRole('textbox', { name: '输入消息' }).fill('杭州明天天气怎么样？')
  await page.getByRole('textbox', { name: '输入消息' }).press('Enter')
  await approveNextTool(page)
  await expect(page.getByText('本轮采用')).toBeVisible()
  await expect(page.locator('.applied-memory').getByText('轻松')).toBeVisible()

  await page.getByRole('textbox', { name: '输入消息' }).fill('请介绍杭州西湖怎么玩')
  await page.getByRole('textbox', { name: '输入消息' }).press('Enter')
  await approveNextTool(page)
  await expect(
    page.getByRole('complementary', { name: '执行详情' }).getByText('杭州西湖步行与游览建议'),
  ).toBeVisible()
  await expect(page.getByText('教学资料', { exact: true })).toBeVisible()
  await expect(page.getByText(/\[K1\]/)).toBeVisible()

  await page.getByRole('button', { name: '清空旅行偏好' }).click()
  await expect(page.getByText('暂无已保存偏好')).toBeVisible()
  await page.reload()
  await expect(page.getByText('暂无已保存偏好')).toBeVisible()
  await page.getByRole('textbox', { name: '输入消息' }).fill('杭州明天天气怎么样？')
  await page.getByRole('textbox', { name: '输入消息' }).press('Enter')
  await page.getByText(/^思考了 /).last().click()
  await expect(
    page.getByText('已复用本会话中的结果，未重新调用工具'),
  ).toBeVisible()
  await expect(page.getByText('本轮采用')).toHaveCount(0)
})

