'use client';

import { useEffect, useRef, useState } from 'react';
import { Alert, Snackbar } from '@mui/material';
import { useCruseStore } from '@/store/cruseStore';

/**
 * Shows a notification when the user's remaining message count
 * crosses a warning threshold (5 remaining) or hits zero.
 * Displays the reset time in the user's local timezone.
 */
export function RateLimitNotification() {
  const remaining = useCruseStore((s) => s.rateLimitRemaining);
  const resetAt = useCruseStore((s) => s.rateLimitResetAt);
  const [showWarning, setShowWarning] = useState(false);
  const [showExhausted, setShowExhausted] = useState(false);
  const prevRemaining = useRef<number | null>(null);

  useEffect(() => {
    if (remaining === null) return;
    const prev = prevRemaining.current;
    prevRemaining.current = remaining;

    if (prev === null) return;

    // Show warning when crossing the 5-remaining threshold
    if (remaining <= 5 && remaining > 0 && (prev > 5 || prev > remaining)) {
      setShowWarning(true);
    }

    // Show exhausted when hitting zero
    if (remaining === 0 && prev > 0) {
      setShowExhausted(true);
    }
  }, [remaining]);

  const resetTimeStr = resetAt
    ? new Date(resetAt).toLocaleTimeString(undefined, {
        hour: '2-digit',
        minute: '2-digit',
        timeZoneName: 'short',
      })
    : '';

  return (
    <>
      <Snackbar
        open={showWarning}
        autoHideDuration={6000}
        onClose={() => setShowWarning(false)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert severity="warning" variant="filled" onClose={() => setShowWarning(false)}>
          You have {remaining} message{remaining !== 1 ? 's' : ''} remaining today.
          {resetTimeStr && ` Resets at ${resetTimeStr}.`}
        </Alert>
      </Snackbar>

      <Snackbar
        open={showExhausted}
        onClose={() => setShowExhausted(false)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert severity="error" variant="filled" onClose={() => setShowExhausted(false)}>
          You&apos;ve reached your daily message limit.
          {resetTimeStr && ` Resets at ${resetTimeStr}.`}
        </Alert>
      </Snackbar>
    </>
  );
}
