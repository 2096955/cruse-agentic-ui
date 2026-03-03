'use client';

import { useEffect, useState } from 'react';
import { Snackbar, Alert, Box, Typography, LinearProgress } from '@mui/material';
import { useCruseStore } from '@/store/cruseStore';

export function ConnectionStatus() {
  const isConnected = useCruseStore((s) => s.isConnected);
  const connectionError = useCruseStore((s) => s.connectionError);
  const sessionId = useCruseStore((s) => s.sessionId);
  const isReconnecting = useCruseStore((s) => s.isReconnecting);
  const reconnectAttempt = useCruseStore((s) => s.reconnectAttempt);

  const [dismissedDisconnect, setDismissedDisconnect] = useState(false);

  // Reset dismissed state when connection is restored
  useEffect(() => {
    if (isConnected) setDismissedDisconnect(false);
  }, [isConnected]);

  // Only show disconnection warning when we have a session but lost connection
  const showDisconnected = sessionId && !isConnected && !connectionError && !dismissedDisconnect;

  return (
    <>
      {/* Reconnection banner */}
      {isReconnecting && (
        <Box
          sx={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            zIndex: 9999,
            bgcolor: 'warning.main',
            color: 'warning.contrastText',
            textAlign: 'center',
            py: 1,
          }}
        >
          <Typography variant="body2" fontWeight="bold">
            Reconnecting... (attempt {reconnectAttempt}/10)
          </Typography>
          <LinearProgress variant="indeterminate" color="inherit" sx={{ mt: 0.5 }} />
        </Box>
      )}

      {/* Disconnected warning */}
      <Snackbar
        open={!!showDisconnected}
        onClose={() => setDismissedDisconnect(true)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert severity="warning" variant="filled" onClose={() => setDismissedDisconnect(true)} sx={{ width: '100%' }}>
          Connection lost. Attempting to reconnect...
        </Alert>
      </Snackbar>
    </>
  );
}
