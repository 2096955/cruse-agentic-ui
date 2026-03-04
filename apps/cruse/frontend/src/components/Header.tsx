'use client';

import { useCallback, useState } from 'react';
import {
  AppBar,
  Badge,
  CircularProgress,
  Toolbar,
  Tooltip,
  Typography,
  Select,
  MenuItem,
  ListSubheader,
  IconButton,
  Button,
  Box,
  Chip,
  useTheme,
  useMediaQuery,
} from '@mui/material';
import {
  AccountTree,
  BugReport,
  DarkMode,
  LightMode,
  Add as AddIcon,
  Hub as HubIcon,
  Settings as SettingsIcon,
  History as HistoryIcon,
} from '@mui/icons-material';
import type { SelectChangeEvent } from '@mui/material';
import { useCruseStore } from '@/store/cruseStore';

// Clerk is optional — UserButton only renders when Clerk is configured
let UserButton: React.ComponentType<any> | null = null;
try {
  if (process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) {
    UserButton = require('@clerk/nextjs').UserButton;
  }
} catch {
  // @clerk/nextjs not installed
}
import { RateLimitBadge } from '@/components/common/RateLimitBadge';
import { SettingsDialog } from '@/components/settings/SettingsDialog';
import { AdminDashboard } from '@/components/admin/AdminDashboard';
import { ConversationHistory } from '@/components/history/ConversationHistory';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

