import {
  Chat,
  ChatApiRequest,
  ChatApiResponse,
  HealthApiResponse,
  Message,
  PipelineStageDefinition,
  PipelineStageEvent,
  RequestStatusResponse,
} from '../types';
import { supabase, isSupabaseConfigured } from './supabase';

export const DEFAULT_API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://10.29.192.128:8000';

const normalizeBaseUrl = (url?: string): string => {
  const raw = (url || DEFAULT_API_BASE_URL).trim();
  return raw.replace(/\/+$/, '');
};

export async function checkApiHealth(baseUrl?: string): Promise<{
  healthy: boolean;
  latencyMs: number;
  payload?: HealthApiResponse;
  error?: string;
}> {
  const endpoint = `${normalizeBaseUrl(baseUrl)}/health`;
  const start = performance.now();
  try {
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 8000);
    const response = await fetch(endpoint, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal: controller.signal,
    });
    window.clearTimeout(timeoutId);
    const latencyMs = Math.round(performance.now() - start);

    if (!response.ok) {
      return {
        healthy: false,
        latencyMs,
        error: `HTTP ${response.status} (${response.statusText || 'Health check failed'})`,
      };
    }

    let payload: HealthApiResponse | undefined;
    try {
      payload = await response.json();
    } catch {
      payload = { status: 'ok' };
    }

    return {
      healthy: true,
      latencyMs,
      payload,
    };
  } catch (err) {
    const latencyMs = Math.round(performance.now() - start);
    return {
      healthy: false,
      latencyMs,
      error: err instanceof Error ? err.message : 'Unable to reach backend server',
    };
  }
}

export async function fetchPipelineStages(
  baseUrl?: string
): Promise<PipelineStageDefinition[]> {
  const endpoint = `${normalizeBaseUrl(baseUrl)}/api/pipeline/stages`;
  try {
    const response = await fetch(endpoint, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) return [];
    const data = await response.json();
    return Array.isArray(data) ? data : [];
  } catch {
    return [];
  }
}

export async function fetchRequestStatus(
  requestId: string,
  baseUrl?: string,
  signal?: AbortSignal
): Promise<RequestStatusResponse | null> {
  const endpoint = `${normalizeBaseUrl(baseUrl)}/api/chat/status/${encodeURIComponent(requestId)}`;
  try {
    const response = await fetch(endpoint, {
      method: 'GET',
      headers: { Accept: 'application/json' },
      signal,
    });
    if (!response.ok) return null;
    return (await response.json()) as RequestStatusResponse;
  } catch {
    return null;
  }
}

export async function cancelRagRequest(
  requestId: string,
  baseUrl?: string
): Promise<boolean> {
  const endpoint = `${normalizeBaseUrl(baseUrl)}/api/chat/cancel/${encodeURIComponent(requestId)}`;
  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    return response.ok;
  } catch {
    return false;
  }
}

async function parseErrorResponse(response: Response): Promise<string> {
  let errorDetail = `API request failed with HTTP ${response.status}`;
  try {
    const errJson = await response.json();
    if (errJson?.error && typeof errJson.error === 'string') {
      errorDetail = errJson.error;
    } else if (errJson?.detail) {
      errorDetail =
        typeof errJson.detail === 'string'
          ? errJson.detail
          : JSON.stringify(errJson.detail);
    }
  } catch {
    // Ignore JSON parse failure on error body
  }
  return errorDetail;
}

export async function queryRagApi(
  request: ChatApiRequest,
  baseUrl?: string,
  signal?: AbortSignal
): Promise<ChatApiResponse> {
  const endpoint = `${normalizeBaseUrl(baseUrl)}/api/chat`;
  const requestId = request.request_id || crypto.randomUUID();
  const payload: ChatApiRequest = {
    query: request.query,
    top_k: request.top_k,
    verbose: Boolean(request.verbose),
    language: 'english',
    request_id: requestId,
  };

  const response = await fetch(endpoint, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      'X-Request-ID': requestId,
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    throw new Error(await parseErrorResponse(response));
  }

  const data: ChatApiResponse = await response.json();
  return data;
}

