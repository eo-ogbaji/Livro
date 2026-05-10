import type { NextConfig } from "next";

// API_URL is a private server-side variable used only in rewrites.
// NEXT_PUBLIC_API_URL is the public fallback (only for direct browser calls).
const apiUrl =
  process.env.API_URL ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000";

const nextConfig: NextConfig = {
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "media.api-sports.io" },
      { protocol: "https", hostname: "media.api-football.com" },
      { protocol: "https", hostname: "media.sofascore.com" },
    ],
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiUrl}/v1/:path*`,
      },
    ];
  },
};

export default nextConfig;
