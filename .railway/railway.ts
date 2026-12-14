import { defineRailway, github, project, service } from "railway/iac";

const repository = "Rabahbelkser/affiliator";
const branch = "main";

export default defineRailway(() => {
  const core = service("Core Platform", {
    source: github(repository, { branch }),
    build: {
      builder: "DOCKERFILE",
      dockerfilePath: "backend/Dockerfile.railway",
      watchPatterns: [
        "backend/**",
        "artifacts/mobile-app/**",
        "lib/api-client-react/**",
        "pnpm-lock.yaml",
        "pnpm-workspace.yaml",
        "package.json",
      ],
    },
    healthcheck: "/api/v1/health",
    healthcheckTimeout: 60,
  });

  const landingPages = service("Landing Pages", {
    source: github(repository, { branch }),
    build: {
      builder: "RAILPACK",
      buildCommand: "pnpm --filter @workspace/landing-pages run build",
      watchPatterns: [
        "artifacts/landing-pages/**",
        "lib/api-client-react/**",
        "pnpm-lock.yaml",
        "pnpm-workspace.yaml",
        "package.json",
      ],
    },
    start: "pnpm --filter @workspace/landing-pages run serve",
    healthcheck: "/",
  });

  return project("Affiliator", {
    variables: { managed: false },
    resources: [landingPages, core],
  });
});