/**
 * Execute a RAG query while receiving real-time pipeline stage updates directly from the backend API.
 *
 * Primary transport: Server-Sent Events (`POST /api/chat/stream`) which emits `event: stage`
 * frames as each backend step executes, followed by `event: result`.
 * Automatic fallback: If `/api/chat/stream` is unsupported (HTTP 404/405), runs `POST /api/chat`
 * concurrently with live status polling against `GET /api/chat/status/{request_id}`.
 */
export async function queryRagApiWithProgress(
  request: ChatApiRequest,
  onProgress: (event: PipelineStageEvent, statusSnapshot?: RequestStatusResponse) => void,
  baseUrl?: string,
  signal?: AbortSignal
): Promise<ChatApiResponse> {
  const normalizedBase = normalizeBaseUrl(baseUrl);
  const requestId = request.request_id || crypto.randomUUID();
  const payload: ChatApiRequest = {
    query: request.query,
    top_k: request.top_k,
    verbose: Boolean(request.verbose),
    language: 'english',
    request_id: requestId,
  };

  const streamEndpoint = `${normalizedBase}/api/chat/stream`;

  let response: Response;
  try {
    response = await fetch(streamEndpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream, application/json',
        'X-Request-ID': requestId,
      },
      body: JSON.stringify(payload),
      signal,
    });
  } catch (err) {
    throw err instanceof Error ? err : new Error('Failed to connect to backend API.');
  }

  // Fallback to POST /api/chat + live GET /api/chat/status/{requestId} polling if SSE endpoint is not present
  if (response.status === 404 || response.status === 405) {
    return queryWithStatusPollingFallback(payload, requestId, onProgress, normalizedBase, signal);
  }

  if (!response.ok) {
    throw new Error(await parseErrorResponse(response));
  }

  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json') && !contentType.includes('text/event-stream')) {
    return (await response.json()) as ChatApiResponse;
  }

  if (!response.body) {
    return queryWithStatusPollingFallback(payload, requestId, onProgress, normalizedBase, signal);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let finalResult: ChatApiResponse | null = null;

  const processEventBlock = (block: string) => {
    const lines = block.split(/\r?\n/);
    let eventType = 'message';
    const dataLines: string[] = [];

    for (const line of lines) {
      if (!line || line.startsWith(':')) continue;
      if (line.startsWith('event:')) {
        eventType = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length === 0) return;
    const rawData = dataLines.join('\n');

    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(rawData);
    } catch {
      return;
    }

    if (eventType === 'stage') {
      const stageEvent: PipelineStageEvent = {
        request_id: String(parsed.request_id || requestId),
        stage: String(parsed.stage || 'processing'),
        step: typeof parsed.step === 'number' ? parsed.step : 1,
        total_steps: typeof parsed.total_steps === 'number' ? parsed.total_steps : 4,
        progress: typeof parsed.progress === 'number' ? parsed.progress : 0,
        status: String(parsed.status || 'running'),
        message: String(parsed.message || 'Processing...'),
        detail: parsed.detail != null ? String(parsed.detail) : null,
        elapsed_ms: typeof parsed.elapsed_ms === 'number' ? parsed.elapsed_ms : undefined,
        timestamp: parsed.timestamp != null ? String(parsed.timestamp) : undefined,
        metadata:
          parsed.metadata && typeof parsed.metadata === 'object'
            ? (parsed.metadata as Record<string, unknown>)
            : undefined,
      };
      onProgress(stageEvent);
    } else if (eventType === 'result') {
      finalResult = parsed as unknown as ChatApiResponse;
    } else if (eventType === 'error') {
      const errMsg =
        typeof parsed.error === 'string'
          ? parsed.error
          : typeof parsed.detail === 'string'
          ? parsed.detail
          : 'Backend pipeline error.';
      throw new Error(errMsg);
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let boundaryIdx = buffer.indexOf('\n\n');
      while (boundaryIdx !== -1) {
        const block = buffer.slice(0, boundaryIdx).trim();
        buffer = buffer.slice(boundaryIdx + 2);
        if (block) {
          processEventBlock(block);
        }
        boundaryIdx = buffer.indexOf('\n\n');
      }
    }

    if (buffer.trim()) {
      processEventBlock(buffer.trim());
    }
  } finally {
    reader.releaseLock();
  }

  if (finalResult) {
    return finalResult;
  }

  // If stream closed before result event, check final status from status tracker endpoint
  const finalStatus = await fetchRequestStatus(requestId, normalizedBase, signal);
  if (finalStatus?.result) {
    return finalStatus.result;
  }
  if (finalStatus?.error) {
    throw new Error(finalStatus.error);
  }
  throw new Error('Stream ended before receiving final response from backend API.');
}

