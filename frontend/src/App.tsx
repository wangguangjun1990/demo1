import {
  BookOpen,
  Bot,
  Check,
  ChevronDown,
  CircleX,
  CloudSun,
  ExternalLink,
  LoaderCircle,
  MapPinned,
  MessageSquare,
  Plus,
  RefreshCw,
  Route,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  TriangleAlert,
  Trash2,
  X,
} from 'lucide-react'
import { FormEvent, KeyboardEvent, useEffect, useReducer, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  clearPreferences,
  createConversation,
  deletePreference,
  getConversation,
  listConversations,
  listPreferences,
  savePreference,
  streamMessage,
  resolveToolApproval,
} from './api'
import { chatReducer, initialState } from './chatReducer'
import type {
  ChatMessage,
  ConversationSummary,
  MemorySuggestion,
  ModelExchange,
  ReasoningSummary,
  ToolActivity,
} from './types'

const PROFILE_STORAGE_KEY = 'travel-agent-profile-id'

const suggestions = [
  '杭州明天天气怎么样？',
  '从上海虹桥站到外滩怎么走？',
  '根据明天天气规划杭州一日游',
]

const historyTimeFormatter = new Intl.DateTimeFormat('zh-CN', {
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

function formatHistoryTime(value: string): string {
  const timestamp = new Date(value)
  return Number.isNaN(timestamp.getTime()) ? '' : historyTimeFormatter.format(timestamp)
}

function App() {
  const [state, dispatch] = useReducer(chatReducer, initialState)
  const [input, setInput] = useState('')
  const [preferenceError, setPreferenceError] = useState<string | null>(null)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [historyLoading, setHistoryLoading] = useState(true)
  const [approvalError, setApprovalError] = useState<string | null>(null)
  const [approvalSubmitting, setApprovalSubmitting] = useState<Set<string>>(new Set())
  const controllerRef = useRef<AbortController | null>(null)
  const transcriptRef = useRef<HTMLDivElement>(null)
  const initializedRef = useRef(false)
  const busy = ['connecting', 'thinking', 'tool_running', 'streaming'].includes(state.status)

  useEffect(() => {
    if (initializedRef.current) return
    initializedRef.current = true
    async function initialize() {
      try {
        const history = await listConversations()
        setConversations(history)
        let profileId: string
        if (history.length > 0) {
          const conversation = await getConversation(history[0].conversationId)
          profileId = conversation.profileId
          dispatch({
            type: 'conversation_loaded',
            conversationId: conversation.conversationId,
            profileId,
            messages: conversation.messages,
          })
        } else {
          const preferredProfileId =
            localStorage.getItem(PROFILE_STORAGE_KEY) ?? crypto.randomUUID()
          const conversation = await createConversation(preferredProfileId)
          profileId = conversation.profileId
          dispatch({
            type: 'conversation_ready',
            conversationId: conversation.conversationId,
            profileId,
          })
          setConversations(await listConversations())
        }
        localStorage.setItem(PROFILE_STORAGE_KEY, profileId)
        try {
          dispatch({ type: 'preferences_loaded', preferences: [] })
          dispatch({ type: 'preferences_loaded', preferences: await listPreferences(profileId) })
        } catch (error) {
          setPreferenceError(error instanceof Error ? error.message : '无法读取旅行偏好')
        }
      } catch (error) {
        dispatch({
          type: 'failed',
          message: error instanceof Error ? error.message : '后端连接失败，请确认服务已启动。',
        })
      } finally {
        setHistoryLoading(false)
      }
    }
    void initialize()
  }, [])

  useEffect(() => {
    const transcript = transcriptRef.current
    if (transcript && typeof transcript.scrollTo === 'function') {
      transcript.scrollTo({ top: transcript.scrollHeight, behavior: 'smooth' })
    }
  }, [state.messages, state.reasoningSummaries, state.modelExchanges, state.activities])

  async function submit(content: string) {
    const value = content.trim()
    if (!value || !state.conversationId || busy) return
    const controller = new AbortController()
    controllerRef.current = controller
    dispatch({ type: 'send', id: crypto.randomUUID(), content: value })
    setConversations((items) =>
      items
        .map((item) =>
          item.conversationId === state.conversationId
            ? {
                ...item,
                title: item.messageCount === 0 ? value.slice(0, 80) : item.title,
                messageCount: item.messageCount + 1,
                updatedAt: new Date().toISOString(),
              }
            : item,
        )
        .sort((left, right) => right.updatedAt.localeCompare(left.updatedAt)),
    )
    setInput('')
    try {
      await streamMessage(state.conversationId, value, controller.signal, (event) =>
        dispatch({ type: 'event', event }),
      )
    } catch (error) {
      if (controller.signal.aborted) dispatch({ type: 'cancelled' })
      else dispatch({ type: 'failed', message: error instanceof Error ? error.message : '请求失败' })
    } finally {
      controllerRef.current = null
      void refreshHistory()
    }
  }

  async function refreshHistory() {
    try {
      setConversations(await listConversations())
      setHistoryError(null)
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : '无法读取历史会话')
    }
  }

  async function loadProfilePreferences(profileId: string) {
    dispatch({ type: 'preferences_loaded', preferences: [] })
    setPreferenceError(null)
    try {
      const preferences = await listPreferences(profileId)
      dispatch({ type: 'preferences_loaded', preferences })
    } catch (error) {
      setPreferenceError(error instanceof Error ? error.message : '无法读取旅行偏好')
    }
  }

  async function loadConversation(conversationId: string) {
    setHistoryLoading(true)
    setHistoryError(null)
    try {
      const conversation = await getConversation(conversationId)
      localStorage.setItem(PROFILE_STORAGE_KEY, conversation.profileId)
      setInput('')
      dispatch({
        type: 'conversation_loaded',
        conversationId: conversation.conversationId,
        profileId: conversation.profileId,
        messages: conversation.messages,
      })
      await loadProfilePreferences(conversation.profileId)
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : '无法读取历史会话')
    } finally {
      setHistoryLoading(false)
    }
  }

  async function startNewConversation() {
    setHistoryLoading(true)
    setHistoryError(null)
    try {
      const preferredProfileId =
        state.profileId ?? localStorage.getItem(PROFILE_STORAGE_KEY) ?? crypto.randomUUID()
      const conversation = await createConversation(preferredProfileId)
      setApprovalSubmitting(new Set())
      localStorage.setItem(PROFILE_STORAGE_KEY, conversation.profileId)
      setInput('')
      dispatch({
        type: 'conversation_ready',
        conversationId: conversation.conversationId,
        profileId: conversation.profileId,
      })
      await loadProfilePreferences(conversation.profileId)
      await refreshHistory()
    } catch (error) {
      const message = error instanceof Error ? error.message : '无法新建会话'
      setHistoryError(message)
      dispatch({ type: 'failed', message })
    } finally {
      setHistoryLoading(false)
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    void submit(input)
  }

  function onComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void submit(input)
    }
  }

  async function confirmSuggestion(suggestion: MemorySuggestion) {
    if (!state.profileId) return
    setPreferenceError(null)
    try {
      const preference = await savePreference(
        state.profileId,
        suggestion.key,
        suggestion.value,
      )
      dispatch({ type: 'preference_saved', preference })
    } catch (error) {
      setPreferenceError(error instanceof Error ? error.message : '无法保存旅行偏好')
    }
  }

  async function removePreference(key: MemorySuggestion['key']) {
    if (!state.profileId) return
    setPreferenceError(null)
    try {
      await deletePreference(state.profileId, key)
      dispatch({ type: 'preference_deleted', key })
    } catch (error) {
      setPreferenceError(error instanceof Error ? error.message : '无法删除旅行偏好')
    }
  }

  async function removeAllPreferences() {
    if (!state.profileId || state.savedPreferences.length === 0) return
    setPreferenceError(null)
    try {
      await clearPreferences(state.profileId)
      dispatch({ type: 'preferences_cleared' })
    } catch (error) {
      setPreferenceError(error instanceof Error ? error.message : '无法清空旅行偏好')
    }
  }

  async function decideToolApproval(activityId: string, approved: boolean) {
    if (!state.conversationId || approvalSubmitting.has(activityId)) return
    setApprovalError(null)
    setApprovalSubmitting((current) => new Set(current).add(activityId))
    try {
      await resolveToolApproval(state.conversationId, activityId, approved)
    } catch (error) {
      setApprovalSubmitting((current) => {
        const next = new Set(current)
        next.delete(activityId)
        return next
      })
      setApprovalError(error instanceof Error ? error.message : '无法提交工具审批结果')
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-mark"><Route size={19} aria-hidden="true" /></div>
        <div>
          <h1>旅行规划 Agent</h1>
          <p>天气 Tool · 高德 MCP · GPT-5.6-Sol</p>
        </div>
        <div className={`connection ${state.status === 'failed' ? 'connection-error' : ''}`}>
          <span />{state.status === 'connecting' ? '连接中' : state.status === 'failed' ? '需要检查' : '已连接'}
        </div>
      </header>

      <main className="workspace">
        <aside className="history-pane" aria-label="历史会话">
          <div className="history-heading">
            <h2>历史会话</h2>
            <button
              type="button"
              onClick={() => void startNewConversation()}
              disabled={busy || historyLoading}
              title="新建会话"
              aria-label="新建会话"
            >
              <Plus size={16} />
            </button>
          </div>
          {historyError && <p className="history-error" role="alert">{historyError}</p>}
          <nav className="history-list" aria-label="会话列表">
            {historyLoading && conversations.length === 0 ? (
              <p className="history-empty">加载中…</p>
            ) : conversations.length === 0 ? (
              <p className="history-empty">暂无历史会话</p>
            ) : (
              conversations.map((conversation) => (
                <button
                  className={
                    conversation.conversationId === state.conversationId
                      ? 'history-item history-item-active'
                      : 'history-item'
                  }
                  type="button"
                  key={conversation.conversationId}
                  onClick={() => void loadConversation(conversation.conversationId)}
                  disabled={busy || historyLoading}
                  aria-current={
                    conversation.conversationId === state.conversationId ? 'page' : undefined
                  }
                >
                  <MessageSquare size={15} aria-hidden="true" />
                  <span>
                    <strong>{conversation.title}</strong>
                    <time dateTime={conversation.updatedAt}>
                      {formatHistoryTime(conversation.updatedAt)}
                    </time>
                  </span>
                </button>
              ))
            )}
          </nav>
        </aside>
        <section className="chat-pane" aria-label="对话">
          <div className="transcript" ref={transcriptRef} aria-live="polite">
            {state.messages.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon"><Sparkles size={24} /></div>
                <h2>从一个具体行程开始</h2>
                <p>提供日期、出发地和目的地，Agent 会组合天气与高德路线结果。</p>
                <div className="suggestions">
                  {suggestions.map((suggestion) => (
                    <button key={suggestion} type="button" onClick={() => void submit(suggestion)} disabled={busy}>
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              state.messages.map((message) => (
                <article key={message.id} className={`message message-${message.role}`}>
                  <div className="message-avatar">
                    {message.role === 'assistant' ? <Bot size={17} /> : '你'}
                  </div>
                  <div className="message-body">
                    {message.role === 'assistant' && <div className="message-label">旅行 Agent</div>}
                    {message.role === 'assistant' && (
                      <MessageExecution
                        message={message}
                        reasoningSummaries={state.reasoningSummaries}
                        modelExchanges={state.modelExchanges}
                        activities={state.activities}
                        approvalSubmitting={approvalSubmitting}
                        onResolveApproval={decideToolApproval}
                      />
                    )}
                    <div className={`message-content ${message.role === 'assistant' ? 'markdown-body' : ''}`}>
                      {message.role === 'assistant' && message.content ? (
                        <AssistantMarkdown content={message.content} />
                      ) : message.content || (message.status === 'streaming' ? <ThinkingDots /> : null)}
                    </div>
                    {message.status === 'cancelled' && <span className="message-note">已停止</span>}
                    {message.status === 'failed' && <span className="message-note error-text">未完成</span>}
                  </div>
                </article>
              ))
            )}
          </div>

          {state.error && (
            <div className="error-banner" role="alert">
              <TriangleAlert size={17} />
              <span>{state.error}</span>
              {state.lastUserContent && !busy && (
                <button type="button" onClick={() => void submit(state.lastUserContent!)} title="重试">
                  <RefreshCw size={16} />
                </button>
              )}
            </div>
          )}

          {approvalError && (
            <div className="error-banner" role="alert">
              <TriangleAlert size={17} />
              <span>{approvalError}</span>
              <button type="button" onClick={() => setApprovalError(null)} title="关闭">
                <X size={16} />
              </button>
            </div>
          )}

          <form className="composer" onSubmit={onSubmit}>
            <textarea
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={onComposerKeyDown}
              placeholder="描述天气问题或想规划的行程…"
              aria-label="输入消息"
              rows={2}
              disabled={state.status === 'connecting'}
            />
            {busy && state.status !== 'connecting' ? (
              <button
                className="icon-button stop-button"
                type="button"
                onClick={() => controllerRef.current?.abort()}
                title="停止生成"
                aria-label="停止生成"
              >
                <Square size={16} fill="currentColor" />
              </button>
            ) : (
              <button
                className="icon-button send-button"
                type="submit"
                disabled={!input.trim() || !state.conversationId}
                title="发送"
                aria-label="发送"
              >
                <Send size={17} />
              </button>
            )}
          </form>
        </section>

        <aside className="context-pane" aria-label="执行详情">
          <section className="context-section preference-section">
            <div className="section-heading">
              <h2>旅行偏好</h2>
              {state.savedPreferences.length > 0 && (
                <button
                  className="section-icon-button"
                  type="button"
                  onClick={() => void removeAllPreferences()}
                  title="清空旅行偏好"
                  aria-label="清空旅行偏好"
                >
                  <Trash2 size={15} />
                </button>
              )}
            </div>

            {state.appliedMemories.length > 0 && (
              <div className="applied-memory">
                <span>本轮采用</span>
                {state.appliedMemories.map((item) => (
                  <p key={item.key}>
                    <strong>{item.label}</strong>{formatPreferenceValue(item.value)}
                  </p>
                ))}
              </div>
            )}

            {state.suggestions.length > 0 && (
              <div className="memory-suggestions">
                {state.suggestions.map((suggestion) => (
                  <div className="memory-suggestion" key={suggestion.key}>
                    <div>
                      <strong>{suggestion.label}</strong>
                      <span>{formatPreferenceValue(suggestion.value)}</span>
                      <p>{suggestion.reason}</p>
                    </div>
                    <div className="suggestion-actions">
                      <button type="button" onClick={() => void confirmSuggestion(suggestion)}>
                        <Check size={14} />保存
                      </button>
                      <button
                        className="secondary-action"
                        type="button"
                        onClick={() => dispatch({ type: 'suggestion_ignored', key: suggestion.key })}
                      >
                        <X size={14} />忽略
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {state.savedPreferences.length > 0 ? (
              <ul className="preference-list">
                {state.savedPreferences.map((preference) => (
                  <li key={preference.key}>
                    <div>
                      <strong>{preference.label}</strong>
                      <span>{formatPreferenceValue(preference.value)}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => void removePreference(preference.key)}
                      title={`删除${preference.label}`}
                      aria-label={`删除${preference.label}`}
                    >
                      <Trash2 size={14} />
                    </button>
                  </li>
                ))}
              </ul>
            ) : state.suggestions.length === 0 ? (
              <p className="muted">暂无已保存偏好</p>
            ) : null}
            {preferenceError && <p className="context-error" role="alert">{preferenceError}</p>}
          </section>

          <section className="context-section itinerary-section">
            <div className="section-heading"><h2>行程安排</h2></div>
            {!state.itinerary ? (
              <p className="muted">完成路线规划后生成</p>
            ) : (
              <div className="itinerary">
                <div className="itinerary-title">
                  <strong>{state.itinerary.title}</strong>
                  {state.itinerary.date && <span>{state.itinerary.date}</span>}
                </div>
                <ol>
                  {state.itinerary.items.map((item, index) => (
                    <li key={`${item.time}-${item.place}-${index}`}>
                      <time>{item.time}</time>
                      <div>
                        <strong>{item.place}</strong>
                        <p>{[item.transport_mode, item.estimated_duration].filter(Boolean).join(' · ')}</p>
                        {item.weather_note && <span className="weather-note"><CloudSun size={13} />{item.weather_note}</span>}
                        {item.map_url && (
                          <a href={item.map_url} target="_blank" rel="noreferrer">
                            打开地图 <ExternalLink size={13} />
                          </a>
                        )}
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </section>

          <section className="context-section citation-section">
            <div className="section-heading"><h2>资料引用</h2></div>
            {state.citations.length === 0 ? (
              <p className="muted">本轮暂无引用</p>
            ) : (
              <ol className="citation-list">
                {state.citations.map((citation) => (
                  <li key={citation.citation_id}>
                    <div className="citation-heading">
                      <span>{citation.citation_id}</span>
                      <BookOpen size={14} />
                    </div>
                    <strong>{citation.title}</strong>
                    <p>{citation.excerpt}</p>
                    <div className="citation-meta">
                      <time dateTime={citation.updated_at}>更新于 {citation.updated_at}</time>
                      <a href={citation.source_url} target="_blank" rel="noreferrer">
                        来源 <ExternalLink size={12} />
                      </a>
                    </div>
                    {citation.educational && <small>教学资料</small>}
                  </li>
                ))}
              </ol>
            )}
          </section>
        </aside>
      </main>
    </div>
  )
}

function ThinkingDots() {
  return <span className="thinking-dots" aria-label="正在生成"><i /><i /><i /></span>
}

function AssistantMarkdown({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        a: ({ children, ...props }) => (
          <a {...props} target="_blank" rel="noopener noreferrer">{children}</a>
        ),
      }}
    >
      {content}
    </ReactMarkdown>
  )
}

interface MessageExecutionProps {
  message: ChatMessage
  reasoningSummaries: ReasoningSummary[]
  modelExchanges: ModelExchange[]
  activities: ToolActivity[]
  approvalSubmitting: Set<string>
  onResolveApproval: (activityId: string, approved: boolean) => Promise<void>
}

function MessageExecution({
  message,
  reasoningSummaries,
  modelExchanges,
  activities,
  approvalSubmitting,
  onResolveApproval,
}: MessageExecutionProps) {
  const reasoning = reasoningSummaries.filter((item) => item.messageId === message.id)
  const exchanges = modelExchanges.filter((item) => item.messageId === message.id)
  const tools = activities.filter((item) => item.messageId === message.id)
  if (reasoning.length === 0 && exchanges.length === 0 && tools.length === 0) return null

  const active = message.status === 'streaming'
  return (
    <details className="message-execution" open={active || undefined}>
      <summary>
        <span>{active ? '正在思考' : `思考了 ${formatThoughtDuration(message, exchanges, tools)}`}</span>
        <ChevronDown size={17} aria-hidden="true" />
      </summary>
      <div className="execution-content">
        {reasoning.length > 0 && (
          <div className="reasoning-prose">
            {reasoning.map((item) => (
              <p key={item.id}>{item.summary}</p>
            ))}
          </div>
        )}

        {exchanges.length > 0 && (
          <section className="execution-group">
            <h3>模型交互</h3>
            <div className="model-exchange-list">
              {exchanges.map((exchange) => (
                <article className="model-exchange" key={exchange.id}>
                  <div className="exchange-heading">
                    <strong>第 {exchange.iteration} 轮 · {exchange.model}</strong>
                    <span className={`exchange-status status-${exchange.status}`}>
                      {modelStatusLabels[exchange.status]}
                    </span>
                  </div>
                  <div className="exchange-meta">
                    推理 {exchange.reasoningEffort || '默认'}
                    {exchange.durationMs !== undefined ? ` · ${exchange.durationMs} ms` : ''}
                  </div>
                  <details className="exchange-payload">
                    <summary>请求数据</summary>
                    <pre>{formatJson({
                      input_items: exchange.inputItems,
                      available_tools: exchange.availableTools,
                    })}</pre>
                  </details>
                  {exchange.status !== 'running' && (
                    <details className="exchange-payload">
                      <summary>响应数据</summary>
                      <pre>{formatJson({
                        status: exchange.status,
                        output_text: exchange.outputText,
                        tool_calls: exchange.toolCalls,
                        error: exchange.error,
                      })}</pre>
                    </details>
                  )}
                </article>
              ))}
            </div>
          </section>
        )}

        {tools.length > 0 && (
          <section className="execution-group">
            <h3>工具调用</h3>
            <ol className="activity-list">
              {tools.map((activity) => (
                <li key={activity.id}>
                  <div className={`activity-icon source-${activity.source}`}>
                    {activity.source === 'local' ? <CloudSun size={16} /> : <MapPinned size={16} />}
                  </div>
                  <div className="activity-body">
                    <strong>{activity.displayName}</strong>
                    <span>
                      第 {activity.iteration} 轮 · {activity.source === 'local' ? '本地 Tool' : '高德 MCP'}
                      {activity.durationMs !== undefined ? ` · ${activity.durationMs} ms` : ''}
                    </span>
                    {activity.source === 'mcp' && (
                      <div className="mcp-call-details">
                        <div className="mcp-method">
                          <span>调用方法</span>
                          <code>{activity.tool}</code>
                        </div>
                        <div className="mcp-arguments">
                          <span>调用参数</span>
                          <pre>{formatJson(activity.arguments ?? {})}</pre>
                        </div>
                      </div>
                    )}
                    {activity.summary && <p className={`activity-summary status-${activity.status}`}>{activity.summary}</p>}
                    {activity.status === 'awaiting_approval' && (
                      <div className="tool-approval">
                        <p>确认后才会执行此工具</p>
                        {activity.source === 'local' && activity.arguments && Object.keys(activity.arguments).length > 0 && (
                          <details>
                            <summary>查看调用参数</summary>
                            <pre>{formatJson(activity.arguments)}</pre>
                          </details>
                        )}
                        <div className="tool-approval-actions">
                          <button
                            type="button"
                            onClick={() => void onResolveApproval(activity.id, true)}
                            disabled={approvalSubmitting.has(activity.id)}
                          >
                            <Check size={14} />批准
                          </button>
                          <button
                            className="secondary-action"
                            type="button"
                            onClick={() => void onResolveApproval(activity.id, false)}
                            disabled={approvalSubmitting.has(activity.id)}
                          >
                            <X size={14} />拒绝
                          </button>
                        </div>
                      </div>
                    )}
                    {activity.details && (
                      <dl className="activity-details">
                        {Object.entries(activity.details).map(([key, value]) => (
                          value !== null && value !== '' && (
                            <div key={key}>
                              <dt>{detailLabels[key] ?? key}</dt>
                              <dd>{Array.isArray(value) ? value.join('；') : String(value)}</dd>
                            </div>
                          )
                        ))}
                      </dl>
                    )}
                  </div>
                  <div className={`activity-status status-${activity.status}`}>
                    {activity.status === 'awaiting_approval' ? (
                      <ShieldCheck size={15} aria-label="等待确认" />
                    ) : activity.status === 'running' ? (
                      <LoaderCircle className="spin" size={15} aria-label="调用中" />
                    ) : activity.status === 'success' || activity.status === 'reused' ? (
                      <Check size={15} aria-label="调用成功" />
                    ) : (
                      <CircleX size={15} aria-label="调用失败" />
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </details>
  )
}

function formatThoughtDuration(
  message: ChatMessage,
  exchanges: ModelExchange[],
  tools: ToolActivity[],
) {
  const startedAt = message.startedAt ? Date.parse(message.startedAt) : Number.NaN
  const completedAt = message.completedAt ? Date.parse(message.completedAt) : Number.NaN
  const fallback = [...exchanges, ...tools].reduce(
    (total, item) => total + (item.durationMs ?? 0),
    0,
  )
  const elapsed = Number.isFinite(startedAt) && Number.isFinite(completedAt)
    ? Math.max(0, completedAt - startedAt)
    : 0
  const duration = elapsed > 0 ? elapsed : fallback
  const minutes = Math.floor(duration / 60_000)
  const seconds = Math.floor((duration % 60_000) / 1000)
  const milliseconds = duration % 1000
  return [minutes ? `${minutes}分钟` : '', seconds ? `${seconds}秒` : '', `${milliseconds}毫秒`]
    .filter(Boolean)
    .join(' ')
}

function formatJson(value: unknown) {
  return JSON.stringify(value, null, 2)
}

function formatPreferenceValue(value: string | string[]) {
  return Array.isArray(value) ? value.join('、') : value
}

const modelStatusLabels: Record<ModelExchange['status'], string> = {
  running: '请求中',
  tool_calls: '请求工具',
  completed: '已完成',
  failed: '失败',
}

const detailLabels: Record<string, string> = {
  location: '地点',
  date: '日期',
  condition: '天气',
  temperature: '温度',
  precipitation: '降水概率',
  wind: '最大风速',
  source: '数据来源',
  result_count: '结果数量',
  places: '候选地点',
  mode: '路线方式',
  distance: '距离（米）',
  duration: '耗时（秒）',
  steps: '路线步骤',
  error: '错误类型',
  titles: '资料标题',
  preference: '偏好类型',
  value: '偏好内容',
}

export default App

