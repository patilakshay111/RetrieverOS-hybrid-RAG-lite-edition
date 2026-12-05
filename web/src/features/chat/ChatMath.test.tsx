import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ReactMarkdown from "react-markdown";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

describe("math rendering", () => {
  it("renders LaTeX formulas with KaTeX instead of raw dollars", () => {
    render(
      <div className="chat-md">
        <ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[rehypeKatex]}>
          {"Range:\n$R = \\dfrac{2u^2 \\sin\\alpha}{g}$"}
        </ReactMarkdown>
      </div>,
    );
    expect(document.querySelector(".katex")).not.toBeNull();
    expect(screen.queryByText(/\$R =/)).toBeNull();
  });
});
