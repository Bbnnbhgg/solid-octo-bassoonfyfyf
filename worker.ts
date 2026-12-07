const PIECE_CODES = [
  "wp", "wn", "wb", "wr", "wq", "wk",
  "bp", "bn", "bb", "br", "bq", "bk",
] as const;

const CORS_HEADERS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
};

function withAssetHeaders(res: Response, pathname: string): Response {
  const headers = new Headers(res.headers);
  for (const [k, v] of Object.entries(CORS_HEADERS)) {
    headers.set(k, v);
  }
  headers.set("Cross-Origin-Resource-Policy", "cross-origin");

  if (pathname.endsWith(".user.js")) {
    headers.set("Content-Type", "text/javascript; charset=utf-8");
    headers.set("Cache-Control", "public, max-age=300");
  } else if (pathname.endsWith(".txt")) {
    headers.set("Content-Type", "text/plain; charset=utf-8");
    headers.set("Cache-Control", "public, max-age=300");
  } else if (pathname.endsWith(".png")) {
    headers.set("Content-Type", "image/png");
    headers.set("Cache-Control", "public, max-age=86400");
  } else if (pathname.endsWith(".jpg") || pathname.endsWith(".jpeg")) {
    headers.set("Content-Type", "image/jpeg");
    headers.set("Cache-Control", "public, max-age=86400");
  } else if (
    pathname === "/" ||
    pathname === "/installer" ||
    pathname === "/rice-pieces-installer" ||
    pathname.endsWith(".html")
  ) {
    headers.set("Content-Type", "text/html; charset=utf-8");
  }

  return new Response(res.body, {
    status: res.status,
    statusText: res.statusText,
    headers,
  });
}

