'use client';

import { useCallback } from 'react';
import { Alert, Button, Snackbar, Stack } from '@mui/material';
import { Refresh as RetryIcon, AddCircle as NewChatIcon } from '@mui/icons-material';
import { useCruseStore } from '@/store/cruseStore';

/**
 * Displays user-friendly error notifications with contextual actions.
 *
 * Errors with `retryable: true` show a "Retry" button.
 * Non-retryable errors (e.g. token limit) show a "New Chat" suggestion.
 */
export function ErrorNotification() {
  const connectionError = useCruseStore((s) => s.connectionError);
  const setConnectionError = useCruseStore((s) => s.setConnectionError);

  const handleDismiss = useCallback(() => {
    setConnectionError(null);
  }, [setConnectionError]);

  if (!connectionError) return null;

  // Determine severity and actions based on error content
  const isTokenLimit = connectionError.toLowerCase().includes('too long');
  const isTimeout = connectionError.toLowerCase().includes('too long to respond');
  const isRetryable = isTimeout || connectionError.toLowerCase().includes('try again');
  const severity = isTokenLimit ? 'warning' : isRetryable ? 'info' : 'error';

  return (
    <Snackbar
      open
      anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      onClose={handleDismiss}
      autoHideDuration={isRetryable ? 10000 : null}
    >
      <Alert
        severity={severity}
        variant="filled"
        onClose={handleDismiss}
        sx={{ width: '100%', maxWidth: 500 }}
        action={
          <Stack direction="row" spacing={1}>
            {isRetryable && (
              <Button
                color="inherit"
                size="small"
                startIcon={<RetryIcon />}
                onClick={handleDismiss}
              >
                Retry
              </Button>
            )}
            {isTokenLimit && (
              <Button
                color="inherit"
                size="small"
                startIcon={<NewChatIcon />}
                onClick={handleDismiss}
              >
                OK
              </Button>
            )}
          </Stack>
        }
      >
        {connectionError}
      </Alert>
    </Snackbar>
  );
}
