/** @type {import('next').NextConfig} */
const nextConfig = {
  ...(process.env.CONTAINER_BUILD === "1" ? { output: "standalone", outputFileTracingRoot: process.cwd() } : {}),
  async rewrites() {
    return [
      {
        source: "/mem0-api/:path*",
        destination: `${process.env.API_INTERNAL_URL || "http://127.0.0.1:28888"}/:path*`,
      },
    ];
  },
  eslint: {
    ignoreDuringBuilds: false,
  },
  typescript: {
    ignoreBuildErrors: false,
  },
  experimental: {
    cpus: 2,
    optimizePackageImports: ["@/components", "@/lib", "@/utils"],
  },
  compress: true,
  images: {
    formats: ["image/webp", "image/avif"],
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
  redirects: async () => {
    return [
      {
        source: "/settings",
        destination: "/dashboard/settings",
        permanent: false,
      },
    ];
  },
};

export default nextConfig;
