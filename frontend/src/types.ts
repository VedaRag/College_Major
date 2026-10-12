export interface User {
  id: string;
  name: string;
  username?: string;
  email: string;
  avatar_url?: string;
}

export interface MessageCitation {
  id: string;
  position: number;
  chunk_id?: string;
  source_title?: string;
  source_url?: string;
  file_name?: string;
  page_number?: number;
  chapter?: string;
  section?: string;
  snippet?: string;
  retrieval_score?: number;
}

export interface Message {
  id: string;
  conversation_id?: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  status?: 'pending' | 'completed' | 'failed';
  model_name?: string;
  created_at?: string;
  citations?: MessageCitation[];
}

export interface Chat {
  id: string;
  user_id?: string;
  title: string;
  messages: Message[];
  created_at?: string;
  updated_at?: string;
  last_message_at?: string;
  is_archived?: boolean;
  is_pinned?: boolean;
}

export interface ChatMetadata {
  id: string;
  title: string;
  updated_at?: string;
  last_message_at?: string;
  is_archived?: boolean;
  is_pinned?: boolean;
}