export function Header() {
  const availableSystems = useCruseStore((s) => s.availableSystems);
  const agentNetwork = useCruseStore((s) => s.agentNetwork);
  const sessionId = useCruseStore((s) => s.sessionId);
  const isConnected = useCruseStore((s) => s.isConnected);
  const isStreaming = useCruseStore((s) => s.isStreaming);
  const darkMode = useCruseStore((s) => s.darkMode);

  const setAgentNetwork = useCruseStore((s) => s.setAgentNetwork);
  const setSessionId = useCruseStore((s) => s.setSessionId);
  const clearMessages = useCruseStore((s) => s.clearMessages);
  const setWidgetSchema = useCruseStore((s) => s.setWidgetSchema);
  const setTheme = useCruseStore((s) => s.setTheme);
  const setSampleQueries = useCruseStore((s) => s.setSampleQueries);
  const toggleDarkMode = useCruseStore((s) => s.toggleDarkMode);
  const debugDrawerOpen = useCruseStore((s) => s.debugDrawerOpen);
  const debugUnreadCount = useCruseStore((s) => s.debugUnreadCount);
  const toggleDebugDrawer = useCruseStore((s) => s.toggleDebugDrawer);
  const isSessionCreating = useCruseStore((s) => s.isSessionCreating);
  const setIsSessionCreating = useCruseStore((s) => s.setIsSessionCreating);
  const networkDrawerOpen = useCruseStore((s) => s.networkDrawerOpen);
  const toggleNetworkDrawer = useCruseStore((s) => s.toggleNetworkDrawer);

  const [settingsOpen, setSettingsOpen] = useState(false);

  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down('sm'));

  const createSession = useCallback(
    async (network: string) => {
      setIsSessionCreating(true);
      try {
        // Destroy old session if exists
        if (sessionId) {
          try {
            await fetch(`${API_BASE}/api/session/${sessionId}`, { method: 'DELETE' });
          } catch {
            // Ignore cleanup errors
          }
        }

        const res = await fetch(`${API_BASE}/api/session`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ agent_network: network }),
        });
        const data = await res.json();
        setSessionId(data.session_id);
        setAgentNetwork(network);
        clearMessages();
        setWidgetSchema(null);
        if (data.theme) {
          setTheme(data.theme);
        }
        setSampleQueries(data.sample_queries || []);
      } catch (err) {
        console.error('Failed to create session:', err);
      } finally {
        setIsSessionCreating(false);
      }
    },
    [sessionId, setSessionId, setAgentNetwork, clearMessages, setWidgetSchema, setTheme, setSampleQueries, setIsSessionCreating]
  );

  const handleSystemChange = (event: SelectChangeEvent<string>) => {
    const network = event.target.value;
    if (network) {
      createSession(network);
    }
  };

  const handleNewChat = () => {
    if (agentNetwork) {
      createSession(agentNetwork);
    }
  };

  const formatSystemName = (name: string) => {
    // "basic/hello_world" -> "Hello World"
    // "industry/airline_policy" -> "Airline Policy"
    const clean = name.replace(/\.hocon$/, '');
    const base = clean.split('/').pop() || clean;
    return base.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  };

  const getSystemCategory = (name: string): string => {
    const clean = name.replace(/\.hocon$/, '');
    const parts = clean.split('/');
    if (parts.length > 1) return parts[0];
    return '';
  };

  // Group systems by category for the dropdown
  const groupedSystems = availableSystems.reduce<Record<string, string[]>>((acc, sys) => {
    const cat = getSystemCategory(sys) || 'other';
    if (!acc[cat]) acc[cat] = [];
    acc[cat].push(sys);
    return acc;
  }, {});

  return (
    <>
    <AppBar
      position="static"
      elevation={0}
      sx={{
        background: 'transparent',
        backdropFilter: 'blur(12px)',
        borderBottom: '1px solid',
        borderColor: darkMode ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.06)',
        zIndex: 2,
      }}
    >
      <Toolbar disableGutters sx={{ px: { xs: 1, sm: 2 }, gap: { xs: 0.5, md: 2 } }}>
        {/* Logo */}
        <HubIcon sx={{ color: 'primary.main', fontSize: 28 }} />
        <Typography
          variant="h6"
          sx={{
            fontWeight: 700,
            background: 'linear-gradient(135deg, #3b82f6, #8b5cf6)',
            WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
            mr: 2,
            display: { xs: 'none', sm: 'block' },
          }}
        >
          CRUSE
        </Typography>

        {/* Agent network selector */}
        <Select
          data-tour="network-selector"
          value={agentNetwork || ''}
          onChange={handleSystemChange}
          displayEmpty
          size="small"
          disabled={isStreaming || isSessionCreating}
          sx={{
            minWidth: { xs: 0, sm: 160, md: 240 },
            flex: { xs: 1, md: 'none' },
            '& .MuiSelect-select': {
              py: 0.75,
            },
          }}
        >
          <MenuItem value="" disabled>
            Select Agent Network
          </MenuItem>
          {Object.entries(groupedSystems).map(([category, systems]) => [
            <ListSubheader key={`header-${category}`} sx={{ textTransform: 'capitalize', fontWeight: 700 }}>
              {category}
            </ListSubheader>,
            ...systems.map((sys) => (
              <MenuItem key={sys} value={sys} sx={{ pl: 4 }}>
                {formatSystemName(sys)}
              </MenuItem>
            )),
          ])}
        </Select>
        {isSessionCreating && <CircularProgress size={20} sx={{ ml: 1 }} />}

        {/* Connection status: dot on xs, Chip on sm+ */}
        {isMobile ? (
          <Box
            sx={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              bgcolor: isConnected ? 'success.main' : 'grey.500',
              ml: 1,
              flexShrink: 0,
            }}
          />
        ) : (
          <Chip
            size="small"
            label={isConnected ? 'Connected' : 'Disconnected'}
            color={isConnected ? 'success' : 'default'}
            variant="outlined"
            sx={{ ml: 1 }}
          />
        )}

        <Box sx={{ flex: 1 }} />

        {/* New Chat: icon-only on mobile, full button on desktop */}
        {isMobile ? (
          <Tooltip title="New Chat">
            <span>
              <IconButton
                onClick={handleNewChat}
                disabled={!agentNetwork || isStreaming || isSessionCreating}
                size="small"
                color="primary"
              >
                <AddIcon />
              </IconButton>
            </span>
          </Tooltip>
        ) : (
          <Button
            variant="outlined"
            startIcon={<AddIcon />}
            onClick={handleNewChat}
            disabled={!agentNetwork || isStreaming || isSessionCreating}
            size="small"
          >
            New Chat
          </Button>
        )}

        {/* Network visualization toggle */}
        <Tooltip title={networkDrawerOpen ? 'Close network view' : 'View agent network'}>
          <span>
            <IconButton onClick={toggleNetworkDrawer} size="small" disabled={!agentNetwork}>
              <AccountTree sx={{ color: networkDrawerOpen ? '#3b82f6' : undefined }} />
            </IconButton>
          </span>
        </Tooltip>

        {/* Debug monitor toggle */}
        <Tooltip title={debugDrawerOpen ? 'Close debug monitor' : 'Open debug monitor'}>
          <IconButton data-tour="debug-toggle" onClick={toggleDebugDrawer} size="small">
            <Badge badgeContent={debugUnreadCount} color="error" max={99}>
              <BugReport sx={{ color: debugDrawerOpen ? '#3b82f6' : undefined }} />
            </Badge>
          </IconButton>
        </Tooltip>

        {/* Dark/Light toggle */}
        <IconButton data-tour="theme-toggle" onClick={toggleDarkMode} size="small">
          {darkMode ? (
            <LightMode sx={{ color: '#fbbf24' }} />
          ) : (
            <DarkMode sx={{ color: '#64748b' }} />
          )}
        </IconButton>

        {/* Rate limit badge */}
        <RateLimitBadge />

        {/* Settings */}
        <Tooltip title="Settings">
          <IconButton size="small" onClick={() => setSettingsOpen(true)}>
            <SettingsIcon />
          </IconButton>
        </Tooltip>

        {/* Chat history */}
        <ConversationHistory />

        {/* Admin dashboard */}
        <AdminDashboard />

        {/* User profile button (Clerk) — only when configured */}
        {UserButton && <UserButton afterSignOutUrl="/sign-in" />}
      </Toolbar>
    </AppBar>
    <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} />
    </>
  );
}
