/**
 * Tiny local CORS proxy for web development.
 * Only needed when testing with `expo start --web` because browsers block
 * cross-origin requests to mimit.gov.it (no CORS headers).
 *
 * Usage: node cors-proxy.js
 * Then the web app fetches via http://localhost:9999/<encoded-url>
 */
const http = require("http");
const https = require("https");
const { URL } = require("url");

const PORT = 9999;

http
  .createServer((req, res) => {
    // CORS headers
    res.setHeader("Access-Control-Allow-Origin", "*");
    res.setHeader("Access-Control-Allow-Methods", "GET");
    if (req.method === "OPTIONS") {
      res.writeHead(204);
      res.end();
      return;
    }

    // Target URL is the path (skip leading /)
    const targetRaw = decodeURIComponent(req.url.slice(1));
    let target;
    try {
      target = new URL(targetRaw);
    } catch {
      res.writeHead(400);
      res.end("Bad target URL");
      return;
    }

    // Only allow HTTPS to known domains
    if (target.protocol !== "https:" || !target.hostname.endsWith("mimit.gov.it")) {
      res.writeHead(403);
      res.end("Forbidden");
      return;
    }

    https
      .get(target.href, (upstream) => {
        res.writeHead(upstream.statusCode, upstream.headers);
        upstream.pipe(res);
      })
      .on("error", (err) => {
        res.writeHead(502);
        res.end(err.message);
      });
  })
  .listen(PORT, () => {
    console.log(`CORS proxy listening on http://localhost:${PORT}`);
  });
