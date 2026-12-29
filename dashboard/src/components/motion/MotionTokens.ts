/**
 * BanglaTau Research Observatory v3.1 — Unified Motion Tokens
 *
 * Shared timing, easing, and spring constants for Framer Motion 12 components.
 * All animations must respect prefers-reduced-motion via MotionProvider.
 */

export const MOTION_DURATION = {
  fast: 0.15,
  standard: 0.25,
  smooth: 0.4,
  dramatic: 0.65,
} as const;

export const MOTION_EASE = {
  out: [0.22, 1, 0.36, 1] as const,
  inOut: [0.65, 0, 0.35, 1] as const,
  sharp: [0.4, 0, 0.2, 1] as const,
};

export const MOTION_SPRING = {
  snappy: { type: "spring" as const, stiffness: 420, damping: 32, mass: 0.7 },
  smooth: { type: "spring" as const, stiffness: 260, damping: 28, mass: 0.9 },
  gentle: { type: "spring" as const, stiffness: 180, damping: 26, mass: 1.0 },
};

export const PAGE_TRANSITION = {
  initial: { opacity: 0, y: 10 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -6 },
  transition: { duration: MOTION_DURATION.smooth, ease: MOTION_EASE.out },
};
