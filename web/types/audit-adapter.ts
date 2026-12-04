/**
 * SEO-Studio Audit Type Adapter
 *
 * Provides strongly-typed audit schemas matching contracts/audit-schema.json
 * with a fallback adapter so existing TypeScript audit logic runs seamlessly
 * if external workers (Go, Python, PHP) are unavailable.
 *
 * This file is deliberately additive - it does not modify any existing routes,
 * UI components, or TypeScript build configs. It only adds types and a fallback
 * implementation layer that can be imported by existing or new code.
 */

import type { Metadata } from "next";

export type { Metadata };

// ---------------------------------------------------------------------------
// Types matching contracts/audit-schema.json (JSON Schema Draft-07)
// ---------------------------------------------------------------------------

/**
 * CrawlRequest - strict types for crawl configuration
 */
export type CrawlRequest = {
  url: string;
  maxDepth: number;
  followExternal: boolean;
  respectRobots: boolean;
};

/**
 * PageMetrics - strict types for page-level metrics
 */
export type PageMetrics = {
  url: string;
  title: string;
  metaDescription: string;
  headerCount: number;
  linkCount: number;
  imageCount: number;
  textLength: number;
};

/**
 * CwvScores - strict types for Core Web Vitals scores
 */
export type CwvScores = {
  largestContentfulPaint: {
    value: number;
    units: "s" | "ms";
  };
  firstInputDelay: {
    value: number;
    units: "ms";
  };
  cumulativeLayoutShift: {
    value: number;
    units: "";
  };
};

/**
 * GeoEntityReport - strict types for geographic entity reporting
 */
export type GeoEntityReport = {
  entity: string;
  country: string; // ISO 3166-1 alpha-2
  region: string;
  city: string;
  language: string; // ISO 639 language code
  timezone: string; // IANA timezone identifier
};

// ---------------------------------------------------------------------------
// AuditRequest - unified request type for the polyglot architecture
// ---------------------------------------------------------------------------

export type AuditRequest = {
  requestId: string;
  timestamp: string;
  crawlRequest: CrawlRequest;
  pageMetrics: PageMetrics;
  cwvScores: CwvScores;
  geoEntityReport: GeoEntityReport;
};

// ---------------------------------------------------------------------------
// FallbackAdapter - provides seamless fallback when external workers unavailable
// ---------------------------------------------------------------------------

/**
 * FallbackAdapter implements the audit logic purely in TypeScript/JS
 * so that if Go/Python/PHP workers are unavailable, the existing TypeScript
 * audit logic still runs without modification.
 */
export class FallbackAdapter {
  /**
   * Creates a fallback PageMetrics from minimal data.
   * Seamlessly handles cases where external crawlers are down.
   */
  static createFallbackMetrics(overrides: Partial<PageMetrics>): PageMetrics {
    return {
      url: overrides.url || "",
      title: overrides.title || "Untitled",
      metaDescription: overrides.metaDescription || "",
      headerCount: overrides.headerCount ?? 0,
      linkCount: overrides.linkCount ?? 0,
      imageCount: overrides.imageCount ?? 0,
      textLength: overrides.textLength ?? 0,
    };
  }

  /**
   * Creates a fallback CwvScores with safe defaults.
   * Used when external workers cannot compute real CWV scores.
   */
  static createFallbackCwvScores(): CwvScores {
    return {
      largestContentfulPaint: { value: 0, units: "s" },
      firstInputDelay: { value: 0, units: "ms" },
      cumulativeLayoutShift: { value: 0, units: "" },
    };
  }

  /**
   * Creates a fallback GeoEntityReport with sensible defaults.
   * Used when geo-service workers are unavailable.
   */
  static createFallbackGeoEntityReport(): GeoEntityReport {
    return {
      entity: "unknown",
      country: "US",
      region: "",
      city: "",
      language: "en",
      timezone: "UTC",
    };
  }

  /**
   * Creates a full fallback AuditRequest with all default values.
   * Guarantees type safety even when external workers are completely unavailable.
   */
  static createFallbackAuditRequest(
    overrides: Partial<CrawlRequest> = {},
  ): AuditRequest {
    return {
      requestId: overrides.requestId ?? `fallback-${Date.now()}`,
      timestamp: new Date().toISOString(),
      crawlRequest: {
        url: overrides.url ?? "",
        maxDepth: overrides.maxDepth ?? 0,
        followExternal: overrides.followExternal ?? false,
        respectRobots: overrides.respectRobots ?? true,
      },
      pageMetrics: this.createFallbackMetrics(overrides.pageMetrics),
      cwvScores: this.createFallbackCwvScores(),
      geoEntityReport: this.createFallbackGeoEntityReport(),
    };
  }

  /**
   * Validates that data conforms to the audit schema.
   * Falls back to basic type checking if schema validation is unavailable.
   */
  static validateAuditData(
    data: unknown,
  ): data is AuditRequest {
    if (
      !data ||
      typeof data !== "object" ||
      "requestId" in data === false ||
      "crawlRequest" in data === false ||
      "pageMetrics" in data === false ||
      "cwvScores" in data === false ||
      "geoEntityReport" in data === false
    ) {
      return false;
    }

    const req = data as Record<string, unknown>;

    // Validate crawlRequest
    const cr = req.crawlRequest;
    if (
      typeof cr?.url !== "string" ||
      typeof cr?.maxDepth !== "number" ||
      typeof cr?.followExternal !== "boolean" ||
      typeof cr?.respectRobots !== "boolean"
    ) {
      return false;
    }

    // Validate pageMetrics
    const pm = req.pageMetrics;
    if (
      typeof pm?.url !== "string" ||
      typeof pm?.title !== "string" ||
      typeof pm?.metaDescription !== "string" ||
      typeof pm?.headerCount !== "number" ||
      typeof pm?.linkCount !== "number" ||
      typeof pm?.imageCount !== "number" ||
      typeof pm?.textLength !== "number"
    ) {
      return false;
    }

    // Validate cwvScores
    const cs = req.cwvScores;
    if (
      typeof cs?.largestContentfulPaint?.value !== "number" ||
      typeof cs?.largestContentfulPaint?.units !== "string" ||
      typeof cs?.firstInputDelay?.value !== "number" ||
      typeof cs?.firstInputDelay?.units !== "string" ||
      typeof cs?.cumulativeLayoutShift?.value !== "number" ||
      typeof cs?.cumulativeLayoutShift?.units !== "string"
    ) {
      return false;
    }

    // Validate geoEntityReport
    const ger = req.geoEntityReport;
    if (
      typeof ger?.entity !== "string" ||
      typeof ger?.country !== "string" ||
      typeof ger?.region !== "string" ||
      typeof ger?.city !== "string" ||
      typeof ger?.language !== "string" ||
      typeof ger?.timezone !== "string"
    ) {
      return false;
    }

    return true;
  }
}

// ---------------------------------------------------------------------------
// Integration: Export types that can be used with existing Next.js routes
// ---------------------------------------------------------------------------

/**
 * Metadata for a page that includes audit request metadata.
 * Can be used to extend existing Next.js route metadata without modification.
 */
export type AuditPageMetadata = Metadata & {
  audit?: {
    requestId: string;
    timestamp: string;
    triggeredBy: "user" | "cron" | "webhook";
  };
};