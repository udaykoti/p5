import React from 'react';

interface BrandLogoProps {
  variant?: 'full' | 'compact';
  className?: string;
}

/**
 * Original geometric RenderGrid AI logo:
 * Isometric 3D render cube surrounded by distributed computing node vertices
 * in the exact Deep Violet (#6941C6) and Mint Green (#10B981) palette.
 */
export const BrandLogo: React.FC<BrandLogoProps> = ({ variant = 'full', className = '' }) => {
  return (
    <span className={`inline-flex items-center gap-2.5 select-none shrink-0 ${className}`}>
      <svg
        width="32"
        height="32"
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="w-8 h-8 shrink-0"
      >
        <rect
          x="1"
          y="1"
          width="62"
          height="62"
          rx="14"
          fill="#F3EEFD"
          stroke="#D9CDF6"
          strokeWidth="2"
        />
        {/* Outer distributed node mesh */}
        <path
          d="M32 13L49 22.8V41.2L32 51L15 41.2V22.8L32 13Z"
          stroke="#6941C6"
          strokeWidth="2.8"
          strokeLinejoin="round"
          fill="#FFFFFF"
          fillOpacity="0.65"
        />
        {/* Top isometric face */}
        <path
          d="M32 13L49 22.8L32 32.6L15 22.8L32 13Z"
          fill="#6941C6"
          fillOpacity="0.22"
        />
        {/* Right isometric face */}
        <path
          d="M32 32.6L49 22.8V41.2L32 51V32.6Z"
          fill="#6941C6"
          fillOpacity="0.12"
        />
        {/* Cube interior edges */}
        <path
          d="M15 22.8L32 32.6L49 22.8M32 32.6V51"
          stroke="#6941C6"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {/* Distributed compute nodes */}
        <circle cx="32" cy="13" r="4" fill="#10B981" stroke="#FFFFFF" strokeWidth="1.5" />
        <circle cx="49" cy="22.8" r="3.4" fill="#6941C6" stroke="#FFFFFF" strokeWidth="1.2" />
        <circle cx="15" cy="22.8" r="3.4" fill="#6941C6" stroke="#FFFFFF" strokeWidth="1.2" />
        <circle cx="49" cy="41.2" r="3.4" fill="#10B981" stroke="#FFFFFF" strokeWidth="1.2" />
        <circle cx="15" cy="41.2" r="3.4" fill="#6941C6" stroke="#FFFFFF" strokeWidth="1.2" />
        <circle cx="32" cy="51" r="3.8" fill="#6941C6" stroke="#FFFFFF" strokeWidth="1.5" />
        <circle cx="32" cy="32.6" r="3.2" fill="#10B981" />
      </svg>

      {variant === 'full' && (
        <span className="text-[15px] font-bold tracking-tight text-[#181426] whitespace-nowrap">
          RenderGrid <span className="text-[#6941C6]">AI</span>
        </span>
      )}
    </span>
  );
};
