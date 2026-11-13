import { beforeEach, describe, expect, it, vi } from 'vitest'

describe('authenticated API requests', () => {
  beforeEach(() => {
    vi.resetModules()
    vi.unstubAllGlobals()
  })

  it('obtains a development token after 401, retries, and reuses it', async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(new Response('', { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: 'signed-token' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        conversation_id: 'conversation-1',
        profile_id: '00000000-0000-4000-8000-000000000001',
      }), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response('[]', {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }))
    vi.stubGlobal('fetch', fetchMock)
    const { createConversation, listPreferences } = await import('./api')

    await createConversation()
    await listPreferences('00000000-0000-4000-8000-000000000001')

    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/auth/development-session', {
      method: 'POST',
    })
    expect(new Headers(fetchMock.mock.calls[2][1]?.headers).get('Authorization'))
      .toBe('Bearer signed-token')
    expect(new Headers(fetchMock.mock.calls[3][1]?.headers).get('Authorization'))
      .toBe('Bearer signed-token')
  })

  it('reports authentication failure when no development session is available', async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(new Response('', { status: 401 }))
      .mockResolvedValueOnce(new Response('', { status: 404 }))
    vi.stubGlobal('fetch', fetchMock)
    const { createConversation } = await import('./api')

    await expect(createConversation()).rejects.toThrow('身份认证失败')
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('maps conversation history and persisted messages for the UI', async () => {
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(JSON.stringify([{
        conversation_id: 'conversation-1',
        profile_id: 'profile-1',
        title: '杭州天气',
        message_count: 2,
        created_at: '2026-11-11T00:00:00Z',
        updated_at: '2026-11-11T01:00:00Z',
      }]), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response(JSON.stringify({
        conversation_id: 'conversation-1',
        profile_id: 'profile-1',
        messages: [{
          message_id: 'message-1',
          role: 'user',
          content: '杭州天气怎么样？',
          created_at: '2026-11-11T00:30:00Z',
        }],
      }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }))
    vi.stubGlobal('fetch', fetchMock)
    const { getConversation, listConversations } = await import('./api')

    const history = await listConversations()
    const detail = await getConversation('conversation-1')

    expect(history[0]).toMatchObject({
      conversationId: 'conversation-1',
      title: '杭州天气',
      messageCount: 2,
    })
    expect(detail.messages[0]).toMatchObject({
      id: 'message-1',
      role: 'user',
      content: '杭州天气怎么样？',
      status: 'completed',
    })
  })
})
