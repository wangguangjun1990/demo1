import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import {
  clearPreferences,
  createConversation,
  deletePreference,
  getConversation,
  listConversations,
  listPreferences,
  savePreference,
  streamMessage,
} from './api'
import type { StreamEvent } from './types'

vi.mock('./api', () => ({
  createConversation: vi.fn(),
  listConversations: vi.fn(),
  getConversation: vi.fn(),
  listPreferences: vi.fn(),
  savePreference: vi.fn(),
  deletePreference: vi.fn(),
  clearPreferences: vi.fn(),
  streamMessage: vi.fn(),
}))

const createConversationMock = vi.mocked(createConversation)
const listConversationsMock = vi.mocked(listConversations)
const getConversationMock = vi.mocked(getConversation)
const listPreferencesMock = vi.mocked(listPreferences)
const savePreferenceMock = vi.mocked(savePreference)
const deletePreferenceMock = vi.mocked(deletePreference)
const clearPreferencesMock = vi.mocked(clearPreferences)
const streamMessageMock = vi.mocked(streamMessage)

function event(
  eventType: StreamEvent['event_type'],
  sequence: number,
  payload: Record<string, unknown> = {},
): StreamEvent {
  return {
    version: '1',
    event_id: `event-${sequence}`,
    event_type: eventType,
    sequence,
    conversation_id: 'conversation-1',
    message_id: 'assistant-1',
    created_at: new Date().toISOString(),
    payload,
  }
}