async function queryWithStatusPollingFallback(
  payload: ChatApiRequest,
  requestId: string,
  onProgress: (event: PipelineStageEvent, statusSnapshot?: RequestStatusResponse) => void,
  normalizedBase: string,
  signal?: AbortSignal
): Promise<ChatApiResponse> {
  let active = true;
  let lastSeenStageKey = '';

  const pollLoop = async () => {
    while (active && !signal?.aborted) {
      const status = await fetchRequestStatus(requestId, normalizedBase, signal);
      if (status) {
        const latestStage =
          status.stages && status.stages.length > 0
            ? status.stages[status.stages.length - 1]
            : ({
                request_id: requestId,
                stage: status.current_stage,
                step: status.step,
                total_steps: status.total_steps,
                progress: status.progress,
                status: status.state === 'completed' ? 'completed' : 'running',
                message: status.message,
                detail: status.detail,
                elapsed_ms: status.elapsed_ms,
                timestamp: status.updated_at,
              } as PipelineStageEvent);

        const stageKey = `${latestStage.stage}:${latestStage.step}:${latestStage.progress}:${latestStage.message}`;
        if (stageKey !== lastSeenStageKey) {
          lastSeenStageKey = stageKey;
          onProgress(latestStage, status);
        }
      }
      await new Promise(resolve => window.setTimeout(resolve, 250));
    }
  };

  const pollPromise = pollLoop();
  try {
    return await queryRagApi(payload, normalizedBase, signal);
  } finally {
    active = false;
    await pollPromise.catch(() => {});
  }
}

const MEMORY_CACHE = new Map<string, Chat>();
let ORDERED_USER_CHATS: Chat[] | null = null;
let flushTimer: number | null = null;

const getStorageKey = (userId: string) => `vedarag_api_chats_${userId}`;

// Non-blocking scheduled localStorage persistence
const scheduleLocalSave = (userId: string, list: Chat[]) => {
  ORDERED_USER_CHATS = list;
  if (typeof window === 'undefined') return;
  if (flushTimer !== null) {
    window.clearTimeout(flushTimer);
  }
  flushTimer = window.setTimeout(() => {
    try {
      localStorage.setItem(getStorageKey(userId), JSON.stringify(list));
    } catch (e) {
      console.error('LocalStorage write error', e);
    }
    flushTimer = null;
  }, 60);
};

const getLocalList = (userId: string): Chat[] => {
  if (ORDERED_USER_CHATS) return ORDERED_USER_CHATS;
  try {
    const stored = localStorage.getItem(getStorageKey(userId));
    if (stored) {
      const parsed: Chat[] = JSON.parse(stored);
      ORDERED_USER_CHATS = parsed;
      parsed.forEach(c => MEMORY_CACHE.set(c.id, c));
      return parsed;
    }
  } catch (e) {
    console.error('Error reading from localStorage', e);
  }
  return [];
};

export interface IChatService {
  getConversations(userId: string): Promise<Chat[]>;
  getConversation(chatId: string): Promise<Chat | null>;
  createConversation(userId: string, title?: string): Promise<Chat>;
  addMessage(
    chatId: string,
    message: Omit<Message, 'id'>,
    userId: string
  ): Promise<{ chat: Chat; message: Message }>;
  updateTitle(chatId: string, title: string, userId: string): Promise<void>;
  togglePinConversation(chatId: string, isPinned: boolean, userId: string): Promise<void>;
  deleteConversation(chatId: string, userId: string): Promise<void>;
  archiveConversation(chatId: string, isArchived: boolean, userId: string): Promise<void>;
  generateMeaningfulTitle(prompt: string): string;
}

