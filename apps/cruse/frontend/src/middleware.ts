import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

const CLERK_KEY = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;

// Only activate Clerk middleware when Clerk is configured
export default async function middleware(request: NextRequest) {
  if (!CLERK_KEY) {
    return NextResponse.next();
  }

  // Dynamically import Clerk middleware only when key is present
  try {
    const { clerkMiddleware, createRouteMatcher } = await import('@clerk/nextjs/server');
    const isPublicRoute = createRouteMatcher(['/sign-in(.*)', '/sign-up(.*)']);
    const handler = clerkMiddleware(async (auth, req) => {
      if (!isPublicRoute(req)) {
        await auth.protect();
      }
    });
    return handler(request, {} as any);
  } catch {
    // Clerk not installed — pass through
    return NextResponse.next();
  }
}

export const config = {
  matcher: ['/((?!.+\\.[\\w]+$|_next).*)', '/', '/(api|trpc)(.*)'],
};
