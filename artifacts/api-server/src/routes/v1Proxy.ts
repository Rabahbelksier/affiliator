import { Router, type IRouter, type Request, type Response } from "express";

const router: IRouter = Router();
const FASTAPI_ORIGIN = process.env.FASTAPI_ORIGIN || "http://127.0.0.1:8000";

router.use("/v1", async (req: Request, res: Response) => {
  const targetUrl = `${FASTAPI_ORIGIN}/api/v1${req.url}`;
  try {
    const headers: Record<string, string> = {};
    if (req.headers["content-type"]) {
      headers["content-type"] = String(req.headers["content-type"]);
    }
    if (req.headers["authorization"]) {
      headers["authorization"] = String(req.headers["authorization"]);
    }

    const init: RequestInit = {
      method: req.method,
      headers,
    };

    if (!["GET", "HEAD"].includes(req.method.toUpperCase()) && req.body !== undefined) {
      init.body = typeof req.body === "string" ? req.body : JSON.stringify(req.body);
      if (!headers["content-type"]) {
        headers["content-type"] = "application/json";
      }
    }

    const upstream = await fetch(targetUrl, init);
    const contentType = upstream.headers.get("content-type") || "application/json";
    const bodyText = await upstream.text();

    res.status(upstream.status);
    res.setHeader("content-type", contentType);
    res.send(bodyText);
  } catch (err) {
    req.log.error({ err, targetUrl }, "Failed to proxy request to FastAPI backend");
    res.status(503).json({
      detail: "Central FastAPI backend is temporarily unavailable",
    });
  }
});

export default router;
