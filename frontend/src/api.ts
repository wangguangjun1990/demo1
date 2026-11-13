import type {
  ChatMessage,
  ConversationSummary,
  PreferenceKey,
  PreferenceValue,
  StreamEvent,
  TravelPreference,
} from './types'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''
const DEVELOPMENT_SESSION_PATH = '/api/auth/development-session'

let accessToken: string | null = null
let sessionRequest: Promise<string | null> | null = null

export interface ConversationSession {
  conversationId: string
  profileId: string
}

export interface ConversationDetail extends ConversationSession {
  messages: ChatMessage[]
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const tokenUsed = accessToken
  let response = await fetch(`${API_BASE}${path}`, withAuthorization(init, tokenUsed))
  if (response.status !== 401) return response

  if (accessToken === tokenUsed) accessToken = null
  const refreshedToken = await acquireDevelopmentSession()
  if (!refreshedToken) return response
  response = await fetch(`${API_BASE}${path}`, withAuthorization(init, refreshedToken))
  return response
}

function withAuthorization(init: RequestInit, token: string | null): RequestInit {
  if (!token) return init
  const headers = new Headers(init.headers)
  headers.set('Authorization', `Bearer ${token}`)
  return { ...init, headers }
}

async function acquireDevelopmentSession(): Promise<string | null> {
  if (sessionRequest) return sessionRequest
  sessionRequest = (async () => {
    const response = await fetch(`${API_BASE}${DEVELOPMENT_SESSION_PATH}`, { method: 'POST' })
    if (!response.ok) return null
    const payload = (await response.json()) as { access_token?: unknown }
    if (typeof payload.access_token !== 'string' || !payload.access_token) return null
    accessToken = payload.access_token
    return accessToken
  })()
  try {
    return await sessionRequest
  } finally {
    sessionRequest = null
  }
}

function responseError(response: Response, fallback: string): Error {
  return new Error(response.status === 401 ? '身份认证失败，请检查真实模式认证配置' : fallback)
}

export async function createConversation(profileId?: string): Promise<ConversationSession> {
  const response = await request('/api/conversations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(profileId ? { profile_id: profileId } : {}),
  })
  if (response.status === 404 && profileId) return createConversation()
  if (!response.ok) throw responseError(response, '无法创建对话')
  const data = (await response.json()) as { conversation_id: string; profile_id: string }
  return { conversationId: data.conversation_id, profileId: data.profile_id }
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const response = await request('/api/conversations')
  if (!response.ok) throw responseError(response, '无法读取历史会话')
  const data = (await response.json()) as Array<{
    conversation_id: string
    profile_id: string
    title: string
    message_count: number
    created_at: string
    updated_at: string
  }>
  return data.map((item) => ({
    conversationId: item.conversation_id,
    profileId: item.profile_id,
    title: item.title,
    messageCount: item.message_count,
    createdAt: item.created_at,
    updatedAt: item.updated_at,
  }))
}

export async function getConversation(conversationId: string): Promise<ConversationDetail> {
  const response = await request(`/api/conversations/${encodeURIComponent(conversationId)}`)
  if (!response.ok) throw responseError(response, '无法读取历史会话')
  const data = (await response.json()) as {
    conversation_id: string
    profile_id: string
    messages: Array<{
      message_id: string
      role: 'user' | 'assistant'
      content: string
      created_at: string
    }>
  }
  return {
    conversationId: data.conversation_id,
    profileId: data.profile_id,
    messages: data.messages.map((message) => ({
      id: message.message_id,
      role: message.role,
      content: message.content,
      status: 'completed',
      startedAt: message.created_at,
      completedAt: message.created_at,
    })),
  }
}

export async function listPreferences(profileId: string): Promise<TravelPreference[]> {
  const response = await request(`/api/profiles/${encodeURIComponent(profileId)}/preferences`)
  if (!response.ok) throw responseError(response, '无法读取旅行偏好')
  return (await response.json()) as TravelPreference[]
}

export async function savePreference(
  profileId: string,
  key: PreferenceKey,
  value: PreferenceValue,
): Promise<TravelPreference> {
  const response = await request(
    `/api/profiles/${encodeURIComponent(profileId)}/preferences/${encodeURIComponent(key)}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ value }),
    },
  )
  if (!response.ok) throw responseError(response, '无法保存旅行偏好')
  return (await response.json()) as TravelPreference
}

export async function deletePreference(
  profileId: string,
  key: PreferenceKey,
): Promise<void> {
  const response = await request(
    `/api/profiles/${encodeURIComponent(profileId)}/preferences/${encodeURIComponent(key)}`,
    { method: 'DELETE' },
  )
  if (!response.ok) throw responseError(response, '无法删除旅行偏好')
}

export async function clearPreferences(profileId: string): Promise<void> {
  const response = await request(
    `/api/profiles/${encodeURIComponent(profileId)}/preferences`,
    { method: 'DELETE' },
  )
  if (!response.ok) throw responseError(response, '无法清空旅行偏好')
}

export async function streamMessage(
  conversationId: string,
  content: string,
  signal: AbortSignal,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const response = await request(
    `/api/conversations/${encodeURIComponent(conversationId)}/messages/stream`,
    {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-Tool-Approval': 'required',
      },
      body: JSON.stringify({ content }),
      signal,
    },
  )
  if (!response.ok || !response.body) {
    throw responseError(
      response,
      response.status === 404 ? '对话已过期，请刷新后重试' : '连接失败',
    )
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  const seen = new Set<string>()
  let lastSequence = -1
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    const frames = buffer.split(/\r?\n\r?\n/)
    buffer = frames.pop() ?? ''
    for (const frame of frames) {
      const data = frame
        .split(/\r?\n/)
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trimStart())
        .join('\n')
      if (!data) continue
      const event = JSON.parse(data) as StreamEvent
      if (seen.has(event.event_id) || event.sequence <= lastSequence) continue
      seen.add(event.event_id)
      lastSequence = event.sequence
      onEvent(event)
    }
  }
}

export async function resolveToolApproval(
  conversationId: string,
  activityId: string,
  approved: boolean,
): Promise<void> {
  const response = await request(
    `/api/conversations/${encodeURIComponent(conversationId)}/tool-approvals/${encodeURIComponent(activityId)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approved }),
    },
  )
  if (!response.ok) throw responseError(response, '无法提交工具审批结果')
}

