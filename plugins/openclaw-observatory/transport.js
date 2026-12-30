import { unifiedLimit } from "./current-cards.js";
import { exact } from "./reader.js";
import { request } from "node:http";
import { isAbsolute } from "node:path";

// Fixed local endpoints; no redirects, retries or caching.
export function socketReader(socketPath, token) {
  return socketPost(socketPath, token, "/synthetic/v1/read", 4096, 300, reply =>
    !Object.keys(reply.cards).some(k => k !== "person"));
}

export function unifiedSocket(socketPath, token, readTimeoutMs = 1500) {
  if (!Number.isInteger(readTimeoutMs) || readTimeoutMs < 1 || readTimeoutMs > 2000) throw Error("Invalid read deadline");
  return socketPost(socketPath, token, "/local/v1/linked", unifiedLimit, readTimeoutMs, () => true);
}

export function captureSocket(socketPath, token) {
  return socketPost(socketPath, token, "/local/v1/observe", 1024, 300,
    reply => exact(reply, ["accepted"]) && typeof reply.accepted === "boolean");
}

export function identitySocket(socketPath, token) {
  return socketPost(socketPath, token, "/synthetic/v1/identity", 4096, 250, () => true);
}

export function activeSocket(socketPath, token) {
  return socketPost(socketPath, token, "/synthetic/v2/active", 16384, 180, () => true);
}

function socketPost(socketPath, token, path, limit, timeout, accept) {
  if (!isAbsolute(socketPath) || !/^[a-f0-9]{64}$/.test(token)) throw Error("Invalid Observatory socket or token");
  return scope => new Promise(resolve => {
    const body = JSON.stringify(scope);
    const req = request({ socketPath, path, method: "POST", agent: false,
      signal: AbortSignal.timeout(timeout), headers: {
        Authorization: `Bearer ${token}`, "Content-Type": "application/json",
        "Content-Length": Buffer.byteLength(body),
      } }, res => {
      const omit = () => { resolve(); res.destroy(); };
      res.on("error", omit);
      if (res.statusCode !== 200 || res.headers["cache-control"] !== "no-store" ||
          res.headers["content-type"] !== "application/json") return omit();
      const chunks = [];
      let bytes = 0;
      res.on("data", chunk => {
        bytes += chunk.length;
        if (bytes > limit) return omit();
        chunks.push(chunk);
      });
      res.on("end", () => {
        try {
          const reply = JSON.parse(new TextDecoder("utf8", { fatal: true }).decode(Buffer.concat(chunks)));
          if (reply.expiresAt > Date.now() + 1000 || !accept(reply)) return omit();
          resolve(reply);
        } catch { omit(); }
      });
    });
    req.on("error", () => resolve());
    req.end(body);
  });
}
