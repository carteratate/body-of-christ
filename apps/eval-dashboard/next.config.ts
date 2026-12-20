import type { NextConfig } from "next";

// Local only: no telemetry-bearing integrations, no images from elsewhere, no API routes
// beyond the GET proxy to the Python read API (src/app/api/[...path]/route.ts).
const nextConfig: NextConfig = {
  poweredByHeader: false,
  agentRules: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
};

export default nextConfig;
