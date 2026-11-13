export type ChatStatus =
  | 'idle'
  | 'connecting'
  | 'thinking'
  | 'tool_running'
  | 'streaming'
  | 'completed'
  | 'failed'
  | 'cancelled'

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  status?: 'streaming' | 'completed' | 'failed' | 'cancelled'
  startedAt?: string
  completedAt?: string
}

export interface ConversationSummary {
  conversationId: string
  profileId: string
  title: string
  messageCount: number
  createdAt: string
  updatedAt: string
}

export interface ToolActivity {
  id: string
  messageId: string
  tool: string
  source: 'local' | 'mcp'
  displayName: string
  iteration: number
  status: 'awaiting_approval' | 'running' | 'reused' | 'success' | 'rejected' | 'failed'
  arguments?: Record<string, unknown>
  summary?: string
  durationMs?: number
  details?: Record<string, string | number | string[] | null>
}

export interface ReasoningSummary {
  id: string
  messageId: string
  iteration: number
  stage: 'analysis' | 'planning' | 'integration'
  summary: string
}

export interface ModelExchange {
  id: string
  messageId: string
  iteration: number
  model: string
  reasoningEffort: string
  status: 'running' | 'tool_calls' | 'completed' | 'failed'
  inputItems: Record<string, unknown>[]
  availableTools: string[]
  durationMs?: number
  outputText?: string
  toolCalls?: Record<string, unknown>[]
  error?: string
}

export interface ItineraryItem {
  time: string
  place: string
  transport_mode?: string | null
  estimated_duration?: string | null
  weather_note?: string | null
  map_url?: string | null
}

export interface Itinerary {
  title: string
  date?: string | null
  items: ItineraryItem[]
}

export type PreferenceKey =
  | 'travel_pace'
  | 'budget_level'
  | 'transport_modes'
  | 'interests'
  | 'dietary_preferences'
  | 'accessibility_needs'

export type PreferenceValue = string | string[]

export interface TravelPreference {
  profile_id: string
  key: PreferenceKey
  label: string
  value: PreferenceValue
  created_at: string
  updated_at: string
}

export interface MemorySuggestion {
  key: PreferenceKey
  label: string
  value: PreferenceValue
  reason: string
}

export interface AppliedMemory {
  key: PreferenceKey
  label: string
  value: PreferenceValue
}

export interface KnowledgeCitation {
  citation_id: string
  document_id: string
  title: string
  excerpt: string
  source_url: string
  updated_at: string
  educational: boolean
}

export interface StreamEvent {
  version: '1'
  event_id: string
  event_type:
    | 'message_start'
    | 'reasoning_summary'
    | 'model_start'
    | 'model_result'
    | 'tool_approval'
    | 'tool_reuse'
    | 'tool_start'
    | 'tool_result'
    | 'text_delta'
    | 'itinerary'
    | 'memory_context'
    | 'memory_suggestion'
    | 'citations'
    | 'message_end'
    | 'error'
    | 'heartbeat'
  sequence: number
  conversation_id: string
  message_id: string
  created_at: string
  payload: Record<string, unknown>
}

