import type {
  AppliedMemory,
  ChatMessage,
  ChatStatus,
  Itinerary,
  KnowledgeCitation,
  MemorySuggestion,
  ModelExchange,
  ReasoningSummary,
  StreamEvent,
  ToolActivity,
  TravelPreference,
  PreferenceKey,
} from './types'

export interface ChatState {
  conversationId: string | null
  profileId: string | null
  status: ChatStatus
  messages: ChatMessage[]
  reasoningSummaries: ReasoningSummary[]
  modelExchanges: ModelExchange[]
  activities: ToolActivity[]
  itinerary: Itinerary | null
  appliedMemories: AppliedMemory[]
  suggestions: MemorySuggestion[]
  savedPreferences: TravelPreference[]
  citations: KnowledgeCitation[]
  error: string | null
  lastUserContent: string | null
}

export type ChatAction =
  | { type: 'conversation_ready'; conversationId: string; profileId: string }
  | {
      type: 'conversation_loaded'
      conversationId: string
      profileId: string
      messages: ChatMessage[]
    }
  | { type: 'send'; id: string; content: string }
  | { type: 'event'; event: StreamEvent }
  | { type: 'failed'; message: string }
  | { type: 'cancelled' }
  | { type: 'preferences_loaded'; preferences: TravelPreference[] }
  | { type: 'preference_saved'; preference: TravelPreference }
  | { type: 'preference_deleted'; key: PreferenceKey }
  | { type: 'preferences_cleared' }
  | { type: 'suggestion_ignored'; key: PreferenceKey }

export const initialState: ChatState = {
  conversationId: null,
  profileId: null,
  status: 'connecting',
  messages: [],
  reasoningSummaries: [],
  modelExchanges: [],
  activities: [],
  itinerary: null,
  appliedMemories: [],
  suggestions: [],
  savedPreferences: [],
  citations: [],
  error: null,
  lastUserContent: null,
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case 'conversation_ready':
      return {
        ...state,
        conversationId: action.conversationId,
        profileId: action.profileId,
        status: 'idle',
        messages: [],
        reasoningSummaries: [],
        modelExchanges: [],
        activities: [],
        itinerary: null,
        appliedMemories: [],
        suggestions: [],
        citations: [],
        error: null,
        lastUserContent: null,
      }
    case 'conversation_loaded':
      return {
        ...state,
        conversationId: action.conversationId,
        profileId: action.profileId,
        status: 'idle',
        messages: action.messages,
        reasoningSummaries: [],
        modelExchanges: [],
        activities: [],
        itinerary: null,
        appliedMemories: [],
        suggestions: [],
        citations: [],
        error: null,
        lastUserContent: null,
      }
    case 'send':
      return {
        ...state,
        status: 'thinking',
        error: null,
        itinerary: null,
        appliedMemories: [],
        citations: [],
        lastUserContent: action.content,
        messages: [...state.messages, { id: action.id, role: 'user', content: action.content }],
      }
    case 'cancelled':
      return {
        ...state,
        status: 'cancelled',
        messages: state.messages.map((message) =>
          message.status === 'streaming' ? { ...message, status: 'cancelled' } : message,
        ),
      }
    case 'failed':
      return { ...state, status: 'failed', error: action.message }
    case 'preferences_loaded':
      return { ...state, savedPreferences: action.preferences }
    case 'preference_saved':
      return {
        ...state,
        savedPreferences: [
          ...state.savedPreferences.filter((item) => item.key !== action.preference.key),
          action.preference,
        ].sort((left, right) => left.key.localeCompare(right.key)),
        suggestions: state.suggestions.filter((item) => item.key !== action.preference.key),
      }
    case 'preference_deleted':
      return {
        ...state,
        savedPreferences: state.savedPreferences.filter((item) => item.key !== action.key),
      }
    case 'preferences_cleared':
      return { ...state, savedPreferences: [], appliedMemories: [] }
    case 'suggestion_ignored':
      return {
        ...state,
        suggestions: state.suggestions.filter((item) => item.key !== action.key),
      }
    case 'event':
      return reduceEvent(state, action.event)
  }
}

