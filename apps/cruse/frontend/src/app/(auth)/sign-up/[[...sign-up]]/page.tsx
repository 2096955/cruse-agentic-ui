'use client';

import { Box, Typography } from '@mui/material';

const CLERK_KEY = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;

export default function SignUpPage() {
  if (!CLERK_KEY) {
    return (
      <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', bgcolor: '#0f172a' }}>
        <Typography color="white">Authentication is not configured. Set NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY to enable sign-up.</Typography>
      </Box>
    );
  }

  const { SignUp } = require('@clerk/nextjs');
  return (
    <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh', bgcolor: '#0f172a' }}>
      <SignUp />
    </Box>
  );
}