export default {
  async fetch(req: Request, env: any, ctx: any): Promise<Response> {
    if (req.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    const url = new URL(req.url);
    const { pathname } = url;

    // JSON manifest of all hosted Rice Pieces Pack assets & CORS URLs
    if (req.method === "GET" && pathname === "/api/pack") {
      const origin = url.origin;
      const sprites: Record<string, string> = {};
      for (const code of PIECE_CODES) {
        sprites[code] = `${origin}/sprites/${code}.png`;
      }

      const manifest = {
        name: "World Rice Championship 2026 — Chess.com Rice Pieces Pack",
        version: "2.1.1",
        installer: `${origin}/`,
        installerHtml: `${origin}/rice-pieces-installer.html`,
        userscript: `${origin}/chess-com-rice-pieces.user.js`,
        bookmarklets: {
          hd: `${origin}/bookmarklet-rice-pieces.txt`,
          lite: `${origin}/bookmarklet-rice-pieces-lite.txt`,
        },
        boards: {
          woodJpg: `${origin}/wood-board-8x8.jpg`,
          woodPng: `${origin}/wood-board-8x8.png`,
        },
        spriteSheet: `${origin}/rice-pieces-sheet.png`,
        sprites,
      };

      return new Response(JSON.stringify(manifest, null, 2), {
        status: 200,
        headers: {
          ...CORS_HEADERS,
          "Content-Type": "application/json; charset=utf-8",
        },
      });
    }

    // Existing whitelist API endpoints
    if (
      (req.method === "POST" && pathname === "/whitelist") ||
      (req.method === "GET" && pathname === "/checkWhitelist")
    ) {
      const GITHUB_TOKEN = env.GITHUB_TOKEN;
      const GITHUB_REPO = env.GITHUB_REPO;
      const GITHUB_FILE_PATH = env.GITHUB_FILE_PATH;

      const GITHUB_API_URL = `https://api.github.com/repos/${GITHUB_REPO}/contents/${GITHUB_FILE_PATH}`;
      const ghHeaders = {
        Authorization: `token ${GITHUB_TOKEN}`,
        "Content-Type": "application/json",
        "User-Agent": "MyCustomUserAgent/1.0",
      };

      const EXPIRATION_TIME = 7 * 24 * 60 * 60 * 1000; // 1 week
      const decodeBase64 = (str: string) => atob(str);
      const encodeBase64 = (str: string) => btoa(str);

      async function updateGitHubFile(playerName: string) {
        const res = await fetch(GITHUB_API_URL, { method: "GET", headers: ghHeaders });
        if (!res.ok) throw new Error("Failed to fetch GitHub content");

        const contentData: any = await res.json();
        const currentTimestamp = Date.now();
        const expirationTimestamp = currentTimestamp + EXPIRATION_TIME;

        const playerData = { name: playerName, expiresAt: expirationTimestamp };
        const content = contentData.content ? decodeBase64(contentData.content) : "[]";
        const whitelist = JSON.parse(content);
        whitelist.push(playerData);

        const newContent = JSON.stringify(whitelist, null, 2);
        const updateRes = await fetch(GITHUB_API_URL, {
          method: "PUT",
          headers: ghHeaders,
          body: JSON.stringify({
            message: `Add ${playerName} to whitelist`,
            content: encodeBase64(newContent),
            sha: contentData.sha,
          }),
        });

        return updateRes.json();
      }

      async function isPlayerWhitelisted(playerName: string) {
        const res = await fetch(GITHUB_API_URL, { method: "GET", headers: ghHeaders });
        if (!res.ok) throw new Error("Failed to fetch GitHub content");

        const contentData: any = await res.json();
        const whitelist = JSON.parse(decodeBase64(contentData.content || "[]"));
        const now = Date.now();

        const player = whitelist.find((entry: any) => entry.name === playerName);
        if (player && player.expiresAt > now) {
          return { isWhitelisted: true, message: "Player is true whitelisted" };
        }

        const updatedWhitelist = whitelist.filter((entry: any) => entry.name !== playerName);
        const newContent = JSON.stringify(updatedWhitelist, null, 2);

        await fetch(GITHUB_API_URL, {
          method: "PUT",
          headers: ghHeaders,
          body: JSON.stringify({
            message: `Remove expired/unlisted player ${playerName}`,
            content: encodeBase64(newContent),
            sha: contentData.sha,
          }),
        });

        return { isWhitelisted: false, message: "Player is not whitelisted or expired" };
      }

      if (req.method === "POST" && pathname === "/whitelist") {
        const body: any = await req.json();
        const playerName = body.playerName;
        if (!playerName) {
          return new Response("Player name is required", { status: 400, headers: CORS_HEADERS });
        }

        const { isWhitelisted, message } = await isPlayerWhitelisted(playerName);
        if (isWhitelisted) {
          return new Response(JSON.stringify({ status: "error", message }), {
            headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
            status: 200,
          });
        }

        await updateGitHubFile(playerName);
        return new Response(JSON.stringify({ status: "success", message: "Player added" }), {
          headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
          status: 200,
        });
      }

      if (req.method === "GET" && pathname === "/checkWhitelist") {
        const playerName = url.searchParams.get("playerName");
        if (!playerName) {
          return new Response("Player name is required", { status: 400, headers: CORS_HEADERS });
        }

        const { isWhitelisted, message } = await isPlayerWhitelisted(playerName);
        return new Response(
          JSON.stringify({ status: isWhitelisted ? "success" : "error", message }),
          {
            headers: { ...CORS_HEADERS, "Content-Type": "application/json" },
            status: isWhitelisted ? 200 : 400,
          }
        );
      }
    }

    // Serve static Rice Pieces Pack assets from ./public
    if ((req.method === "GET" || req.method === "HEAD") && env.ASSETS) {
      let assetReq = req;
      if (pathname === "/" || pathname === "/installer" || pathname === "/installer/") {
        const rewriteUrl = new URL("/index.html", url.origin);
        assetReq = new Request(rewriteUrl.toString(), req);
      } else if (pathname === "/rice-pieces-installer") {
        const rewriteUrl = new URL("/rice-pieces-installer.html", url.origin);
        assetReq = new Request(rewriteUrl.toString(), req);
      }

      const assetRes = await env.ASSETS.fetch(assetReq);
      if (assetRes.status !== 404) {
        return withAssetHeaders(assetRes, pathname);
      }
    }

    return new Response("Not Found", { status: 404, headers: CORS_HEADERS });
  },
};
