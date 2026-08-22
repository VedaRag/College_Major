export interface User {
  name: string;
  username?: string;
  email: string;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
}

export interface Chat {
  id: string;
  title: string;
  messages: Message[];
}

export interface UploadedFile {
  id: string;
  name: string;
  type: string;
}