function reduceEvent(state: ChatState, event: StreamEvent): ChatState {
  const payload = event.payload
  if (event.event_type === 'message_start') {
    return {
      ...state,
      status: 'thinking',
      messages: [
        ...state.messages,
        {
          id: event.message_id,
          role: 'assistant',
          content: '',
          status: 'streaming',
          startedAt: event.created_at,
        },
      ],
    }
  }
  if (event.event_type === 'text_delta') {
    const content = String(payload.content ?? '')
    return {
      ...state,
      status: 'streaming',
      messages: state.messages.map((message) =>
        message.id === event.message_id
          ? { ...message, content: message.content + content, status: 'streaming' }
          : message,
      ),
    }
  }
  if (event.event_type === 'reasoning_summary') {
    const stage = payload.stage
    const reasoning: ReasoningSummary = {
      id: event.event_id,
      messageId: event.message_id,
      iteration: Number(payload.iteration ?? 1),
      stage:
        stage === 'planning' || stage === 'integration' ? stage : 'analysis',
      summary: String(payload.summary ?? '正在处理请求。'),
    }
    return {
      ...state,
      status: 'thinking',
      reasoningSummaries: [...state.reasoningSummaries, reasoning],
    }
  }
  if (event.event_type === 'model_start') {
    const inputItems = Array.isArray(payload.input_items)
      ? (payload.input_items as Record<string, unknown>[])
      : []
    const availableTools = Array.isArray(payload.available_tools)
      ? payload.available_tools.map(String)
      : []
    const exchange: ModelExchange = {
      id: String(payload.exchange_id ?? event.event_id),
      messageId: event.message_id,
      iteration: Number(payload.iteration ?? 1),
      model: String(payload.model ?? ''),
      reasoningEffort: String(payload.reasoning_effort ?? ''),
      status: 'running',
      inputItems,
      availableTools,
    }
    return {
      ...state,
      status: 'thinking',
      modelExchanges: [...state.modelExchanges, exchange],
    }
  }
  if (event.event_type === 'model_result') {
    const exchangeId = String(payload.exchange_id ?? '')
    const status = payload.status
    const normalizedStatus: ModelExchange['status'] =
      status === 'tool_calls' || status === 'completed' || status === 'failed'
        ? status
        : 'completed'
    return {
      ...state,
      modelExchanges: state.modelExchanges.map((exchange) =>
        exchange.id === exchangeId
          ? {
              ...exchange,
              status: normalizedStatus,
              durationMs: Number(payload.duration_ms ?? 0),
              outputText: String(payload.output_text ?? ''),
              toolCalls: Array.isArray(payload.tool_calls)
                ? (payload.tool_calls as Record<string, unknown>[])
                : [],
              error: payload.error ? String(payload.error) : undefined,
            }
          : exchange,
      ),
    }
  }
  if (event.event_type === 'tool_approval') {
    const rawArguments = payload.arguments
    const activity: ToolActivity = {
      id: String(payload.activity_id ?? event.event_id),
      messageId: event.message_id,
      source: payload.source === 'mcp' ? 'mcp' : 'local',
      tool: String(payload.tool ?? ''),
      displayName: String(payload.display_name ?? payload.tool ?? '执行工具'),
      iteration: Number(payload.iteration ?? 1),
      status: 'awaiting_approval',
      arguments:
        rawArguments && typeof rawArguments === 'object' && !Array.isArray(rawArguments)
          ? (rawArguments as Record<string, unknown>)
          : {},
    }
    return {
      ...state,
      status: 'tool_running',
      activities: [...state.activities, activity],
    }
  }
  if (event.event_type === 'tool_reuse') {
    const rawArguments = payload.arguments
    const rawDetails = payload.details
    const details =
      rawDetails && typeof rawDetails === 'object' && !Array.isArray(rawDetails)
        ? (rawDetails as Record<string, string | number | string[] | null>)
        : undefined
    const activity: ToolActivity = {
      id: String(payload.activity_id ?? event.event_id),
      messageId: event.message_id,
      source: payload.source === 'mcp' ? 'mcp' : 'local',
      tool: String(payload.tool ?? ''),
      displayName: String(payload.display_name ?? payload.tool ?? '复用工具结果'),
      iteration: Number(payload.iteration ?? 1),
      status: 'reused',
      arguments:
        rawArguments && typeof rawArguments === 'object' && !Array.isArray(rawArguments)
          ? (rawArguments as Record<string, unknown>)
          : undefined,
      summary: String(payload.summary ?? '已复用本会话中的结果'),
      details,
    }
    return {
      ...state,
      status: 'thinking',
      activities: [...state.activities, activity],
    }
  }
  if (event.event_type === 'tool_start') {
    const rawArguments = payload.arguments
    const activity: ToolActivity = {
      id: String(payload.activity_id ?? event.event_id),
      messageId: event.message_id,
      source: payload.source === 'mcp' ? 'mcp' : 'local',
      tool: String(payload.tool ?? ''),
      displayName: String(payload.display_name ?? payload.tool ?? '执行工具'),
      iteration: Number(payload.iteration ?? 1),
      status: 'running',
      arguments:
        rawArguments && typeof rawArguments === 'object' && !Array.isArray(rawArguments)
          ? (rawArguments as Record<string, unknown>)
          : undefined,
    }
    const exists = state.activities.some((item) => item.id === activity.id)
    return {
      ...state,
      status: 'tool_running',
      activities: exists
        ? state.activities.map((item) =>
            item.id === activity.id
              ? {
                  ...item,
                  ...activity,
                  arguments: activity.arguments ?? item.arguments,
                }
              : item,
          )
        : [...state.activities, activity],
    }
  }
  if (event.event_type === 'tool_result') {
    const tool = String(payload.tool ?? '')
    const activityId = String(payload.activity_id ?? '')
    const rawDetails = payload.details
    const details =
      rawDetails && typeof rawDetails === 'object' && !Array.isArray(rawDetails)
        ? (rawDetails as Record<string, string | number | string[] | null>)
        : undefined
    return {
      ...state,
      status: 'thinking',
      activities: state.activities.map((activity) =>
        (activityId ? activity.id === activityId : activity.tool === tool) &&
        (activity.status === 'running' || activity.status === 'awaiting_approval')
          ? {
              ...activity,
              status: payload.success
                ? 'success'
                : payload.rejected
                  ? 'rejected'
                  : 'failed',
              summary: String(payload.summary ?? ''),
              durationMs: Number(payload.duration_ms ?? 0),
              details,
            }
          : activity,
      ),
    }
  }
  if (event.event_type === 'itinerary') {
    return { ...state, itinerary: payload as unknown as Itinerary }
  }
  if (event.event_type === 'memory_context') {
    const preferences = Array.isArray(payload.preferences)
      ? payload.preferences.map((item) => {
          const memory = item as Omit<AppliedMemory, 'key'> & { preference_key: AppliedMemory['key'] }
          return { key: memory.preference_key, label: memory.label, value: memory.value }
        })
      : []
    return { ...state, appliedMemories: preferences }
  }
  if (event.event_type === 'memory_suggestion') {
    const rawSuggestion = payload as unknown as Omit<MemorySuggestion, 'key'> & {
      preference_key: MemorySuggestion['key']
    }
    const suggestion: MemorySuggestion = {
      key: rawSuggestion.preference_key,
      label: rawSuggestion.label,
      value: rawSuggestion.value,
      reason: rawSuggestion.reason,
    }
    return {
      ...state,
      suggestions: [
        ...state.suggestions.filter((item) => item.key !== suggestion.key),
        suggestion,
      ],
    }
  }
  if (event.event_type === 'citations') {
    const citations = Array.isArray(payload.citations)
      ? (payload.citations as KnowledgeCitation[])
      : []
    return { ...state, citations }
  }
  if (event.event_type === 'message_end') {
    return {
      ...state,
      status: 'completed',
      messages: state.messages.map((message) =>
        message.id === event.message_id
          ? { ...message, status: 'completed', completedAt: event.created_at }
          : message,
      ),
    }
  }
  if (event.event_type === 'error') {
    return {
      ...state,
      status: 'failed',
      error: String(payload.message ?? '回答生成失败'),
      messages: state.messages.map((message) =>
        message.id === event.message_id ? { ...message, status: 'failed' } : message,
      ),
    }
  }
  return state
}

