import { apiService } from './api';

/**
 * Market Copilot chat turn API.
 * POST /api/chat/turn — see backend/application/services/chat_turn/service.py
 * for the full response contract (kind: answer | disambiguation | clarify | limit_reached).
 */
export async function chatTurn({ message, conversation = [], context = {} }) {
  return apiService.makeRequest(
    '/chat/turn',
    {
      method: 'POST',
      body: JSON.stringify({ message, conversation, context }),
    },
    '/api'
  );
}

/** Compact a UI message list into the rolling window the backend expects. */
export function buildConversationPayload(messages) {
  return messages.slice(-8).map((msg) => {
    if (msg.role === 'user') {
      return { role: 'user', content: msg.content };
    }
    return {
      role: 'assistant',
      summary: msg.turn?.conclusion?.headline || msg.content || '',
      asset: msg.turn?.asset || null,
    };
  });
}

export default { chatTurn, buildConversationPayload };
