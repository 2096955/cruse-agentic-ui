'use client';

import { useState } from 'react';
import {
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  IconButton,
  InputAdornment,
  InputLabel,
  List,
  ListItem,
  ListItemText,
  MenuItem,
  Select,
  TextField,
  Typography,
} from '@mui/material';
import {
  Delete as DeleteIcon,
  Key as KeyIcon,
  Visibility,
  VisibilityOff,
} from '@mui/icons-material';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

const PROVIDERS = [
  { id: 'openai', name: 'OpenAI', models: ['gpt-4o', 'gpt-5', 'gpt-5.2'] },
  { id: 'anthropic', name: 'Anthropic', models: ['claude-sonnet-4-5', 'claude-opus-4'] },
  { id: 'google', name: 'Google Gemini', models: ['gemini-2.5-pro', 'gemini-2.5-flash'] },
  { id: 'azure_openai', name: 'Azure OpenAI', models: ['custom-deployment'] },
];

interface StoredKey {
  provider: string;
  last_four: string;
}

interface SettingsDialogProps {
  open: boolean;
  onClose: () => void;
}

export function SettingsDialog({ open, onClose }: SettingsDialogProps) {
  const [provider, setProvider] = useState('openai');
  const [apiKey, setApiKey] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [storedKeys, setStoredKeys] = useState<StoredKey[]>([]);
  const [saving, setSaving] = useState(false);

  const handleSaveKey = async () => {
    if (!apiKey.trim()) return;
    setSaving(true);
    try {
      await fetch(`${API_BASE}/api/keys`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider, key: apiKey }),
      });
      setStoredKeys((prev) => [
        ...prev.filter((k) => k.provider !== provider),
        { provider, last_four: apiKey.slice(-4) },
      ]);
      setApiKey('');
    } catch (err) {
      console.error('Failed to save API key:', err);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteKey = async (providerToDelete: string) => {
    try {
      await fetch(`${API_BASE}/api/keys/${providerToDelete}`, { method: 'DELETE' });
      setStoredKeys((prev) => prev.filter((k) => k.provider !== providerToDelete));
    } catch (err) {
      console.error('Failed to delete API key:', err);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
          <KeyIcon color="primary" />
          Settings
        </Box>
      </DialogTitle>
      <DialogContent>
        <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 2 }}>
          Add your own API key to continue chatting after reaching the platform limit.
        </Typography>

        <FormControl fullWidth size="small" sx={{ mb: 2 }}>
          <InputLabel>Provider</InputLabel>
          <Select value={provider} label="Provider" onChange={(e) => setProvider(e.target.value)}>
            {PROVIDERS.map((p) => (
              <MenuItem key={p.id} value={p.id}>{p.name}</MenuItem>
            ))}
          </Select>
        </FormControl>

        <TextField
          fullWidth
          size="small"
          label="API Key"
          value={apiKey}
          onChange={(e) => setApiKey(e.target.value)}
          type={showKey ? 'text' : 'password'}
          placeholder="sk-..."
          sx={{ mb: 2 }}
          InputProps={{
            endAdornment: (
              <InputAdornment position="end">
                <IconButton size="small" onClick={() => setShowKey(!showKey)}>
                  {showKey ? <VisibilityOff fontSize="small" /> : <Visibility fontSize="small" />}
                </IconButton>
              </InputAdornment>
            ),
          }}
        />

        <Button
          variant="contained"
          onClick={handleSaveKey}
          disabled={!apiKey.trim() || saving}
          fullWidth
          sx={{ mb: 3 }}
        >
          {saving ? 'Saving...' : 'Save API Key'}
        </Button>

        {storedKeys.length > 0 && (
          <>
            <Divider sx={{ mb: 2 }} />
            <Typography variant="subtitle2" sx={{ mb: 1 }}>Stored Keys</Typography>
            <List dense>
              {storedKeys.map((key) => (
                <ListItem
                  key={key.provider}
                  secondaryAction={
                    <IconButton edge="end" size="small" onClick={() => handleDeleteKey(key.provider)}>
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  }
                >
                  <ListItemText
                    primary={PROVIDERS.find((p) => p.id === key.provider)?.name || key.provider}
                    secondary={`Key ending in ...${key.last_four}`}
                  />
                  <Chip label="Active" size="small" color="success" variant="outlined" sx={{ mr: 1 }} />
                </ListItem>
              ))}
            </List>
          </>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Close</Button>
      </DialogActions>
    </Dialog>
  );
}
