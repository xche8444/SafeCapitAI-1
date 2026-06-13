import { useCallback, useEffect, useRef, useState } from 'react';
import { buildConversationPayload, chatTurn } from '../services/chatService';

const STORAGE_KEY = 'safecapitai:copilot-chat:v1';
const LEGACY_KEYS = ['safecapitai:landing-chat-smart:v2'];
// NOTE: 'safecapitai:smart-pending-prompt' is NOT legacy — the guided landing
// chat (logged-out page) uses it to hand a prompt off to CopilotChat.
const LEGACY_SESSION_KEYS = [];
const MAX_MESSAGES = 40;

function loadStored() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed?.version !== 1 || !Array.isArray(parsed.messages)) return null;
    return parsed;
  } catch {
    return null;
  }
}

function clearLegacyStorage() {
  try {
    LEGACY_KEYS.forEach((key) => window.localStorage.removeItem(key));
    LEGACY_SESSION_KEYS.forEach((key) => window.sessionStorage.removeItem(key));
  } catch {
    /* storage unavailable — non-fatal */
  }
}

/**
 * Chat session state machine + persistence.
 *
 * Message shapes:
 *   { id, role: 'user', content }
 *   { id, role: 'assistant', status: 'pending' | 'done' | 'failed', turn?: <backend response>, error? }
 */
export function useChatSession() {
  const [messages, setMessages] = useState(() => {
    clearLegacyStorage();
    return loadStored()?.messages || [];
  });
  const [activeAsset, setActiveAsset] = useState(() => loadStored()?.activeAsset || null);
  const [quota, setQuota] = useState(null);
  const [sending, setSending] = useState(false);
  const idRef = useRef(0);

  const nextId = useCallback(() => {
    idRef.current += 1;
    return `m${Date.now()}-${idRef.current}`;
  }, []);

  // Persist (cap size; strip pending placeholders).
  useEffect(() => {
    try {
      const persistable = messages
        .filter((m) => m.role === 'user' || m.status === 'done')
        .slice(-MAX_MESSAGES);
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ version: 1, savedAt: new Date().toISOString(), messages: persistable, activeAsset })
      );
    } catch {
      /* quota/private mode — non-fatal */
    }
  }, [messages, activeAsset]);

  const send = useCallback(
    async (text, { selectedChoice = null } = {}) => {
      const message = (text || '').trim();
      if (!message || sending) return;

      const userMsg = { id: nextId(), role: 'user', content: message };
      const pendingMsg = { id: nextId(), role: 'assistant', status: 'pending' };
      // History from the closure state — safe because the `sending` guard
      // prevents concurrent sends (updater side-effects are NOT reliable).
      const history = buildConversationPayload(messages);
      setMessages((prev) => [...prev, userMsg, pendingMsg]);
      setSending(true);

      try {
        const turn = await chatTurn({
          message,
          conversation: history,
          context: {
            active_asset: activeAsset,
            selected_choice: selectedChoice,
          },
        });
        if (turn?.asset) setActiveAsset(turn.asset);
        if (turn?.quota) setQuota(turn.quota);
        setMessages((prev) =>
          prev.map((m) => (m.id === pendingMsg.id ? { ...m, status: 'done', turn } : m))
        );
        return turn;
      } catch (error) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === pendingMsg.id
              ? { ...m, status: 'failed', error: error?.message || 'Request failed' }
              : m
          )
        );
        return null;
      } finally {
        setSending(false);
      }
    },
    [sending, activeAsset, nextId, messages]
  );

  const chooseAsset = useCallback(
    (choice, originalPrompt) => send(originalPrompt || choice.symbol, { selectedChoice: choice }),
    [send]
  );

  // Anonymous users: show the login wall instantly, client-side, with no API
  // round-trip (the backend would only return limit_reached anyway).
  const pushLoginWall = useCallback(
    (text) => {
      const userMsg = { id: nextId(), role: 'user', content: (text || '').trim() };
      const wallMsg = {
        id: nextId(),
        role: 'assistant',
        status: 'done',
        turn: {
          kind: 'limit_reached',
          conclusion: {
            mode: 'template',
            headline: 'Sign in to use the Market Copilot',
            body_markdown:
              'Create a free account or sign in to ask the copilot — unlimited questions, evidence cards, live charts, and saved sessions.',
          },
          quota: { authenticated: false },
        },
      };
      setMessages((prev) => [...prev, userMsg, wallMsg]);
    },
    [nextId]
  );

  const patchLatestPriceCard = useCallback((turnId, priceData) => {
    setMessages((prev) =>
      prev.map((m) => {
        if (m.role !== 'assistant' || m.turn?.turn_id !== turnId) return m;
        const evidence = (m.turn.evidence || []).map((block) =>
          block.id === 'price' && priceData
            ? { ...block, status: 'ok', data: priceData, as_of: new Date().toISOString() }
            : block
        );
        return { ...m, turn: { ...m.turn, evidence } };
      })
    );
  }, []);

  const clear = useCallback(() => {
    // The persist effect writes the now-empty session back to storage, so a
    // reload after clearing shows a fresh thread (no manual removeItem needed).
    setMessages([]);
    setActiveAsset(null);
  }, []);

  const limitReached = messages.some(
    (m) => m.role === 'assistant' && m.turn?.kind === 'limit_reached'
  );

  return {
    messages,
    activeAsset,
    quota,
    sending,
    limitReached,
    send,
    chooseAsset,
    pushLoginWall,
    patchLatestPriceCard,
    clear,
  };
}

export default useChatSession;
