import type { NextConfig } from "next";

// Azure Static Web Apps 정적 배포 (docs/design/2026-07-21-azure-swa-deployment-operations.md §4.3)
const nextConfig: NextConfig = {
  output: "export",
  // 정적 호스트가 재작성 규칙 없이 /profile/ → profile/index.html 을 서빙하게 한다.
  trailingSlash: true,
};

export default nextConfig;
