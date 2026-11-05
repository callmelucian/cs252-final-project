import type { VideoItem, ChatMessage } from './types';

export const INITIAL_VIDEOS: VideoItem[] = [
  { id: '1', title: 'Lecture 1 - Logic', duration: '12:48', selected: true },
  { id: '2', title: 'Lecture 2 - Reasoning', duration: '18:32' },
  { id: '3', title: 'Lecture 3 - Patterns', duration: '09:15' },
  { id: '4', title: 'Lecture 4 - Systems', duration: '24:06' },
];

export const INITIAL_MESSAGES: ChatMessage[] = [
  {
    id: 'msg-1',
    sender: 'user',
    text: 'When did the professor mention about the number theory?',
  },
  {
    id: 'msg-2',
    sender: 'assistant',
    text: `In the video Discrete_Math_Lec03.mp4, the professor discusses Number Theory at 2 key moments:
⏱ [14:20 - 18:45] — Introduction to Prime Numbers, Divisibility Rules, and the Euclidean Algorithm. (Confidence: 94%)
⏱ [32:15 - 35:40] — Modular Arithmetic and applications of Fermat's Little Theorem. (Confidence: 86%)

Click on any timestamp above to jump directly to that section in the video player.`,
  },
  {
    id: 'msg-3',
    sender: 'user',
    text: 'The video didn’t exist',
  },
  {
    id: 'msg-4',
    sender: 'assistant',
    text: `Oh.
AI can make mistakes you know.`,
  },
];
