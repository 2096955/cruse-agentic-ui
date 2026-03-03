'use client';

import { Chip, Tooltip } from '@mui/material';
import { useCruseStore } from '@/store/cruseStore';

/**
 * Displays the user's remaining message count as a colored chip.
 * Color transitions: green (>50%) → warning (>20%) → error (≤20%).
 * Shows rate limit reset time in tooltip.
 */
export function RateLimitBadge() {
  const remaining = useCruseStore((s) => s.rateLimitRemaining);
  const total = useCruseStore((s) => s.rateLimitTotal);
  const resetAt = useCruseStore((s) => s.rateLimitResetAt);

  if (remaining === null || total === null) return null;

  const pct = total > 0 ? remaining / total : 0;
  const color = pct > 0.5 ? 'success' : pct > 0.2 ? 'warning' : 'error';

  const resetTimeStr = resetAt
    ? new Date(resetAt).toLocaleTimeString(undefined, {
        hour: '2-digit',
        minute: '2-digit',
        timeZoneName: 'short',
      })
    : 'Unknown';

  return (
    <Tooltip title={`Resets at ${resetTimeStr}`} arrow>
      <Chip
        size="small"
        label={`${remaining}/${total}`}
        color={color}
        variant="outlined"
      />
    </Tooltip>
  );
}
