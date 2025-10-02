import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LLM Guard Demo",
  description: "FastAPI + llm-guard 예제",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}

