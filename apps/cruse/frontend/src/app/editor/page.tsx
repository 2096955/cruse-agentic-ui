'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  Box,
  Button,
  FormControl,
  InputLabel,
  MenuItem,
  Select,
  Snackbar,
  Alert,
  Typography,
  AppBar,
  Toolbar,
  IconButton,
} from '@mui/material';
import { ArrowBack, Save as SaveIcon, Refresh as RefreshIcon } from '@mui/icons-material';
import { useTheme } from '@mui/material/styles';
import Link from 'next/link';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

/**
 * In-browser HOCON editor page.
 * Issue #10: Allows viewing and editing agent network HOCON configs.
 *
 * Uses a textarea for now. To upgrade to Monaco Editor:
 * 1. npm install @monaco-editor/react
 * 2. Replace the <textarea> with <Editor language="hocon" ... />
 */
export default function EditorPage() {
  const muiTheme = useTheme();
  const [networks, setNetworks] = useState<string[]>([]);
  const [selected, setSelected] = useState('');
  const [content, setContent] = useState('');
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/systems`)
      .then((r) => r.json())
      .then((d) => setNetworks(d.systems || []))
      .catch(() => setError('Failed to load networks'));
  }, []);

  const loadConfig = useCallback(async (network: string) => {
    setSelected(network);
    try {
      const res = await fetch(`${API_BASE}/api/hocon/${network}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setContent(data.content || '# No content available');
    } catch {
      setContent(`# HOCON config for: ${network}\n# (Read-only preview — backend endpoint not yet implemented)`);
    }
  }, []);

  const handleSave = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/hocon/${selected}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setSaved(true);
    } catch {
      setError('Save not available yet — backend endpoint pending');
    }
  }, [selected, content]);

  return (
    <Box sx={{ height: '100vh', display: 'flex', flexDirection: 'column', bgcolor: muiTheme.palette.background.default }}>
      <AppBar position="static" elevation={0} sx={{ bgcolor: muiTheme.palette.background.paper }}>
        <Toolbar sx={{ gap: 2 }}>
          <Link href="/" passHref>
            <IconButton sx={{ color: 'white' }}><ArrowBack /></IconButton>
          </Link>
          <Typography variant="h6" sx={{ fontWeight: 700, color: 'white' }}>
            HOCON Editor
          </Typography>
          <FormControl size="small" sx={{ minWidth: 240 }}>
            <InputLabel sx={{ color: 'white' }}>Agent Network</InputLabel>
            <Select
              value={selected}
              label="Agent Network"
              onChange={(e) => loadConfig(e.target.value)}
              sx={{ color: 'white' }}
            >
              {networks.map((n) => (
                <MenuItem key={n} value={n}>{n}</MenuItem>
              ))}
            </Select>
          </FormControl>
          <Box sx={{ flex: 1 }} />
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={() => selected && loadConfig(selected)}
            disabled={!selected}
            size="small"
            sx={{ color: 'white', borderColor: 'rgba(255,255,255,0.3)' }}
          >
            Reload
          </Button>
          <Button
            variant="contained"
            startIcon={<SaveIcon />}
            onClick={handleSave}
            disabled={!selected}
            size="small"
          >
            Save
          </Button>
        </Toolbar>
      </AppBar>

      <Box sx={{ flex: 1, p: 2, overflow: 'hidden' }}>
        <textarea
          value={content}
          onChange={(e) => setContent(e.target.value)}
          style={{
            width: '100%',
            height: '100%',
            backgroundColor: muiTheme.palette.background.paper,
            color: '#e2e8f0',
            border: '1px solid rgba(255,255,255,0.1)',
            borderRadius: 8,
            padding: 16,
            fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
            fontSize: 14,
            lineHeight: 1.6,
            resize: 'none',
            outline: 'none',
          }}
          placeholder="Select an agent network to view its HOCON configuration..."
          spellCheck={false}
        />
      </Box>

      <Snackbar open={saved} autoHideDuration={3000} onClose={() => setSaved(false)}>
        <Alert severity="success" variant="filled">Configuration saved</Alert>
      </Snackbar>
      <Snackbar open={!!error} autoHideDuration={5000} onClose={() => setError(null)}>
        <Alert severity="error" variant="filled">{error}</Alert>
      </Snackbar>
    </Box>
  );
}
