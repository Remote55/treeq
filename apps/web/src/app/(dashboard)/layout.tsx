import Link from 'next/link';
import { type ReactNode } from 'react';

import { SignOutButton } from '../../components/auth/sign-out-button';
import { createClient } from '../../lib/supabase-server';

/**
 * Is anyone signed in?
 *
 * getUser validates the token with Supabase rather than trusting the cookie,
 * which is what the middleware does on every request already. A missing or
 * broken Supabase config answers "no" instead of throwing: the 3D viewer under
 * this layout is public, and it should still render for a visitor when auth is
 * the thing that is broken.
 */
async function isSignedIn(): Promise<boolean> {
  if (!process.env.NEXT_PUBLIC_SUPABASE_URL || !process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY) {
    return false;
  }
  try {
    const supabase = await createClient();
    const {
      data: { user },
    } = await supabase.auth.getUser();
    return user !== null;
  } catch {
    return false;
  }
}

export default async function DashboardLayout({ children }: { children: ReactNode }) {
  const signedIn = await isSignedIn();

  return (
    <div className="min-h-screen">
      <header className="bg-background/80 sticky top-0 z-50 border-b border-border backdrop-blur-md">
        <nav className="container mx-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-3 px-4 py-3 sm:h-16 sm:flex-nowrap sm:py-0">
          <Link href="/" className="flex shrink-0 items-center gap-2 whitespace-nowrap">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/logo-128.png"
              alt="TreeQ Carbon"
              width={32}
              height={32}
              className="h-8 w-8 object-contain"
            />
            <span className="font-display text-base font-bold tracking-tight">TreeQ Carbon</span>
          </Link>
          {/* "Dashboard" pointed at an account page and a reviewer read it as
              the way home, clicked, and landed somewhere they did not expect.
              The labels now name their destinations: the front page is หน้าแรก
              and goes to /, and the account page says what it holds. */}
          <div className="order-3 flex w-full flex-wrap items-center gap-x-4 gap-y-2 whitespace-nowrap text-sm font-medium sm:order-2 sm:w-auto">
            <Link href="/" className="text-muted-foreground transition-colors hover:text-foreground">
              หน้าแรก
            </Link>
            <Link
              href="/dashboard/viewer"
              className="text-muted-foreground transition-colors hover:text-foreground"
            >
              โมเดล 3 มิติ
            </Link>
            <Link
              href="/dashboard/run-v2"
              className="text-muted-foreground transition-colors hover:text-foreground"
            >
              ทดลอง Run v2
            </Link>
            <Link
              href="/dashboard"
              className="text-muted-foreground transition-colors hover:text-foreground"
            >
              บัญชีของฉัน
            </Link>
          </div>
          <div className="order-2 shrink-0 sm:order-3">
            <SignOutButton signedIn={signedIn} />
          </div>
        </nav>
      </header>
      {children}
    </div>
  );
}
