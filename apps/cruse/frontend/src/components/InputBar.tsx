'use client';

import { useState, useCallback, useRef, useEffect } from 'react';
import { Box, IconButton, TextField, Chip, Typography } from '@mui/material';
import {
  Send as SendIcon,
  Description as FormIcon,
  AttachFile as AttachFileIcon,
  Close as CloseIcon,
} from '@mui/icons-material';
import { useCruseStore } from '@/store/cruseStore';
import { useWebSocket } from '@/hooks/useWebSocket';

const ACCEPTED_FILE_TYPES = 'image/*,.pdf,.txt,.csv';
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5001';

interface AttachedFile {
  file: File;
  previewUrl: string | null;
}

/**
 * Scrape form data from the legacy HTML widget panel.
 * The WidgetCard wraps legacy HTML in <form id="cruse-legacy-form">,
 * mirroring the original Flask <form id="assistant-gui">.
 */
function scrapeLegacyFormData(): Record<string, unknown> | null {
  const form = document.getElementById('cruse-legacy-form') as HTMLFormElement | null;
  if (!form) return null;

  const fd = new FormData(form);
  const result: Record<string, unknown> = {};
  for (const [key, value] of fd.entries()) {
    result[key] = value;
  }
  return Object.keys(result).length > 0 ? result : null;
}

/**
 * Upload files to the backend and return their metadata.
 */
async function uploadFiles(files: File[]): Promise<{ name: string; size: number }[]> {
  const formData = new FormData();
  for (const file of files) {
    formData.append('files', file);
  }
  try {
    const response = await fetch(`${API_BASE_URL}/api/upload`, {
      method: 'POST',
      body: formData,
    });
    if (!response.ok) {
      console.error('File upload failed:', response.statusText);
      return files.map((f) => ({ name: f.name, size: f.size }));
    }
    const data = await response.json();
    return data.files || [];
  } catch (err) {
    console.error('File upload error:', err);
    // Fall back to local file names even if upload fails
    return files.map((f) => ({ name: f.name, size: f.size }));
  }
}

