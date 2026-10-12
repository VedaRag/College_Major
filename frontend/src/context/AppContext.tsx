import React, {
  createContext,
  useContext,
  useMemo,
  useState,
  useEffect,
  useCallback,
  ReactNode,
} from 'react';
import { User, Chat } from '../types';
import { chatService } from '../services/chatService';

interface AppContextType {
  user: User;
  setUser: React.Dispatch<React.SetStateAction<User>>;
  chats: Chat[];
  recentChats: Chat[];
  activeChat: Chat;
  activeChatId: string;
  isGenerating: boolean;
  setActiveChatId: (id: string) => void;
  startNewChat: () => void;
  sendMessage: (content: string) => Promise<void>;
  renameChat: (id: string, newTitle: string) => Promise<void>;
  deleteChat: (id: string) => Promise<void>;
  archiveChat: (id: string) => Promise<void>;
}

const AppContext = createContext<AppContextType | null>(null);

const DRAFT_WELCOME_ID = 'welcome';

const blankWelcomeChat: Chat = {
  id: DRAFT_WELCOME_ID,
  title: 'New conversation',
  messages: [],
};

// Simulated Ayurveda responses for VedaRAG with scholarly verse, translation, and explanation hierarchy
const generateAyurvedicResponse = (prompt: string): { content: string; sourceTitle: string; snippet: string } => {
  const p = prompt.toLowerCase();
  if (p.includes('agni')) {
    return {
      content: `### ॥ अग्नि लक्षणम् • Classical Principle of Agni ॥\n\n> **मूल श्लोकः (Verse):**\n> समदोषः समाग्निश्च समधातुमलक्रियः।\n> प्रसन्नात्मेन्द्रियमनाः स्वस्थ इत्यभिधीयते॥\n> *(सुश्रुतसंहिता, सूत्रस्थानम् १५/४८)*\n\n**भाषानुवादः (Translation):**\n"One whose Doshas are in equilibrium, whose digestive fire (Agni) is balanced, whose bodily tissues (Dhatus) and metabolic wastes (Malas) function harmoniously, and whose soul, senses, and mind remain tranquil, is termed truly healthy (Swastha)."\n\n**व्याख्या (Scholarly Explication):**\nIn classical Ayurveda, **Agni** is the primary metabolic force of transformation. It operates across 13 distinct biological levels:\n\n1. **जाठराग्नि (Jatharagni)**: The master digestive fire situated in the Grahani (duodenum/stomach), governing initial food digestion.\n2. **भूताग्नि (Bhutagni - 5 forms)**: Elemental metabolic transformations corresponding to Prithvi, Jala, Tejas, Vayu, and Akasha.\n3. **धात्वाग्नि (Dhatvagni - 7 forms)**: Cellular tissue synthesis governing Rasa, Rakta, Mamsa, Meda, Asthi, Majja, and Shukra, culminating in Ojas.`,
      sourceTitle: 'Sushruta Samhita, Sutrasthana Ch. 15, Verse 48',
      snippet: 'Agni is described as the root of vital breath, complexion, strength, and longevity.',
    };
  }
  if (p.includes('dosha') || p.includes('vata') || p.includes('pitta') || p.includes('kapha')) {
    return {
      content: `### ॥ त्रिदोष सिद्धान्तः • The Tridosha Equilibrium ॥\n\n> **मूल श्लोकः (Verse):**\n> वायुः पित्तं कफश्चेति त्रयो दोषाः समासतः।\n> विकृताऽविकृता देहं घ्नन्ति ते वर्तयन्ति च॥\n> *(अष्टाङ्गहृदयम्, सूत्रस्थानम् १/६)*\n\n**भाषानुवादः (Translation):**\n"Vayu (Vata), Pitta, and Kapha are the three primary functional forces (Doshas). In their vitiated state they destroy the body, while in their balanced state they sustain and nourish life."\n\n**व्याख्या (Scholarly Explication):**\nThe Tridoshas govern the physiological architecture of the living organism:\n\n* **वात (Vata - Air & Ether)**: Governs kinetic motion, neurological conduction, sensory reception, and cellular transport.\n* **पित्त (Pitta - Fire & Water)**: Governs thermodynamic transformation, enzymatic digestion, visual perception, and intellect.\n* **कफ (Kapha - Water & Earth)**: Governs structural cohesion, lubrication of joints, cellular stability, and immunity (Vyadhikshamatva).`,
      sourceTitle: 'Ashtanga Hridayam, Sutrasthana Ch. 1, Verse 6',
      snippet: 'Equilibrium (Prakriti) sustains the living organism; imbalance (Vikriti) generates pathology.',
    };
  }
  if (p.includes('subhashita') || p.includes('shloka') || p.includes('verse') || p.includes('hitabhuk')) {
    return {
      content: `### ॥ आहार विधिः • Classical Dietary Regimen ॥\n\n> **मूल श्लोकः (Verse):**\n> हितभुक् स्यान्मितभुक् स्यादल्पभुक् च तथा नरः।\n> न तस्य रोगा जायन्ते जायन्ते वा न दुर्जयाः॥\n> *(भावप्रकाश निघण्टु)*\n\n**भाषानुवादः (Translation):**\n"One who consumes wholesome food (Hitabhuk), who eats in measured moderation (Mitabhuk), and eats only when previously ingested food is fully digested (Alpabhuk), shall not be afflicted by diseases, nor will ailments prove incurable."\n\n**व्याख्या (Scholarly Explication):**\nAyurvedic dietetics (Ahara Vidhi) regards food as the supreme medicine (*महाभेषजम्*):\n\n* **हितभुक् (Hitabhuk)**: Consuming nutrition aligned with one's individual constitution (Prakriti), season (Ritu), and Agni.\n* **मितभुक् (Mitabhuk)**: Eating until 1/3 of the stomach remains empty for Vata circulation, avoiding lethargy.\n* **अल्पभुक् (Alpabhuk)**: Strict avoidance of eating during indigestion (Ajirna) to prevent Ama endotoxin accumulation.`,
      sourceTitle: 'Bhavaprakasha Nighantu & Charaka Samhita, Sutrasthana Ch. 28',
      snippet: 'Ahara is the foundation of sustenance, complexion, vitality, and longevity.',
    };
  }
  return {
    content: `### ॥ संहिता विचारः • Inquiry on Classical Lore ॥\n\n> **शास्त्र प्रमाणम् (Textual Citation):**\n> स्वास्थस्य स्वास्थ्यरक्षणमातुरस्य विकारप्रशमनं च॥\n> *(चरकसंहिता, सूत्रस्थानम् ३०/२६)*\n\n**भाषानुवादः (Translation):**\n"The twin objectives of Ayurveda are the preservation of health in the healthy, and the alleviation of disorders in the afflicted."\n\n**व्याख्या (Scholarly Explication):**\nThank you for consulting **VedaRAG** regarding *${prompt}*.\n\nAccording to the classical compendia (Charaka, Sushruta, and Vagbhata), true equilibrium arises from attuned circadian rhythm (**दिनचर्या**), seasonal regimen (**ऋतुचर्या**), wholesome diet (**आहार**), and ethical conduct (**सद्वृत्त**).\n\nYou may explore specific verses, single herbs (*द्रव्यगुण*), doshic etiologies (*निदान*), or formulation references.`,
    sourceTitle: 'Charaka Samhita, Sutrasthana Ch. 30, Verse 26',
    snippet: 'Swasthasya swasthya rakshanam, aturasya vikara prashamanam cha.',
  };
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User>(() => {
    const savedUser = localStorage.getItem('vedarag_user');
    if (savedUser) {
      try {
        return JSON.parse(savedUser);
      } catch (e) {
        console.error(e);
      }
    }
    return {
      id: '00000000-0000-0000-0000-000000000001',
      name: 'Yash',
      username: 'yash',
      email: 'yash@vedarag.local',
    };
  });

  const [chats, setChats] = useState<Chat[]>([]);
  const [activeChatId, setActiveChatIdState] = useState<string>(() => {
    return localStorage.getItem('vedarag_active_chat_id') || DRAFT_WELCOME_ID;
  });
  const [isGenerating, setIsGenerating] = useState<boolean>(false);

  // Synchronize user to localStorage
  useEffect(() => {
    localStorage.setItem('vedarag_user', JSON.stringify(user));
  }, [user]);

  // Load conversations on mount or user change
  useEffect(() => {
    let isMounted = true;
    const load = async () => {
      const loaded = await chatService.getConversations(user.id);
      if (isMounted) {
        setChats(loaded);
        // Verify activeChatId exists in loaded chats or keep welcome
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

  // Filter only actual conversations (chats with at least 1 message) for recent list
  const recentChats = useMemo(() => {
    return chats.filter(c => c.messages && c.messages.length > 0 && !c.is_archived);
  }, [chats]);

  // Resolve current active conversation object
  const activeChat = useMemo(() => {
    if (activeChatId === DRAFT_WELCOME_ID) {
      return blankWelcomeChat;
    }
    const found = chats.find(c => c.id === activeChatId);
    return found || blankWelcomeChat;
  }, [chats, activeChatId]);

  // Start a new chat puts user in clean draft state without creating empty entry in list
  const startNewChat = useCallback(() => {
    setActiveChatId(DRAFT_WELCOME_ID);
  }, [setActiveChatId]);

  // Send message with optimistic update, loading state, duplicate prevention
  const sendMessage = useCallback(
    async (content: string) => {
      if (!content.trim() || isGenerating) return;

      setIsGenerating(true);
      const text = content.trim();

      // Determine target chat ID
      let targetChatId = activeChatId;
      let isBrandNew = false;

      if (targetChatId === DRAFT_WELCOME_ID) {
        isBrandNew = true;
        targetChatId = crypto.randomUUID();
      }

      const userMsgId = crypto.randomUUID();
      const now = new Date().toISOString();
      const meaningfulTitle = chatService.generateMeaningfulTitle(text);

      // Optimistic update for UI
      setChats(prevChats => {
        if (isBrandNew) {
          const freshChat: Chat = {
            id: targetChatId,
            user_id: user.id,
            title: meaningfulTitle,
            messages: [
              {
                id: userMsgId,
                role: 'user',
                content: text,
                created_at: now,
              },
            ],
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
              messages: [
                ...chat.messages,
                {
                  id: userMsgId,
                  role: 'user',
                  content: text,
                  created_at: now,
                },
              ],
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

      // Persist user message to service
      await chatService.addMessage(
        targetChatId,
        {
          role: 'user',
          content: text,
          created_at: now,
        },
        user.id
      );

      // Simulate generation latency (or streaming response)
      setTimeout(async () => {
        const generated = generateAyurvedicResponse(text);
        const assistantMsgId = crypto.randomUUID();
        const finishTime = new Date().toISOString();

        const assistantMsg = {
          role: 'assistant' as const,
          content: generated.content,
          status: 'completed' as const,
          model_name: 'llama-3.3-70b-versatile',
          created_at: finishTime,
          citations: [
            {
              id: crypto.randomUUID(),
              position: 1,
              source_title: generated.sourceTitle,
              snippet: generated.snippet,
            },
          ],
        };

        // Persist assistant message
        await chatService.addMessage(targetChatId, assistantMsg, user.id);

        // Update state with assistant response
        setChats(prevChats => {
          return prevChats.map(chat => {
            if (chat.id === targetChatId) {
              return {
                ...chat,
                messages: [
                  ...chat.messages,
                  {
                    ...assistantMsg,
                    id: assistantMsgId,
                  },
                ],
                updated_at: finishTime,
                last_message_at: finishTime,
              };
            }
            return chat;
          });
        });

        setIsGenerating(false);
      }, 700);
    },
    [activeChatId, isGenerating, user.id, setActiveChatId]
  );

  const renameChat = useCallback(
    async (id: string, newTitle: string) => {
      const trimmed = newTitle.trim();
      if (!trimmed) return;

      setChats(prev =>
        prev.map(c => (c.id === id ? { ...c, title: trimmed, updated_at: new Date().toISOString() } : c))
      );

      await chatService.updateTitle(id, trimmed, user.id);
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

  const value = useMemo(
    () => ({
      user,
      setUser,
      chats,
      recentChats,
      activeChat,
      activeChatId,
      isGenerating,
      setActiveChatId,
      startNewChat,
      sendMessage,
      renameChat,
      deleteChat,
      archiveChat,
    }),
    [
      user,
      chats,
      recentChats,
      activeChat,
      activeChatId,
      isGenerating,
      setActiveChatId,
      startNewChat,
      sendMessage,
      renameChat,
      deleteChat,
      archiveChat,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within AppProvider');
  return context;
};