import type { CSSProperties } from "react";
import "./zennofab-brand.css";

export type ZennofabLogoProps = {
  size?: number;
  iconOnly?: boolean;
  showTagline?: boolean;
  reveal?: boolean;
  className?: string;
};

export default function ZennofabLogo({
  size = 40,
  iconOnly = false,
  showTagline = true,
  reveal = false,
  className = "",
}: ZennofabLogoProps) {
  const style = {
    "--brand-size": `${size}px`,
  } as CSSProperties;

  return (
    <div
      className={`zf-brand ${reveal ? "zf-brand-reveal" : ""} ${className}`.trim()}
      style={style}
      aria-label="ZENNOFAB"
    >
      <svg
        className="zf-brand-mark"
        viewBox="0 0 64 48"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        focusable="false"
      >
        <path
          className="zf-ribbon-primary"
          d="M4 13 L14 3 H46 L17 32 H5 L33 10 H17 L14 13 Z"
        />
        <path
          className="zf-ribbon-secondary"
          d="M11 44 L21 34 H36 L50 20 H60 L36 44 Z"
        />
        <path
          className="zf-ribbon-accent"
          d="M43 20 L60 3 H64 V9 L53 20 Z"
        />
      </svg>

      {!iconOnly && (
        <div className="zf-brand-text">
          <div className="zf-wordmark">
            ZENNO<span>FAB</span>
          </div>

          {showTagline && (
            <div className="zf-tagline">
              Intelligence Beyond Energy
            </div>
          )}
        </div>
      )}
    </div>
  );
}
