"use client";

import { createContext, useContext, type ReactNode } from "react";

const ClerkStatusContext = createContext<boolean>(false);

export function ClerkStatusProvider({
  enabled,
  children,
}: {
  enabled: boolean;
  children: ReactNode;
}) {
  return (
    <ClerkStatusContext.Provider value={enabled}>
      {children}
    </ClerkStatusContext.Provider>
  );
}

export function useClerkEnabled(): boolean {
  return useContext(ClerkStatusContext);
}
