'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  Box,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemText,
  Toolbar,
  Tooltip,
  Typography,
} from '@mui/material';
import { Close as CloseIcon, History as HistoryIcon } from '@mui/icons-material';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

interface HistorySession {
  session_id: string;
  agent_network: string;
}

export function ConversationHistory() {
  const [open, setOpen] = useState(false);
  const [sessions, setSessions] = useState<HistorySession[]>([]);

  const fetchHistory = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/history`);
      const data = await res.json();
      setSessions(data.sessions || []);
    } catch {
      // Silently fail
    }
  }, []);

  useEffect(() => {
    if (open) fetchHistory();
  }, [open, fetchHistory]);

  return (
    <>
      <Tooltip title="Chat History">
        <IconButton size="small" onClick={() => setOpen(true)}>
          <HistoryIcon />
        </IconButton>
      </Tooltip>

      <Drawer anchor="left" open={open} onClose={() => setOpen(false)} PaperProps={{ sx: { width: 320 } }}>
        <Toolbar sx={{ justifyContent: 'space-between' }}>
          <Typography variant="h6" fontWeight={700}>History</Typography>
          <IconButton onClick={() => setOpen(false)}><CloseIcon /></IconButton>
        </Toolbar>
        <List>
          {sessions.length === 0 ? (
            <Box sx={{ p: 2, textAlign: 'center' }}>
              <Typography variant="body2" color="text.secondary">No conversation history yet.</Typography>
            </Box>
          ) : (
            sessions.map((s) => (
              <ListItemButton key={s.session_id}>
                <ListItemText
                  primary={s.agent_network}
                  secondary={`Session: ${s.session_id.slice(0, 8)}...`}
                />
              </ListItemButton>
            ))
          )}
        </List>
      </Drawer>
    </>
  );
}
