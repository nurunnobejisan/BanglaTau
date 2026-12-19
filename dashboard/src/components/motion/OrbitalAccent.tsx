"use client";

import { motion } from "framer-motion";

export function OrbitalAccent() {
  return (
    <div className="pointer-events-none fixed right-6 top-20 z-0 hidden opacity-35 lg:block" aria-hidden="true">
      <svg width="220" height="220" viewBox="0 0 220 220" fill="none">
        <motion.circle
          cx="110"
          cy="110"
          r="98"
          stroke="#006A4E"
          strokeWidth="1"
          strokeDasharray="6 6"
          animate={{ rotate: 360 }}
          transition={{ duration: 40, repeat: Infinity, ease: "linear" }}
          style={{ transformOrigin: "110px 110px" }}
        />
        <motion.ellipse
          cx="110"
          cy="110"
          rx="86"
          ry="42"
          stroke="#006A4E"
          strokeWidth="1"
          animate={{ rotate: -360 }}
          transition={{ duration: 28, repeat: Infinity, ease: "linear" }}
          style={{ transformOrigin: "110px 110px" }}
        />
        <motion.ellipse
          cx="110"
          cy="110"
          rx="42"
          ry="86"
          stroke="#D92B3A"
          strokeWidth="0.9"
          strokeOpacity="0.6"
          animate={{ rotate: 360 }}
          transition={{ duration: 22, repeat: Infinity, ease: "linear" }}
          style={{ transformOrigin: "110px 110px" }}
        />
        <motion.circle
          cx="110"
          cy="12"
          r="4.5"
          fill="#006A4E"
          animate={{ scale: [1, 1.4, 1] }}
          transition={{ duration: 2.4, repeat: Infinity }}
        />
        <motion.circle
          cx="196"
          cy="110"
          r="4"
          fill="#D92B3A"
          animate={{ scale: [1, 1.5, 1] }}
          transition={{ duration: 3, repeat: Infinity }}
        />
        <circle cx="110" cy="110" r="5" fill="#006A4E" />
      </svg>
    </div>
  );
}