export function InputBar() {
  const [input, setInput] = useState('');
  const [attachments, setAttachments] = useState<AttachedFile[]>([]);
  const inputRef = useRef<HTMLInputElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const isStreaming = useCruseStore((s) => s.isStreaming);
  const isSessionCreating = useCruseStore((s) => s.isSessionCreating);
  const sessionId = useCruseStore((s) => s.sessionId);
  const widgetFormData = useCruseStore((s) => s.widgetFormData);
  const widgetSchema = useCruseStore((s) => s.widgetSchema);
  const pendingInput = useCruseStore((s) => s.pendingInput);
  const setPendingInput = useCruseStore((s) => s.setPendingInput);
  const setWidgetSubmitted = useCruseStore((s) => s.setWidgetSubmitted);
  const { sendMessage } = useWebSocket();

  // Handle pending input from sample query chips
  useEffect(() => {
    if (pendingInput && sessionId && !isStreaming) {
      sendMessage(pendingInput);
      setPendingInput(null);
    }
  }, [pendingInput, sessionId, isStreaming, sendMessage, setPendingInput]);

  // Clean up preview URLs on unmount
  useEffect(() => {
    return () => {
      attachments.forEach((a) => {
        if (a.previewUrl) URL.revokeObjectURL(a.previewUrl);
      });
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const isLegacyHtml = widgetSchema && '_html' in widgetSchema;

  const hasRjsfFormData = !isLegacyHtml && widgetSchema && Object.keys(widgetFormData).some(
    (k) => widgetFormData[k] !== undefined && widgetFormData[k] !== null && widgetFormData[k] !== ''
  );

  // For legacy HTML widgets, we always enable Send (we can't know form state
  // from React — we scrape on send, just like the original Flask app).
  const hasFormData = isLegacyHtml || hasRjsfFormData;

  const handleFileSelect = useCallback((e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    const newAttachments: AttachedFile[] = Array.from(files).map((file) => {
      const isImage = file.type.startsWith('image/');
      return {
        file,
        previewUrl: isImage ? URL.createObjectURL(file) : null,
      };
    });

    setAttachments((prev) => [...prev, ...newAttachments]);

    // Reset the file input so the same file can be selected again
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  }, []);

  const handleRemoveAttachment = useCallback((index: number) => {
    setAttachments((prev) => {
      const removed = prev[index];
      if (removed.previewUrl) URL.revokeObjectURL(removed.previewUrl);
      return prev.filter((_, i) => i !== index);
    });
  }, []);

  const handleSend = useCallback(async () => {
    const text = input.trim();
    if (!sessionId) return;
    if (isStreaming) return;

    let formData: Record<string, unknown> | undefined;

    if (isLegacyHtml) {
      // Scrape native HTML form elements from the DOM, just like the original
      // Flask sendUserInput() used new FormData(document.getElementById('assistant-gui'))
      const scraped = scrapeLegacyFormData();
      if (scraped) {
        formData = scraped;
      }
    } else if (hasRjsfFormData) {
      formData = widgetFormData;
    }

    // Handle file attachments
    let attachmentInfo: { name: string; size: number }[] = [];
    if (attachments.length > 0) {
      attachmentInfo = await uploadFiles(attachments.map((a) => a.file));
    }

    // Need either text, form data, or attachments to send
    if (!text && !formData && attachments.length === 0) return;

    // Build the message text including attachment file names
    let messageText = text || '';
    if (attachmentInfo.length > 0) {
      const fileNames = attachmentInfo.map((f) => f.name).join(', ');
      const attachmentSuffix = `[Attached: ${fileNames}]`;
      messageText = messageText
        ? `${messageText}\n${attachmentSuffix}`
        : attachmentSuffix;
    }
    if (!messageText && formData) {
      messageText = '<form submitted>';
    }

    sendMessage(messageText, formData);
    if (formData) {
      setWidgetSubmitted(true);
    }
    setInput('');
    // Clean up attachment preview URLs and clear the list
    attachments.forEach((a) => {
      if (a.previewUrl) URL.revokeObjectURL(a.previewUrl);
    });
    setAttachments([]);
    inputRef.current?.focus();
  }, [input, isStreaming, sessionId, sendMessage, isLegacyHtml, hasRjsfFormData, widgetFormData, setWidgetSubmitted, attachments]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const hasContent = input.trim() || hasFormData || attachments.length > 0;

  return (
    <Box
      data-tour="input-bar"
      sx={{
        p: 2,
        borderTop: '1px solid',
        borderColor: 'divider',
        display: 'flex',
        gap: 1,
        alignItems: 'flex-end',
      }}
    >
      {/* Hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept={ACCEPTED_FILE_TYPES}
        style={{ display: 'none' }}
        onChange={handleFileSelect}
      />

      <Box sx={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 0.5 }}>
        {hasFormData && (
          <Chip
            icon={<FormIcon />}
            label={isLegacyHtml
              ? 'Form choices will be sent with your message'
              : 'Form data will be sent with your message'
            }
            size="small"
            color="primary"
            variant="outlined"
            sx={{ alignSelf: 'flex-start' }}
          />
        )}

        {/* Attachment previews */}
        {attachments.length > 0 && (
          <Box
            sx={{
              display: 'flex',
              gap: 1,
              flexWrap: 'wrap',
              p: 1,
              bgcolor: 'action.hover',
              borderRadius: 2,
            }}
          >
            {attachments.map((attachment, index) => (
              <Box
                key={`${attachment.file.name}-${index}`}
                sx={{
                  position: 'relative',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 0.5,
                  bgcolor: 'background.paper',
                  borderRadius: 1.5,
                  p: 0.5,
                  pr: 1,
                  border: '1px solid',
                  borderColor: 'divider',
                  maxWidth: 200,
                }}
              >
                {attachment.previewUrl ? (
                  <Box
                    component="img"
                    src={attachment.previewUrl}
                    alt={attachment.file.name}
                    sx={{
                      width: 36,
                      height: 36,
                      borderRadius: 1,
                      objectFit: 'cover',
                    }}
                  />
                ) : (
                  <Box
                    sx={{
                      width: 36,
                      height: 36,
                      borderRadius: 1,
                      bgcolor: 'primary.main',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      color: 'white',
                      fontSize: 10,
                      fontWeight: 700,
                    }}
                  >
                    {attachment.file.name.split('.').pop()?.toUpperCase() || 'FILE'}
                  </Box>
                )}
                <Typography
                  variant="caption"
                  noWrap
                  sx={{ maxWidth: 120, display: 'block' }}
                >
                  {attachment.file.name}
                </Typography>
                <IconButton
                  size="small"
                  onClick={() => handleRemoveAttachment(index)}
                  sx={{ ml: 'auto', p: 0.25 }}
                >
                  <CloseIcon sx={{ fontSize: 14 }} />
                </IconButton>
              </Box>
            ))}
          </Box>
        )}

        <TextField
          inputRef={inputRef}
          fullWidth
          multiline
          maxRows={4}
          placeholder={
            sessionId
              ? hasFormData
                ? 'Add a message (optional) and press Send to submit the form...'
                : 'Type your message...'
              : 'Select an agent network first'
          }
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!sessionId || isStreaming || isSessionCreating}
          sx={{
            '& .MuiOutlinedInput-root': {
              borderRadius: 3,
            },
          }}
        />
      </Box>

      {/* Attach file button */}
      <IconButton
        onClick={() => fileInputRef.current?.click()}
        disabled={!sessionId || isStreaming || isSessionCreating}
        sx={{
          width: 44,
          height: 44,
          color: attachments.length > 0 ? 'primary.main' : 'text.secondary',
        }}
      >
        <AttachFileIcon fontSize="small" />
      </IconButton>

      {/* Send button */}
      <IconButton
        color="primary"
        onClick={handleSend}
        disabled={!hasContent || isStreaming || isSessionCreating || !sessionId}
        sx={{
          bgcolor: 'primary.main',
          color: 'white',
          width: 44,
          height: 44,
          '&:hover': { bgcolor: 'primary.dark' },
          '&:disabled': { bgcolor: 'action.disabledBackground' },
        }}
      >
        <SendIcon fontSize="small" />
      </IconButton>
    </Box>
  );
}
