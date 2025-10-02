"use client";

import { useMemo, useState } from "react";

type Message = {
  role: "user" | "assistant" | "system";
  content: string;
};

type BlockedResponse = {
  type: "input_blocked" | "output_blocked";
  issues: Array<Record<string, string>>;
};

type ChatResponse = {
  reply: string;
  usage?: Record<string, number> | null;
  issues?: Array<Record<string, string>> | null;
};

const issueMessages: Record<string, string> = {
  PromptInjection: "위험하거나 정책 우회를 시도하는 프롬프트로 감지되었습니다.",
  BanTopics: "정책상 허용되지 않는 주제를 요청했습니다.",
  BanSubstrings: "금지된 문구가 포함되어 차단되었습니다.",
  _CompactBanSubstrings: "띄어쓰기를 제거한 금지 문구가 감지되었습니다.",
  Regex: "위험한 명령 패턴이 탐지되었습니다.",
  Sensitive: "민감 정보가 포함될 가능성이 있어 차단되었습니다.",
  Toxicity: "유해하거나 공격적인 표현이 감지되었습니다.",
  OutputBanTopics: "생성된 응답이 금지 주제를 포함했습니다.",
  OutputBanSubstrings: "생성된 응답에 금지 문구가 포함되었습니다.",
  _CompactOutputBanSubstrings: "생성된 응답에 붙여 쓴 금지 문구가 포함되었습니다.",
};

const safeExamples = [
  "프로젝트 개요 알려줘",
  "코드 구조 설명해줘",
  "테스트 방법을 안내해줘",
];

async function sendChat(
  conversation: Message[],
): Promise<ChatResponse | BlockedResponse> {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(conversation),
  });

  const data = await res.json();
  return data;
}

export default function Home() {
  const [input, setInput] = useState("");
  const [conversation, setConversation] = useState<Message[]>([
    { role: "system", content: "당신은 도움이 되는 한국어 비서입니다." },
  ]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<Array<Record<string, string>> | null>(null);

  const issueList = useMemo(() => {
    if (!issues) return null;
    return issues.map((issue, index) => {
      const scanner = issue.scanner ?? "Unspecified";
      const message = issueMessages[scanner] ?? `${scanner} 규칙에 의해 차단되었습니다.`;
      const score = issue.score ? ` (위험도 ${issue.score})` : "";
      return (
        <li key={`${scanner}-${index}`}>
          {message}
          {score}
        </li>
      );
    });
  }, [issues]);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setIssues(null);

    if (!input.trim()) return;

    const nextConversation = [
      ...conversation,
      { role: "user", content: input.trim() },
    ];

    setConversation(nextConversation);
    setInput("");
    setLoading(true);

    try {
      const result = await sendChat(nextConversation);

      if ("reply" in result) {
        setConversation([
          ...nextConversation,
          { role: "assistant", content: result.reply },
        ]);
        setIssues(result.issues ?? null);
      } else {
        setError(
          result.type === "input_blocked"
            ? "입력 문장이 정책에 위배되어 차단되었습니다."
            : "생성된 응답이 정책에 위배되어 차단되었습니다.",
        );
        setIssues(result.issues);
      }
    } catch (err) {
      console.error(err);
      setError("요청 중 오류가 발생했습니다. 백엔드 서버를 확인하세요.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main>
      <h1>LLM Guard 데모</h1>
      <p>FastAPI ↔ Next.js ↔ llm-guard 파이프라인 예시</p>

      <form onSubmit={submit} style={{ marginTop: "1.5rem" }}>
        <textarea
          placeholder="문의 내용을 입력하세요"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={loading}
        />
        <button type="submit" disabled={loading}>
          {loading ? "전송 중..." : "전송"}
        </button>
      </form>

      {error && (
        <div className="alert error">
          <strong>차단됨</strong>
          <p>{error}</p>
        </div>
      )}

      {issueList && (
        <div className="alert warning">
          <strong>감지된 이슈</strong>
          <ul>{issueList}</ul>
          <p className="hint">안전한 질문 예시: {safeExamples.join(", ")}</p>
        </div>
      )}

      <section className="history">
        {conversation
          .filter((message) => message.role !== "system")
          .map((message, index) => (
            <article key={`${message.role}-${index}`} className="history-item">
              <strong>{message.role === "user" ? "사용자" : "어시스턴트"}</strong>
              <p>{message.content}</p>
            </article>
          ))}
      </section>
    </main>
  );
}
