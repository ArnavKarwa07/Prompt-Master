export const CLERK_PUBLISHABLE_KEY =
  process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY || "";

function isValidPublishableKey(key: string | undefined): boolean {
  return (
    Boolean(key?.startsWith("pk_")) &&
    !key!.includes("your_clerk_publishable_key")
  );
}

function isValidSecretKey(key: string | undefined): boolean {
  return (
    Boolean(key?.startsWith("sk_")) &&
    !key!.includes("your_clerk_secret_key")
  );
}

/**
 * Client-safe check for whether Clerk UI components can initialize.
 *
 * Both NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY and CLERK_SECRET_KEY are required in
 * the server environment for Clerk auth to work end-to-end. CLERK_SECRET_KEY
 * must never be exposed to the browser bundle; use isClerkServerConfigured()
 * in server contexts (e.g. proxy.ts) to validate both keys together.
 */
export const IS_CLERK_CONFIGURED = isValidPublishableKey(CLERK_PUBLISHABLE_KEY);

/**
 * Server-side check verifying both the publishable key (pk_) and secret key (sk_)
 * are configured and not placeholder values. Always returns false in browsers.
 */
export function isClerkServerConfigured(): boolean {
  if (typeof window !== "undefined") {
    return false;
  }
  return (
    isValidPublishableKey(process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY) &&
    isValidSecretKey(process.env.CLERK_SECRET_KEY)
  );
}
