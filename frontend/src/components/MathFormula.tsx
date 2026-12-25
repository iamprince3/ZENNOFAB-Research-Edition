import React, { useMemo } from "react";
import katex from "katex";
import "katex/dist/katex.min.css";

interface MathFormulaProps {
  latex: string;
  displayMode?: boolean;
  className?: string;
}

/** Local offline KaTeX math renderer (zero external CDN requests). */
export const MathFormula: React.FC<MathFormulaProps> = ({ latex, displayMode = true, className = "" }) => {
  const html = useMemo(() => {
    try {
      return katex.renderToString(latex, {
        displayMode,
        throwOnError: false,
        strict: false,
      });
    } catch {
      return latex;
    }
  }, [latex, displayMode]);

  return (
    <div
      className={`overflow-x-auto text-[#0D1B1A] dark:text-[#ECF2F0] ${className}`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
};
