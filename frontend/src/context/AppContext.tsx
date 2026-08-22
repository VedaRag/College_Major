import React, { createContext, useContext, useMemo, useState, ReactNode } from 'react';
import { User, Chat, UploadedFile } from '../types';

interface AppContextType {
  user: User;
  setUser: React.Dispatch<React.SetStateAction<User>>;
  chats: Chat[];
  archivedChats: Chat[];
  activeChat: Chat;
  activeChatId: string;
  setActiveChatId: (id: string) => void;
  createChat: () => string;
  updateChat: (id: string, updater: (chat: Chat) => Chat) => void;
  archiveChat: (id: string) => void;
  deleteChat: (id: string) => void;
  uploadedFiles: UploadedFile[];
  setUploadedFiles: React.Dispatch<React.SetStateAction<UploadedFile[]>>;
}

const AppContext = createContext<AppContextType | null>(null);

const welcomeChat: Chat = {
  id: 'welcome',
  title: 'New conversation',
  messages: [],
};

const starterChats: Chat[] = [
  {
    id: 'subhashitas',
    title: 'Understanding the Subhashitas',
    messages: [
      { id: 's1', role: 'user', content: 'Translate the Shlokas' },
      { id: 's2', role: 'assistant', content: 'Select any Sanskrit shloka and I will provide an accurate translation along with its meaning and context.' },
    ],
  },
];

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User>({
    name: 'Random',
    username: 'random',
    email: 'random@example.com',
  });

  const [chats, setChats] = useState<Chat[]>(starterChats);
  const [archivedChats, setArchivedChats] = useState<Chat[]>([]);
  const [activeChatId, setActiveChatId] = useState<string>('welcome');
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);

  const activeChat = activeChatId === 'welcome' 
    ? welcomeChat 
    : chats.find(chat => chat.id === activeChatId) || welcomeChat;

  const createChat = () => {
    const chat: Chat = { id: crypto.randomUUID(), title: 'New conversation', messages: [] };
    setChats(old => [chat, ...old]);
    setActiveChatId(chat.id);
    return chat.id;
  };

  const updateChat = (id: string, updater: (chat: Chat) => Chat) => {
    setChats(old => old.map(chat => (chat.id === id ? updater(chat) : chat)));
  };

  const archiveChat = (id: string) => {
    const chat = chats.find(item => item.id === id);
    if (!chat) return;
    setChats(old => old.filter(item => item.id !== id));
    setArchivedChats(old => [chat, ...old]);
    if (activeChatId === id) setActiveChatId('welcome');
  };

  const deleteChat = (id: string) => {
    setChats(old => old.filter(item => item.id !== id));
    setArchivedChats(old => old.filter(item => item.id !== id));
    if (activeChatId === id) setActiveChatId('welcome');
  };

  const value = useMemo(
    () => ({
      user, setUser,
      chats, archivedChats,
      activeChat, activeChatId, setActiveChatId,
      createChat, updateChat, archiveChat, deleteChat,
      uploadedFiles, setUploadedFiles,
    }),
    [user, chats, archivedChats, activeChat, activeChatId, uploadedFiles]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within AppProvider');
  return context;
};