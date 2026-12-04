import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface Props {
  content: string;
  className?: string;
}

/** Render assistant/user chat content as Markdown (GFM). */
export function MarkdownMessage({ content, className }: Props) {
  const text = content ?? "";
  if (!text.trim()) return null;
  return (
    <div className={`md-body ${className ?? ""}`.trim()}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
}
