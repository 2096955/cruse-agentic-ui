'use client';

import { useEffect } from 'react';
import { Box } from '@mui/material';
import { useCruseStore } from '@/store/cruseStore';
import { CruseLayout } from '@/components/CruseLayout';
import { ErrorBoundary } from '@/components/common/ErrorBoundary';
import { ConnectionStatus } from '@/components/common/ConnectionStatus';
import { ErrorNotification } from '@/components/common/ErrorNotification';
import { RateLimitNotification } from '@/components/common/RateLimitNotification';
import { useSessionPersistence } from '@/hooks/useSessionPersistence';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

export default function Home() {
  const setAvailableSystems = useCruseStore((s) => s.setAvailableSystems);
  const setIsSystemsLoading = useCruseStore((s) => s.setIsSystemsLoading);
  const setRateLimitRemaining = useCruseStore((s) => s.setRateLimitRemaining);
  const setRateLimitTotal = useCruseStore((s) => s.setRateLimitTotal);
  const setRateLimitResetAt = useCruseStore((s) => s.setRateLimitResetAt);
  useSessionPersistence();

  useEffect(() => {
    const fetchSystems = async () => {
      setIsSystemsLoading(true);
      try {
        const res = await fetch(`${API_BASE}/api/systems`);
        const data = await res.json();
        setAvailableSystems(data.systems || []);
      } catch (err) {
        console.error('Failed to fetch systems:', err);
      } finally {
        setIsSystemsLoading(false);
      }
    };
    fetchSystems();
  }, [setAvailableSystems, setIsSystemsLoading]);

  useEffect(() => {
    fetch(`${API_BASE}/api/rate-limit`)
      .then((r) => r.json())
      .then((data) => {
        setRateLimitRemaining(data.remaining);
        setRateLimitTotal(data.limit);
        setRateLimitResetAt(data.reset_at);
      })
      .catch(() => {});
  }, [setRateLimitRemaining, setRateLimitTotal, setRateLimitResetAt]);

  return (
    <ErrorBoundary>
      <Box
        sx={{
          height: '100vh',
          width: '100vw',
          overflow: 'hidden',
          position: 'relative',
        }}
      >
        <CruseLayout />
        <ConnectionStatus />
        <ErrorNotification />
        <RateLimitNotification />
      </Box>
    </ErrorBoundary>
  );
}
