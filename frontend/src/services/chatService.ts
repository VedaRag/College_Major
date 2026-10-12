import { Chat, Message } from '../types';
import { supabase, isSupabaseConfigured } from './supabase';

const MEMORY_CACHE = new Map<string, Chat>();

const getStorageKey = (userId: string) => `vedarag_chats_${userId}`;

export interface IChatService {
  getConversations(userId: string): Promise<Chat[]>;
  getConversation(chatId: string): Promise<Chat | null>;
  createConversation(userId: string, title?: string): Promise<Chat>;
  addMessage(chatId: string, message: Omit<Message, 'id'>, userId: string): Promise<{ chat: Chat; message: Message }>;
  updateTitle(chatId: string, title: string, userId: string): Promise<void>;
  deleteConversation(chatId: string, userId: string): Promise<void>;
  archiveConversation(chatId: string, isArchived: boolean, userId: string): Promise<void>;
  generateMeaningfulTitle(prompt: string): string;
}

export const chatService: IChatService = {
  generateMeaningfulTitle(prompt: string): string {
    const cleaned = prompt.trim().replace(/^["']|["']$/g, '');
    if (!cleaned) return 'New conversation';
    
    // Take the first line or up to first sentence
    const firstLine = cleaned.split('\n')[0].trim();
    const firstSentence = firstLine.split(/[.?!]/)[0].trim();
    const base = firstSentence || firstLine;
    
    if (base.length <= 40) {
      return base.charAt(0).toUpperCase() + base.slice(1);
    }
    return base.slice(0, 37).trim() + '…';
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

        // Lean fetch messages for active chats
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

        // Update in-memory cache
        result.forEach(chat => MEMORY_CACHE.set(chat.id, chat));
        return result;
      } catch (err) {
        console.warn('Supabase fetch failed, falling back to local cache:', err);
      }
    }

    // Fallback: LocalStorage persistence
    try {
      const stored = localStorage.getItem(getStorageKey(userId));
      if (stored) {
        const parsed: Chat[] = JSON.parse(stored);
        parsed.forEach(chat => MEMORY_CACHE.set(chat.id, chat));
        return parsed;
      }
    } catch (e) {
      console.error('Error reading from localStorage', e);
    }

    // Default starter conversation if none exists
    const starterChat: Chat = {
      id: 'subhashitas-intro',
      user_id: userId,
      title: 'Understanding the Subhashitas',
      created_at: new Date(Date.now() - 3600000).toISOString(),
      updated_at: new Date(Date.now() - 3600000).toISOString(),
      last_message_at: new Date(Date.now() - 3600000).toISOString(),
      messages: [
        {
          id: 'm1',
          role: 'user',
          content: 'What is the significance of Subhashitas in Sanskrit literature?',
          created_at: new Date(Date.now() - 3600000).toISOString(),
        },
        {
          id: 'm2',
          role: 'assistant',
          content: 'Subhashitas (सुभाषित, meaning "well spoken" or "good speech") are traditional Sanskrit epigrams or wise verses. They distill moral wisdom, philosophy, and practical advice on ethics (Niti), daily conduct, and spiritual values into compact poetic couplets.',
          created_at: new Date(Date.now() - 3590000).toISOString(),
          citations: [
            {
              id: 'c1',
              position: 1,
              source_title: 'Sanskrit Subhashita Sangraha',
              snippet: 'सुभाषितं रसास्वादः सुहृद्भिः सह संगतिः...',
            },
          ],
        },
      ],
    };

    const initial = [starterChat];
    localStorage.setItem(getStorageKey(userId), JSON.stringify(initial));
    MEMORY_CACHE.set(starterChat.id, starterChat);
    return initial;
  },

  async getConversation(chatId: string): Promise<Chat | null> {
    if (MEMORY_CACHE.has(chatId)) {
      return MEMORY_CACHE.get(chatId)!;
    }
    return null;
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

    // Save to localStorage
    try {
      const stored = localStorage.getItem(getStorageKey(userId));
      const list: Chat[] = stored ? JSON.parse(stored) : [];
      list.unshift(newChat);
      localStorage.setItem(getStorageKey(userId), JSON.stringify(list));
    } catch (e) {
      console.error('LocalStorage write error', e);
    }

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
        title: msgData.role === 'user' ? this.generateMeaningfulTitle(msgData.content) : 'New conversation',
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

    chat.messages.push(message);
    chat.updated_at = now;
    chat.last_message_at = now;

    // If it was the first user message, assign a meaningful title if not already named
    if (chat.messages.length === 1 && msgData.role === 'user' && chat.title === 'New conversation') {
      chat.title = this.generateMeaningfulTitle(msgData.content);
    }

    // Persist to Supabase if available
    if (isSupabaseConfigured() && supabase) {
      try {
        // Upsert conversation record
        await supabase.from('conversations').upsert({
          id: chat.id,
          user_id: userId,
          title: chat.title,
          updated_at: now,
          last_message_at: now,
        });

        // Insert message
        await supabase.from('messages').insert({
          id: message.id,
          conversation_id: chat.id,
          role: message.role,
          content: message.content,
          status: message.status || 'completed',
          model_name: message.model_name || 'llama-3.3-70b-versatile',
          created_at: message.created_at,
        });

        // Insert citations if any
        if (message.citations && message.citations.length > 0) {
          const citationsToInsert = message.citations.map((c, idx) => ({
            id: c.id || crypto.randomUUID(),
            message_id: message.id,
            position: c.position || idx + 1,
            chunk_id: c.chunk_id || `chunk-${idx}`,
            source_title: c.source_title,
            source_url: c.source_url,
            snippet: c.snippet,
          }));
          await supabase.from('message_citations').insert(citationsToInsert);
        }
      } catch (err) {
        console.warn('Supabase message persist error:', err);
      }
    }

    // Persist to LocalStorage
    try {
      const stored = localStorage.getItem(getStorageKey(userId));
      let list: Chat[] = stored ? JSON.parse(stored) : [];
      const index = list.findIndex(c => c.id === chatId);
      if (index >= 0) {
        list[index] = chat;
      } else {
        list.unshift(chat);
      }
      localStorage.setItem(getStorageKey(userId), JSON.stringify(list));
    } catch (e) {
      console.error('LocalStorage write error', e);
    }

    return { chat, message };
  },

  async updateTitle(chatId: string, title: string, userId: string): Promise<void> {
    const chat = MEMORY_CACHE.get(chatId);
    if (chat) {
      chat.title = title;
      chat.updated_at = new Date().toISOString();
    }

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').update({ title, updated_at: new Date().toISOString() }).eq('id', chatId);
      } catch (err) {
        console.warn('Supabase updateTitle error:', err);
      }
    }

    try {
      const stored = localStorage.getItem(getStorageKey(userId));
      if (stored) {
        const list: Chat[] = JSON.parse(stored);
        const target = list.find(c => c.id === chatId);
        if (target) {
          target.title = title;
          target.updated_at = new Date().toISOString();
          localStorage.setItem(getStorageKey(userId), JSON.stringify(list));
        }
      }
    } catch (e) {
      console.error('LocalStorage write error', e);
    }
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

    try {
      const stored = localStorage.getItem(getStorageKey(userId));
      if (stored) {
        let list: Chat[] = JSON.parse(stored);
        list = list.filter(c => c.id !== chatId);
        localStorage.setItem(getStorageKey(userId), JSON.stringify(list));
      }
    } catch (e) {
      console.error('LocalStorage write error', e);
    }
  },

  async archiveConversation(chatId: string, isArchived: boolean, userId: string): Promise<void> {
    const chat = MEMORY_CACHE.get(chatId);
    if (chat) {
      chat.is_archived = isArchived;
    }

    if (isSupabaseConfigured() && supabase) {
      try {
        await supabase.from('conversations').update({ is_archived: isArchived }).eq('id', chatId);
      } catch (err) {
        console.warn('Supabase archive error:', err);
      }
    }

    try {
      const stored = localStorage.getItem(getStorageKey(userId));
      if (stored) {
        const list: Chat[] = JSON.parse(stored);
        const target = list.find(c => c.id === chatId);
        if (target) {
          target.is_archived = isArchived;
          localStorage.setItem(getStorageKey(userId), JSON.stringify(list));
        }
      }
    } catch (e) {
      console.error('LocalStorage write error', e);
    }
  },
};
