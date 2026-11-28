import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

export function Markdown({ texto, className = "" }: { texto: string; className?: string }) {
  return (
    <div className={`md text-[15px] leading-relaxed ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{texto}</ReactMarkdown>
    </div>
  );
}
