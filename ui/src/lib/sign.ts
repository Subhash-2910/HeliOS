/**
 * The browser half of a signed approval (HELIOS_MASTER.md §5.5,
 * contracts/canonical.md steps 5 and 6).
 *
 * Pure functions only: bytes in, bytes out. Key storage and registration are
 * in lib/keys.ts. This file has no app imports so `pnpm test` can run it in
 * Node against the server's vector (sign.test.ts).
 *
 * What gets signed is the ASCII bytes of "HELIOS-APPROVAL-v1\n" + action_hash
 * (one newline, none trailing): Ed25519, detached, base64url without padding.
 */
import * as ed from "@noble/ed25519";

const SIGN_PREFIX = "HELIOS-APPROVAL-v1\n";
const ACTION_HASH = /^[0-9a-f]{64}$/;

export function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

export function fromBase64Url(text: string): Uint8Array {
  const padded = text.replaceAll("-", "+").replaceAll("_", "/") + "=".repeat((4 - (text.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
}

/** SHA-256 of the UTF-8 bytes of `text`, lowercase hex. The action hash is this over the canonical string. */
export async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** The exact bytes an approval signs. Throws unless `actionHash` is 64 lowercase hex characters. */
export function signedMessage(actionHash: string): Uint8Array {
  if (!ACTION_HASH.test(actionHash)) throw new Error("The action hash must be 64 lowercase hex characters.");
  return new TextEncoder().encode(SIGN_PREFIX + actionHash);
}

/** Detached Ed25519 signature over the approval message, base64url without padding (86 characters). */
export async function signActionHash(actionHash: string, secretKey: Uint8Array): Promise<string> {
  return toBase64Url(await ed.signAsync(signedMessage(actionHash), secretKey));
}

export async function publicKeyOf(secretKey: Uint8Array): Promise<Uint8Array> {
  return ed.getPublicKeyAsync(secretKey);
}

/** Both halves base64url. The secret key never leaves the browser; only the public key is registered. */
export interface StoredKeyPair {
  secretKey: string;
  publicKey: string;
}

export async function generateKeyPair(): Promise<StoredKeyPair> {
  const secretKey = ed.utils.randomSecretKey();
  return { secretKey: toBase64Url(secretKey), publicKey: toBase64Url(await publicKeyOf(secretKey)) };
}
