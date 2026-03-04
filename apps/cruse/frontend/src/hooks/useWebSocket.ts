import { useCallback, useEffect, useRef } from 'react';
import { useCruseStore } from '@/store/cruseStore';
import type { WidgetCardDefinition } from '@/types/widget';

const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:5001';
const BASE_DELAY_MS = 1000;
const MAX_DELAY_MS = 30000;
const MAX_RECONNECT_ATTEMPTS = 10;
const JITTER_FACTOR = 0.3;

function getReconnectDelay(attempt: number): number {
  const exponential = Math.min(BASE_DELAY_MS * Math.pow(2, attempt), MAX_DELAY_MS);
  const jitter = exponential * JITTER_FACTOR * Math.random();
  return exponential + jitter;
}

interface ServerEvent {
  type: string;
  data: unknown;
}

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectAttempts = useRef(0);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout>>();

  const sessionId = useCruseStore((s) => s.sessionId);
  const setIsConnected = useCruseStore((s) => s.setIsConnected);
  const setConnectionError = useCruseStore((s) => s.setConnectionError);
  const addMessage = useCruseStore((s) => s.addMessage);
  const setIsStreaming = useCruseStore((s) => s.setIsStreaming);
  const setStreamingContent = useCruseStore((s) => s.setStreamingContent);
  const appendStreamingContent = useCruseStore((s) => s.appendStreamingContent);
  const setWidgetSchema = useCruseStore((s) => s.setWidgetSchema);
  const setTheme = useCruseStore((s) => s.setTheme);
  const setAgentActivity = useCruseStore((s) => s.setAgentActivity);
  const addTraceEntry = useCruseStore((s) => s.addTraceEntry);
  const addLogEntry = useCruseStore((s) => s.addLogEntry);
  const setIsReconnecting = useCruseStore((s) => s.setIsReconnecting);
  const setReconnectAttempt = useCruseStore((s) => s.setReconnectAttempt);
  const setRateLimitRemaining = useCruseStore((s) => s.setRateLimitRemaining);
  const setRateLimitTotal = useCruseStore((s) => s.setRateLimitTotal);
  const setRateLimitResetAt = useCruseStore((s) => s.setRateLimitResetAt);

  const handleEvent = useCallback(
    (event: ServerEvent) => {
      switch (event.type) {
        case 'chat_token':
          appendStreamingContent(event.data as string);
          break;

        case 'chat_complete':
          addMessage({
            id: crypto.randomUUID(),
            role: 'assistant',
            content: event.data as string,
            timestamp: Date.now(),
          });
          break;

        case 'widget_schema': {
          const raw = event.data as Record<string, unknown> | null;
          // Check for display:false (agent says no widget needed)
          if (!raw || raw.display === false) {
            setWidgetSchema(null);
          } else {
            setWidgetSchema(raw as unknown as WidgetCardDefinition);
          }
          break;
        }

        case 'theme':
          setTheme(event.data as any);
          break;

        case 'agent_activity':
          setAgentActivity(event.data as any);
          break;

        case 'agent_trace':
          addTraceEntry({ ...(event.data as any), id: crypto.randomUUID() });
          break;

        case 'server_log':
          addLogEntry({ ...(event.data as any), id: crypto.randomUUID() });
          break;

        case 'done':
          setIsStreaming(false);
          setStreamingContent('');
          setAgentActivity({ status: 'idle', agents: [] });
          break;

        case 'rate_limit_info': {
          const info = event.data as { remaining: number; limit: number; reset_at: string };
          setRateLimitRemaining(info.remaining);
          setRateLimitTotal(info.limit);
          setRateLimitResetAt(info.reset_at);
          break;
        }

        case 'error': {
          setIsStreaming(false);
          setStreamingContent('');
          const errData = event.data as { message?: string; category?: string; retryable?: boolean } | null;
          setConnectionError(errData?.message || 'Unknown error');
          break;
        }
      }
    },
    [
      addMessage,
      addLogEntry,
      addTraceEntry,
      appendStreamingContent,
      setAgentActivity,
      setConnectionError,
      setIsStreaming,
      setRateLimitRemaining,
      setRateLimitTotal,
      setRateLimitResetAt,
      setStreamingContent,
      setTheme,
      setWidgetSchema,
    ]
  );

  const connect = useCallback(() => {
    if (!sessionId) return;

    // Clean up existing connection
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    const ws = new WebSocket(`${WS_BASE_URL}/ws/chat/${sessionId}`);

    ws.onopen = () => {
      setIsConnected(true);
      setConnectionError(null);
      setIsReconnecting(false);
      setReconnectAttempt(0);
      reconnectAttempts.current = 0;

      // Send auth first-message with Clerk session token
      // The backend expects: {"type": "auth", "token": "<jwt>"}
      // If Clerk is not configured, skip silently (dev mode allows anonymous)
      try {
        const win = window as any;
        if (win.Clerk?.session) {
          win.Clerk.session.getToken().then((token: string | null) => {
            if (token && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: 'auth', token }));
            }
          }).catch(() => {
            // Clerk not ready or no session — anonymous access
          });
        }
      } catch {
        // Clerk not available
      }
    };

    ws.onmessage = (event) => {
      try {
        const parsed: ServerEvent = JSON.parse(event.data);
        handleEvent(parsed);
      } catch {
        console.error('Failed to parse WebSocket message:', event.data);
      }
    };

    ws.onclose = (event) => {
      setIsConnected(false);
      wsRef.current = null;

      // Don't reconnect if closed intentionally (4xxx codes or clean close)
      if (event.code >= 4000 || event.code === 1000) {
        setIsReconnecting(false);
        return;
      }

      // Auto-reconnect with exponential backoff
      if (reconnectAttempts.current < MAX_RECONNECT_ATTEMPTS) {
        setIsReconnecting(true);
        const delay = getReconnectDelay(reconnectAttempts.current);
        reconnectAttempts.current++;
        setReconnectAttempt(reconnectAttempts.current);
        reconnectTimer.current = setTimeout(connect, delay);
      } else {
        setIsReconnecting(false);
        setConnectionError('Connection lost. Please refresh the page.');
      }
    };

    ws.onerror = () => {
      setConnectionError('WebSocket connection error');
    };

    wsRef.current = ws;
  }, [sessionId, handleEvent, setIsConnected, setConnectionError, setIsReconnecting, setReconnectAttempt]);

  // Connect when sessionId changes
  useEffect(() => {
    connect();

    return () => {
      clearTimeout(reconnectTimer.current);
      if (wsRef.current) {
        wsRef.current.close(1000);
        wsRef.current = null;
      }
    };
  }, [connect]);

  const sendMessage = useCallback(
    (text: string, formData?: Record<string, unknown>) => {
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
        setConnectionError('Not connected. Please wait or refresh.');
        return;
      }

      // Add user message to store
      addMessage({
        id: crypto.randomUUID(),
        role: 'user',
        content: text,
        timestamp: Date.now(),
      });

      setIsStreaming(true);
      setConnectionError(null);

      wsRef.current.send(
        JSON.stringify({
          text,
          form_data: formData || null,
        })
      );
    },
    [addMessage, setIsStreaming, setConnectionError]
  );

  return { sendMessage, isConnected: !!wsRef.current };
}
