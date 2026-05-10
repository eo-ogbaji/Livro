"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, Bell, BarChart3, Settings, Zap } from "lucide-react";
import { cn } from "@/lib/utils";
import { useLiveStore } from "@/store";

const navItems = [
  { href: "/dashboard", label: "Live", icon: Activity },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/admin", label: "System", icon: Settings },
];

export function Navbar() {
  const pathname = usePathname();
  const { unreadCount, isConnected } = useLiveStore();

  return (
    <nav className="fixed top-0 left-0 right-0 z-50 h-14 border-b border-livro-border bg-livro-darker/95 backdrop-blur-md">
      <div className="flex h-full items-center px-4 gap-4">
        {/* Logo */}
        <Link href="/dashboard" className="flex items-center gap-2 mr-4">
          <Zap className="h-5 w-5 text-livro-green" />
          <span className="font-bold text-white tracking-wider text-sm">LIVRO</span>
          <span className="text-xs text-muted-foreground hidden sm:block">Football Intelligence</span>
        </Link>

        {/* Nav links */}
        <div className="flex items-center gap-1">
          {navItems.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium transition-colors relative",
                pathname.startsWith(href)
                  ? "bg-white/10 text-white"
                  : "text-muted-foreground hover:text-white hover:bg-white/5"
              )}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
              {label === "Alerts" && unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 h-4 w-4 rounded-full bg-livro-red text-[10px] flex items-center justify-center font-bold">
                  {unreadCount > 99 ? "99+" : unreadCount}
                </span>
              )}
            </Link>
          ))}
        </div>

        {/* Connection status */}
        <div className="ml-auto flex items-center gap-2">
          <div className="flex items-center gap-1.5">
            <div className={cn("h-2 w-2 rounded-full", isConnected ? "live-dot" : "bg-red-500")} />
            <span className="text-xs text-muted-foreground hidden sm:block">
              {isConnected ? "Live" : "Reconnecting..."}
            </span>
          </div>
        </div>
      </div>
    </nav>
  );
}
