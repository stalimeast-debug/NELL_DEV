// Strict PII-free volunteer QR payload encoder/decoder: volcheck:v1:<volunteer_id>

export const QR_PREFIX = "volcheck:v1:";

const VOLUNTEER_ID_PATTERN = /^[a-zA-Z0-9_-]{1,64}$/;

export function encodeVolunteerQr(volunteerId: string): string {
  const trimmed = volunteerId.trim();
  return `${QR_PREFIX}${trimmed}`;
}

export interface DecodedVolunteerQr {
  volunteerId: string;
  normalizedPayload: string;
}

/**
 * Parses either a full QR payload ("volcheck:v1:v_001") or a manual volunteer ID ("v_001").
 * Returns null if the input is empty or malformed.
 */
export function decodeVolunteerQr(raw: string): DecodedVolunteerQr | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  let candidate = trimmed;
  if (trimmed.toLowerCase().startsWith(QR_PREFIX)) {
    candidate = trimmed.slice(QR_PREFIX.length).trim();
  }

  if (!VOLUNTEER_ID_PATTERN.test(candidate)) {
    return null;
  }

  return {
    volunteerId: candidate,
    normalizedPayload: `${QR_PREFIX}${candidate}`,
  };
}