export const chatService: IChatService = {
  generateMeaningfulTitle(prompt: string): string {
    const cleaned = prompt.trim().replace(/^["']|["']$/g, '');
    if (!cleaned) return 'New Research Query';

    const firstLine = cleaned.split('\n')[0].trim();
    const firstSentence = firstLine.split(/[.?!]/)[0].trim();
    const base = firstSentence || firstLine;

    if (base.length <= 48) {
      return base.charAt(0).toUpperCase() + base.slice(1);
    }
    return base.slice(0, 45).trim() + '…';
  },

  async getConversations(userId: string): Promise<Chat[]> {
    if (isSupabaseConfigured() && supabase) {
      try {
        const { data: convs, error } = await supabase
          .from('conversations')
          .select('id, user_id, title, created_at, updated_at, last_message_at, is_archived, is_pinned')
          .eq('user_id', userId)
          .order('updated_at', { ascending: false });

        if (error) throw error;
        if (!convs) return [];

        const convIds = convs.map(c => c.id);
        const { data: msgs } = await supabase
          .from('messages')
          .select('id, conversation_id, role, content, status, model_name, created_at')
          .in('conversation_id', convIds)
          .order('created_at', { ascending: true });

        const messagesByConv: Record<string, Message[]> = {};
        msgs?.forEach(m => {
          if (!messagesByConv[m.conversation_id]) {
            messagesByConv[m.conversation_id] = [];
          }
          messagesByConv[m.conversation_id].push({
            id: m.id,
            conversation_id: m.conversation_id,
            role: m.role as 'user' | 'assistant' | 'system',
            content: m.content,
            status: m.status as 'pending' | 'completed' | 'failed',
            model_name: m.model_name,
            created_at: m.created_at,
          });
        });

        const result: Chat[] = convs.map(c => ({
          id: c.id,
          user_id: c.user_id,
          title: c.title,
          created_at: c.created_at,
          updated_at: c.updated_at,
          last_message_at: c.last_message_at,
          is_archived: c.is_archived,
          is_pinned: c.is_pinned,
          messages: messagesByConv[c.id] || [],
        }));

        ORDERED_USER_CHATS = result;
        result.forEach(chat => MEMORY_CACHE.set(chat.id, chat));
        return result;
      } catch (err) {
        console.warn('Supabase fetch failed, falling back to local cache:', err);
      }
    }

    return getLocalList(userId);
  },

  async getConversation(chatId: string): Promise<Chat | null> {
    return MEMORY_CACHE.get(chatId) || null;
  },

  async createConversation(userId: string, title = 'New conversation'): Promise<Chat> {
    const id = crypto.randomUUID();
    const now = new Date().toISOString();
    const newChat: Chat = {
      id,
      user_id: userId,
      title,
      messages: [],
      created_at: now,
      updated_at: now,
      last_message_at: now,
      is_archived: false,
      is_pinned: false,
    };

    MEMORY_CACHE.set(id, newChat);

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').insert({
          id,
          user_id: userId,
          title,
          created_at: now,
          updated_at: now,
          last_message_at: now,
        });
      } catch (err) {
        console.warn('Failed to insert conversation to Supabase:', err);
      }
    }

    const list = [newChat, ...getLocalList(userId)];
    scheduleLocalSave(userId, list);
    return newChat;
  },

  async addMessage(
    chatId: string,
    msgData: Omit<Message, 'id'>,
    userId: string
  ): Promise<{ chat: Chat; message: Message }> {
    let chat = MEMORY_CACHE.get(chatId);
    const now = new Date().toISOString();

    if (!chat) {
      chat = {
        id: chatId,
        user_id: userId,
        title:
          msgData.role === 'user'
            ? this.generateMeaningfulTitle(msgData.content)
            : 'New conversation',
        messages: [],
        created_at: now,
        updated_at: now,
        last_message_at: now,
      };
      MEMORY_CACHE.set(chatId, chat);
    }

    const messageId = crypto.randomUUID();
    const message: Message = {
      ...msgData,
      id: messageId,
      conversation_id: chatId,
      created_at: msgData.created_at || now,
    };

    const updatedMessages = [...chat.messages, message];
    const updatedTitle =
      updatedMessages.length === 1 &&
      msgData.role === 'user' &&
      chat.title === 'New conversation'
        ? this.generateMeaningfulTitle(msgData.content)
        : chat.title;

    const updatedChat: Chat = {
      ...chat,
      title: updatedTitle,
      messages: updatedMessages,
      updated_at: now,
      last_message_at: now,
    };

    MEMORY_CACHE.set(chatId, updatedChat);

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').upsert({
          id: updatedChat.id,
          user_id: userId,
          title: updatedChat.title,
          updated_at: now,
          last_message_at: now,
        });

        await supabase.from('messages').insert({
          id: message.id,
          conversation_id: updatedChat.id,
          role: message.role,
          content: message.content,
          status: message.status || 'completed',
          model_name: message.model_name || 'vedarag-api',
          created_at: message.created_at,
        });

        if (message.citations && message.citations.length > 0) {
          const citationsToInsert = message.citations.map((c, idx) => ({
            id: c.id || crypto.randomUUID(),
            message_id: message.id,
            position: c.position || idx + 1,
            chunk_id: c.chunk_id || `chunk-${idx}`,
            source_title: c.source_title || c.title,
            source_url: c.source_url,
            snippet: c.snippet || c.text,
          }));
          await supabase.from('message_citations').insert(citationsToInsert);
        }
      } catch (err) {
        console.warn('Supabase message persist error:', err);
      }
    }

    const currentList = getLocalList(userId);
    const idx = currentList.findIndex(c => c.id === chatId);
    const nextList =
      idx >= 0
        ? currentList.map((c, i) => (i === idx ? updatedChat : c))
        : [updatedChat, ...currentList];
    scheduleLocalSave(userId, nextList);

    return { chat: updatedChat, message };
  },

  async updateTitle(chatId: string, title: string, userId: string): Promise<void> {
    const now = new Date().toISOString();
    const chat = MEMORY_CACHE.get(chatId);
    if (chat) {
      MEMORY_CACHE.set(chatId, { ...chat, title, updated_at: now });
    }

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').update({ title, updated_at: now }).eq('id', chatId);
      } catch (err) {
        console.warn('Supabase updateTitle error:', err);
      }
    }

    const nextList = getLocalList(userId).map(c =>
      c.id === chatId ? { ...c, title, updated_at: now } : c
    );
    scheduleLocalSave(userId, nextList);
  },

  async togglePinConversation(chatId: string, isPinned: boolean, userId: string): Promise<void> {
    const chat = MEMORY_CACHE.get(chatId);
    if (chat) {
      MEMORY_CACHE.set(chatId, { ...chat, is_pinned: isPinned });
    }

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').update({ is_pinned: isPinned }).eq('id', chatId);
      } catch (err) {
        console.warn('Supabase togglePin error:', err);
      }
    }

    const nextList = getLocalList(userId).map(c =>
      c.id === chatId ? { ...c, is_pinned: isPinned } : c
    );
    scheduleLocalSave(userId, nextList);
  },

  async deleteConversation(chatId: string, userId: string): Promise<void> {
    MEMORY_CACHE.delete(chatId);

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').delete().eq('id', chatId);
      } catch (err) {
        console.warn('Supabase deleteConversation error:', err);
      }
    }

    const nextList = getLocalList(userId).filter(c => c.id !== chatId);
    scheduleLocalSave(userId, nextList);
  },

  async archiveConversation(chatId: string, isArchived: boolean, userId: string): Promise<void> {
    const chat = MEMORY_CACHE.get(chatId);
    if (chat) {
      MEMORY_CACHE.set(chatId, { ...chat, is_archived: isArchived });
    }

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').update({ is_archived: isArchived }).eq('id', chatId);
      } catch (err) {
        console.warn('Supabase archive error:', err);
      }
    }

    const nextList = getLocalList(userId).map(c =>
      c.id === chatId ? { ...c, is_archived: isArchived } : c
    );
    scheduleLocalSave(userId, nextList);
  },
};
