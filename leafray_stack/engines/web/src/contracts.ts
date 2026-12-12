/**
 * LeafRay HyperFrames & Web Engine Component Contracts (Section 11 & 17 aligned).
 * Strict schema contract consumed by Codex's future sandboxed renderer & validated via tsc.
 */

export type AspectRatio = "16:9" | "9:16" | "1:1";
export type OutputFormat = "mp4_yuv420p" | "webm_vp9_alpha";

export interface SecurityBoundarySpec {
  readonly treatAsUntrustedCode: true;
  readonly allowNetworkRequests: false;
  readonly hostResolverBlockRule: "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost";
  readonly allowExternalAssetUrls: false;
  readonly requiredBrowserFlags: readonly string[];
}

export interface TimingContract {
  readonly minDurationSeconds: number;
  readonly maxDurationSeconds: number;
  readonly defaultDurationSeconds: number;
  readonly supportedFps: readonly (24 | 30 | 60)[];
  readonly deterministicSeekGlobal: "window.__hyperframesSeek(tSeconds)";
}

export interface ResourceBudget {
  readonly maxWorkers: 2;
  readonly maxChromiumMemoryMiB: 3200;
  readonly timeoutSeconds: 120;
}

export interface ParameterSchemaField {
  readonly type: "string" | "number" | "boolean" | "enum" | "cue_list";
  readonly required: boolean;
  readonly maxLength?: number;
  readonly min?: number;
  readonly max?: number;
  readonly values?: readonly string[];
  readonly defaultValue: unknown;
}

export interface CreativeComponentContract {
  readonly componentId: string;
  readonly version: string;
  readonly capabilityIds: readonly string[];
  readonly engine: "hyperframes" | "regl-gl-transitions" | "three-webgl";
  readonly runtimeVersion: string;
  readonly entryHtml: string;
  readonly supportedAspects: readonly AspectRatio[];
  readonly supportedResolutions: readonly string[];
  readonly outputFormats: readonly OutputFormat[];
  readonly transparentAlpha: boolean;
  readonly timing: TimingContract;
  readonly resources: ResourceBudget;
  readonly security: SecurityBoundarySpec;
  readonly assetDependencies: readonly string[];
  readonly parameters: Record<string, ParameterSchemaField>;
  readonly invocationExample: string;
}

export const DEFAULT_SANDBOX_POLICY: SecurityBoundarySpec = {
  treatAsUntrustedCode: true,
  allowNetworkRequests: false,
  hostResolverBlockRule: "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, localhost",
  allowExternalAssetUrls: false,
  requiredBrowserFlags: [
    "--disable-extensions",
    "--disable-background-networking",
    "--no-sandbox-note:run-inside-windows-job-object",
  ],
};

export function validateComponentTiming(
  contract: CreativeComponentContract,
  durationSeconds: number,
  aspect: AspectRatio
): { ok: boolean; reason?: string } {
  if (!contract.supportedAspects.includes(aspect)) {
    return { ok: false, reason: `Unsupported aspect ratio: ${aspect}` };
  }
  if (
    durationSeconds < contract.timing.minDurationSeconds ||
    durationSeconds > contract.timing.maxDurationSeconds
  ) {
    return { ok: false, reason: `Duration ${durationSeconds}s out of bounds` };
  }
  return { ok: true };
}
