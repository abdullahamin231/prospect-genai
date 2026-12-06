import { auth } from "@/auth";

const API_URL = (process.env.PROSPECT_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

const FORWARD = [
  "accept",
  "content-type",
  "authorization",
  "x-user-email",
  "range",
];

async function proxy(
  request: Request,
  context: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const { path } = await context.params;
  const session = await auth();
  const url = new URL(request.url);
  const joined = path.join("/");
  const target = joined === "health" ? `${API_URL}/health${url.search}` : `${API_URL}/api/${joined}${url.search}`;

  const headers = new Headers();
  for (const name of FORWARD) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  if (session?.user?.email) headers.set("x-user-email", session.user.email);
  if (session?.idToken) headers.set("authorization", `Bearer ${session.idToken}`);
  if (!session?.user?.email && !headers.has("x-user-email")) {
    headers.set("x-user-email", "demo@prospect.local");
  }

  const method = request.method.toUpperCase();
  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();

  let upstream: Response;
  try {
    upstream = await fetch(target, { method, headers, body, cache: "no-store" });
  } catch {
    return Response.json(
      { detail: `PROSPECT API is unreachable at ${API_URL}. Start the FastAPI server or set PROSPECT_API_URL.` },
      { status: 502 },
    );
  }

  const responseHeaders = new Headers();
  for (const [key, value] of upstream.headers.entries()) {
    if (["content-encoding", "content-length", "transfer-encoding", "connection"].includes(key)) continue;
    responseHeaders.set(key, value);
  }
  return new Response(upstream.body, {
    status: upstream.status,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
