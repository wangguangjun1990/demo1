import { describe, expect, it } from 'vitest'
import { chatReducer, initialState } from './chatReducer'
import type { StreamEvent } from './types'

function event(eventType: StreamEvent['event_type'], sequence: number, payload = {}): StreamEvent {
  return {
    version: '1', event_id: `event-${sequence}`, event_type: eventType, sequence,
    conversation_id: 'conversation-1', message_id: 'assistant-1', created_at: new Date().toISOString(), payload,
  }
}

describe('chatReducer', () => {
  it('restores persisted messages and clears transient execution state', () => {
    const state = chatReducer(
      {
        ...initialState,
        status: 'completed',
        activities: [{
          id: 'tool-1', messageId: 'assistant-1', tool: 'query_weather', source: 'local',
          displayName: '查询天气', iteration: 1, status: 'success',
        }],
      },
      {
        type: 'conversation_loaded',
        conversationId: 'conversation-2',
        profileId: 'profile-2',
        messages: [{ id: 'message-1', role: 'user', content: '历史消息', status: 'completed' }],
      },
    )
    expect(state.conversationId).toBe('conversation-2')
    expect(state.messages[0].content).toBe('历史消息')
    expect(state.activities).toEqual([])
    expect(state.status).toBe('idle')
  })

  it('appends streamed text and completes the assistant message', () => {
    let state = chatReducer(initialState, {
      type: 'conversation_ready',
      conversationId: 'conversation-1',
      profileId: 'profile-1',
    })
    state = chatReducer(state, { type: 'send', id: 'user-1', content: '规划杭州一日游' })
    state = chatReducer(state, { type: 'event', event: event('message_start', 0) })
    state = chatReducer(state, { type: 'event', event: event('text_delta', 1, { content: '上午游览西湖' }) })
    state = chatReducer(state, { type: 'event', event: event('message_end', 2) })
    expect(state.messages.at(-1)?.content).toBe('上午游览西湖')
    expect(state.status).toBe('completed')
  })

  it('tracks local and MCP tool activity separately', () => {
    let state = chatReducer(initialState, { type: 'event', event: event('reasoning_summary', 0, { iteration: 1, stage: 'analysis', summary: '正在分析请求。' }) })
    state = chatReducer(state, { type: 'event', event: event('tool_start', 1, { activity_id: 'tool-1', iteration: 1, source: 'local', tool: 'query_weather', display_name: '查询天气' }) })
    state = chatReducer(state, { type: 'event', event: event('tool_result', 2, { activity_id: 'tool-1', source: 'local', tool: 'query_weather', success: true, summary: '调用成功', duration_ms: 12, details: { condition: '多云' } }) })
    expect(state.reasoningSummaries[0]).toMatchObject({ iteration: 1, stage: 'analysis' })
    expect(state.activities[0]).toMatchObject({ id: 'tool-1', source: 'local', status: 'success', durationMs: 12, details: { condition: '多云' } })
  })

  it('keeps MCP method arguments from start through result', () => {
    let state = chatReducer(initialState, {
      type: 'event',
      event: event('tool_start', 0, {
        activity_id: 'mcp-tool-1',
        iteration: 1,
        source: 'mcp',
        tool: 'maps_text_search',
        display_name: '搜索地点',
        arguments: { keywords: '河坊街', city: '杭州' },
      }),
    })
    state = chatReducer(state, {
      type: 'event',
      event: event('tool_result', 1, {
        activity_id: 'mcp-tool-1',
        tool: 'maps_text_search',
        success: true,
        summary: '调用成功',
        duration_ms: 20,
        details: { result_count: 1 },
      }),
    })

    expect(state.activities[0]).toMatchObject({
      tool: 'maps_text_search',
      source: 'mcp',
      status: 'success',
      arguments: { keywords: '河坊街', city: '杭州' },
    })
  })

  it('keeps a tool pending until approval and records rejection', () => {
    let state = chatReducer(initialState, {
      type: 'event',
      event: event('tool_approval', 0, {
        activity_id: 'tool-approval-1',
        iteration: 1,
        source: 'mcp',
        tool: 'maps_direction_transit_integrated',
        display_name: '规划公共交通路线',
        arguments: { origin: '上海虹桥站', destination: '外滩' },
      }),
    })
    expect(state.activities[0]).toMatchObject({
      id: 'tool-approval-1',
      status: 'awaiting_approval',
      arguments: { origin: '上海虹桥站', destination: '外滩' },
    })

    state = chatReducer(state, {
      type: 'event',
      event: event('tool_result', 1, {
        activity_id: 'tool-approval-1',
        tool: 'maps_direction_transit_integrated',
        success: false,
        rejected: true,
        summary: '用户已拒绝执行',
        details: { error: 'user_rejected' },
      }),
    })
    expect(state.activities[0]).toMatchObject({
      status: 'rejected',
      summary: '用户已拒绝执行',
    })
  })

  it('shows a reused result without marking the tool as executed', () => {
    const state = chatReducer(initialState, {
      type: 'event',
      event: event('tool_reuse', 0, {
        activity_id: 'cached-weather-1',
        iteration: 1,
        source: 'local',
        tool: 'query_weather',
        display_name: '查询天气',
        summary: '已复用本会话中的结果，未重新调用工具',
        details: { location: '杭州', temperature: '10–18°C' },
      }),
    })

    expect(state.activities[0]).toMatchObject({
      id: 'cached-weather-1',
      status: 'reused',
      summary: '已复用本会话中的结果，未重新调用工具',
    })
    expect(state.status).toBe('thinking')
  })

  it('associates safe model exchange data with the assistant message', () => {
    let state = chatReducer(initialState, {
      type: 'event',
      event: event('model_start', 0, {
        exchange_id: 'exchange-1',
        iteration: 1,
        model: 'gpt-5.6-sol',
        reasoning_effort: 'high',
        input_items: [{ role: 'user', content: '规划杭州行程' }],
        available_tools: ['query_weather'],
      }),
    })
    state = chatReducer(state, {
      type: 'event',
      event: event('model_result', 1, {
        exchange_id: 'exchange-1',
        status: 'tool_calls',
        duration_ms: 21,
        output_text: '',
        tool_calls: [{ tool: 'query_weather', arguments: { location: '杭州' } }],
      }),
    })
    expect(state.modelExchanges[0]).toMatchObject({
      id: 'exchange-1',
      messageId: 'assistant-1',
      model: 'gpt-5.6-sol',
      reasoningEffort: 'high',
      status: 'tool_calls',
      durationMs: 21,
    })
  })

  it('stores itinerary data and marks a cancelled stream', () => {
    let state = chatReducer(initialState, { type: 'event', event: event('message_start', 0) })
    state = chatReducer(state, {
      type: 'event',
      event: event('itinerary', 1, {
        title: '杭州一日游',
        items: [{ time: '09:00', place: '西湖' }],
      }),
    })
    state = chatReducer(state, { type: 'cancelled' })
    expect(state.itinerary?.title).toBe('杭州一日游')
    expect(state.status).toBe('cancelled')
    expect(state.messages[0].status).toBe('cancelled')
  })

  it('tracks applied memory, pending suggestions, saved preferences, and citations', () => {
    let state = chatReducer(initialState, {
      type: 'event',
      event: event('memory_context', 0, {
        preferences: [{ preference_key: 'travel_pace', label: '旅行节奏', value: '轻松' }],
      }),
    })
    state = chatReducer(state, {
      type: 'event',
      event: event('memory_suggestion', 1, {
        preference_key: 'interests', label: '兴趣偏好', value: ['历史'], reason: '用户明确说明',
      }),
    })
    state = chatReducer(state, {
      type: 'event',
      event: event('citations', 2, {
        citations: [{
          citation_id: 'K1', document_id: 'doc-1', title: '资料', excerpt: '摘要',
          source_url: 'https://example.com', updated_at: '2026-11-10', educational: true,
        }],
      }),
    })
    state = chatReducer(state, {
      type: 'preference_saved',
      preference: {
        profile_id: 'profile-1', key: 'interests', label: '兴趣偏好', value: ['历史'],
        created_at: '2026-11-10T00:00:00Z', updated_at: '2026-11-10T00:00:00Z',
      },
    })
    expect(state.appliedMemories[0].value).toBe('轻松')
    expect(state.suggestions).toHaveLength(0)
    expect(state.savedPreferences[0].key).toBe('interests')
    expect(state.citations[0].citation_id).toBe('K1')
  })
})

