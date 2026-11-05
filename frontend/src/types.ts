export interface VideoItem {
  id: string;
  title: string;
  duration: string;
  file?: File;
  selected?: boolean;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
}
