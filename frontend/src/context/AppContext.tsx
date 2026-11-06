import React, {
  createContext,
  useContext,
  useMemo,
  useState,
  useEffect,
  useCallback,
  useRef,
  ReactNode,
} from 'react';
import { User, Chat, AppSettings, Message, PipelineStageEvent } from '../types';
import {
  chatService,
  queryRagApiWithProgress,
  cancelRagRequest,
  checkApiHealth,
  DEFAULT_API_BASE_URL,
} from '../services/chatService';
import { supabase, isSupabaseConfigured } from '../services/supabase';

export type ApiHealthStatus = 'checking' | 'online' | 'offline';

interface AppContextType {
  user: User;
  setUser: React.Dispatch<React.SetStateAction<User>>;
  updateUserProfile: (updated: Partial<User>) => void;
  settings: AppSettings;
  updateSettings: (newSettings: Partial<AppSettings>) => void;
  chats: Chat[];
  recentChats: Chat[];
  activeChat: Chat;
  activeChatId: string;
  isGenerating: boolean;
  ragStep: number;
  ragTotalSteps: number;
  ragProgress: number;
  ragStage: string | null;
  ragStageMessage: string | null;
  ragStageDetail: string | null;
  ragStages: PipelineStageEvent[];
  activeRequestId: string | null;
  cancelGeneration: () => Promise<void>;
  apiHealth: ApiHealthStatus;
  apiLatencyMs: number | null;
  apiHealthError: string | null;
  refreshApiHealth: () => Promise<void>;
  setActiveChatId: (id: string) => void;
  startNewChat: () => void;
  sendMessage: (content: string) => Promise<void>;
  regenerateLastResponse: () => Promise<void>;
  renameChat: (id: string, newTitle: string) => Promise<void>;
  togglePinChat: (id: string) => Promise<void>;
  deleteChat: (id: string) => Promise<void>;
  archiveChat: (id: string) => Promise<void>;
  clearAllChats: () => Promise<void>;
  exportChatsData: () => void;
  exportSingleChat: (chatId?: string) => void;
  resetSettings: () => void;
  resetUserProfile: () => void;
}

const AppContext = createContext<AppContextType | null>(null);

const DRAFT_WELCOME_ID = 'welcome';

const blankWelcomeChat: Chat = {
  id: DRAFT_WELCOME_ID,
  title: 'New Research Query',
  messages: [],
};

export const DEFAULT_APP_SETTINGS: AppSettings = {
  topK: 5,
  verbose: false,
  language: 'english',
  apiBaseUrl: DEFAULT_API_BASE_URL,
  fontSize: 'standard',
  autoScroll: true,
  theme: 'parchment',
};