describe('App', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    listConversationsMock.mockResolvedValue([])
    createConversationMock.mockResolvedValue({
      conversationId: 'conversation-1',
      profileId: '00000000-0000-4000-8000-000000000001',
    })
    listPreferencesMock.mockResolvedValue([])
    deletePreferenceMock.mockResolvedValue()
    clearPreferencesMock.mockResolvedValue()
  })

  it('shows history on the left and restores a selected conversation', async () => {
    listConversationsMock.mockResolvedValue([
      {
        conversationId: 'conversation-2',
        profileId: '00000000-0000-4000-8000-000000000002',
        title: '上海到外滩路线',
        messageCount: 2,
        createdAt: '2026-11-11T02:00:00Z',
        updatedAt: '2026-11-11T03:00:00Z',
      },
      {
        conversationId: 'conversation-1',
        profileId: '00000000-0000-4000-8000-000000000001',
        title: '杭州天气',
        messageCount: 2,
        createdAt: '2026-11-11T00:00:00Z',
        updatedAt: '2026-11-11T01:00:00Z',
      },
    ])
    getConversationMock.mockImplementation(async (conversationId) => ({
      conversationId,
      profileId:
        conversationId === 'conversation-2'
          ? '00000000-0000-4000-8000-000000000002'
          : '00000000-0000-4000-8000-000000000001',
      messages: [
        {
          id: `message-${conversationId}`,
          role: 'user',
          content: conversationId === 'conversation-2' ? '从上海怎么去外滩？' : '杭州天气怎么样？',
          status: 'completed',
        },
      ],
    }))

    render(<App />)

    expect(await screen.findByText('从上海怎么去外滩？')).toBeVisible()
    expect(screen.getByRole('button', { name: /上海到外滩路线/ })).toHaveAttribute(
      'aria-current',
      'page',
    )
    await userEvent.click(screen.getByRole('button', { name: /杭州天气/ }))
    expect(await screen.findByText('杭州天气怎么样？')).toBeVisible()
    expect(getConversationMock).toHaveBeenLastCalledWith('conversation-1')
  })

  it('renders streamed tool activity and itinerary', async () => {
    streamMessageMock.mockImplementation(async (_conversation, _content, _signal, onEvent) => {
      onEvent(event('message_start', 0))
      onEvent(event('reasoning_summary', 1, {
        iteration: 1,
        stage: 'analysis',
        summary: '正在分析天气与行程需求。',
      }))
      onEvent(event('model_start', 2, {
        exchange_id: 'exchange-1',
        iteration: 1,
        model: 'gpt-5.6-sol',
        reasoning_effort: 'high',
        input_items: [{ role: 'user', content: '根据明天天气规划杭州一日游' }],
        available_tools: ['query_weather'],
      }))
      onEvent(event('model_result', 3, {
        exchange_id: 'exchange-1',
        status: 'tool_calls',
        duration_ms: 10,
        output_text: '',
        tool_calls: [{ tool: 'query_weather', arguments: { location: '杭州' } }],
      }))
      onEvent(
        event('tool_start', 4, {
          activity_id: 'tool-1',
          iteration: 1,
          source: 'local',
          tool: 'query_weather',
          display_name: '查询天气',
        }),
      )
      onEvent(event('tool_result', 5, {
        activity_id: 'tool-1',
        tool: 'query_weather',
        success: true,
        summary: '调用成功',
        duration_ms: 18,
        details: { condition: '多云', temperature: '16–24°C', source: '模拟天气（稳定伪随机）' },
      }))
      onEvent(event('text_delta', 6, { content: '建议上午游览西湖。' }))
      onEvent(
        event('itinerary', 7, {
          title: '杭州一日游',
          items: [{ time: '09:00', place: '西湖', weather_note: '多云' }],
        }),
      )
      onEvent(event('message_end', 8))
    })

    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: '根据明天天气规划杭州一日游' }))
    expect(await screen.findByText('建议上午游览西湖。')).toBeVisible()
    await userEvent.click(screen.getByText(/^思考了 /))
    expect(screen.getByText('正在分析天气与行程需求。')).toBeVisible()
    expect(screen.getByText('第 1 轮 · gpt-5.6-sol')).toBeVisible()
    expect(screen.getByText('请求数据')).toBeVisible()
    expect(screen.getByText('响应数据')).toBeVisible()
    expect(screen.getByText('查询天气')).toBeVisible()
    expect(screen.getByText('调用成功')).toBeVisible()
    expect(screen.getByText('16–24°C')).toBeVisible()
    expect(screen.getByText('模拟天气（稳定伪随机）')).toBeVisible()
    expect(screen.getByText('杭州一日游', { exact: true })).toBeVisible()
  })

  it('shows the MCP method and concrete call arguments', async () => {
    streamMessageMock.mockImplementation(async (_conversation, _content, _signal, onEvent) => {
      onEvent(event('message_start', 0))
      onEvent(event('tool_start', 1, {
        activity_id: 'mcp-tool-1',
        iteration: 1,
        source: 'mcp',
        tool: 'maps_text_search',
        display_name: '搜索地点',
        arguments: { keywords: '河坊街', city: '杭州' },
      }))
      onEvent(event('tool_result', 2, {
        activity_id: 'mcp-tool-1',
        tool: 'maps_text_search',
        success: true,
        summary: '调用成功',
        duration_ms: 20,
        details: { result_count: 1, source: 'Amap MCP' },
      }))
      onEvent(event('text_delta', 3, { content: '已找到地点。' }))
      onEvent(event('message_end', 4))
    })

    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: '从上海虹桥站到外滩怎么走？' }))
    expect(await screen.findByText('已找到地点。')).toBeVisible()
    await userEvent.click(screen.getByText(/^思考了 /))
    expect(screen.getByText('调用方法')).toBeVisible()
    expect(screen.getByText('maps_text_search')).toBeVisible()
    expect(screen.getByText('调用参数')).toBeVisible()
    expect(screen.getByText(/"keywords": "河坊街"/)).toBeVisible()
    expect(screen.getByText(/"city": "杭州"/)).toBeVisible()
  })

  it('stops an active response', async () => {
    streamMessageMock.mockImplementation(
      async (_conversation, _content, signal, onEvent) => {
        onEvent(event('message_start', 0))
        await new Promise<void>((_resolve, reject) => {
          signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
        })
      },
    )

    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: '杭州明天天气怎么样？' }))
    await userEvent.click(await screen.findByRole('button', { name: '停止生成' }))
    await waitFor(() => expect(screen.getByText('已停止')).toBeVisible())
  })

  it('renders assistant Markdown with GFM while keeping user text literal', async () => {
    streamMessageMock.mockImplementation(async (_conversation, _content, _signal, onEvent) => {
      onEvent(event('message_start', 0))
      onEvent(event('text_delta', 1, {
        content: [
          '## 行程建议',
          '',
          '**西湖**适合上午游览。',
          '',
          '| 时间 | 地点 |',
          '| --- | --- |',
          '| 09:00 | 西湖 |',
          '',
          '- 携带雨具',
        ].join('\n'),
      }))
      onEvent(event('message_end', 2))
    })

    render(<App />)
    const composer = await screen.findByRole('textbox', { name: '输入消息' })
    await userEvent.type(composer, '**用户原文**')
    await userEvent.keyboard('{Enter}')

    expect(await screen.findByRole('heading', { name: '行程建议', level: 2 })).toBeVisible()
    expect(screen.getByText('西湖', { selector: 'strong' })).toBeVisible()
    expect(screen.getByRole('table')).toBeVisible()
    expect(screen.getByText('携带雨具', { selector: 'li' })).toBeVisible()
    const userMessage = screen.getByText('**用户原文**')
    expect(userMessage.querySelector('strong')).toBeNull()
    expect(screen.getAllByText('你')).toHaveLength(1)
  })

  it('confirms a preference suggestion and renders knowledge citations', async () => {
    savePreferenceMock.mockResolvedValue({
      profile_id: '00000000-0000-4000-8000-000000000001',
      key: 'travel_pace',
      label: '旅行节奏',
      value: '轻松',
      created_at: '2026-11-10T00:00:00Z',
      updated_at: '2026-11-10T00:00:00Z',
    })
    streamMessageMock.mockImplementation(async (_conversation, _content, _signal, onEvent) => {
      onEvent(event('message_start', 0))
      onEvent(event('memory_suggestion', 1, {
        preference_key: 'travel_pace',
        label: '旅行节奏',
        value: '轻松',
        reason: '你明确提到了旅行节奏。',
      }))
      onEvent(event('text_delta', 2, { content: '请确认是否保存。' }))
      onEvent(event('citations', 3, {
        citations: [{
          citation_id: 'K1',
          document_id: 'hangzhou-west-lake',
          title: '杭州西湖步行与游览建议',
          excerpt: '西湖景区适合按片区安排步行路线。',
          source_url: 'https://wgly.hangzhou.gov.cn/',
          updated_at: '2026-11-10',
          educational: true,
        }],
      }))
      onEvent(event('message_end', 4))
    })

    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: '杭州明天天气怎么样？' }))
    expect(await screen.findByText('你明确提到了旅行节奏。')).toBeVisible()
    expect(screen.getByText('杭州西湖步行与游览建议')).toBeVisible()
    expect(screen.getByText('教学资料')).toBeVisible()

    await userEvent.click(screen.getByRole('button', { name: '保存' }))
    await waitFor(() => expect(savePreferenceMock).toHaveBeenCalledWith(
      '00000000-0000-4000-8000-000000000001',
      'travel_pace',
      '轻松',
    ))
    expect(screen.getByRole('button', { name: '删除旅行节奏' })).toBeVisible()
  })
})
