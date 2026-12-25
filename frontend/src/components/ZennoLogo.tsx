import React from "react";
import ZennofabLogo from "./ZennofabLogo";

interface ZennoLogoProps {
  size?: number;
  lightText?: boolean;
  animated?: boolean;
  compact?: boolean;
  showBadge?: boolean;
  monochrome?: boolean;
  showTagline?: boolean;
  className?: string;
}

/** Compatibility wrapper routing every legacy ZennoLogo call cleanly through the approved Z-ribbon ZennofabLogo. */
export const ZennoLogo: React.FC<ZennoLogoProps> = ({
  size = 36,
  compact = false,
  animated = false,
  showTagline = true,
  className = "",
}) => (
  <ZennofabLogo
    size={size}
    iconOnly={compact}
    showTagline={showTagline}
    reveal={animated}
    className={className}
  />
);

export const ZennoWordmark: React.FC<{ color?: string; height?: number }> = () => (
  <span className="zf-wordmark" style={{ fontSize: "18px" }}>
    ZENNO<span>FAB</span>
  </span>
);