export const DEFAULT_USER: User = {
  id: '00000000-0000-0000-0000-000000000001',
  name: 'Yash',
  username: 'yash',
  email: 'yash@vedarag.local',
  role: 'Ayurvedic Researcher',
  specialization: 'Ayurvedic Pharmaceutics & Formulations',
  institution: 'VedaRAG Research Workspace',
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User>(() => {
    const savedUser = localStorage.getItem('vedarag_user');
    if (savedUser) {
      try {
        return { ...DEFAULT_USER, ...JSON.parse(savedUser) };
      } catch (e) {
        console.error(e);
      }
    }
    return DEFAULT_USER;
  });

  const [settings, setSettings] = useState<AppSettings>(() => {
    const saved = localStorage.getItem('vedarag_api_settings');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        return {
          ...DEFAULT_APP_SETTINGS,
          ...parsed,
          language: 'english',
          topK: typeof parsed.topK === 'number' ? parsed.topK : DEFAULT_APP_SETTINGS.topK,
          verbose: typeof parsed.verbose === 'boolean' ? parsed.verbose : DEFAULT_APP_SETTINGS.verbose,
          apiBaseUrl:
            !parsed.apiBaseUrl || parsed.apiBaseUrl === 'http://10.29.192.128:8000'
              ? DEFAULT_API_BASE_URL
              : parsed.apiBaseUrl,
        };
      } catch (e) {
        console.error(e);
      }
    }
    return DEFAULT_APP_SETTINGS;
  });

  const [chats, setChats] = useState<Chat[]>([]);
  const [activeChatId, setActiveChatIdState] = useState<string>(() => {
    return localStorage.getItem('vedarag_active_chat_id') || DRAFT_WELCOME_ID;
  });

  // Live API-dependent pipeline waiting state (zero hardcoded timers)
  const [isGenerating, setIsGenerating] = useState<boolean>(false);
  const [ragStep, setRagStep] = useState<number>(0);
  const [ragTotalSteps, setRagTotalSteps] = useState<number>(4);
  const [ragProgress, setRagProgress] = useState<number>(0);
  const [ragStage, setRagStage] = useState<string | null>(null);
  const [ragStageMessage, setRagStageMessage] = useState<string | null>(null);
  const [ragStageDetail, setRagStageDetail] = useState<string | null>(null);
  const [ragStages, setRagStages] = useState<PipelineStageEvent[]>([]);
  const [activeRequestId, setActiveRequestId] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const [apiHealth, setApiHealth] = useState<ApiHealthStatus>('checking');
  const [apiLatencyMs, setApiLatencyMs] = useState<number | null>(null);
  const [apiHealthError, setApiHealthError] = useState<string | null>(null);

  const refreshApiHealth = useCallback(async () => {
    setApiHealth('checking');
    const result = await checkApiHealth(settings.apiBaseUrl);
    if (result.healthy) {
      setApiHealth('online');
      setApiLatencyMs(result.latencyMs);
      setApiHealthError(null);
    } else {
      setApiHealth('offline');
      setApiLatencyMs(result.latencyMs);
      setApiHealthError(result.error || 'Service unreachable');
    }
  }, [settings.apiBaseUrl]);

  useEffect(() => {
    refreshApiHealth();
  }, [refreshApiHealth]);

  // Synchronize user to localStorage
  useEffect(() => {
    localStorage.setItem('vedarag_user', JSON.stringify(user));
  }, [user]);

  // Synchronize settings to localStorage and apply theme & font classes
  useEffect(() => {
    localStorage.setItem('vedarag_api_settings', JSON.stringify(settings));
    const root = document.documentElement;
    if (settings.fontSize === 'scholarly-large') {
      root.classList.add('scholarly-large-text');
    } else {
      root.classList.remove('scholarly-large-text');
    }
    root.setAttribute('data-theme', settings.theme || 'parchment');
  }, [settings]);

  const updateUserProfile = useCallback((updated: Partial<User>) => {
    setUser(prev => {
      const next = { ...prev, ...updated };
      localStorage.setItem('vedarag_user', JSON.stringify(next));
      return next;
    });
  }, []);

  const resetUserProfile = useCallback(() => {
    setUser(DEFAULT_USER);
    localStorage.setItem('vedarag_user', JSON.stringify(DEFAULT_USER));
  }, []);

  const updateSettings = useCallback((newSettings: Partial<AppSettings>) => {
    setSettings(prev => ({
      ...prev,
      ...newSettings,
      language: 'english',
    }));
  }, []);

  const resetSettings = useCallback(() => {
    setSettings(DEFAULT_APP_SETTINGS);
    localStorage.setItem('vedarag_api_settings', JSON.stringify(DEFAULT_APP_SETTINGS));
  }, []);

  // Synchronize authenticated Supabase session on startup and auth changes
  useEffect(() => {
    if (!isSupabaseConfigured() || !supabase) return;

    supabase.auth.getSession().then(({ data: { session } }) => {
      if (session?.user) {
        setUser(prev => ({
          ...prev,
          id: session.user.id,
          name: session.user.user_metadata?.name || session.user.email?.split('@')[0] || prev.name,
          username: session.user.user_metadata?.username || session.user.email?.split('@')[0] || prev.username,
          email: session.user.email || prev.email,
          role: session.user.user_metadata?.role || prev.role,
        }));
      }
    });

    const { data: authListener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session?.user) {
        setUser(prev => ({
          ...prev,
          id: session.user.id,
          name: session.user.user_metadata?.name || session.user.email?.split('@')[0] || prev.name,
          username: session.user.user_metadata?.username || session.user.email?.split('@')[0] || prev.username,
          email: session.user.email || prev.email,
          role: session.user.user_metadata?.role || prev.role,
        }));
      }
    });

    return () => {
      authListener.subscription.unsubscribe();
    };
  }, []);

  // Load conversations on mount or user change
  useEffect(() => {
    let isMounted = true;
    const load = async () => {
      const loaded = await chatService.getConversations(user.id);
      if (isMounted) {
        setChats(loaded);
        const savedId = localStorage.getItem('vedarag_active_chat_id');
        if (savedId && savedId !== DRAFT_WELCOME_ID) {
          const exists = loaded.some(c => c.id === savedId);
          if (!exists) {
            setActiveChatIdState(loaded.length > 0 ? loaded[0].id : DRAFT_WELCOME_ID);
          }
        }
      }
    };
    load();
    return () => {
      isMounted = false;
    };
  }, [user.id]);

  const setActiveChatId = useCallback((id: string) => {
    setActiveChatIdState(id);
    localStorage.setItem('vedarag_active_chat_id', id);
  }, []);

  // Sort pinned chats first, then by updated_at
  const recentChats = useMemo(() => {
    return chats
      .filter(c => c.messages && c.messages.length > 0 && !c.is_archived)
      .sort((a, b) => {
        if (a.is_pinned && !b.is_pinned) return -1;
        if (!a.is_pinned && b.is_pinned) return 1;
        return 0;
      });
  }, [chats]);

  const activeChat = useMemo(() => {
    if (activeChatId === DRAFT_WELCOME_ID) {
      return blankWelcomeChat;
    }
    return chats.find(c => c.id === activeChatId) || blankWelcomeChat;
  }, [chats, activeChatId]);

  const startNewChat = useCallback(() => {
    setActiveChatId(DRAFT_WELCOME_ID);
  }, [setActiveChatId]);

  const cancelGeneration = useCallback(async () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (activeRequestId) {
      await cancelRagRequest(activeRequestId, settings.apiBaseUrl);
    }
  }, [activeRequestId, settings.apiBaseUrl]);

  const executeApiTurn = useCallback(
    async (targetChatId: string, queryText: string) => {
      const requestId = crypto.randomUUID();
      const abortController = new AbortController();
      abortControllerRef.current = abortController;

      setIsGenerating(true);
      setActiveRequestId(requestId);
      setRagStep(1);
      setRagTotalSteps(4);
      setRagProgress(2);
      setRagStage('connecting');
      setRagStageMessage('Connecting to VedaRAG API stream...');
      setRagStageDetail(`POST ${settings.apiBaseUrl}/api/chat/stream`);
      setRagStages([]);

      const startTime = performance.now();

      const handleStageProgress = (event: PipelineStageEvent) => {
        setRagStep(event.step || 1);
        setRagTotalSteps(event.total_steps || 4);
        setRagProgress(typeof event.progress === 'number' ? event.progress : 0);
        setRagStage(event.stage);
        setRagStageMessage(event.message);
        setRagStageDetail(event.detail ?? null);
        setRagStages(prev => {
          const markedPrev = prev.map(item =>
            item.status === 'running' && item.stage !== event.stage
              ? { ...item, status: 'completed' }
              : item
          );
          const existingIdx = markedPrev.findIndex(item => item.stage === event.stage);
          if (existingIdx >= 0) {
            return markedPrev.map((item, idx) => (idx === existingIdx ? event : item));
          }
          return [...markedPrev, event];
        });
      };

      try {
        const apiResponse = await queryRagApiWithProgress(
          {
            query: queryText,
            top_k: settings.topK,
            verbose: settings.verbose,
            language: 'english',
            request_id: requestId,
          },
          handleStageProgress,
          settings.apiBaseUrl,
          abortController.signal
        );

        const clientElapsedMs = Math.round(performance.now() - startTime);
        const finishTime = new Date().toISOString();
        const totalRetrievalMs =
          apiResponse.trace?.timings_ms?.total_retrieval != null
            ? Math.round(apiResponse.trace.timings_ms.total_retrieval)
            : clientElapsedMs;

        const assistantMsgData: Omit<Message, 'id'> = {
          role: 'assistant',
          content: apiResponse.answer || '',
          status: 'completed',
          api_status: apiResponse.status || (apiResponse.answer ? 'answered' : 'abstained'),
          error: apiResponse.error || null,
          model_name: 'vedarag-api',
          created_at: finishTime,
          retrieval_ms: totalRetrievalMs,
          citations: apiResponse.citations || [],
          retrieved_chunks: apiResponse.retrieved_chunks || [],
          trace: apiResponse.trace,
          request_params: {
            top_k: settings.topK,
            verbose: settings.verbose,
            language: 'english',
          },
        };

        const { message: savedAssistantMsg } = await chatService.addMessage(
          targetChatId,
          assistantMsgData,
          user.id
        );

        setChats(prevChats =>
          prevChats.map(chat => {
            if (chat.id === targetChatId) {
              return {
                ...chat,
                messages: [...chat.messages, savedAssistantMsg],
                updated_at: finishTime,
                last_message_at: finishTime,
              };
            }
            return chat;
          })
        );
        setApiHealth('online');
      } catch (err) {
        const finishTime = new Date().toISOString();
        const isAborted =
          abortController.signal.aborted ||
          (err instanceof DOMException && err.name === 'AbortError');
        const errMsg = isAborted
          ? 'Query cancelled by user.'
          : err instanceof Error
          ? err.message
          : 'Failed to connect to the RAG backend API.';

        const failedMsgData: Omit<Message, 'id'> = {
          role: 'assistant',
          content: '',
          status: 'failed',
          api_status: isAborted ? 'cancelled' : 'error',
          error: isAborted
            ? errMsg
            : `Backend API Error (${settings.apiBaseUrl}/api/chat): ${errMsg}`,
          model_name: 'vedarag-api',
          created_at: finishTime,
          citations: [],
          retrieved_chunks: [],
          request_params: {
            top_k: settings.topK,
            verbose: settings.verbose,
            language: 'english',
          },
        };

        const { message: savedFailedMsg } = await chatService.addMessage(
          targetChatId,
          failedMsgData,
          user.id
        );

        setChats(prevChats =>
          prevChats.map(chat => {
            if (chat.id === targetChatId) {
              return {
                ...chat,
                messages: [...chat.messages, savedFailedMsg],
                updated_at: finishTime,
                last_message_at: finishTime,
              };
            }
            return chat;
          })
        );
        if (!isAborted) {
          setApiHealth('offline');
        }
      } finally {
        abortControllerRef.current = null;
        setIsGenerating(false);
        setActiveRequestId(null);
        setRagStep(0);
        setRagProgress(0);
        setRagStage(null);
        setRagStageMessage(null);
        setRagStageDetail(null);
        setRagStages([]);
      }
    },
    [settings.topK, settings.verbose, settings.apiBaseUrl, user.id]
  );

  const sendMessage = useCallback(
    async (content: string) => {
      if (!content.trim() || isGenerating) return;

      const text = content.trim();
      let targetChatId = activeChatId;
      let isBrandNew = false;

      if (targetChatId === DRAFT_WELCOME_ID) {
        isBrandNew = true;
        targetChatId = crypto.randomUUID();
      }

      const now = new Date().toISOString();
      const meaningfulTitle = chatService.generateMeaningfulTitle(text);

      const userMsgPayload: Omit<Message, 'id'> = {
        role: 'user',
        content: text,
        created_at: now,
        request_params: {
          top_k: settings.topK,
          verbose: settings.verbose,
          language: 'english',
        },
      };

      const { message: savedUserMsg } = await chatService.addMessage(
        targetChatId,
        userMsgPayload,
        user.id
      );

      setChats(prevChats => {
        if (isBrandNew) {
          const freshChat: Chat = {
            id: targetChatId,
            user_id: user.id,
            title: meaningfulTitle,
            messages: [savedUserMsg],
            created_at: now,
            updated_at: now,
            last_message_at: now,
          };
          return [freshChat, ...prevChats];
        }

        return prevChats.map(chat => {
          if (chat.id === targetChatId) {
            return {
              ...chat,
              messages: [...chat.messages, savedUserMsg],
              updated_at: now,
              last_message_at: now,
            };
          }
          return chat;
        });
      });

      if (isBrandNew) {
        setActiveChatId(targetChatId);
      }

      await executeApiTurn(targetChatId, text);
    },
    [
      activeChatId,
      isGenerating,
      user.id,
      settings.topK,
      settings.verbose,
      setActiveChatId,
      executeApiTurn,
    ]
  );

  const regenerateLastResponse = useCallback(async () => {
    if (isGenerating || activeChatId === DRAFT_WELCOME_ID) return;
    const current = chats.find(c => c.id === activeChatId);
    if (!current || current.messages.length === 0) return;

    const lastUserMsg = [...current.messages].reverse().find(m => m.role === 'user');
    if (!lastUserMsg) return;

    setChats(prev =>
      prev.map(c => {
        if (c.id !== activeChatId) return c;
        const lastIdx = c.messages.length - 1;
        if (lastIdx >= 0 && c.messages[lastIdx].role === 'assistant') {
          return { ...c, messages: c.messages.slice(0, lastIdx) };
        }
        return c;
      })
    );

    await executeApiTurn(activeChatId, lastUserMsg.content);
  }, [activeChatId, chats, isGenerating, executeApiTurn]);

  const renameChat = useCallback(
    async (id: string, newTitle: string) => {
      const trimmed = newTitle.trim();
      if (!trimmed) return;

      setChats(prev =>
        prev.map(c =>
          c.id === id ? { ...c, title: trimmed, updated_at: new Date().toISOString() } : c
        )
      );

      await chatService.updateTitle(id, trimmed, user.id);
    },
    [user.id]
  );

  const togglePinChat = useCallback(
    async (id: string) => {
      let nextPinned = false;
      setChats(prev =>
        prev.map(c => {
          if (c.id === id) {
            nextPinned = !c.is_pinned;
            return { ...c, is_pinned: nextPinned };
          }
          return c;
        })
      );
      await chatService.togglePinConversation(id, nextPinned, user.id);
    },
    [user.id]
  );

  const deleteChat = useCallback(
    async (id: string) => {
      setChats(prev => prev.filter(c => c.id !== id));
      await chatService.deleteConversation(id, user.id);

      if (activeChatId === id) {
        setActiveChatId(DRAFT_WELCOME_ID);
      }
    },
    [activeChatId, user.id, setActiveChatId]
  );

  const archiveChat = useCallback(
    async (id: string) => {
      setChats(prev => prev.map(c => (c.id === id ? { ...c, is_archived: true } : c)));
      await chatService.archiveConversation(id, true, user.id);

      if (activeChatId === id) {
        setActiveChatId(DRAFT_WELCOME_ID);
      }
    },
    [activeChatId, user.id, setActiveChatId]
  );

  const clearAllChats = useCallback(async () => {
    setChats([]);
    setActiveChatId(DRAFT_WELCOME_ID);
    localStorage.removeItem(`vedarag_api_chats_${user.id}`);
    localStorage.removeItem('vedarag_active_chat_id');
  }, [user.id, setActiveChatId]);

  const exportChatsData = useCallback(() => {
    const exportPayload = {
      app: 'VedaRAG Research Platform',
      version: '3.0.0',
      exported_at: new Date().toISOString(),
      api_base_url: settings.apiBaseUrl,
      user: {
        name: user.name,
        username: user.username,
        email: user.email,
        role: user.role,
      },
      total_conversations: chats.length,
      conversations: chats,
    };
    const dataStr =
      'data:text/json;charset=utf-8,' +
      encodeURIComponent(JSON.stringify(exportPayload, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute(
      'download',
      `vedarag-conversations-${new Date().toISOString().slice(0, 10)}.json`
    );
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  }, [user, chats, settings.apiBaseUrl]);

  const exportSingleChat = useCallback(
    (chatId?: string) => {
      const target = chatId ? chats.find(c => c.id === chatId) : activeChat;
      if (!target || !target.messages.length) return;

      const mdLines: string[] = [
        `# ${target.title}`,
        `**VedaRAG Research Transcript** • Exported ${new Date().toLocaleDateString()}`,
        `Researcher: ${user.name} (${user.role || 'Ayurvedic Researcher'})`,
        '',
        '---',
        '',
      ];

      target.messages.forEach(m => {
        if (m.role === 'user') {
          mdLines.push(`### Research Query`);
          mdLines.push(m.content);
          mdLines.push('');
        } else {
          mdLines.push(
            `### VedaRAG Response (${(m.api_status || m.status || 'completed').toUpperCase()})`
          );
          if (m.content) {
            mdLines.push(m.content);
            mdLines.push('');
          }
          if (m.error) {
            mdLines.push(`> **Notice:** ${m.error}`);
            mdLines.push('');
          }
          if (m.retrieved_chunks && m.retrieved_chunks.length > 0) {
            mdLines.push('**Retrieved Passages:**');
            m.retrieved_chunks.forEach((chunk, i) => {
              const scorePct = chunk.score ? `${(chunk.score * 100).toFixed(1)}%` : 'N/A';
              mdLines.push(
                `- **[${i + 1}] ${chunk.title || 'Source Document'}** (${scorePct} match, Page ${
                  chunk.page_number ?? 'N/A'
                }, Section: ${chunk.section || 'N/A'})`
              );
              mdLines.push(`  > ${chunk.text}`);
            });
            mdLines.push('');
          }
          mdLines.push('---');
          mdLines.push('');
        }
      });

      const dataStr =
        'data:text/markdown;charset=utf-8,' + encodeURIComponent(mdLines.join('\n'));
      const slug =
        target.title
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, '-')
          .replace(/^-|-$/g, '') || 'conversation';
      const downloadAnchor = document.createElement('a');
      downloadAnchor.setAttribute('href', dataStr);
      downloadAnchor.setAttribute('download', `vedarag-${slug}.md`);
      document.body.appendChild(downloadAnchor);
      downloadAnchor.click();
      downloadAnchor.remove();
    },
    [chats, activeChat, user]
  );

  const value = useMemo(
    () => ({
      user,
      setUser,
      updateUserProfile,
      settings,
      updateSettings,
      chats,
      recentChats,
      activeChat,
      activeChatId,
      isGenerating,
      ragStep,
      ragTotalSteps,
      ragProgress,
      ragStage,
      ragStageMessage,
      ragStageDetail,
      ragStages,
      activeRequestId,
      cancelGeneration,
      apiHealth,
      apiLatencyMs,
      apiHealthError,
      refreshApiHealth,
      setActiveChatId,
      startNewChat,
      sendMessage,
      regenerateLastResponse,
      renameChat,
      togglePinChat,
      deleteChat,
      archiveChat,
      clearAllChats,
      exportChatsData,
      exportSingleChat,
      resetSettings,
      resetUserProfile,
    }),
    [
      user,
      updateUserProfile,
      settings,
      updateSettings,
      chats,
      recentChats,
      activeChat,
      activeChatId,
      isGenerating,
      ragStep,
      ragTotalSteps,
      ragProgress,
      ragStage,
      ragStageMessage,
      ragStageDetail,
      ragStages,
      activeRequestId,
      cancelGeneration,
      apiHealth,
      apiLatencyMs,
      apiHealthError,
      refreshApiHealth,
      setActiveChatId,
      startNewChat,
      sendMessage,
      regenerateLastResponse,
      renameChat,
      togglePinChat,
      deleteChat,
      archiveChat,
      clearAllChats,
      exportChatsData,
      exportSingleChat,
      resetSettings,
      resetUserProfile,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const context = useContext(AppContext);
  if (!context) {
    throw new Error('useApp must be used within an AppProvider');
  }
  return context;
}