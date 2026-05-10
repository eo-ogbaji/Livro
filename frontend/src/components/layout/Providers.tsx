"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import { useState, useEffect } from "react";
import { Toaster } from "sonner";
import { useGlobalWebSocket } from "@/hooks/useWebSocket";
import { useAuthStore } from "@/store";

function WebSocketConnector() {
  const token = useAuthStore((s) => s.token);
  useGlobalWebSocket(token);
  return null;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 15_000,
            retry: 2,
            refetchOnWindowFocus: false,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <WebSocketConnector />
      {children}
      <Toaster
        position="top-right"
        theme="dark"
        toastOptions={{
          style: { background: "#111827", border: "1px solid #1F2937", color: "#fff" },
        }}
      />
      {process.env.NODE_ENV === "development" && <ReactQueryDevtools />}
    </QueryClientProvider>
  );
}
