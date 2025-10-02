import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export async function POST(request: NextRequest) {
  const conversation = await request.json();

  // FastAPI 백엔드의 llm-guard 보호된 /chat 엔드포인트로 프록시
  const res = await fetch(`${BACKEND_URL}/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ conversation }),
  });

  const data = await res.json();

  return NextResponse.json(data, { status: res.status });
}

