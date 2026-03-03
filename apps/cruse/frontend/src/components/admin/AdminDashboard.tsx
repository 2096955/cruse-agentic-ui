'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Drawer,
  Grid,
  IconButton,
  List,
  ListItem,
  ListItemText,
  Toolbar,
  Tooltip,
  Typography,
} from '@mui/material';
import {
  AdminPanelSettings,
  Close as CloseIcon,
  Group as UsersIcon,
  Message as MessagesIcon,
  NetworkCheck as NetworkIcon,
  Timer as SessionIcon,
} from '@mui/icons-material';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

interface StatsData {
  activeSessions: number;
  totalSystems: number;
  sessions: Array<{ session_id: string; agent_network: string }>;
}

function StatCard({ title, value, icon }: { title: string; value: string | number; icon: React.ReactNode }) {
  return (
    <Card variant="outlined" sx={{ height: '100%' }}>
      <CardContent>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
          {icon}
          <Typography variant="caption" color="text.secondary">{title}</Typography>
        </Box>
        <Typography variant="h4" fontWeight={700}>{value}</Typography>
      </CardContent>
    </Card>
  );
}

export function AdminDashboard() {
  const [open, setOpen] = useState(false);
  const [stats, setStats] = useState<StatsData | null>(null);

  const fetchStats = useCallback(async () => {
    try {
      const [sessionsRes, systemsRes] = await Promise.all([
        fetch(`${API_BASE}/api/sessions`),
        fetch(`${API_BASE}/api/systems`),
      ]);
      const sessionsData = await sessionsRes.json();
      const systemsData = await systemsRes.json();
      setStats({
        activeSessions: sessionsData.sessions?.length || 0,
        totalSystems: systemsData.systems?.length || 0,
        sessions: sessionsData.sessions || [],
      });
    } catch (err) {
      console.error('Failed to fetch admin stats:', err);
    }
  }, []);

  useEffect(() => {
    if (open) fetchStats();
  }, [open, fetchStats]);

  return (
    <>
      <Tooltip title="Admin Dashboard">
        <IconButton size="small" onClick={() => setOpen(true)}>
          <AdminPanelSettings />
        </IconButton>
      </Tooltip>

      <Drawer anchor="right" open={open} onClose={() => setOpen(false)} PaperProps={{ sx: { width: 400 } }}>
        <Toolbar sx={{ justifyContent: 'space-between' }}>
          <Typography variant="h6" fontWeight={700}>Admin Dashboard</Typography>
          <IconButton onClick={() => setOpen(false)}><CloseIcon /></IconButton>
        </Toolbar>

        <Box sx={{ p: 2 }}>
          <Grid container spacing={2} sx={{ mb: 3 }}>
            <Grid item xs={6}>
              <StatCard
                title="Active Sessions"
                value={stats?.activeSessions ?? '—'}
                icon={<SessionIcon color="primary" />}
              />
            </Grid>
            <Grid item xs={6}>
              <StatCard
                title="Agent Networks"
                value={stats?.totalSystems ?? '—'}
                icon={<NetworkIcon color="secondary" />}
              />
            </Grid>
          </Grid>

          <Typography variant="subtitle2" sx={{ mb: 1 }}>Active Sessions</Typography>
          <List dense>
            {stats?.sessions.map((s) => (
              <ListItem key={s.session_id}>
                <ListItemText
                  primary={s.agent_network}
                  secondary={`Session: ${s.session_id.slice(0, 8)}...`}
                />
              </ListItem>
            )) || (
              <ListItem>
                <ListItemText primary="No active sessions" secondary="Sessions will appear here when users connect" />
              </ListItem>
            )}
          </List>
        </Box>
      </Drawer>
    </>
  );
}
